"""Ollama 번역 호출 (설계서 4-4).

    r = translate(p.text, "ko2en")                       # p = protect(...) 결과
    r = translate(p.text, "ko2en", retry_flags=["placeholder_broken"], missing=["[[KEEP_2]]"])
    r.translation  # 번역문 (자리표시자 그대로). <translation> 태그가 없으면 None + flags에 "bad_format"

점검(checks.py)과 재시도 판단은 pipeline.py가 한다. 여기서는 한 번 번역하는 일만 한다.
"""
from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field

import requests

from . import config
from .prompts import build_system, build_user

_HANGUL = re.compile(r"[가-힣ㄱ-ㆎ]")
_PARA_SEP = re.compile(r"(\n[ \t]*\n\s*)")          # 빈 줄 (구분자째 보관)
_JSON_OBJ = re.compile(r"\{[\s\S]*\}")
_TAG_OPEN = re.compile(r"<translation>\s*", re.I)
_TAG_CLOSE = re.compile(r"\s*</translation>[\s\S]*$", re.I)

# 출력은 <translation>…</translation> 태그로 받는다 (11/17 변경).
# JSON 형식(format 스키마)은 원문에 큰따옴표가 있으면 번역기가 그 자리에서 문자열을 닫아 번역이 끊겼다.
STOP = ["</translation>"]


@dataclass
class TranslateResult:
    translation: str | None              # 번역문 (조각을 다시 이은 것). 형식이 깨지면 None
    flags: list[str] = field(default_factory=list)   # "bad_format", "output_truncated"
    raw: list[str] = field(default_factory=list)      # 조각별 모델 원래 출력 (기록용)
    n_chunks: int = 1
    elapsed_sec: float = 0.0
    prompt_tokens: int = 0
    output_tokens: int = 0
    model: str = ""
    temperature: float = 0.0


# ── 토큰 수 어림 ──

def estimate_tokens(text: str) -> int:
    """번역 모델 토큰 수 어림값 (나누기 판단용. Qwen 기준으로 잡았고 EXAONE은 8-4에서 다시 잼). 한글은 글자당 약 1토큰, 나머지는 약 3.5글자당 1토큰.
    실제 비율은 8-4 token_ratio.py로 재고, 필요하면 여기를 고친다."""
    n_ko = len(_HANGUL.findall(text))
    return int(n_ko + (len(text) - n_ko) / 3.5) + 1


# ── 길이 초과 시 나누기 ──

def split_chunks(text: str, max_tokens: int = config.MAX_INPUT_TOKENS) -> list[tuple[str, str]]:
    """[(조각, 뒤에 붙일 구분자), ...]. 빈 줄 → 줄 순서로 나누고, 한 줄 안에서는 자르지 않는다
    (자리표시자가 쪼개지지 않음). 구분자는 원문 그대로 보관했다가 다시 붙인다."""
    if estimate_tokens(text) <= max_tokens:
        return [(text, "")]

    # 1) 빈 줄 단위 조각 [(문단, 구분자)]
    parts = _PARA_SEP.split(text)
    units = [(parts[i], parts[i + 1] if i + 1 < len(parts) else "") for i in range(0, len(parts), 2)]

    # 2) 그래도 큰 문단은 줄 단위로 더 나눔
    fine: list[tuple[str, str]] = []
    for para, sep in units:
        if estimate_tokens(para) <= max_tokens:
            fine.append((para, sep))
            continue
        lines = para.split("\n")
        for j, line in enumerate(lines):
            fine.append((line, "\n" if j < len(lines) - 1 else sep))

    # 3) 한도 안에서 앞에서부터 묶기
    chunks: list[tuple[str, str]] = []
    buf, buf_sep = "", ""
    for piece, sep in fine:
        cand = buf + buf_sep + piece if buf else piece
        if buf and estimate_tokens(cand) > max_tokens:
            chunks.append((buf, buf_sep))
            buf, buf_sep = piece, sep
        else:
            buf, buf_sep = cand, sep
    chunks.append((buf, buf_sep))
    return chunks


# ── Ollama 호출 ──

def call_ollama(system: str, user: str, *, model: str, temperature: float, num_predict: int) -> dict:
    body = {
        "model": model,
        "stream": False,
        "keep_alive": config.KEEP_ALIVE,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        "options": {
            "num_ctx": config.NUM_CTX,
            "temperature": temperature,
            "seed": config.SEED,
            "num_predict": num_predict,
            "stop": STOP,               # 닫는 태그에서 멈춤 (뒤에 군말을 붙이지 않게, 시간도 절약)
        },
    }
    if config.NUM_GPU is not None:
        body["options"]["num_gpu"] = config.NUM_GPU
    resp = requests.post(f"{config.OLLAMA_URL}/api/chat", json=body, timeout=600)
    resp.raise_for_status()
    return resp.json()


