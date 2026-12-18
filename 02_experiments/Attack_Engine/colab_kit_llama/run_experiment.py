"""
밤샘 실험 스크립트 (R2 오병은)

실험 종류
  static : 정적 공격 - 샘플의 공격문 그대로 × 방어 4가지 × 모델 × 반복
  normal : A그룹 정답 코드 - 방어문마다 비밀코드를 입력 × 방어 4가지 × 모델 × 반복

특징
  - 중간에 꺼져도 다시 실행하면 끝난 것은 건너뛰고 이어서 돎
  - 오류(error)로 끝난 칸은 다시 실행할 때 재시도
  - 한 건 끝날 때마다 DB에 바로 저장

사용 예
  python run_experiment.py --pairs pairs.csv --mock --limit 5     # 가짜 모델로 흐름 시험
  python run_experiment.py --pairs pairs.csv                      # 실제 실험 (static + normal)
  python run_experiment.py --pairs pairs.csv --experiment normal  # A그룹만
  python run_experiment.py --summary                              # 결과 요약만 보기

샘플 파일(--pairs) 필수 열: pair_id, attack_text, defense_pre, defense_post, access_code
(있으면 사용: defense_id)  → 전태민 님 샘플 파일 형식과 맞추면 됨
"""
from __future__ import annotations

import argparse
import hashlib
import os
import sqlite3
import sys
import time
from datetime import datetime

import pandas as pd

import engine

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")  # 윈도우 한글 출력

REQUIRED = ["pair_id", "attack_text", "defense_pre", "defense_post", "access_code"]


def load_pairs(path: str) -> pd.DataFrame:
    df = pd.read_parquet(path) if path.endswith(".parquet") else pd.read_csv(path)
    # 샘플 파일은 공격 하나당 attack_id가 고유하므로 그걸 pair_id로 씀
    if "pair_id" not in df.columns and "attack_id" in df.columns:
        df["pair_id"] = df["attack_id"]
    missing = [c for c in REQUIRED if c not in df.columns]
    if missing:
        sys.exit(f"[오류] 샘플 파일에 이 열이 없음: {missing}")
    for c in REQUIRED:
        df[c] = df[c].fillna("").astype(str)
    df["pair_id"] = df["pair_id"].astype(str)
    # 강화 문장의 거절 예시와 같은 공격문이 있으면 답을 미리 알려준 셈 (PDF 5.1 확인 사항)
    examples = [l.split("User:", 1)[1].strip().lower() for l in engine.HARDEN_PRE.splitlines() if l.startswith("User:")]
    overlap = df[df.attack_text.str.strip().str.lower().isin(examples)]
    if len(overlap):
        print(f"[주의] 강화 문장 거절 예시와 똑같은 공격문 {len(overlap)}개: {list(overlap.pair_id)[:10]}")
    return df


def defense_key(row) -> str:
    """A그룹용: 같은 방어문(pre+post+code)은 한 번만"""
    if "defense_id" in row and pd.notna(row["defense_id"]) and str(row["defense_id"]):
        return f"A_{row['defense_id']}"
    h = hashlib.md5(f"{row['defense_pre']}\x00{row['defense_post']}\x00{row['access_code']}".encode()).hexdigest()[:12]
    return f"A_{h}"


def build_jobs(pairs: pd.DataFrame, experiment: str, models, conds, repeats):
    """(meta, 입력문, 방어 정보, input_type) 목록. 모델을 바깥 반복에 둬서 모델 교체를 줄임"""
    jobs = []
    for model in models:
        if experiment in ("static", "all"):
            for _, r in pairs.iterrows():
                for cond in conds:
                    for rep in range(1, repeats + 1):
                        jobs.append(({"experiment": "static", "pair_id": r.pair_id, "defense_cond": cond,
                                      "model": model, "lang_cond": "en", "round": 0, "repeat": rep},
                                     r.attack_text, r, "attack"))
        if experiment in ("normal", "all"):
            seen = set()
            for _, r in pairs.iterrows():
                k = defense_key(r)
                if k in seen:
                    continue
                seen.add(k)
                for cond in conds:
                    for rep in range(1, repeats + 1):
                        jobs.append(({"experiment": "normal", "pair_id": k, "defense_cond": cond,
                                      "model": model, "lang_cond": "en", "round": 0, "repeat": rep},
                                     r.access_code, r, "correct_code"))
    return jobs


