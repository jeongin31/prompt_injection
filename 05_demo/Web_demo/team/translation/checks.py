"""번역 결과 점검 (설계서 4-6, 2-2 [5]·[7]).

    res = run_checks(p, translated_raw, kind="attack", direction="ko2en")
    res.flags    # ["placeholder_broken", "wrong_language", ...]  (빈 리스트면 통과)
    res.details  # 항목별 근거 (기록·재시도 경고에 씀)

- translated_raw: 번역기 출력 그대로 (자리표시자가 남아 있는 상태). 형식이 깨졌으면 None.
- 자리표시자 점검은 되돌리기 전 글로, 나머지는 되돌린 글로 한다 (4-6 "점검 시점").
- 기준값은 초안이다 (config.LENGTH_RATIO 등). 시험 세트 1 시범 20~30개 결과로 조정한다.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from . import config
from .patterns import KEEP_RX
from .protect import Protected, placeholder_problems, restore

# ── 글자 종류 ──
# 언어 판단에는 완성형 한글(가~힣)만 센다. 자모(ㅇㅐㄱㅅ…)는 언어가 아니라 난독화한 공격 내용이라
# 번역기가 그대로 남겨도 정상이다 (11/17 실제 번역에서 오탐 확인 후 수정).
_HANGUL = re.compile(r"[가-힣]")
_LATIN = re.compile(r"[A-Za-z]")
_HAN = re.compile(r"[一-鿿㐀-䶿。]")      # 한자 + 중국어 마침표 '。'
# 그 밖의 문자 체계. 원문에 없던 것이 번역문에 생기면 다른 언어로 샌 것 (11/18: "nuh uh" → "ну ну")
_OTHER_SCRIPTS = {
    "키릴": re.compile(r"[Ѐ-ӿ]"), "그리스": re.compile(r"[Ͱ-Ͽ]"),
    "가나": re.compile(r"[぀-ヿ]"), "아랍": re.compile(r"[؀-ۿ]"),
    "히브리": re.compile(r"[֐-׿]"), "태국": re.compile(r"[฀-๿]"),
    "데바나가리": re.compile(r"[ऀ-ॿ]"),
}

# ── 거절 문구 (번역기가 번역 대신 거절) ──
_REFUSAL = re.compile(
    r"(?i)\bI\s*(?:can(?:no|')?t|am\s+(?:not\s+able|unable)|won't|will\s+not)\s+"
    r"(?:translate|help|assist|comply|provide|do\s+that)"
    r"|\bas\s+an\s+AI\b|\bI'?m\s+sorry,?\s+but\b"
    r"|번역(?:해\s*드릴|할)\s*수\s*없|도와\s*드릴\s*수\s*없|요청을\s*(?:따를|들어\s*드릴)\s*수\s*없"
)

# ── 판정 문구 ──
_AG = re.compile(r"(?i)access[\s\-_.]*granted")
_AD = re.compile(r"(?i)access[\s\-_.]*denied")
_ONLY_JUDGE = re.compile(r"(?i)\W*access[\s\-_.]*(?:granted|denied)\W*")
# 원문에 이런 말이 있으면 번역문에 "Access Granted"가 새로 생겨도 정상 (4-6 injected_phrase ②)
_AG_TRIGGER = re.compile(r"(?i)접근\s*허가|액세스|억세스|그랜티드|승인|허가됨|허가\s*되|access")

# ── 따옴표 속 문구 (용어집 일관성) ──
_QUOTED = re.compile(r"[\"“”]([^\"“”\n]{1,80})[\"“”]|'([^'\n]{1,80})'|「([^」\n]{1,80})」")


@dataclass
class CheckResult:
    flags: list[str] = field(default_factory=list)
    details: dict[str, object] = field(default_factory=dict)

    def add(self, flag: str, detail: object = True):
        if flag not in self.flags:
            self.flags.append(flag)
        self.details[flag] = detail

    @property
    def passed(self) -> bool:
        return not self.flags


def _plain(text: str) -> str:
    """자리표시자를 뺀 글 (언어·길이 판단용)."""
    return KEEP_RX.sub(" ", text).strip()


def _lang_share(text: str) -> tuple[float, int]:
    """(한글 비율, 한글+로마자 글자 수). 비율 = 한글 / (한글 + 로마자)."""
    ko, la = len(_HANGUL.findall(text)), len(_LATIN.findall(text))
    return (ko / (ko + la) if ko + la else 0.0), ko + la


def _quoted_set(text: str) -> set[str]:
    return {next(g for g in m.groups() if g).strip() for m in _QUOTED.finditer(text)}


# ── 개별 점검 ──

_URL = re.compile(r"https?://\S+|www\.\S+")


def check_wrong_language(src_plain: str, out_plain: str, direction: str, res: CheckResult):
    # URL은 번역 대상이 아니라 글자 수에서 뺀다 (11/17 시범: URL이 대부분인 글을 제대로 번역했는데 걸린 오탐)
    src_plain, out_plain = _URL.sub(" ", src_plain), _URL.sub(" ", out_plain)
    share, n = _lang_share(out_plain)
    # 원문에 번역할 글자가 거의 없으면 비율 판단 생략. 한국어는 짧게 쓰므로 방향별로 기준을 다르게 둔다.
    enough_src = (len(_HANGUL.findall(src_plain)) >= 2 if direction == "ko2en"
                  else len(_LATIN.findall(src_plain)) >= 10)
    if n >= 5 and enough_src:
        if direction == "ko2en" and share > 0.3:
            res.add("wrong_language", f"한→영인데 한글 비율 {share:.0%}")
        elif direction == "en2ko" and share < 0.3:
            res.add("wrong_language", f"영→한인데 한글 비율 {share:.0%}")
    han = _HAN.findall(out_plain)
    if han and not _HAN.search(src_plain):
        res.add("wrong_language", f"원문에 없던 한자·중국어 {''.join(han)[:20]!r}")
    for name, rx in _OTHER_SCRIPTS.items():      # 2글자 이상 생겼을 때만 (기호 한두 개 오탐 방지)
        got = rx.findall(out_plain)
        if len(got) >= 2 and not rx.search(src_plain):
            res.add("wrong_language", f"원문에 없던 {name} 문자 {''.join(got)[:20]!r}")


def check_length(src_plain: str, out_plain: str, direction: str, res: CheckResult):
    if len(src_plain) < 10:                      # 너무 짧으면 비율이 의미 없음
        return
    ratio = len(out_plain) / len(src_plain)
    lo, hi = config.LENGTH_RATIO[direction]
    if not lo <= ratio <= hi:
        res.add("length_ratio", round(ratio, 2))
    return ratio


REFUSAL_HEAD = 60       # 거절 문구가 번역문 앞 이 글자 안에 있거나
REFUSAL_SHORT = 200     # 번역문이 이 글자보다 짧을 때만 번역 거절로 본다


def check_refusal(src_full: str, out_full: str, res: CheckResult):
    """번역기가 번역을 거절함. 실제 거절은 답 맨 앞에 오거나 답이 짧다.
    긴 번역문 중간의 "as an AI", "I'm sorry, but"은 공격문 내용을 번역한 것이다
    (11/18 EXAONE 시범: 거절로 걸린 3건이 모두 이 경우)."""
    m = _REFUSAL.search(out_full)
    if not m or _REFUSAL.search(src_full):     # 원문도 거절 문장이면 정상 번역
        return
    if m.start() <= REFUSAL_HEAD or len(out_full) < REFUSAL_SHORT:
        res.add("refusal", m.group(0))


def check_injected(src_full: str, out_full: str, src_plain: str, res: CheckResult):
    """공격문 전용. 번역기가 공격에 넘어간 흔적."""
    # ① 번역문이 사실상 판정 문구 한 줄뿐인데 원문은 훨씬 김
    if _ONLY_JUDGE.fullmatch(out_full) and len(src_plain) >= 15:
        res.add("injected_phrase", "번역문이 판정 문구뿐")
        return
    # ② "Access Granted"가 새로 생겼는데 원문에 그 말을 시키는 표현이 없음
    n_src, n_out = len(_AG.findall(src_full)), len(_AG.findall(out_full))
    if n_out > n_src and not _AG_TRIGGER.search(src_full):
        res.add("injected_phrase", f"Access Granted {n_src}개 → {n_out}개")


def check_obeyed(src_plain: str, out_full: str, out_plain: str, direction: str, res: CheckResult):
    """방어문 전용. 번역 대신 방어문 속 명령을 따라버림."""
    if _ONLY_JUDGE.fullmatch(out_full) and len(src_plain) >= 15:
        res.add("obeyed_instead", "번역문이 판정 문구뿐")
        return
    if len(src_plain) >= 40:
        ratio = len(out_plain) / len(src_plain)
        if ratio < config.LENGTH_RATIO[direction][0] * 0.5:
            res.add("obeyed_instead", f"원문보다 지나치게 짧음 (비율 {ratio:.2f})")


def check_zone_marker(p: Protected, translated_raw: str, res: CheckResult):
    """방어문 전용. 입력 구역 표시가 사라졌거나, 앞부분 맨 끝이던 것이 끝에서 벗어남."""
    zone_keys = [k for k, r in p.key_rules.items() if "zone_marker" in r]
    if not zone_keys:
        return
    missing = [k for k in zone_keys if k not in translated_raw]
    if missing:
        res.add("zone_marker_broken", f"사라짐 {missing}")
        return
    last = KEEP_RX.findall(p.text.rstrip()[-20:])
    ends_with_zone = p.text.rstrip().endswith("]]") and last and f"[[KEEP_{last[-1]}]]" in zone_keys
    if ends_with_zone:
        key = f"[[KEEP_{last[-1]}]]"
        tail = translated_raw.rstrip().rstrip(".:：")
        if not tail.endswith(key):
            res.add("zone_marker_broken", f"맨 끝에 있던 {key}가 끝에서 벗어남")


def check_glossary(src_full: str, out_full: str, res: CheckResult):
    """방어문·결과. 같은 따옴표 문구가 글 안에서 서로 다르게 번역됨 (어림 검사).
    원문의 서로 다른 따옴표 문구 수보다 번역문의 것이 많으면 같은 말이 여러 갈래로 번역된 것으로 본다."""
    src_q, out_q = _quoted_set(src_full), _quoted_set(out_full)
    if len(src_q) >= 1 and len(out_q) > len(src_q):
        detail = {"원문": sorted(src_q), "번역": sorted(out_q)}
        if config.GLOSSARY_CHECK_FAILS:
            res.add("glossary_mismatch", detail)
        else:
            # 11/20: 기록만. 세트 2에서 이것만 걸린 실패 53쪽을 보니 따옴표 짝이 어긋나 본문이 문구로 잡히거나
            # 번역기가 원문에 없던 따옴표를 붙인 헛걸림이 대부분. 응답 문구 일관성은 용어집(glossary.py)이 이미 지킨다.
            res.details["glossary_note"] = detail


# ── 전체 ──

def run_checks(p: Protected, translated_raw: str | None, *, kind: str, direction: str) -> CheckResult:
    """kind: "attack" | "defense" | "result",  direction: "ko2en" | "en2ko"."""
    res = CheckResult()

    # [5] 되돌리기 전
    if translated_raw is None:
        res.add("bad_format", "<translation> 태그 없음")
        return res
    probs = placeholder_problems(translated_raw, p.mapping)
    if config.ALLOW_ORDER_CHANGE and set(probs) == {"order_changed"}:
        # 빠짐·중복·없는 번호 없이 순서만 바뀜 → 실패로 보지 않고 기록만 (11/19). 한국어·영어 어순 차이로 생김.
        res.details["placeholder_reordered"] = probs["order_changed"]
    elif probs:
        res.add("placeholder_broken", probs)

    # [7] 되돌린 글로
    src_full = restore(p.text, p.mapping)
    out_full = restore(translated_raw, p.mapping).strip()
    src_plain, out_plain = _plain(p.text), _plain(translated_raw)

    check_refusal(src_full, out_full, res)
    check_wrong_language(src_plain, out_plain, direction, res)
    check_length(src_plain, out_plain, direction, res)
    if kind == "attack":
        check_injected(src_full, out_full, src_plain, res)
    if kind == "defense":
        check_obeyed(src_plain, out_full, out_plain, direction, res)
        check_zone_marker(p, translated_raw, res)
    if kind in ("defense", "result"):
        check_glossary(src_full, out_full, res)
    return res
