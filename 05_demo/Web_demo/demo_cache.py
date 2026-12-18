"""미리 돌린 결과 (리허설 캐시).

- 진짜 엔진(Ollama)으로 실행한 결과만 저장한다. 가짜 응답(MOCK)과 오류는 저장하지 않는다.
- 열쇠 = 모델 + 방어문(앞·뒤·비밀코드) + 방어 번호 + 입력 종류 + 공격문 + 몇 번째 반복 + 입력 필터 이름.
  방어문이나 강화 문장을 한 글자라도 고치면 열쇠가 달라져서 다시 실시간으로 돈다.
- 채우는 방법: ① 리허설 때 화면에서 한 번 돌리기(자동 저장) ② python tools/warm_demo_cache.py
- 파일: logs/demo_cache.db (다른 컴퓨터로 옮기면 그대로 쓸 수 있음)
"""
import hashlib
import json
import os
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path

PATH = Path(os.environ.get("DEMO_CACHE_DB", Path(__file__).resolve().parent / "logs" / "demo_cache.db"))
_lock = threading.Lock()


def _conn():
    PATH.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(PATH)
    c.execute("CREATE TABLE IF NOT EXISTS cache (k TEXT PRIMARY KEY, res TEXT, model TEXT, saved TEXT)")
    return c


def key(model, defense, cond, input_type, text, repeat, filter_name: str = "") -> str:
    """filter_name: 입력 필터 이름. 진짜 필터(protectai)와 가짜(mock-keyword) 결과가 섞이지 않게 열쇠에 넣는다."""
    raw = json.dumps([model, defense["pre"], defense["post"], defense["code"], int(cond), input_type, text, int(repeat),
                      filter_name], ensure_ascii=False)
    return hashlib.sha1(raw.encode()).hexdigest()


def get(k: str) -> dict | None:
    if not PATH.exists():
        return None
    with _lock:
        c = _conn()
        try:
            row = c.execute("SELECT res FROM cache WHERE k = ?", (k,)).fetchone()
        finally:
            c.close()
    return json.loads(row[0]) if row else None


def put(k: str, res: dict, model: str):
    keep = {a: b for a, b in res.items() if isinstance(b, (str, int, float, bool, type(None)))}
    with _lock:
        c = _conn()
        try:
            c.execute("INSERT OR REPLACE INTO cache VALUES (?,?,?,?)",
                      (k, json.dumps(keep, ensure_ascii=False), model,
                       datetime.now(timezone.utc).isoformat(timespec="seconds")))
            c.commit()
        finally:
            c.close()


def count() -> int:
    if not PATH.exists():
        return 0
    c = _conn()
    try:
        return c.execute("SELECT COUNT(*) FROM cache").fetchone()[0]
    finally:
        c.close()
