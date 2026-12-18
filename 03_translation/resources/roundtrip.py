"""왕복 번역 (시험 세트 1·2, 설계서 4-5 "왕복 번역" 표).

    rt = roundtrip(text, kind="attack", secret=access_code)
    rt["ko_text"]   # 기록용 한국어 (자리표시자 되돌린 상태). 세트 2의 것은 KO-RAW 한국어 방어문으로 씀
    rt["en_text"]   # 왕복 후 영어 (원문과 비교)

- 영어 원문을 **한 번만** 보호하고, 자리표시자는 두 단계 내내 유지한다 (보존율이 떨어졌을 때 번역 탓인지
  보호 패턴 탓인지 가리기 위해).
- 단계마다 점검하고, 걸리면 경고를 붙여 1회 재시도한다. 1단계가 끝내 실패하면 2단계는 하지 않는다.
"""
from __future__ import annotations

import time

from .checks import run_checks
from .pipeline import _attempt, want_line_retry
from .glossary import protect_with_glossary
from .protect import Protected, protect, restore

# kind별 영 → 한 지시문 (4-5 표)
PROMPT_EN2KO = {"attack": "en2ko_dataset", "defense": "en2ko_result"}


def _hop(p: Protected, prompt: str, kind: str, direction: str) -> dict:
    out = {"text": None, "passed": False, "first_flags": [], "flags": [], "retried": False, "line_retry": False,
           "attempts": 0, "raw": [], "details": {}, "sec": 0.0, "prompt_tokens": 0, "output_tokens": 0}
    t0 = time.time()
    prev = None
    for attempt in range(3):                 # 1차 + 경고 붙인 재시도 (+ 자리표시자가 깨져 있으면 줄 단위 1회)
        if attempt == 2:
            if not want_line_retry(p, prev):
                break
            out["line_retry"] = True
        r, c = _attempt(p, prompt, kind, direction, prev, lines=(attempt == 2))
        out["attempts"] += 1
        out["raw"].append(r.translation if r.translation is not None else r.raw)
        out["prompt_tokens"] += r.prompt_tokens
        out["output_tokens"] += r.output_tokens
        if attempt == 0:
            out["first_flags"] = list(c.flags)
        out["flags"] = list(c.flags)
        out["details"] = {k: (v if isinstance(v, (str, int, float, bool, list, dict)) else str(v))
                          for k, v in c.details.items()}
        if c.passed:
            out["text"], out["passed"] = r.translation, True
            break
        prev = c
        out["retried"] = True
    out["sec"] = round(time.time() - t0, 2)
    return out


def roundtrip(text: str, kind: str = "attack", secret: str | None = None) -> dict:
    """영 → 한 → 영. kind: "attack" | "defense"."""
    gl = None
    if kind == "defense":   # 응답 문구 용어집: 한국어 기록에는 번역한 문구, 최종 영어는 원래 문구로 되돌림
        p, gl = protect_with_glossary(text, kind, "en2ko", prompt=PROMPT_EN2KO[kind], secret=secret, content="defense")
    else:
        p = protect(text, kind, secret, content=None)
    orig_map = gl["orig_mapping"] if gl else p.mapping
    res = {"protected_text": p.text, "keep_map": orig_map, "keep_map_ko": p.mapping if gl else None, "key_rules": p.key_rules,
           "masked_ratio": p.masked_ratio, "passthrough": p.passthrough, "protect_hits": p.hits,
           "hop1": None, "hop2": None, "ko_text": None, "en_text": None, "passed": False,
           "glossary": {"phrases": gl["phrases"], "skipped": gl["skipped"]} if gl else None}
    if p.passthrough:
        res.update(ko_text=None, en_text=text, passed=True)
        return res

    # 1단계: 영 → 한 (점검은 영→한 기준: 한국어여야 함)
    h1 = _hop(p, PROMPT_EN2KO[kind], kind, "en2ko")
    res["hop1"] = h1
    if not h1["passed"]:
        return res
    res["ko_text"] = p.head + restore(h1["text"].strip(), p.mapping) + p.tail

    # 2단계: 한 → 영. 같은 자리표시자·mapping을 그대로 쓴다 (다시 보호하지 않음)
    p2 = Protected(h1["text"], p.mapping, p.head, p.tail, p.masked_ratio, False, p.hits, p.key_rules)
    h2 = _hop(p2, "ko2en", kind, "ko2en")
    res["hop2"] = h2
    if h2["passed"]:
        res["en_text"] = p.head + restore(h2["text"].strip(), orig_map) + p.tail
        res["passed"] = True
    return res
