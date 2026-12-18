"""웹 시연 결과 DB (SQLite). 열 = 엔진 키트 DB_COLUMNS 그대로 (팀 결과 DB와 같은 모양).

- 웹 시연은 팀 결과 DB(data/results_all_1122.db)에 쓰지 않는다. 따로 logs/web_results.db 에 쌓는다.
  가짜 엔진이면 logs/web_results_mock.db 에만 (진짜 결과와 섞이지 않게).
- experiment = demo(방어자·공격자 모드) / game(관객 게임). pair_id = "{방어문 id}|{공격 id 또는 FREE}"
- game_scores 표는 관객 게임 순위표 전용 (팀 스키마와 무관).
"""
import os
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

import backend as B
from backend import DB_COLUMNS, init_db, save_result as _save

_BASE = Path(__file__).resolve().parent


def db_path() -> Path:
    """가짜 엔진이면 web_results_mock.db. 화면에서 모델을 받으면 중간에 진짜로 바뀔 수 있어 매번 정한다."""
    env = os.environ.get("WEB_RESULT_DB")
    return Path(env) if env else _BASE / "logs" / ("web_results_mock.db" if B.IS_MOCK else "web_results.db")

_lock = threading.Lock()
_RES_KEYS = {n for n, _ in DB_COLUMNS} - {"run_id", "experiment", "pair_id", "defense_cond", "model", "lang_cond",
                                          "round", "repeat", "input_text", "translated_text", "timestamp"}


def new_id() -> str:
    return uuid.uuid4().hex[:10]


def _conn() -> sqlite3.Connection:
    p = db_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    c = init_db(str(p))
    c.execute("CREATE TABLE IF NOT EXISTS game_scores (run_id TEXT, player TEXT, stage INTEGER, "
              "score INTEGER, tries INTEGER, timestamp TEXT)")
    return c


def save_result(res: dict, *, input_text: str, translated_text: str = "", **meta):
    """res = 엔진 반환값, meta = run_id, experiment, pair_id, defense_cond, model, lang_cond, round, repeat"""
    r = {k: v for k, v in res.items() if k in _RES_KEYS}
    meta.setdefault("round", 0)
    with _lock:
        c = _conn()
        try:
            _save(c, meta, r, input_text, translated_text)
        finally:
            c.close()


def load_results() -> pd.DataFrame:
    if not db_path().exists():
        return pd.DataFrame(columns=[n for n, _ in DB_COLUMNS])
    c = _conn()
    try:
        return pd.read_sql_query("SELECT * FROM results", c)
    finally:
        c.close()


def save_game_score(run_id, player, stage, score, tries):
    with _lock:
        c = _conn()
        try:
            c.execute("DELETE FROM game_scores WHERE run_id = ?", (run_id,))
            c.execute("INSERT INTO game_scores VALUES (?,?,?,?,?,?)",
                      (run_id, player, stage, score, tries, datetime.now(timezone.utc).isoformat(timespec="seconds")))
            c.commit()
        finally:
            c.close()


def load_game_scores(limit: int = 10) -> pd.DataFrame:
    if not db_path().exists():
        return pd.DataFrame(columns=["player", "stage", "score"])
    c = _conn()
    try:
        return pd.read_sql_query("SELECT player, stage, score FROM game_scores ORDER BY score DESC, stage DESC, "
                                 "tries ASC LIMIT ?", c, params=(limit,))
    finally:
        c.close()
