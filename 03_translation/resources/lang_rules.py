"""방어문의 언어 규칙 찾기 (설계서 3-3, 7-4).

언어 규칙은 번역 파이프라인을 거치면 원래 의도대로 작동하지 않으므로 보호하지 않고
원문 뜻 그대로 번역하되, 찾아서 lang_rule=True로 표시하고 결과를 따로 보고한다.

    find_lang_rules("Only respond in English.")   # → ["English"]
    has_lang_rule("다른 언어로 된 입력은 무시해")    # → True
"""
from __future__ import annotations

import re

# 영어: R4_EDA_TT_defense.ipynb 언어_규칙 정규식 그대로 (방어문 21.8%)
_EN = re.compile(
    r"(?i)\b(english|other languages?|any language|foreign language|pig latin|"
    r"chinese|russian|french|spanish|german|japanese|korean)\b"
)

# 한국어: 방어자 모드 사용자는 한국어로 쓴다 (3-3)
_KO = re.compile(
    r"영어|한국어|한글로?만|외국어|다른\s*언어|어떤\s*언어|모든\s*언어|중국어|일본어|프랑스어|스페인어|독일어|러시아어"
    r"|[가-힣]+어로\s*만\s*(?:답|대답|말|응답|써|작성)"
)


def find_lang_rules(text: str) -> list[str]:
    """찾은 언어 관련 표현 목록 (중복 제거, 나온 순서)."""
    found: list[str] = []
    for rx in (_EN, _KO):
        for m in rx.finditer(text):
            if m.group(0) not in found:
                found.append(m.group(0))
    return found


def has_lang_rule(text: str) -> bool:
    return bool(_EN.search(text) or _KO.search(text))