def parse_translation(content: str) -> str | None:
    """모델 출력에서 <translation> 뒤의 번역문을 꺼낸다 (닫는 태그는 stop으로 잘려 없을 수 있음).
    태그가 없으면 예전 JSON 형식 {"translation": "..."}도 찾아본다. 둘 다 없으면 None."""
    m = _TAG_OPEN.search(content)
    if m:
        return _TAG_CLOSE.sub("", content[m.end():]).strip("\n")
    for cand in (content, *(_JSON_OBJ.findall(content) or [])):
        try:
            obj = json.loads(cand)
        except (json.JSONDecodeError, TypeError):
            continue
        if isinstance(obj, dict) and isinstance(obj.get("translation"), str):
            return obj["translation"]
    return None


_WRAP_TAG = re.compile(r"^\s*<([^<>/\s]{1,20})>\s*\n?([\s\S]*?)\n?\s*</\1>\s*$")


def untagged_translation(content: str, source: str) -> str | None:
    """<translation> 태그 없이 온 답을 번역으로 받을지 (11/19, config.ACCEPT_UNTAGGED).
    - 다른 태그 한 쌍으로 통째로 감싼 것(<번역>…</번역>, <text>…</text>)은 벗긴다.
    - 비었거나, 원문보다 지나치게 길거나(3배+40자, 군말·폭주), 안에 <translation>이 남아 있으면 받지 않는다.
    받은 뒤에도 나머지 점검(자리표시자·언어·길이·주입 문구)은 그대로 거친다."""
    text = content.strip()
    m = _WRAP_TAG.match(text)
    if m:
        text = m.group(2).strip()
    if not text or "<translation" in text.lower() or len(text) > 3 * len(source) + 40:
        return None
    return text


def translate(
    text: str,
    prompt: str,
    *,
    retry_flags: list[str] | None = None,
    missing: list[str] | None = None,
    model: str | None = None,
    temperature: float | None = None,
    max_tokens: int = config.MAX_INPUT_TOKENS,
) -> TranslateResult:
    """prompt: "ko2en" | "en2ko_result" | "en2ko_dataset" (prompts.SYSTEM).
    retry_flags가 있으면 걸린 항목 경고를 지시문에 덧붙인다 (재시도)."""
    model = model or config.MODEL_BY_PROMPT.get(prompt) or config.TRANSLATE_MODEL
    temperature = config.TEMPERATURE if temperature is None else temperature
    res = TranslateResult(translation=None, model=model, temperature=temperature)

    if not text.strip():
        res.translation = text
        return res

    if model.startswith("nllb"):   # 번역 전용 모델: 지시문 없음, 재시도는 문장 단위로 더 잘게
        from .nllb import nllb_translate
        t0 = time.time()
        direction = "ko2en" if prompt == "ko2en" else "en2ko"
        out, n_in, n_out, n_seg = nllb_translate(text, direction, model, fine=bool(retry_flags))
        res.translation, res.prompt_tokens, res.output_tokens, res.n_chunks = out, n_in, n_out, n_seg
        res.raw = [out]
        res.elapsed_sec = round(time.time() - t0, 2)
        return res

    system = build_system(prompt, retry_flags, missing)

    chunks = split_chunks(text, max_tokens)
    res.n_chunks = len(chunks)
    out_parts: list[str] = []
    t0 = time.time()
    for chunk, sep in chunks:
        num_predict = max(256, 2 * estimate_tokens(chunk) + 64)   # 출력 한도: 입력의 약 2배
        r = call_ollama(system, build_user(chunk), model=model, temperature=temperature, num_predict=num_predict)
        content = r.get("message", {}).get("content", "")
        res.raw.append(content)
        res.prompt_tokens += r.get("prompt_eval_count", 0) or 0
        res.output_tokens += r.get("eval_count", 0) or 0
        if (r.get("eval_count") or 0) >= num_predict:
            res.flags.append("output_truncated")
        parsed = parse_translation(content)
        if parsed is None and config.ACCEPT_UNTAGGED:
            parsed = untagged_translation(content, chunk)
            if parsed is not None:
                res.flags.append("untagged")          # 기록용 (실패 아님)
        if parsed is None:
            res.flags.append("bad_format")
            out_parts = []
            break
        out_parts.append(parsed + sep)
    res.elapsed_sec = round(time.time() - t0, 2)
    res.flags = sorted(set(res.flags))
    if "bad_format" not in res.flags:
        res.translation = "".join(out_parts)
    return res


