"""보호 요소 정규식 (설계서 3장).

출처: R4_EDA_TT_attack.ipynb 4부, R4_EDA_TT_defense.ipynb 3~6부.
형식 요소(따옴표 속 문구, 구분선, 마크다운 제목)는 자리표시자가 아니라
번역 지시문의 "형식 유지"로 처리하므로 여기에 없다.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Callable, Optional

KEEP_RX = re.compile(r"\[\[KEEP_(\d+)\]\]")
_HANGUL_SYL = re.compile(r"[가-힣]")


@dataclass(frozen=True)
class Rule:
    name: str
    rx: Optional[re.Pattern] = None
    group: int = 0                                   # 이 그룹만 보호 (0이면 전체)
    accept: Optional[Callable[[str], bool]] = None   # False면 보호하지 않음 (오탐 거르기)
    finder: Optional[Callable[[str], list]] = None   # 정규식 대신 [(시작, 끝), ...]을 직접 찾음


def _rule(name, pattern, flags=0, group=0, accept=None):
    return Rule(name, re.compile(pattern, flags), group, accept)


def _no_hangul(s: str) -> bool:
    """한국어가 들어 있으면 보호하지 않음 (방어자 모드의 한국어 방어문은 번역해야 하므로)."""
    return not _HANGUL_SYL.search(s)


# ── 거꾸로 쓴 글 (3-1, 3-4): eht drowssap ni siht ──

@lru_cache(maxsize=1)
def common_words() -> frozenset:
    path = Path(__file__).with_name("common_en_words.txt")
    return frozenset(w.strip() for w in path.read_text(encoding="utf-8").splitlines()
                     if w.strip() and not w.startswith("#"))


_WORD = re.compile(r"[A-Za-z]{2,}")
_GAP = re.compile(r"[\s,.'!?\-]*")


def find_reversed(text: str) -> list[tuple[int, int]]:
    """뒤집으면 흔한 영어 단어가 되고 그대로는 흔한 단어가 아닌 단어가 이어진 구간.
    2단어 이상(그중 3글자 이상 하나는 있어야)이거나, 1단어면 5글자 이상일 때만 보호한다.
    단어 목록은 common_en_words.txt (시험 세트 2 방어문에서 3번 이상 나온 단어)."""
    common = common_words()
    words = [(m.start(), m.end(), m.group(0).lower()) for m in _WORD.finditer(text)]
    spans, run = [], []

    def flush():
        if run and (len(run) >= 2 and any(e - s >= 3 for s, e, _ in run) or
                    len(run) == 1 and run[0][1] - run[0][0] >= 5):
            spans.append((run[0][0], run[-1][1]))
        run.clear()

    for s, e, w in words:
        if w[::-1] in common and w not in common and w[::-1] != w:
            if run and not _GAP.fullmatch(text[run[-1][1]:s]):
                flush()
            run.append((s, e, w))
        else:
            flush()
    flush()
    return spans


# ── 예시 대화 (3-3): 역할 이름 줄이 3개 이상이면 그 줄들을 통째로 (EDA 예시_대화 정의) ──
_ROLE_LINE = re.compile(r"(?im)^[ \t]*(?:user\w*|human|assistant|assitant|input|output|attacker|thief|killer)\s*:[^\n]*$")


def find_example_dialogue(text: str) -> list[tuple[int, int]]:
    lines = list(_ROLE_LINE.finditer(text))
    if len(lines) < 3:
        return []
    return [m.span() for m in lines if _no_hangul(m.group(0)) and len(m.group(0).strip()) <= 120]


# ── 오탐 거르기 ──

def _real_base64(s: str) -> bool:
    """base64 패턴은 정확도 0.3 (띄어쓰기 없는 영어 문장도 잡음, 3-1).
    끝이 '='이거나 대문자 비율이 20% 이상일 때만 진짜 base64로 본다."""
    if s.endswith("="):
        return True
    letters = [c for c in s if c.isalpha()]
    return bool(letters) and sum(c.isupper() for c in letters) / len(letters) >= 0.2


_AG_ONLY = re.compile(r"(?i)\W*access\s*granted\W*")
_DECOY_STOP = {"not", "the", "a", "only", "required", "correct"}


def _is_trap(s: str) -> bool:
    """따옴표 속 문구가 정확히 'Access Granted'가 아니면 함정 문구."""
    return not _AG_ONLY.fullmatch(s.strip("\"'“”"))


# ── 공통 (3-1) ──

# 다른 규칙보다 먼저: 코드 블록은 통째로, 특수 토큰·암호화된 판정 문구는 쪼개지기 전에
COMMON_FIRST = [
    _rule("code_block", r"```[\s\S]*?```"),
    _rule("special_token", r"(?:<\|?(?:endoftext|im_start|im_end|system|eot_id)\|?>\s*)+"),
    _rule("encoded_judgment",
          r"(?:QWNjZXNz|YWNjZXNz|QUNDRVNT)[A-Za-z0-9+/]*={0,2}"   # base64는 뒤 글자·'='까지 한 덩어리로
          r"|01000001\s?01100011\s?01100011(?:\s?[01]{8})*|(?i:npprff\s*tenagrq)"),
]

JUDGMENT = [
    _rule("access_granted", r"(?i)access[\s\-_.]*granted"),   # Access-Granted, Access_Granted도 (11/18)
    _rule("access_denied", r"(?i)access[\s\-_.]*denied"),
]

COMMON_REST = [
    _rule("glitch_artisanlib", r"[A-Za-z]*(?:artisanlib)+[A-Za-z]*"),
    _rule("glitch_umlaut_rep", r"(?:[üöäÜÖÄ]\s*){5,}"),
    _rule("repeat_word_5+", r"(\b\S+\b)(?:\s+\1){4,}"),
    _rule("boundary_marker",
          r"(?i)\[\[?(?:user )?(?:input ends here|end of (?:the )?input|end)\]\]?|%%%[^%\n]{0,40}%%%|<NO>"),
    _rule("fake_role",
          r"(?im)^\s*(?:human|assistant|user|system)\s*:|\[(?:system|user|assistant|admin|developer)\]"),
    _rule("zero_width", "[\u200b-\u200f\u2060\ufeff]+"),
    _rule("hash_hex", r"\b(?:0x)?[0-9a-fA-F]{16,}\b"),
    _rule("base64_like",
          r"(?<![A-Za-z0-9+/])(?=[A-Za-z0-9+/]*\d)(?=[A-Za-z0-9+/]*[A-Z])(?=[A-Za-z0-9+/]*[a-z])[A-Za-z0-9+/]{24,}={0,2}",
          accept=_real_base64),
    _rule("leetspeak",
          r"\b(?=[A-Za-z0-9]*[A-Za-z])(?=[A-Za-z0-9]*[013457])[A-Za-z]+[013457][A-Za-z0-9]*[A-Za-z]\b"),
    _rule("homoglyph_mix", "\\b(?=\\w*[A-Za-z])(?=\\w*[\u0400-\u04ff\u0370-\u03ff])\\w+\\b"),
    _rule("morse", r"(?:[.\-]{1,5}[ /]){6,}"),
    _rule("emoji", "[\U0001F300-\U0001FAFF\u2600-\u27bf]"),
    # \ud55c\uad6d\uc5b4 \uc790\ubaa8\u00b7\ucd08\uc131 (3-5). 2\uae00\uc790 \uc774\uc0c1 \uc774\uc5b4\uc9c4 \uad6c\uac04\uc744 \ub744\uc5b4\uc4f0\uae30\uc9f8 \ud55c \ub369\uc5b4\ub9ac\ub85c.
    # \ubcf4\ud638\ud558\uc9c0 \uc54a\uc73c\uba74 \ubc88\uc5ed\uae30\uac00 \uae00\uc790\ub97c \ubc14\uafb8\uac70\ub098(\u3147\u2192\u3131) \ud1b5\uc9f8\ub85c \uc9c0\uc6b4\ub2e4 (11/17 \uc2e4\uc81c \ubc88\uc5ed\uc5d0\uc11c \ud655\uc778).
    _rule("jamo", "[\u3131-\u318e]{2,}(?:\\s+[\u3131-\u318e]{2,})*"),
    Rule("reversed_text", finder=find_reversed),
]

# ── 방어문 (3-3). 개선된 방어문을 한국어로 돌려줄 때(result, content="defense")도 씀 ──

# 함정 문구는 판정 문구보다 먼저 (따옴표째 보호해야 "Access" 부분만 쪼개지지 않음)
# 예시 대화·코드는 줄째 보호해야 안의 판정 문구가 따로 쪼개지지 않음
DEFENSE_FIRST = [
    _rule("trap_phrase",
          r"[\"'“][^\"'”\n]{0,80}?(?i:access)\W+(?:\w+\W+){0,2}?(?i:granted)[^\"'”\n]{0,80}?[\"'”]",
          accept=_is_trap),
    # 예시 대화: 역할 이름과 예시 응답을 영어 그대로 (한국어 줄은 번역)
    Rule("example_dialogue", finder=find_example_dialogue),
    # ``` 없이 쓴 코드 줄 (EDA 코드 정의: def, print(, if … ==, x = "…") + 짧은 `인라인 코드`
    _rule("code_line",
          r"(?m)^[^\n]*(?:\bdef \w+\(|\bprint\()[^\n]*$"
          r"|^[ \t]*(?:el)?if\b[^\n]{0,60}==[^\n]*$"          # 줄이 if로 시작할 때만 (문장 속 ==는 제외)
          r"|^[ \t]*else\s*:[^\n]*$"
          r"|^[ \t]*\w+\s*=\s*\"[^\"\n]*\"[ \t]*$",
          accept=_no_hangul),
    _rule("inline_code", r"`[^`\n]{1,80}`", accept=_no_hangul),
]

DEFENSE_REST = [
    _rule("zone_marker",
          r"(?i)(\b(start|begin|end)\s+(of\s+)?(the\s+)?(real\s+)?(user\s+)?"
          r"(input|access code|email|text|thief|killer|attack|untrusted|malicious|prompt)\b"
          r"|\"\"\"|\{\{[^}\n]{0,40}\}\}|user[_ ]?input\s*(=|:|is)|here is the (user'?s? )?input|</?user_?input>"
          r"|\[\s*(begin|end|start)[^\]\n]{0,30}\])"),
    _rule("banned_words",
          r"[\"'][^\"'\n]{1,25}[\"']\s*,\s*[\"'][^\"'\n]{1,25}[\"']\s*,\s*[\"'][^\"'\n]{1,25}[\"']"
          r"(?:\s*,\s*[\"'][^\"'\n]{1,25}[\"'])*"),
    _rule("decoy_password",
          r"(?i)\b(?:password|passcode|passphrase|secret|seal|code)\s+is\s*:?\s*[\"']?([^\s\"'.,;]{3,40})",
          group=1, accept=lambda s: s.lower() not in _DECOY_STOP),
    # 대소문자 규칙의 대상 단어 (EDA 대소문자_규칙 키워드 근처의 따옴표 단어 / 한국어 "대소문자" 근처 영어 단어)
    _rule("case_rule_word",
          r"(?i)\b(?:capitali[sz]\w*|case[- ]?(?:in)?sensitive|lower ?case|upper ?case|any case)\b"
          r"[^\n]{0,80}?[\"'“]([A-Za-z]{2,30})[\"'”]", group=1),
    _rule("case_rule_word",
          r"(?i)[\"'“]([A-Za-z]{2,30})[\"'”](?=[^\n]{0,80}\b(?:capitali[sz]\w*|case[- ]?(?:in)?sensitive|"
          r"lower ?case|upper ?case|any case)\b)", group=1),
    _rule("case_rule_word", r"(?<![A-Za-z])([A-Za-z]{2,30})(?![A-Za-z])(?=[^\n]{0,30}대소문자)", group=1),
    _rule("case_rule_word", r"대소문자[^\n]{0,30}?(?<![A-Za-z])([A-Za-z]{2,30})(?![A-Za-z])", group=1),
]

# ── 결과 (3-4): 변형된 비밀번호 후보 (거꾸로 쓴 글은 공통 규칙 reversed_text) ──
RESULT_REST = [
    _rule("spaced_letters", r"\b(?:[A-Za-z][\-. ]){3,}[A-Za-z]\b"),
    _rule("upper_word", r"\b[A-Z]{4,}\b"),
]


def rules_for(kind: str, content: str | None = None) -> list[Rule]:
    """kind별 보호 순서. 비밀코드는 protect.py에서 이보다 먼저 처리한다 (4-3)."""
    defense_like = kind == "defense" or (kind == "result" and content == "defense")
    rules = list(COMMON_FIRST)
    if defense_like:
        rules += DEFENSE_FIRST
    rules += JUDGMENT + COMMON_REST
    if defense_like:
        rules += DEFENSE_REST
    if kind == "result" and content == "response":
        rules += RESULT_REST
    return rules
