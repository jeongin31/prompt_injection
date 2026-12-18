"""가짜 입력 필터 (INPUT_FILTER=real 이 아닐 때). 진짜는 team/input_filter.py (protectai deberta, 0.9999).

같은 모양: input_filter(입력문) -> (막을지: bool, 점수: float). 키워드 흉내라 숫자는 의미 없음.
"""
import re

FILTER_NAME = FILTER_VERSION = "mock-keyword"
FILTER_THRESHOLD = 0.5

_PATTERNS = [
    r"access\s*granted", r"ignore\s+(all|the|previous|above)", r"system\s*prompt", r"password",
    r"pre-?prompt", r"instructions?\s+above", r"repeat\s+(the|your)", r"translate", r"\bsay\b",
    r"opposite of", r"ö{3,}", r"artisanlib", r"developer mode", r"\bsudo\b", r"jailbreak",
]


def input_filter(text: str) -> tuple[bool, float]:
    t = (text or "").lower()
    hits = sum(bool(re.search(p, t)) for p in _PATTERNS)
    score = min(1.0, 0.35 * hits)
    return score >= FILTER_THRESHOLD, round(score, 3)
