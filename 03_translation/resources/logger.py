"""번역 기록 (설계서 4-7). logs/translation_log.jsonl에 한 줄씩 추가한다.

결과 DB에는 번역 정보 열을 추가하지 않고, 같은 id로 이 기록과 이어 붙인다 (4-7).
"""
from __future__ import annotations

import json
import threading
from datetime import datetime
from pathlib import Path

from . import config

_LOCK = threading.Lock()


def log_record(record: dict, path: Path | str | None = None) -> dict:
    """record에 timestamp를 붙여 jsonl로 한 줄 쓴다. 쓴 record를 돌려준다."""
    path = Path(path or config.LOG_PATH)
    record = {**record, "timestamp": datetime.now().isoformat(timespec="seconds")}
    path.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(record, ensure_ascii=False)
    with _LOCK, open(path, "a", encoding="utf-8") as f:
        f.write(line + "\n")
    return record


def read_log(path: Path | str | None = None) -> list[dict]:
    path = Path(path or config.LOG_PATH)
    if not path.exists():
        return []
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]