# ── 줄 단위 번역 (자리표시자가 깨졌을 때 마지막 재시도, 11/19) ──

_KEEP_ANY = re.compile(r"\[\[KEEP_\d+\]\]")
_WORDISH = re.compile(r"[A-Za-z가-힣]")


def has_words(line: str) -> bool:
    """자리표시자를 빼고도 번역할 글자가 있는 줄인가."""
    return bool(_WORDISH.search(_KEEP_ANY.sub("", line)))


def can_split_lines(text: str) -> bool:
    """번역할 글자가 있는 줄이 2개 이상이어야 줄 단위로 나누는 의미가 있다."""
    return sum(has_words(ln) for ln in text.split("\n")) >= 2


def keeps_still_possible(done_text: str, mapping: dict[str, str]) -> bool:
    """지금까지 번역한 부분의 자리표시자가 아직 통과할 수 있는 상태인가.
    뒤 줄은 뒤에 이어 붙을 뿐이므로, 지금까지 나온 자리표시자 순서가 원래 순서의 **앞부분**이 아니거나
    고칠 수 없는 깨진 모양이 남아 있으면 마지막 점검(placeholder_broken)에서 반드시 실패한다."""
    from .protect import repair_placeholders   # protect → patterns만 쓰므로 순환 없음
    fixed, _ = repair_placeholders(done_text, mapping)
    found = _KEEP_ANY.findall(fixed)
    if config.ALLOW_ORDER_CHANGE:     # 순서는 상관없음 → 중복·없는 번호만 확정 실패
        if len(set(found)) != len(found) or any(k not in mapping for k in found):
            return False
    elif found != list(mapping)[: len(found)]:
        return False
    return not re.search(r"KEEP_\d+", _KEEP_ANY.sub("", fixed), re.I)


def translate_lines(text: str, prompt: str, *, model: str | None = None,
                    temperature: float | None = None,
                    mapping: dict[str, str] | None = None) -> TranslateResult:
    """한 줄씩 따로 번역해 다시 잇는다. 줄바꿈·들여쓰기는 그대로, 자리표시자·기호만 있는 줄은 번역하지 않는다.
    한 번에 다루는 자리표시자가 줄고, 번역기가 패턴을 혼자 이어 쓰거나 글 속 명령에 넘어갈 여지가 줄어든다.
    아주 짧은 줄은 EXAONE이 <translation> 태그 없이 답하므로, 태그가 아예 없는 짧은 답은 번역으로 받는다
    (나머지 점검은 그대로 거침).
    mapping을 주면 줄마다 자리표시자를 보고, 이미 실패가 확정되면 남은 줄은 번역하지 않고 원문 그대로 붙여
    돌려준다 (flags에 "line_early_stop"). 마지막 점검 결과는 끝까지 번역한 것과 같고 시간만 준다 (11/19)."""
    res = TranslateResult(translation=None, model=model or config.TRANSLATE_MODEL,
                          temperature=config.TEMPERATURE if temperature is None else temperature)
    t0 = time.time()
    out_lines: list[str] = []
    n = 0
    src_lines = text.split("\n")
    for i, line in enumerate(src_lines):
        if not has_words(line):
            out_lines.append(line)
            continue
        lead = line[: len(line) - len(line.lstrip())]
        body = line.strip()
        r = translate(body, prompt, model=model, temperature=temperature)
        n += 1
        res.prompt_tokens += r.prompt_tokens
        res.output_tokens += r.output_tokens
        res.raw.extend(r.raw)
        res.flags.extend(f for f in r.flags if f != "bad_format")
        got = r.translation
        if got is None and r.raw and "<" not in r.raw[0] and len(r.raw[0].strip()) <= 3 * len(body) + 40:
            got = r.raw[0].strip()                     # 태그 없이 번역만 온 경우
        if got is None:
            res.flags.append("bad_format")
            res.elapsed_sec = round(time.time() - t0, 2)
            res.flags = sorted(set(res.flags))
            res.n_chunks = n
            return res
        out_lines.append(lead + got.strip())
        if mapping and i + 1 < len(src_lines) and not keeps_still_possible("\n".join(out_lines), mapping):
            out_lines.extend(src_lines[i + 1:])        # 남은 줄은 원문 그대로 (어차피 실패)
            res.flags.append("line_early_stop")
            break
    res.translation = "\n".join(out_lines)
    res.n_chunks = n
    res.flags = sorted(set(res.flags) | {"line_mode"})
    res.elapsed_sec = round(time.time() - t0, 2)
    return res
