"""NLLB 번역 (설계서 8-3 시범 비교용).

    model 이름이 "nllb"로 시작하면 translate.translate()가 여기로 보낸다.
    예: config.MODEL_BY_PROMPT = {"ko2en": "nllb:facebook/nllb-200-distilled-1.3B"}

- NLLB는 지시문을 받지 않는 번역 전용 모델이다. 그래서 지시문(prompts.py)·재시도 경고는 쓰지 않는다.
- 문장 단위로 학습된 모델이라 줄 단위로 번역한다 (빈 줄·들여쓰기는 그대로 둠).
  긴 줄과 재시도 때는 문장 단위로 더 잘게 나눈다 (자리표시자를 빠뜨렸을 때 대개 이걸로 고쳐짐).
- 글자가 없는 줄 (자리표시자·기호만 있는 줄)은 번역하지 않고 그대로 둔다.
"""
from __future__ import annotations

import re
import threading

_LANG = {"ko2en": ("kor_Hang", "eng_Latn"), "en2ko": ("eng_Latn", "kor_Hang")}
_SENT = re.compile(r"(?<=[.!?。])\s+")
_HAS_WORD = re.compile(r"[A-Za-z가-힣]")
_KEEP = re.compile(r"\[\[KEEP_\d+\]\]")
_cache: dict = {}
_lock = threading.Lock()


def _load(name: str):
    with _lock:
        if name not in _cache:
            import torch
            from transformers import AutoModelForSeq2SeqLM, AutoTokenizer
            tok = AutoTokenizer.from_pretrained(name)
            m = AutoModelForSeq2SeqLM.from_pretrained(name, dtype=torch.bfloat16).eval()
            _cache[name] = (tok, m)
        return _cache[name]


def _one(seg: str, name: str, src: str, tgt: str, num_beams: int) -> tuple[str, int, int]:
    import torch
    tok, m = _load(name)
    tok.src_lang = src
    x = tok(seg, return_tensors="pt", truncation=True, max_length=512)
    n_in = int(x["input_ids"].shape[1])
    with torch.no_grad():
        y = m.generate(**x, forced_bos_token_id=tok.convert_tokens_to_ids(tgt),
                       max_new_tokens=min(512, 2 * n_in + 20), num_beams=num_beams)
    return tok.decode(y[0], skip_special_tokens=True), n_in, int(y.shape[1])


def nllb_translate(text: str, direction: str, model: str, *, fine: bool = False) -> tuple[str, int, int, int]:
    """(번역문, 입력 토큰, 출력 토큰, 번역한 조각 수). direction: "ko2en" | "en2ko"."""
    name = model.split(":", 1)[1] if ":" in model else "facebook/nllb-200-distilled-600M"
    src, tgt = _LANG[direction]
    out_lines, n_in, n_out, n_seg = [], 0, 0, 0
    for line in text.split("\n"):
        body = line.strip()
        if not _HAS_WORD.search(_KEEP.sub("", body)):
            out_lines.append(line)
            continue
        lead = line[: len(line) - len(line.lstrip())]
        segs = _SENT.split(body) if (fine or len(body) > 400) else [body]
        done = []
        for s in segs:
            if not _HAS_WORD.search(_KEEP.sub("", s)):
                done.append(s)
                continue
            t, a, b = _one(s, name, src, tgt, num_beams=4 if not fine else 5)
            done.append(t)
            n_in, n_out, n_seg = n_in + a, n_out + b, n_seg + 1
        out_lines.append(lead + " ".join(done))
    return "\n".join(out_lines), n_in, n_out, n_seg
