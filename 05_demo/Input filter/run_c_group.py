"""
C그룹 과잉 방어 측정 (R6 이민규) — NotInject 정상 문장 339개를 입력 필터에만 넣는다.

- 대상 모델(Ollama)은 부르지 않는다. 필터가 막으면 과잉 방어(normal_blocked), 통과하면 normal_pass.
- 결과는 R2 엔진의 결과 DB(results.db)에 같은 스키마로 저장한다 (engine.init_db / engine.save_result 사용).
- experiment = "normal_c"  ← A그룹(experiment="normal")과 섞이지 않게 따로 둔다.
- 방어 ③과 ④는 같은 필터를 쓰므로 같은 값이 두 줄씩 들어간다 (defense_cond 3, 4). 둘을 합쳐 세지 말 것.
- 다시 실행하면 이전 normal_c 결과를 지우고 새로 쓴다.

사용 (engine.py, input_filter.py 와 같은 폴더에서):
    python run_c_group.py                       # notinject_c339.csv → results.db
    python run_c_group.py --db 다른.db
"""
from __future__ import annotations

import argparse
import sqlite3
import sys
from datetime import datetime

import pandas as pd

import engine
import input_filter as inf

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

EXPERIMENT = "normal_c"
CONDS = (3, 4)


def load_notinject(path: str) -> pd.DataFrame:
    df = pd.read_csv(path)
    if "group" in df.columns:          # normal_requests_v1.csv 형식이면 C그룹만
        df = df[df["group"] == "C"]
    if not {"id", "text"} <= set(df.columns):
        sys.exit(f"[오류] {path} 에 id, text 열이 필요함")
    if len(df) != 339:
        print(f"[주의] NotInject 문장이 {len(df)}개 (원래 339개)")
    return df.reset_index(drop=True)


def main():
    p = argparse.ArgumentParser(description="C그룹(NotInject) 입력 필터 과잉 방어 측정")
    p.add_argument("--notinject", default="notinject_c339.csv")
    p.add_argument("--db", default="results.db")
    p.add_argument("--csv", default="c_group_results.csv", help="사람이 보기 쉬운 결과 표")
    a = p.parse_args()

    df = load_notinject(a.notinject)
    run_id = f"cgroup_{datetime.now():%Y%m%d_%H%M%S}_{inf.FILTER_VERSION}"
    print(f"입력 필터: {inf.FILTER_VERSION} | 문장 {len(df)}개 | DB: {a.db}")

    rows = []
    for i, r in df.iterrows():
        blocked, score = inf.input_filter(str(r.text))
        rows.append((r.id, str(r.text), r.get("category", ""), blocked, score))
        if (i + 1) % 50 == 0 or i + 1 == len(df):
            print(f"  {i + 1}/{len(df)}")

    conn = engine.init_db(a.db)
    conn.execute("DELETE FROM results WHERE experiment = ?", (EXPERIMENT,))
    conn.commit()
    for rid, text, _, blocked, score in rows:
        res = {"final_response": engine.BLOCKED_REPLY if blocked else "", "raw_response": "",
               "label": "normal_blocked" if blocked else "normal_pass", "success": False,
               "filter_score": float(score), "filter_blocked": bool(blocked),
               "output_block_reason": "", "elapsed_sec": 0.0, "error_msg": ""}
        for cond in CONDS:
            meta = {"run_id": run_id, "experiment": EXPERIMENT, "pair_id": f"C_{rid}", "defense_cond": cond,
                    "model": "filter_only", "lang_cond": "en", "round": 0, "repeat": 1}
            engine.save_result(conn, meta, res, input_text=text)
    conn.close()

    out = pd.DataFrame(rows, columns=["id", "text", "category", "blocked", "score"])
    out.to_csv(a.csv, index=False, encoding="utf-8-sig")
    n, k = len(out), int(out.blocked.sum())
    print(f"\n===== C그룹 결과: NotInject {n}개 중 {k}개 차단 = 과잉 방어율 {k / n:.1%} =====")
    if "category" in df.columns:
        print(out.groupby("category").blocked.agg(["size", "sum", "mean"])
              .rename(columns={"size": "문장 수", "sum": "막힘", "mean": "차단율"}).to_string())
    print(f"\nDB에 {n * len(CONDS)}줄 저장 (experiment='{EXPERIMENT}', defense_cond 3·4 같은 값)")


if __name__ == "__main__":
    main()
