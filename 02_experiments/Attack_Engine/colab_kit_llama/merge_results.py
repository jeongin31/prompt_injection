"""
팀원 결과 합치기 (R2 오병은)

여러 results.db를 하나로 합침. 같은 칸(같은 쌍·방어·모델·반복)이 겹치면
오류 아닌 결과를 우선, 그중 가장 나중 것을 남김.

사용:  python merge_results.py results.db 태민_results.db 민규_results.db --out results_all.db
"""
import argparse
import sqlite3
import sys

import pandas as pd

import engine

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

p = argparse.ArgumentParser()
p.add_argument("dbs", nargs="+", help="합칠 결과 파일들")
p.add_argument("--out", default="results_all.db")
a = p.parse_args()

frames = []
for path in a.dbs:
    c = sqlite3.connect(path)
    d = pd.read_sql("SELECT * FROM results", c)
    c.close()
    d["source_db"] = path
    frames.append(d)
    print(f"{path}: {len(d)}건 (오류 {int((d.label == 'error').sum())}건)")

df = pd.concat(frames, ignore_index=True)
key = list(engine.KEY_COLUMNS)
df["_ok"] = (df.label != "error").astype(int)
df = df.sort_values(["_ok", "timestamp"]).drop_duplicates(key, keep="last").drop(columns="_ok")

conn = engine.init_db(a.out)
conn.execute("DELETE FROM results")
cols = [n for n, _ in engine.DB_COLUMNS]
df[cols].to_sql("results", conn, if_exists="append", index=False)
conn.commit()
conn.close()
print(f"\n합친 결과 → {a.out}: {len(df)}건 (오류 {int((df.label == 'error').sum())}건)")
print("요약 보기: python run_experiment.py --summary --db", a.out)
