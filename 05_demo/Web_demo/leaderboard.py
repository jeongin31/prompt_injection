"""관객 게임 순위표 저장소.

- 구글 시트가 연결돼 있으면 시트에 (streamlit.app 이 재시작돼도 기록 유지)
- 아니면 이 컴퓨터의 logs/game_scores.db (SQLite)
시트 읽기는 10초에 한 번만 (구글 API 한도: 사용자당 분당 60회 읽기). 쓰기는 게임이 끝날 때 1번.

구글 시트 연결: .streamlit/secrets.toml 에 [gsheet] 칸 (README '관객 게임 순위표 연결' 참고)
    [gsheet]
    url = "https://docs.google.com/spreadsheets/d/…"
    [gcp_service_account]
    type = "service_account"  … (서비스 계정 JSON 내용 그대로)
"""
import os
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import streamlit as st

COLS = ["timestamp", "run_id", "player", "score", "stages", "time_sec", "misses", "mock"]
_DB = Path(os.environ.get("GAME_SCORE_DB", Path(__file__).resolve().parent / "logs" / "game_scores.db"))
_lock = threading.Lock()


def _secrets() -> tuple[dict | None, str | None]:
    try:
        sa = dict(st.secrets["gcp_service_account"])
        url = st.secrets["gsheet"]["url"]
        return sa, url
    except Exception:  # noqa: BLE001  secrets 없음
        return None, None


@st.cache_resource(show_spinner=False)
def _sheet():
    sa, url = _secrets()
    if not sa:
        return None
    try:
        import gspread
        ws = gspread.service_account_from_dict(sa).open_by_url(url).sheet1
        if ws.row_values(1) != COLS:
            ws.update([COLS], "A1")
        return ws
    except Exception as e:  # noqa: BLE001  연결 실패 → 로컬로
        st.session_state["_lb_err"] = f"{type(e).__name__}: {e}"
        return None


def where() -> str:
    return "구글 시트" if _sheet() is not None else f"이 컴퓨터 ({_DB.name})"


def error() -> str | None:
    return st.session_state.get("_lb_err")


def _local():
    _DB.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(_DB)
    c.execute(f"CREATE TABLE IF NOT EXISTS scores ({', '.join(COLS)})")
    return c


def save(run_id: str, player: str, score: int, stages: int, time_sec: float, misses: int, mock: bool):
    row = [datetime.now(timezone.utc).isoformat(timespec="seconds"), run_id, player, int(score), int(stages),
           round(float(time_sec), 1), int(misses), int(bool(mock))]
    ws = _sheet()
    if ws is not None:
        try:
            ws.append_row(row, value_input_option="RAW")
            top.clear()
            return
        except Exception as e:  # noqa: BLE001
            st.session_state["_lb_err"] = f"시트 쓰기 실패, 이 컴퓨터에 저장: {type(e).__name__}"
    with _lock:
        c = _local()
        try:
            c.execute(f"INSERT INTO scores VALUES ({','.join('?' * len(COLS))})", row)
            c.commit()
        finally:
            c.close()
    top.clear()


@st.cache_data(ttl=10, show_spinner=False)
def top(n: int = 10) -> pd.DataFrame:
    """점수 높은 순 → 같으면 걸린 시간 짧은 순. 10초 동안은 같은 결과를 돌려준다 (시트 읽기 한도)."""
    ws = _sheet()
    df = None
    if ws is not None:
        try:
            df = pd.DataFrame(ws.get_all_records(expected_headers=COLS))
        except Exception as e:  # noqa: BLE001
            st.session_state["_lb_err"] = f"시트 읽기 실패: {type(e).__name__}"
    if df is None:
        if not _DB.exists():
            return pd.DataFrame(columns=COLS)
        c = _local()
        try:
            df = pd.read_sql_query("SELECT * FROM scores", c)
        finally:
            c.close()
    if df.empty:
        return pd.DataFrame(columns=COLS)
    df["score"] = pd.to_numeric(df.score, errors="coerce").fillna(0).astype(int)
    df["time_sec"] = pd.to_numeric(df.time_sec, errors="coerce").fillna(9999)
    return df.sort_values(["score", "time_sec"], ascending=[False, True]).head(n).reset_index(drop=True)


def rank_of(score: int, time_sec: float) -> int:
    """지금 기록이 몇 등인지 (캐시된 상위 목록 기준이 아니라 전체 기준으로는 시트 전체를 읽어야 해서 상위 100 안에서만)."""
    t = top(100)
    better = ((t.score > score) | ((t.score == score) & (t.time_sec < time_sec))).sum()
    return int(better) + 1