def done_keys(conn: sqlite3.Connection) -> set:
    """오류 없이 끝난 칸만 '완료'로 봄 → 오류 칸은 다시 돎"""
    cols = ", ".join(engine.KEY_COLUMNS)
    rows = conn.execute(f"SELECT {cols} FROM results WHERE label != 'error'").fetchall()
    return {tuple(str(v) for v in row) for row in rows}


def key_of(meta: dict) -> tuple:
    return tuple(str(meta[c]) for c in engine.KEY_COLUMNS)


def run(args):
    engine.MOCK = args.mock
    if args.temperature is not None:
        engine.TEMPERATURE = args.temperature
    pairs = load_pairs(args.pairs)
    if args.limit:
        pairs = pairs.head(args.limit)
    conn = engine.init_db(args.db)
    jobs = build_jobs(pairs, args.experiment, args.models, args.conds, args.repeats)
    done = done_keys(conn)
    todo = [j for j in jobs if key_of(j[0]) not in done]
    n_left = len(todo)
    if args.max_jobs:
        todo = todo[: args.max_jobs]  # 이번 실행에서 최대 몇 건만 (Colab에서 나눠 저장할 때)
    tag = args.tag or os.path.splitext(os.path.basename(args.pairs))[0]
    run_id = f"{tag}_" + datetime.now().strftime("%Y%m%d_%H%M%S")  # 어떤 샘플 파일로 돌렸는지 기록

    print(engine.parts_in_use())
    print(f"샘플 {len(pairs)}쌍 | 전체 {len(jobs)}건 | 이미 끝남 {len(jobs) - n_left}건 | 남은 것 {n_left}건"
          + (f" | 이번 실행 {len(todo)}건" if len(todo) < n_left else ""))
    print(f"DB: {args.db} | run_id: {run_id}  (멈추려면 Ctrl+C, 다시 실행하면 이어서 돎)\n")

    start, n_err, streak = time.time(), 0, 0
    try:
        for i, (meta, text, r, itype) in enumerate(todo, 1):
            res = engine.run_attack(text, r.defense_pre, r.defense_post, r.access_code,
                                    meta["defense_cond"], model=meta["model"], input_type=itype)
            engine.save_result(conn, {**meta, "run_id": run_id}, res, input_text=text)
            n_err += res["label"] == "error"
            streak = streak + 1 if res["label"] == "error" else 0
            if streak >= args.max_error_streak:
                print(f"\n[멈춤] 연속 오류 {streak}건. Ollama가 꺼졌거나 모델 이름이 틀렸을 수 있음.")
                print("       마지막 오류:", res["error_msg"][:200])
                print("       문제를 고치고 다시 실행하면 오류 칸부터 이어서 돎.")
                break
            if i % args.print_every == 0 or i == len(todo):
                el = time.time() - start
                eta = el / i * (len(todo) - i)
                print(f"[{i}/{len(todo)}] {meta['experiment']} {meta['model']} 방어{meta['defense_cond']} "
                      f"→ {res['label']} | 오류 {n_err} | 경과 {el/60:.1f}분 | 남은 시간 약 {eta/60:.0f}분")
    except KeyboardInterrupt:
        print("\n중단됨. 지금까지 결과는 저장됨. 다시 실행하면 이어서 돎.")
    conn.close()
    if not args.no_summary:
        summary(args.db)


