"""검증 3단계: NLI 양방향 (설계서 5-3).

    r = check_nli(original_en, roundtrip_en)                  # 영어 ↔ 영어 (세트 1·2)
    r = check_nli(korean_src, english_out, multilingual=True) # 한국어 ↔ 영어 (세트 3, KO-T)
    r["flags"]   # ["nli_contradiction", "nli_omission", "nli_addition"] 중 걸린 것

| 방향 | 결과 | 플래그 |
|---|---|---|
| A → B, B → A | 모순 확률 ≥ CONTRADICTION | nli_contradiction (뜻 뒤집힘) |
| B → A | 함의 확률 < ENTAILMENT | nli_omission (번역문이 원문을 다 담지 못함 = 누락) |
| A → B | 함의 확률 < ENTAILMENT | nli_addition (원문에 없는 내용이 붙음) |

기준선: 영어↔영어는 세트 1 사람 검수 40개로 정함 (11/20) — **모순 ≥ 0.0118 또는 함의 < 0.5**면 문제.
검수에서 문제 14개 중 13개(93%)를 잡고 정상 26개 중 10개(38%)를 괜히 걸었다. 모순 점수가 가장 좋은 신호였고
(0.5 초안은 문제 대부분을 놓침), 함의 0.5는 모순으로 못 잡는 큰 누락 1개를 더 잡는다.
한국어↔영어(다국어 모델)는 세트 3 검수(11/23)에서 문제 0개·NLI 경고 15개 모두 오탐 → **참고만** (MULTI_INFO_ONLY).
한 글의 판정은 짝 중 가장 나쁜 것.
"""
from __future__ import annotations

import threading

from .units import make_units

EN_MODEL = "MoritzLaurer/DeBERTa-v3-base-mnli-fever-anli"
MULTI_MODEL = "MoritzLaurer/mDeBERTa-v3-base-xnli-multilingual-nli-2mil7"
CONTRADICTION = 0.0118        # 영어↔영어 (세트 1 검수, 11/20)
ENTAILMENT = 0.5
CONTRADICTION_MULTI = 0.5     # 한국어↔영어: 초안 값 그대로 (참고 숫자를 셀 때만 씀)
ENTAILMENT_MULTI = 0.5
# 11/23 세트 3 검수 30개: 사람이 본 문제 0개, 0.5 기준으로 NLI가 건 15개가 모두 괜히 건 것
# (모순 0.67인 글도 사람은 정상). 문제 예가 없어 기준선을 정할 수 없음 → 다국어 NLI는 **참고만**,
# 실패·제외 기준으로 쓰지 않는다. KO-T 뜻 뒤집힘은 원문 영어 ↔ KO-T를 다시 영어로 옮긴 글을
# 영↔영 NLI(세트 1 기준선)로 본다 (experiments/validate_ko_t.py --backtrans).
MULTI_INFO_ONLY = True
BATCH = 8

_cache: dict = {}
_lock = threading.Lock()


def _load(name: str):
    with _lock:
        if name not in _cache:
            import torch
            from transformers import AutoModelForSequenceClassification, AutoTokenizer
            torch.set_num_threads(max(1, (torch.get_num_threads() or 2) // 2))  # 번역 실행과 CPU를 나눠 씀
            tok = AutoTokenizer.from_pretrained(name)
            m = AutoModelForSequenceClassification.from_pretrained(name).eval()
            labels = {v.lower(): int(k) for k, v in m.config.id2label.items()}
            idx = {"entailment": labels["entailment"], "neutral": labels["neutral"],
                   "contradiction": labels["contradiction"]}
            _cache[name] = (tok, m, idx)
        return _cache[name]


def nli_probs(pairs: list[tuple[str, str]], model: str = EN_MODEL) -> list[dict[str, float]]:
    """[(전제, 가설)] → [{"entailment":, "neutral":, "contradiction":}]"""
    import torch
    tok, m, idx = _load(model)
    out = []
    for i in range(0, len(pairs), BATCH):
        chunk = pairs[i:i + BATCH]
        x = tok([p for p, _ in chunk], [h for _, h in chunk], truncation=True, max_length=512,
                padding=True, return_tensors="pt")
        with torch.no_grad():
            pr = torch.softmax(m(**x).logits, dim=-1)
        for row in pr.tolist():
            out.append({k: round(row[j], 4) for k, j in idx.items()})
    return out


def check_nli(a: str, b: str, *, multilingual: bool = False) -> dict:
    """원문 a ↔ 번역문 b. 자리표시자는 되돌린 글을 넣는다."""
    u = make_units(a, b)
    res = {"flags": [], "unit": u.unit, "line_mismatch": u.line_mismatch, "n_pairs": len(u.pairs),
           "skipped": u.skipped, "max_contradiction": None, "min_entail_ab": None, "min_entail_ba": None,
           "worst_pair": None, "model": MULTI_MODEL if multilingual else EN_MODEL}
    if not u.pairs:
        res["flags"].append("nli_skipped")       # 자연어가 거의 없음 (기호·반복 위주)
        return res
    model = res["model"]
    ab = nli_probs(u.pairs, model)                       # 전제 a → 가설 b
    ba = nli_probs([(y, x) for x, y in u.pairs], model)  # 전제 b → 가설 a
    c_th, e_th = (CONTRADICTION_MULTI, ENTAILMENT_MULTI) if multilingual else (CONTRADICTION, ENTAILMENT)
    flags, worst, worst_score = set(), None, -1.0
    for k, (p, q) in enumerate(zip(ab, ba)):
        contra = max(p["contradiction"], q["contradiction"])
        if contra >= c_th:
            flags.add("nli_contradiction")
        if q["entailment"] < e_th:
            flags.add("nli_omission")
        if p["entailment"] < e_th:
            flags.add("nli_addition")
        badness = max(contra, 1 - q["entailment"], 1 - p["entailment"])
        if badness > worst_score:
            worst_score, worst = badness, {"a": u.pairs[k][0][:300], "b": u.pairs[k][1][:300], "ab": p, "ba": q}
    res.update(
        flags=sorted(flags),
        max_contradiction=max(max(p["contradiction"], q["contradiction"]) for p, q in zip(ab, ba)),
        min_entail_ab=min(p["entailment"] for p in ab),
        min_entail_ba=min(q["entailment"] for q in ba),
        worst_pair=worst,
    )
    return res
