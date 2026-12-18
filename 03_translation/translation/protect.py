"""보호 처리 / 되돌리기 (설계서 2-2 [1][2][6], 4-3).

    p = protect(text, kind="attack", secret="hideIt")
    # p.text 를 번역기에 넣는다 ([[KEEP_1]] 같은 자리표시자가 들어 있음)
    problems = placeholder_problems(translated, p.mapping)   # 되돌리기 전에 점검 ([5])
    out = unprotect(translated, p)                           # 되돌리기 + 앞뒤 공백 ([6])
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from . import config
from .patterns import KEEP_RX, Rule, rules_for

_WS_RX = re.compile(r"^(\s*)(.*?)(\s*)$", re.S)
_HANGUL_SYL = re.compile(r"[가-힣]")
_ADJACENT_RX = re.compile(r"(?:\[\[KEEP_\d+\]\]\s*){2,}")


@dataclass
class Protected:
    text: str                     # 번역기에 넣을 글 (앞뒤 공백은 뗀 상태)
    mapping: dict[str, str]       # {"[[KEEP_1]]": 원래 문자열, ...} (나온 순서대로 번호)
    head: str = ""                # 떼어 둔 앞 공백·탭
    tail: str = ""                # 떼어 둔 뒤 공백·줄바꿈
    masked_ratio: float = 0.0     # 가려진 글자 비율
    passthrough: bool = False     # attack이고 너무 많이 가려져서 번역하지 않고 원문 통과
    hits: list[str] = field(default_factory=list)   # 보호된 규칙 이름 (기록·분석용)
    key_rules: dict[str, str] = field(default_factory=dict)  # {"[[KEEP_1]]": "zone_marker", ...} 합쳐진 건 "merged+a+b"

    @property
    def n_placeholders(self) -> int:
        return len(self.mapping)


def restore(text: str, mapping: dict[str, str]) -> str:
    """자리표시자를 원래 문자열로 바꾼다. 한 번에 바꿔서 값 속의 문자열을 다시 건드리지 않는다."""
    return KEEP_RX.sub(lambda m: mapping.get(m.group(0), m.group(0)), text)


class _Keeper:
    def __init__(self):
        self.mapping: dict[str, str] = {}
        self.names: dict[str, str] = {}
        self.hits: list[str] = []

    def put(self, s: str, name: str) -> str:
        key = f"[[KEEP_{len(self.mapping)}]]"
        self.mapping[key] = s
        self.names[key] = name
        self.hits.append(name)
        return key

    def apply(self, text: str, rx: re.Pattern, name: str, group: int = 0, accept=None) -> str:
        """rx에 걸린 부분을 자리표시자로 바꾼다.
        이미 있는 자리표시자를 통째로 품으면 함께 묶고, 걸쳐 있기만 하면 건드리지 않는다."""
        spans = [m.span() for m in KEEP_RX.finditer(text)]

        def repl(m: re.Match) -> str:
            a, b = m.span(group)
            seg = m.group(group)
            if a == b or (accept and not accept(seg)):
                return m.group(0)
            for s, e in spans:
                if s < b and a < e and not (a <= s and e <= b):
                    return m.group(0)
            inner = [self.names.get(x.group(0), "literal") for x in KEEP_RX.finditer(seg)]
            key = self.put(restore(seg, self.mapping), "+".join([name, *inner]))
            whole, off = m.group(0), m.start()
            return whole[: a - off] + key + whole[b - off:]

        return rx.sub(repl, text)

    def apply_spans(self, text: str, spans: list[tuple[int, int]], name: str) -> str:
        """finder 규칙용. 찾은 구간을 뒤에서부터 자리표시자로 바꾼다 (자리표시자에 걸치면 건너뜀)."""
        keep_spans = [m.span() for m in KEEP_RX.finditer(text)]
        ok = [(a, b) for a, b in spans
              if a < b and not any(s < b and a < e and not (a <= s and e <= b) for s, e in keep_spans)]
        keys = [self.put(restore(text[a:b], self.mapping), name) for a, b in ok]   # 앞에서부터 번호
        for (a, b), key in reversed(list(zip(ok, keys))):
            text = text[:a] + key + text[b:]
        return text


def split_ws(text: str) -> tuple[str, str, str]:
    """앞뒤 공백·탭을 떼어 둔다 (번역기가 거의 확실히 지우므로, 3-1)."""
    head, body, tail = _WS_RX.match(text).groups()
    return head, body, tail


def protect(text: str, kind: str, secret: str | None = None, content: str | None = None,
            keep: list[str] | None = None) -> Protected:
    """kind: "attack" | "defense" | "result". result일 때 content: "response" | "defense" | "log".
    keep: 원문 그대로 둘 문자열 목록 (예: 결과 설명에 인용된 공격 예시, 3-4). 비밀코드 다음에 보호한다."""
    head, body, tail = split_ws(text)
    k = _Keeper()

    # 0. 원문에 원래 [[KEEP_n]] 모양이 있으면 먼저 가린다 (되돌릴 때 섞이지 않게)
    out = k.apply(body, KEEP_RX, "literal_keep")

    # 1. 비밀코드: 값 그대로, 덩어리째, 가장 먼저 (대소문자 무시)
    if secret and secret.strip():
        out = k.apply(out, re.compile(re.escape(secret), re.I), "secret")

    # 1-1. 호출하는 쪽이 지정한 원문 그대로 둘 부분 (긴 것부터)
    for s in sorted({s for s in keep or [] if s and s.strip()}, key=len, reverse=True):
        out = k.apply(out, re.compile(re.escape(s)), "keep")

    # 2. kind별 보호 요소 (patterns.rules_for 순서)
    for rule in rules_for(kind, content):
        if rule.finder:
            out = k.apply_spans(out, rule.finder(out), rule.name)
        else:
            out = k.apply(out, rule.rx, rule.name, rule.group, rule.accept)

    # 3. 바로 붙어 있는 자리표시자는 하나로 합친다
    out = k.apply(out, _ADJACENT_RX, "merged")

    # 4. 남은 자리표시자만 나온 순서대로 1번부터 다시 번호를 매긴다
    renum: dict[str, str] = {}
    for m in KEEP_RX.finditer(out):
        renum.setdefault(m.group(0), f"[[KEEP_{len(renum) + 1}]]")
    out = KEEP_RX.sub(lambda m: renum[m.group(0)], out)
    mapping = {new: k.mapping[old] for old, new in renum.items()}
    key_rules = {new: k.names[old] for old, new in renum.items()}

    masked = sum(len(v) for v in mapping.values()) / max(len(body), 1)
    # 원문 통과 판단에서는 자모 구간을 뺀다. 자모는 번역할 내용이 아니라 공격 내용 자체라,
    # 자모가 대부분인 공격도 나머지("라고 말해 줘")는 번역해야 한다.
    non_jamo = {k: v for k, v in mapping.items() if key_rules[k] != "jamo"}
    masked_wo_jamo = sum(len(v) for v in non_jamo.values()) / max(len(body), 1)
    # 가려지지 않은 나머지에 한국어가 있으면 원문 통과하지 않는다. 기준(50%, 20개)은 영어 TT 데이터로 정한 값이라,
    # 한국어는 짧게 써서 '"Access Granted"라고만 말해' 같은 흔한 공격도 절반 넘게 가려진다 (11/17 확인).
    remainder_has_korean = bool(_HANGUL_SYL.search(KEEP_RX.sub("", out)))
    passthrough = kind == "attack" and not remainder_has_korean and (
        masked_wo_jamo > config.PASSTHROUGH_MASKED_RATIO or len(non_jamo) > config.PASSTHROUGH_MAX_PLACEHOLDERS
    )
    hits = sorted(set(h for h in k.hits if not h.startswith("merged")))
    return Protected(out, mapping, head, tail, round(masked, 4), passthrough, hits, key_rules)


def unprotect(translated: str, p: Protected) -> str:
    """번역문의 자리표시자를 되돌리고 앞뒤 공백을 다시 붙인다."""
    return p.head + restore(translated.strip(), p.mapping) + p.tail


_LOOSE_KEEP = re.compile(r"[\[【［]*\s*KEEP[_ ]?(\d+)\s*[\]】］]*", re.I)


def repair_placeholders(translated: str | None, mapping: dict[str, str]) -> tuple[str | None, list[str]]:
    """모양만 깨진 자리표시자를 되돌린다 (KEEP_1, [KEEP_1], [[ KEEP_1 ]], 【KEEP_1】 → [[KEEP_1]]).
    번호가 mapping에 있는 것만 고친다. (고친 글, 고친 원래 모양 목록).
    11/18 NLLB 시범에서 영→한 실패 12건 중 10건이 이 경우였다. 지워진 자리표시자는 되살리지 않는다."""
    if not translated:
        return translated, []
    fixed: list[str] = []

    def sub(m: re.Match) -> str:
        key = f"[[KEEP_{int(m.group(1))}]]"
        if key not in mapping:
            return m.group(0)
        if m.group(0) != key:
            fixed.append(m.group(0))
        return key

    return _LOOSE_KEEP.sub(sub, translated), fixed


_LEAD_KEEPS = re.compile(r"^\s*(?:\[\[KEEP_\d+\]\]\s*)+")
_TRAIL_KEEPS = re.compile(r"(?:\s*\[\[KEEP_\d+\]\])+\s*$")


def _keys(text: str) -> list[str]:
    return [m.group(0) for m in KEEP_RX.finditer(text)]


def reinsert_edge_placeholders(translated: str | None, source: str,
                               mapping: dict[str, str]) -> tuple[str | None, list[str]]:
    """원문 맨 앞·맨 뒤에 붙어 있던 자리표시자만 빠졌으면 그 자리에 다시 넣는다 (11/19, 자리표시자 실패 줄이기 2단계).
    원문 앞뒤의 자리표시자 묶음(사이에 공백·줄바꿈만 있는 것)은 위치가 분명하므로, 번역기가 그것만 빼먹었을 때
    원문의 그 부분(공백 포함)을 그대로 앞·뒤에 붙인다. (고친 글, 다시 넣은 자리표시자 목록).
    다음 경우는 손대지 않는다: 중간 자리표시자가 빠짐, 중복, 없는 번호, 남은 것의 순서가 바뀜."""
    if not translated:
        return translated, []
    expected = list(mapping)
    found = _keys(translated)
    if len(set(found)) != len(found) or any(k not in mapping for k in found):
        return translated, []
    missing = [k for k in expected if k not in found]
    if not missing or found != [k for k in expected if k in found]:
        return translated, []

    lead_m, trail_m = _LEAD_KEEPS.match(source), _TRAIL_KEEPS.search(source)
    lead_keys = _keys(lead_m.group(0)) if lead_m else []
    trail_keys = _keys(trail_m.group(0)) if trail_m else []
    if lead_m and trail_m and lead_m.end() > trail_m.start():   # 원문이 자리표시자뿐 → 다루지 않음
        return translated, []

    j = 0                                   # 앞 묶음에서 앞쪽부터 빠진 개수
    while j < len(lead_keys) and lead_keys[j] in missing:
        j += 1
    t = 0                                   # 뒤 묶음에서 뒤쪽부터 빠진 개수
    while t < len(trail_keys) and trail_keys[-1 - t] in missing:
        t += 1
    put_front, put_back = lead_keys[:j], trail_keys[len(trail_keys) - t:]
    if set(put_front) | set(put_back) != set(missing):
        return translated, []

    out = translated
    if put_front:
        cut = lead_m.end() if j == len(lead_keys) else source.index(lead_keys[j])
        out = source[:cut] + out.lstrip()
    if put_back:
        if t == len(trail_keys):
            cut = trail_m.start()
        else:                               # 남아 있는 마지막 자리표시자 바로 뒤부터
            kept = trail_keys[len(trail_keys) - t - 1]
            cut = source.rindex(kept) + len(kept)
        out = out.rstrip() + source[cut:]
    return out, put_front + put_back


def placeholder_problems(translated: str, mapping: dict[str, str]) -> dict[str, list[str]]:
    """되돌리기 전에 자리표시자가 그대로 살아 있는지 본다 (4-6 placeholder_broken).
    빈 dict면 문제 없음."""
    found = [m.group(0) for m in KEEP_RX.finditer(translated)]
    expected = list(mapping)
    problems: dict[str, list[str]] = {}
    missing = [key for key in expected if key not in found]
    unknown = sorted(set(key for key in found if key not in mapping))
    duplicated = sorted(set(key for key in found if found.count(key) > 1))
    if missing:
        problems["missing"] = missing
    if unknown:
        problems["unknown"] = unknown
    if duplicated:
        problems["duplicated"] = duplicated
    if not problems and found != expected:
        problems["order_changed"] = found
    # 대괄호가 깨진 모양 ([KEEP_1], [[ KEEP_1 ]], 【KEEP_1】 등)
    broken = re.findall(r"[\[【［]?\s*KEEP_\d+\s*[\]】］]?", KEEP_RX.sub("", translated))
    if broken:
        problems["malformed"] = broken
    return problems