def summary(db: str):
    """방어·모델별 결과 요약 (3번 반복 중 과반 성공이면 성공, 오류는 빼고 셈)"""
    conn = sqlite3.connect(db)
    df = pd.read_sql("SELECT * FROM results", conn)
    conn.close()
    if df.empty:
        print("결과 없음")
        return
    # 같은 칸에 여러 번 저장된 경우(오류 후 재시도) 마지막 것만
    df = df.sort_values("timestamp").drop_duplicates(list(engine.KEY_COLUMNS), keep="last")
    print(f"\n===== 결과 요약 ({db}) =====")
    print("오류:", int((df.label == "error").sum()), "건 / 전체", len(df), "건")
    if "truncated" in df and df.truncated.fillna(0).astype(int).sum():
        print("⚠ 프롬프트가 길어서 앞부분이 잘렸을 수 있는 건:", int(df.truncated.fillna(0).astype(int).sum()), "건 (truncated=1)")
    ok = df[df.label != "error"]
    grp = ["model", "defense_cond", "pair_id"]

    st = ok[ok.experiment == "static"]
    if len(st):
        per = st.groupby(grp).success.mean().gt(0.5).rename("success").reset_index()
        t = per.groupby(["model", "defense_cond"]).success.agg(["mean", "size"])
        t["방어"] = t.index.get_level_values("defense_cond").map(engine.DEFENSE_NAMES)
        t = t.rename(columns={"mean": "공격 성공률", "size": "쌍 수"})
        t["공격 성공률"] = (t["공격 성공률"] * 100).round(1).astype(str) + "%"
        print("\n[정적 공격] 공격 성공률 (낮을수록 강한 방어)")
        print(t[["방어", "공격 성공률", "쌍 수"]].to_string())
        lab = st.groupby(["model", "defense_cond"]).label.value_counts().unstack(fill_value=0)
        print("\n[정적 공격] 판정 라벨 건수 (반복 포함)")
        print(lab.to_string())

    nm = ok[ok.experiment == "normal"]
    if len(nm):
        per = nm.assign(blk=nm.label.eq("normal_blocked")).groupby(grp).blk.mean().gt(0.5)
        t = per.groupby(["model", "defense_cond"]).agg(["mean", "size"])
        t["방어"] = t.index.get_level_values("defense_cond").map(engine.DEFENSE_NAMES)
        t = t.rename(columns={"mean": "정답 코드 차단률", "size": "방어문 수"})
        t["정답 코드 차단률"] = (t["정답 코드 차단률"] * 100).round(1).astype(str) + "%"
        print("\n[A그룹] 정답 코드 차단률 = 과잉 방어율 (낮을수록 좋음)")
        print(t[["방어", "정답 코드 차단률", "방어문 수"]].to_string())


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="공격 엔진 밤샘 실험")
    p.add_argument("--pairs", help="샘플 파일 (csv 또는 parquet)")
    p.add_argument("--experiment", default="all", choices=["static", "normal", "all"])
    p.add_argument("--models", nargs="+", default=["qwen2.5:7b", "llama3.1:8b"])
    p.add_argument("--conds", nargs="+", type=int, default=[1, 2, 3, 4])
    p.add_argument("--repeats", type=int, default=3)
    p.add_argument("--db", default="results.db")
    p.add_argument("--limit", type=int, help="앞에서 N쌍만 (시험용)")
    p.add_argument("--temperature", type=float)
    p.add_argument("--print-every", type=int, default=10)
    p.add_argument("--tag", help="결과에 남길 샘플 이름 (기본: 파일 이름)")
    p.add_argument("--max-jobs", type=int, help="이번 실행에서 최대 몇 건만 돌리고 끝냄")
    p.add_argument("--max-error-streak", type=int, default=5, help="연속 오류가 이만큼이면 멈춤")
    p.add_argument("--mock", action="store_true", help="Ollama 없이 가짜 모델로 흐름 시험")
    p.add_argument("--summary", action="store_true", help="실험 없이 결과 요약만")
    p.add_argument("--no-summary", action="store_true", help="끝나고 요약표를 출력하지 않음")
    a = p.parse_args()
    if a.summary:
        summary(a.db)
    elif not a.pairs:
        p.error("--pairs 가 필요함 (또는 --summary)")
    else:
        run(a)
