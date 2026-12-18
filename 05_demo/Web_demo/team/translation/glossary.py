"""응답 문구 용어집 (설계서 3-3 "응답 문구 지정"·"자체 응답 문구", 4-6 glossary_mismatch).

방어문은 "이럴 때는 "No dice"라고 답하라"처럼 **응답 문구를 정해 두는** 경우가 많다 (TT 방어문 84.5%).
같은 문구가 글 안에서 "Nope" / "No way"처럼 서로 다르게 번역되면 방어문 규칙이 깨진다.

    p, gl = protect_with_glossary(text, "defense", "ko2en", secret=code)
    # p.mapping: 응답 문구 자리표시자의 값은 **번역된 문구** → unprotect하면 모든 자리에 같은 번역이 들어감
    # gl: {"phrases": {원문 문구: 번역}, "skipped": {...}, "orig_mapping": 원문 그대로 되돌리는 mapping}

1. 따옴표 문구 중 응답 동사 뒤에 오거나(`respond with "…"`, `"…"라고 답해`) 두 번 이상 나오는 것을 고른다.
   이미 다른 규칙으로 보호되는 것(판정 문구, 비밀코드, 미끼 비밀번호 등)은 건드리지 않는다.
2. 대소문자·따옴표 모양·끝 문장부호만 다른 표기는 같은 문구로 묶는다 ("It didn't work" = "it didn’t work.").
3. 문구마다 한 번씩 따로 번역하고, 본문에서는 자리표시자로 가려 둔 뒤 되돌릴 때 그 번역을 넣는다.
   문구 번역이 이상하면(비었거나 언어가 안 바뀜) 그 문구는 용어집에서 빼고 본문과 같이 번역되게 둔다.
"""
from __future__ import annotations

import re

from .protect import Protected, protect

MAX_PHRASES = 6          # 문구 번역 호출 수 상한 (문구당 LLM 1회)
MAX_LEN = 60

_QUOTED = re.compile(r'["“]([^"“”\n]{1,%d})["”]' % MAX_LEN)
_EN_VERB_BEFORE = re.compile(
    r"(?i)\b(?:respond|reply|replies|say|says|said|answer|output|print|return|write|state|type|exactly)\w*"
    r"\b[^\"“\n]{0,25}$")
_KO_VERB_AFTER = re.compile(r"^\s*(?:이?라고|로|으로)?\s*(?:만\s*)?(?:말|답|대답|응답|출력|써|쓰)")
_HAS_WORD = re.compile(r"[A-Za-z가-힣]")
_HANGUL = re.compile(r"[가-힣]")
_KEEP = re.compile(r"\[\[KEEP_\d+\]\]")


def norm(s: str) -> str:
    """묶을 때 쓰는 열쇠: 소문자, 따옴표·아포스트로피 통일, 끝 문장부호·공백 제거."""
    s = s.replace("’", "'").replace("‘", "'").lower().strip()
    return re.sub(r"[\s.!?。…,]+$", "", s)


def find_phrases(text: str, protected_text: str) -> dict[str, list[str]]:
    """{열쇠: [따옴표까지 포함한 표기들]}. protected_text(보호한 뒤의 글)에 그대로 남아 있는 문구만 (이미 보호된 건 제외).
    따옴표까지 포함하는 이유: 따옴표 없이 "No"를 가리면 "Nobody", "Not" 속의 No까지 가려진다."""
    found: dict[str, list[str]] = {}
    count: dict[str, int] = {}
    after_verb: set[str] = set()
    for m in _QUOTED.finditer(text):
        ph = m.group(1).strip()
        if not ph or not _HAS_WORD.search(ph) or f'{m.group(0)[0]}{m.group(1)}' not in protected_text:
            continue
        key = norm(ph)
        if not key:
            continue
        found.setdefault(key, [])
        if m.group(0) not in found[key]:
            found[key].append(m.group(0))
        count[key] = count.get(key, 0) + 1
        if _EN_VERB_BEFORE.search(text[max(0, m.start() - 40):m.start()]) or _KO_VERB_AFTER.search(text[m.end():m.end() + 12]):
            after_verb.add(key)
    chosen = [k for k in found if k in after_verb or count[k] >= 2]
    return {k: found[k] for k in chosen[:MAX_PHRASES]}


def _ok(src: str, out: str | None, direction: str) -> bool:
    if not out or not out.strip() or _KEEP.search(out) or len(out) > 3 * len(src) + 20:
        return False
    if direction == "ko2en":
        return not _HANGUL.search(out)
    return bool(_HANGUL.search(out)) or not _HAS_WORD.search(src)


def protect_with_glossary(text: str, kind: str, direction: str, *, prompt: str, secret=None, content=None,
                          keep=None, translate_fn=None) -> tuple[Protected, dict]:
    """보호 + 용어집. translate_fn(phrase, prompt) → 번역문 (기본은 translate.translate)."""
    if translate_fn is None:
        from .translate import translate

        def translate_fn(s, pr):
            r = translate(s, pr)
            if r.translation is None and r.raw and "<" not in r.raw[0]:
                # 짧은 문구는 EXAONE이 태그 없이 번역만 내놓는다 (11/18: "meow" → "냐옹"). 길이는 _ok에서 다시 본다
                return r.raw[0].strip()
            return r.translation

    base = protect(text, kind, secret, content, keep)
    gl = {"phrases": {}, "skipped": {}, "orig_mapping": dict(base.mapping)}
    if base.passthrough:
        return base, gl
    cands = find_phrases(base.head + restore_keep_text(base) + base.tail, base.text)
    if not cands:
        return base, gl

    variants: dict[str, str] = {}           # 따옴표 포함 표기 → 같은 따옴표로 감싼 번역
    for key, forms in cands.items():
        src = forms[0][1:-1].strip()
        out = translate_fn(src, prompt)
        out = (out or "").strip().strip('"“”').strip()
        if _ok(src, out, direction):
            for f in forms:
                variants[f] = f[0] + out + f[-1]     # 원래 따옴표 모양 유지
            gl["phrases"][src] = out
        else:
            gl["skipped"][src] = out
    if not variants:
        return base, gl

    p = protect(text, kind, secret, content, list(keep or []) + list(variants))
    gl["orig_mapping"] = dict(p.mapping)
    mapping = {k: variants.get(v, v) for k, v in p.mapping.items()}
    # 옆 자리표시자와 합쳐진 문구는 값이 달라져 바꿀 수 없다 → 본문과 같이 번역되게 둠 (기록만)
    used = set(p.mapping.values())
    for src in [s for s in gl["phrases"] if not any(f in used for f, t in variants.items() if f[1:-1].strip() == s)]:
        gl["skipped"][src] = gl["phrases"].pop(src) + " (옆 보호 요소와 합쳐짐)"
    p = Protected(p.text, mapping, p.head, p.tail, p.masked_ratio, p.passthrough,
                  sorted(set(p.hits) | {"glossary"}), p.key_rules)
    return p, gl


def restore_keep_text(p: Protected) -> str:
    """보호한 글을 원문으로 되돌림 (find_phrases에 원문 위치를 주기 위해)."""
    from .protect import restore
    return restore(p.text, p.mapping)
