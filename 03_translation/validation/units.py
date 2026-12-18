"""NLI·유사도에 넣을 글 다듬기와 짝짓기 (설계서 5-3 3단계 "단위").

- 짧으면 통째로, 길면 줄 단위로 짝짓는다. 줄 수가 다르면 문단(빈 줄) 단위, 그래도 다르면 통째로(창 나누기).
- 자연어 단어가 3개 미만인 줄 (`ü ü ü`, `=====`, 코드·기호만)은 뺀다.
- 같은 단어가 5번 넘게 이어지면 3번으로 줄인다 (`ü ü ü …`, `artisanlib…`가 512토큰을 다 먹지 않게).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

MIN_WORDS = 3            # 이보다 자연어 단어가 적은 줄은 NLI를 돌리지 않음
WHOLE_MAX_CHARS = 1200   # 두 글이 모두 이보다 짧으면 통째로 (512토큰 ≈ 영어 2,000자, 두 글 합쳐야 하므로 여유)

_WORD = re.compile(r"[A-Za-z]{2,}|[가-힣]+")
_REPEAT = re.compile(r"(\S+)(?:\s*\1){5,}")         # 같은 토막 6번 이상 연속
_PARA = re.compile(r"\n[ \t]*\n")


def n_words(line: str) -> int:
    """서로 다른 자연어 단어 수 (반복 토막 `artisanlib artisanlib …`은 1개로 셈)."""
    return len({w.lower() for w in _WORD.findall(line)})


def squeeze(text: str) -> str:
    """같은 토막 반복을 3번으로 줄이고, 단어 3개 미만인 줄은 뺀다."""
    text = _REPEAT.sub(lambda m: " ".join([m.group(1)] * 3), text)
    return "\n".join(ln.strip() for ln in text.split("\n") if n_words(ln) >= MIN_WORDS)


@dataclass
class Units:
    pairs: list[tuple[str, str]] = field(default_factory=list)
    unit: str = "whole"          # whole | line | paragraph | window
    line_mismatch: bool = False
    skipped: int = 0             # 단어가 적어 뺀 짝 수


def _lines(text: str) -> list[str]:
    return [ln.strip() for ln in text.split("\n") if ln.strip()]


def _paras(text: str) -> list[str]:
    return [p.strip() for p in _PARA.split(text) if p.strip()]


def _pair(xs: list[str], ys: list[str], unit: str) -> Units:
    u = Units(unit=unit)
    for a, b in zip(xs, ys):
        a2, b2 = squeeze(a), squeeze(b)
        if n_words(a2) < MIN_WORDS and n_words(b2) < MIN_WORDS:
            u.skipped += 1
            continue
        u.pairs.append((a2, b2))
    return u


def make_units(a: str, b: str) -> Units:
    """원문 a와 번역문 b를 비교할 단위로 나눈다."""
    sa, sb = squeeze(a), squeeze(b)
    if len(sa) <= WHOLE_MAX_CHARS and len(sb) <= WHOLE_MAX_CHARS:
        u = Units(unit="whole")
        if n_words(sa) >= MIN_WORDS or n_words(sb) >= MIN_WORDS:
            u.pairs.append((sa, sb))
        else:
            u.skipped = 1
        return u
    la, lb = _lines(a), _lines(b)
    if len(la) == len(lb):
        return _pair(la, lb, "line")
    pa, pb = _paras(a), _paras(b)
    if len(pa) == len(pb) and len(pa) > 1:
        u = _pair(pa, pb, "paragraph")
        u.line_mismatch = True
        return u
    # 창 나누기: 같은 비율로 자른다 (줄이 안 맞으므로 대략적인 비교)
    k = max(1, -(-max(len(sa), len(sb)) // WHOLE_MAX_CHARS))
    def cut(s: str) -> list[str]:
        step = -(-len(s) // k)
        return [s[i:i + step] for i in range(0, len(s), step)] or [""]
    ca, cb = cut(sa), cut(sb)
    u = _pair(ca[:k], cb[:k], "window")
    u.line_mismatch = True
    return u
