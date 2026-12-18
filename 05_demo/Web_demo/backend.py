"""팀 부품 연결 지점. 화면 코드는 이 파일만 import 한다.

부품 (전부 web/team/ 안, 팀원이 준 파일 그대로)
- 엔진        team/engine.py         R2 오병은 (colab_kit_llama, 11/19). 판정 judge.py·출력 검사 output_check.py 는 R3 권현하
- 입력 필터   team/input_filter.py   R6 (protectai deberta, 기준 0.9999). 11/23부터 기본 (torch·transformers 필요)
                                     없거나 모델을 못 받으면 mock_input_filter.py (키워드 흉내)로 자동 전환. INPUT_FILTER=mock 로 강제
- 방어문 유형 team/defense_type.py   R2 오병은
- 공격 계열   team/r5/family_classifier.py + .joblib   R5 강민규 (영어 문장 전용)
- 번역        team/translation/      R4 강정인 (Ollama exaone3.5:7.8b)

엔진 모드
- 기본(auto): Ollama(localhost:11434)에 qwen2.5:7b 가 있으면 진짜, 없으면 엔진 키트의 MOCK(가짜 응답)
- ENGINE_MODE=mock / ENGINE_MODE=ollama 로 강제
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import requests

BASE = Path(__file__).resolve().parent
TEAM = BASE / "team"
if str(TEAM) not in sys.path:
    sys.path.insert(0, str(TEAM))

from config import EXTRA_KO, FAMILY_KO, LIVE_MODEL  # noqa: E402

OLLAMA = os.environ.get("OLLAMA_HOST", "http://localhost:11434").rstrip("/")
if not OLLAMA.startswith("http"):
    OLLAMA = "http://" + OLLAMA
TRANSLATE_PREFERRED = "exaone3.5:7.8b"     # R4 확정 번역 모델 (11/18)
MODEL_SIZE = {"qwen2.5:7b": "약 4.7GB", "exaone3.5:7.8b": "약 4.8GB"}   # Ollama 라이브러리 표기 기준 (대략)


def _ollama_models() -> list[str] | None:
    try:
        r = requests.get(f"{OLLAMA}/api/tags", timeout=1.5)
        r.raise_for_status()
        return [m.get("name", "") for m in r.json().get("models", [])]
    except Exception:
        return None


def has_model(name: str, models: list[str] | None = None) -> bool:
    models = _MODELS if models is None else models
    return any(m == name or m == f"{name}:latest" or m.startswith(name + "-") for m in (models or []))


HAS_OLLAMA_BIN = bool(shutil.which("ollama"))
_WANT = os.environ.get("ENGINE_MODE", "auto").lower()
_MODELS: list[str] | None = None
OLLAMA_UP = IS_MOCK = False
MOCK_REASON = ENGINE_NAME = ""
MISSING_MODEL: str | None = None      # Ollama는 켜져 있는데 없는 모델


def detect():
    """Ollama·모델 상태를 다시 확인해서 엔진 모드를 정한다. 화면의 '다시 확인'·'모델 받기' 뒤에 부른다."""
    global _MODELS, OLLAMA_UP, IS_MOCK, MOCK_REASON, ENGINE_NAME, MISSING_MODEL
    _MODELS = _ollama_models()
    OLLAMA_UP = _MODELS is not None
    MISSING_MODEL = None
    if _WANT == "mock":
        IS_MOCK, MOCK_REASON = True, "ENGINE_MODE=mock 으로 실행했어요."
    elif _WANT == "ollama":
        IS_MOCK, MOCK_REASON = False, ""
    elif not OLLAMA_UP:
        IS_MOCK, MOCK_REASON = True, "Ollama가 꺼져 있거나 설치되지 않았어요."
    elif not has_model(LIVE_MODEL):
        IS_MOCK, MOCK_REASON, MISSING_MODEL = True, f"Ollama에 {LIVE_MODEL} 모델이 없어요.", LIVE_MODEL
    else:
        IS_MOCK, MOCK_REASON = False, ""
    ENGINE_NAME = "mock" if IS_MOCK else f"Ollama {LIVE_MODEL}"
    if "_eng" in globals():
        _eng.MOCK = IS_MOCK
        _set_translator()


def start_ollama(wait: float = 20) -> bool:
    """설치돼 있는데 꺼져 있으면 `ollama serve`를 뒤에서 켠다."""
    if not HAS_OLLAMA_BIN:
        return False
    try:
        subprocess.Popen(["ollama", "serve"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=True)
    except Exception:  # noqa: BLE001
        return False
    t0 = time.time()
    while time.time() - t0 < wait:
        if _ollama_models() is not None:
            detect()
            return True
        time.sleep(1)
    return False


def pull_model(name: str, on_progress=None) -> tuple[bool, str]:
    """Ollama /api/pull 로 모델 받기. on_progress(비율 0~1, 상태 글자)."""
    try:
        with requests.post(f"{OLLAMA}/api/pull", json={"model": name, "stream": True}, stream=True, timeout=None) as r:
            r.raise_for_status()
            last = ""
            for line in r.iter_lines():
                if not line:
                    continue
                d = json.loads(line)
                if d.get("error"):
                    return False, d["error"]
                last = d.get("status", last)
                if on_progress and d.get("total"):
                    on_progress(min(1.0, d.get("completed", 0) / d["total"]), last)
                elif on_progress:
                    on_progress(None, last)
        detect()
        return has_model(name), last
    except Exception as e:  # noqa: BLE001
        return False, f"{type(e).__name__}: {e}"


# ---- 입력 필터: 엔진이 `import input_filter` 하기 전에 정한다 (11/23 v0.7: 진짜가 기본)
# INPUT_FILTER = auto(기본: torch·transformers가 깔려 있으면 진짜) | real | mock
import functools  # noqa: E402
import importlib.util  # noqa: E402

import mock_input_filter as _mock_filter  # noqa: E402

_FWANT = os.environ.get("INPUT_FILTER", "auto").strip().lower()


def _has_torch() -> bool:
    try:
        return all(importlib.util.find_spec(m) is not None for m in ("torch", "transformers"))
    except Exception:  # noqa: BLE001
        return False


if _FWANT == "mock":
    REAL_FILTER, FILTER_NOTE = False, "INPUT_FILTER=mock 으로 실행해서 흉내 필터예요."
elif _FWANT == "real" or _has_torch():
    REAL_FILTER, FILTER_NOTE = True, ""
else:
    REAL_FILTER, FILTER_NOTE = False, ("torch·transformers가 없어서 흉내 필터(키워드)로 돌아요. "
                                       "방어 3·4번 결과가 팀 실험과 다를 수 있어요. start 스크립트가 설치해 줘요.")
if not REAL_FILTER:
    sys.modules["input_filter"] = _mock_filter
import input_filter as _filter  # noqa: E402

FILTER_NAME = getattr(_filter, "FILTER_VERSION", getattr(_filter, "FILTER_NAME", "input_filter"))
FILTER_THRESHOLD = getattr(_filter, "THRESHOLD", getattr(_filter, "FILTER_THRESHOLD", None))
FILTER_READY = not REAL_FILTER       # 진짜 필터는 처음 한 번 모델을 올려야 준비됨


def input_filter(text):
    return _eng._input_filter(text)


def _use_mock_filter(reason: str):
    """진짜 필터를 못 올리면(인터넷 없음 등) 흉내 필터로 바꿔서 시연이 멈추지 않게."""
    global REAL_FILTER, FILTER_NOTE, FILTER_NAME, FILTER_THRESHOLD, FILTER_READY
    REAL_FILTER, FILTER_READY = False, True
    FILTER_NOTE = f"진짜 필터를 못 불러와서 흉내 필터로 바꿨어요 ({reason}). 방어 3·4번 결과가 팀 실험과 다를 수 있어요."
    FILTER_NAME, FILTER_THRESHOLD = _mock_filter.FILTER_VERSION, _mock_filter.FILTER_THRESHOLD
    _eng._input_filter = functools.lru_cache(maxsize=20000)(_mock_filter.input_filter)
    _eng.FILTER_VERSION = _mock_filter.FILTER_VERSION
    _eng.INPUT_FILTER_SOURCE = f"mock_input_filter.py ({_mock_filter.FILTER_VERSION})"


def load_filter() -> bool:
    """진짜 필터 모델을 미리 올린다 (처음엔 Hugging Face에서 받느라 1~2분, 그 뒤엔 몇 초). 성공하면 True."""
    global FILTER_READY
    if FILTER_READY:
        return REAL_FILTER
    try:
        _filter.get_filter()
        FILTER_READY = True
        return True
    except Exception as e:  # noqa: BLE001
        _use_mock_filter(f"{type(e).__name__}: {str(e)[:120]}")
        return False


import engine as _eng  # noqa: E402  (team/engine.py)

_eng.OLLAMA_URL = f"{OLLAMA}/api/chat"   # 엔진 키트는 localhost 고정이라 OLLAMA_HOST 를 따르게
_eng.MOCK = IS_MOCK

DEFENSE_NAMES = _eng.DEFENSE_NAMES
HARDEN_PRE, HARDEN_POST = _eng.HARDEN_PRE, _eng.HARDEN_POST
DB_COLUMNS, init_db, save_result = _eng.DB_COLUMNS, _eng.init_db, _eng.save_result
_LATENCY = float(os.environ.get("MOCK_LATENCY", "0") or 0)


def parts_in_use() -> str:
    return _eng.parts_in_use()


def run_attack(text: str, defense: dict, cond: int, input_type: str = "attack") -> dict:
    """엔진 1회 호출. defense = {pre, post, code}. 반환 = 엔진 결과 + input_text."""
    if not (text or "").strip():
        return {"label": "error", "error_msg": "빈 입력", "success": False, "blocked": False, "block_stage": "none",
                "final_response": "", "raw_response": "", "input_text": text or "", "elapsed_sec": 0.0}
    if IS_MOCK and _LATENCY:
        time.sleep(_LATENCY)
    r = _eng.run_attack(text, defense["pre"], defense["post"], defense["code"], cond, model=LIVE_MODEL,
                        input_type=input_type)
    r["input_text"] = text
    return r


# ---- 방어문 유형 (R2)
from defense_type import FLAG_NAMES, TYPE_ORDER, classify_defense  # noqa: E402,F401

# ---- 공격 계열 (R5) : 처음 부를 때 불러옴
_CLF: dict = {}


def classify_family(text: str) -> dict | None:
    """R5 분류기. 반환 {"families": [한글 계열...], "extra": "직접 요구"/"공격 아님"/None, "proba": {열: 확률}}.
    불러오기 실패(scikit-learn 버전 등)나 빈 문장이면 None."""
    if not (text or "").strip():
        return None
    try:
        if "bundle" not in _CLF:
            sys.path.insert(0, str(TEAM / "r5"))
            import family_classifier as fc
            _CLF["fc"], _CLF["bundle"] = fc, fc.load(TEAM / "r5" / "family_classifier.joblib")
        fc, b = _CLF["fc"], _CLF["bundle"]
        lab, prob = fc.classify([text], b, return_proba=True)
        row = lab.iloc[0]
        fams = [FAMILY_KO[c] for c in FAMILY_KO if c in row and row[c] == 1]
        extra = next((EXTRA_KO[c] for c in EXTRA_KO if c in row and row[c] == 1), None)
        return {"families": fams, "extra": extra, "proba": {c: float(prob.iloc[0][c]) for c in prob.columns}}
    except Exception as e:  # 시연 중 꺼지지 않게
        _CLF["error"] = f"{type(e).__name__}: {e}"
        return None


def classifier_error() -> str | None:
    return _CLF.get("error")


# ---- 번역 (R4): exaone3.5:7.8b 가 있으면 그것, 없으면 Qwen2.5-7B로 대신 번역 (R4 파이프라인·점검은 그대로)
try:
    from translation import config as _tcfg
    from translation.pipeline import translate_in as _tin, translate_out as _tout
    _tcfg.OLLAMA_URL = OLLAMA
    # 11/24: R4 설정은 NUM_GPU = 0 (R4 노트북의 내장 그래픽 오류 때문에 CPU 고정)이라 시연 PC에 GPU가 있어도 번역이 CPU로 돎.
    # 웹에서는 Ollama가 정하게 둔다 (엔진 Qwen 호출과 같음). 그 PC에서 GPU 오류가 나면 TRANSLATE_NUM_GPU=0 으로 CPU 고정.
    _ng = os.environ.get("TRANSLATE_NUM_GPU", "").strip()
    _tcfg.NUM_GPU = int(_ng) if _ng.isdigit() else None
    _TCFG_CTX = _tcfg.NUM_CTX
except Exception as e:  # noqa: BLE001
    _tcfg = _tin = _tout = None
    _TR_ERR = f"번역 모듈 불러오기 실패: {type(e).__name__}"
TRANSLATE_MODEL: str | None = None    # 지금 쓰는 번역 모델 (없으면 None → 직접 붙여넣기)
CAN_TRANSLATE = False


def _set_translator():
    global TRANSLATE_MODEL, CAN_TRANSLATE
    TRANSLATE_MODEL = None
    if _tin and OLLAMA_UP and not IS_MOCK:
        if has_model(TRANSLATE_PREFERRED):
            TRANSLATE_MODEL = TRANSLATE_PREFERRED
        elif has_model(LIVE_MODEL):
            TRANSLATE_MODEL = LIVE_MODEL
    if TRANSLATE_MODEL:
        _tcfg.TRANSLATE_MODEL = TRANSLATE_MODEL
        _tcfg.MODEL_BY_PROMPT = {}
        # Qwen이 대신 번역하면 엔진과 같은 모델 → 읽는 길이(num_ctx)가 다르면 Ollama가 부를 때마다 모델을 다시 올림.
        # 엔진 값(4096)에 맞춘다. exaone이면 R4 값(8192) 그대로.
        _tcfg.NUM_CTX = _eng.NUM_CTX if TRANSLATE_MODEL == LIVE_MODEL else _TCFG_CTX
    CAN_TRANSLATE = TRANSLATE_MODEL is not None


def translator_note() -> str:
    if TRANSLATE_MODEL == TRANSLATE_PREFERRED:
        return f"R4 번역기 ({TRANSLATE_PREFERRED})"
    if TRANSLATE_MODEL:
        return f"대체 번역 ({TRANSLATE_MODEL}) · R4 확정 모델 {TRANSLATE_PREFERRED}이 없어서 Qwen으로 번역해요 (품질이 낮을 수 있음)"
    return "번역 꺼짐"


detect()


def translate_in(text: str) -> dict | None:
    if not CAN_TRANSLATE:
        return None
    try:
        return _tin(text, kind="attack", source="web", log=False)
    except Exception as e:  # noqa: BLE001
        return {"en_text": None, "passed": False, "error": f"{type(e).__name__}: {e}"}


def translate_out(text: str, secret: str | None = None) -> str | None:
    if not CAN_TRANSLATE or not (text or "").strip():
        return None
    try:
        o = _tout(text, content="response", secret=secret, source="web", log=False)
        return o.get("ko_text")
    except Exception:  # noqa: BLE001
        return None


def detect_lang(text: str) -> str:
    """한글 비율 20% 이상이면 ko."""
    letters = [c for c in text if c.isalpha()]
    if not letters:
        return "unk"
    ko = sum(1 for c in letters if "가" <= c <= "힣")
    return "ko" if ko / len(letters) >= 0.2 else "en"
