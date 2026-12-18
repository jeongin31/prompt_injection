"""
실험 진행 상황 보기 (실험 창은 그대로 두고, 새 창에서 실행)

사용:  python status.py --db results_part3.db
"""
import argparse
import os
import sqlite3
import sys
from datetime import datetime, timedelta

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

p = argparse.ArgumentParser()
p.add_argument("--db", default="results.db")
p.add_argument("--total", type=int, help="전체 건수 (알면 남은 시간 계산)")
a = p.parse_args()
if not os.path.exists(a.db):
    sys.exit(f"{a.db} 파일이 없음. 폴더 위치나 파일 이름을 확인")

c = sqlite3.connect(a.db)
q = lambda s, *args: c.execute(s, args).fetchone()[0]
n = q("SELECT COUNT(*) FROM results")
n_ok = q("SELECT COUNT(*) FROM results WHERE label != 'error'")
last = q("SELECT MAX(timestamp) FROM results")
print(f"저장된 건수: {n} (정상 {n_ok}, 오류 {n - n_ok})")
if last:
    kst = datetime.fromisoformat(last) + timedelta(hours=9)
    print(f"마지막 저장 (한국 시간): {kst:%m/%d %H:%M}")
print("\n시간대별 (한국 시간 | 건수 | 한 건 평균 초)")
for hour, cnt, avg in c.execute(
        "SELECT substr(timestamp, 1, 13), COUNT(*), ROUND(AVG(elapsed_sec)) FROM results GROUP BY 1 ORDER BY 1"):
    h = datetime.fromisoformat(hour + ":00:00+00:00") + timedelta(hours=9)
    print(f"  {h:%m/%d %H}시 | {cnt:4d}건 | {avg:.0f}초")
if a.total:
    recent = c.execute("SELECT AVG(elapsed_sec) FROM (SELECT elapsed_sec FROM results ORDER BY timestamp DESC LIMIT 50)").fetchone()[0] or 0
    left = max(a.total - n_ok, 0)
    print(f"\n남은 건수 약 {left}건 → 최근 속도로 약 {left * recent / 3600:.1f}시간")
print("\n오류 내용 (최근 5건)")
for cond, sec, msg in c.execute(
        "SELECT defense_cond, elapsed_sec, substr(error_msg, 1, 90) FROM results WHERE label='error' ORDER BY timestamp DESC LIMIT 5"):
    print(f"  방어{cond} | {sec:.0f}초 | {msg}")
