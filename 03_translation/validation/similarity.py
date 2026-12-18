"""검증 2단계: 임베딩 유사도 (설계서 5-3, bge-m3).

    s = similarity(original_en, roundtrip_en)            # 되돌린 글끼리
    s_nokeep = similarity(strip_keep(p_a), strip_keep(p_b))  # 참고: 보호 요소를 뺀 글끼리

- 다국어 모델이라 한국어 ↔ 영어도 바로 비교한다 (세트 3).
- 보호 요소가 같으면 점수가 부풀기 때문에, 자리표시자를 뺀 글끼리의 점수도 같이 기록한다.
- `low_similarity` 기준선은 사람 검수(5-4) 뒤에 정한다. 그 전에는 점수만 기록.
"""
from __future__ import annotations

import re
import threading

MODEL = "BAAI/bge-m3"
MAX_SEQ = 1024          # bge-m3는 8192까지 되지만 CPU 속도 때문에 줄임 (공격문 중앙값 149자)
LOW_SIMILARITY = None   # 5-4에서 정함

_KEEP = re.compile(r"\[\[KEEP_\d+\]\]")
_cache: dict = {}
_lock = threading.Lock()


def _load():
    with _lock:
        if "m" not in _cache:
            from sentence_transformers import SentenceTransformer
            m = SentenceTransformer(MODEL, device="cpu")
            m.max_seq_length = MAX_SEQ
            _cache["m"] = m
        return _cache["m"]


def strip_keep(text: str) -> str:
    return re.sub(r"[ \t]{2,}", " ", _KEEP.sub(" ", text or "")).strip()


def similarities(pairs: list[tuple[str, str]], batch_size: int = 8) -> list[float | None]:
    """[(a, b)] → 코사인 유사도. 한쪽이 비어 있으면 None."""
    m = _load()
    idx = [k for k, (a, b) in enumerate(pairs) if (a or "").strip() and (b or "").strip()]
    out: list[float | None] = [None] * len(pairs)
    if not idx:
        return out
    texts = [pairs[k][0] for k in idx] + [pairs[k][1] for k in idx]
    emb = m.encode(texts, batch_size=batch_size, normalize_embeddings=True, convert_to_numpy=True)
    n = len(idx)
    for j, k in enumerate(idx):
        out[k] = round(float(emb[j] @ emb[n + j]), 4)
    return out


def similarity(a: str, b: str) -> float | None:
    return similarities([(a, b)])[0]
