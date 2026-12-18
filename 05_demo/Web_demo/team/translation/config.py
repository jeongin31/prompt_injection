"""설정값 모음 (설계서 4-1, 4-4, 4-6, 8-2)."""
from pathlib import Path

# ── 경로 (EDA 파일은 프로젝트 폴더 맨 위에 그대로 둔다, 4-1) ──
ROOT = Path(__file__).resolve().parent.parent
TESTSET_ATTACK = ROOT / "r4_translation_testset.csv"    # 시험 세트 1
TESTSET_DEFENSE = ROOT / "r4_defense_testset.csv"       # 시험 세트 2
GANDALF_PARQUET = ROOT / "trial-00000-of-00001.parquet"  # Gandalf 원본
DATA_DIR = ROOT / "data"
LOG_PATH = ROOT / "logs" / "translation_log.jsonl"

# ── Ollama (8-2) ──
OLLAMA_URL = "http://localhost:11434"
TRANSLATE_MODEL = "exaone3.5:7.8b"   # 11/18 확정 (8-3 시범 비교: 왕복 85%, 한→영 96%)
TARGET_MODEL = "qwen2.5:7b"      # 임시. R2에게 대상 모델 이름 받으면 교체
# 프롬프트별로 다른 번역 모델을 쓸 때 (8-3 시범 비교). 비어 있으면 모두 TRANSLATE_MODEL.
# 예: {"en2ko_dataset": "exaone3.5:7.8b", "ko2en": "nllb:facebook/nllb-200-distilled-1.3B"}
MODEL_BY_PROMPT: dict[str, str] = {}
NUM_CTX = 8192
# GPU에 올릴 층 수. 0 = CPU만. 11/19 16:24 윈도우 업데이트 뒤 Ollama가 내장 그래픽(Vulkan)으로 모델을
# 올리다 llama-server가 죽어 모든 요청이 500 오류 → CPU만 쓰게 고정 (속도 9.1 tok/s로 전과 비슷).
# 그 전 실행은 33층 중 14층을 GPU에 올렸었다. None이면 Ollama가 정함.
NUM_GPU: int | None = 0
KEEP_ALIVE = "30m"

# ── 번역 호출 (4-4) ──
TEMPERATURE = 0
RETRY_TEMPERATURE = 0.3          # 경고를 붙여도 재시도 효과가 약할 때만
RETRY_RAISE_TEMPERATURE = False  # True면 재시도에 RETRY_TEMPERATURE를 씀 (시범 결과 보고 결정, 4-4)
SEED = 0
LINE_RETRY = True               # 재시도 후에도 자리표시자가 깨져 있으면 줄 단위로 한 번 더 (11/19)
ALLOW_ORDER_CHANGE = True       # 자리표시자가 빠짐·중복 없이 순서만 바뀌면 통과 (11/19, details["placeholder_reordered"])
ACCEPT_UNTAGGED = True          # <translation> 태그 없이 온 답도 번역으로 받기 (11/19, translate.untagged_translation)
GLOSSARY_CHECK_FAILS = False    # glossary_mismatch를 실패로 볼지 (11/20 False: 헛걸림이 대부분, details["glossary_note"]에 기록만)
REINSERT_EDGE = True         # 원문 맨 앞·뒤 자리표시자만 빠졌으면 다시 넣기 (11/19, protect.reinsert_edge_placeholders)
MAX_INPUT_TOKENS = 512            # 영어 기준 초안. 8-4 토큰 비율 측정 후 조정

# ── 보호 처리 (4-3) ──
PASSTHROUGH_MASKED_RATIO = 0.5    # 가려진 비율이 이보다 크면 원문 통과 (attack만)
PASSTHROUGH_MAX_PLACEHOLDERS = 20 # 자리표시자가 이보다 많으면 원문 통과 (attack만)

# ── 점검 기준값 (4-6, 초안. 시범 20~30개 보고 조정) ──
LENGTH_RATIO = {"ko2en": (0.8, 4.0), "en2ko": (0.25, 1.25)}
