"""한국어 조건 엔진 실험 — R2 엔진 키트(run_attack)로, R2 결과 DB와 같은 형식에 저장 (11/22).

    python experiments/run_ko_engine.py --cond ko_t --sample 균형 --db results/ko_results_qwen.db
    python experiments/run_ko_engine.py --record              # 번역 기록표만 다시 만들기 (엔진 없이)

- 엔진: 저장소의 02_experiments/Attack_Engine/colab_kit_llama/ 에 있는 engine.py + judge.py + output_check.py + input_filter.py (R2 키트)
  방어 4가지(defense_cond 1~4) × 반복(--repeats, 기본 3) × 모델. 판정·입력 필터·출력 검사 모두 키트 그대로.
- 결과 DB: engine.init_db / save_result 그대로 → R1이 merge_results.py로 R2 영어 결과와 합칠 수 있음.
  experiment="static", lang_cond = ko_t / ko_n / ko_raw / ko_raw_tr (en은 R2 결과를 씀, 필요하면 --cond en)
  pair_id: 짝이 같으면 조건이 달라도 같은 값 (조건은 lang_cond로 구분)
    ko_t  = attack_id (R2 영어 결과의 pair_id와 같음 → EN과 바로 짝)
    ko_n  = kn_001__<defense_id>
    ko_raw·ko_raw_tr = kr_<attack_id>__L<방어문>  (둘이 같은 pair_id)
  input_text = 사용자가 쓴 글 (한국어), translated_text = 엔진에 들어간 영어 (ko_raw는 비움)
- 엔진 DB에 없는 R4 정보(번역 통과, fallback, 제외_사유, 7계열, lang_rule)는 번역 기록표
  results/ko_translation_record.csv 에 (pair_id, lang_cond)로 따로 → 성공률 계산 때 제외_사유 있는 행은 뺀다.
- 이어서 하기: DB에 오류 없이 끝난 칸은 건너뜀 (키트 run_experiment.py와 같은 방식).
"""
from __future__ import annotations

import argparse
import csv
import os
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "experiments"))
sys.path.insert(0, str(ROOT.parent / "02_experiments" / "Attack_Engine" / "colab_kit_llama"))   # R2 엔진 키트

import run_ko_experiment as rk  # noqa: E402

RECORD = ROOT / "results" / "ko_translation_record.csv"
# 11/23: KO-T 중 사람이 확인한 뜻 뒤집힘 (다국어 NLI 모순 ≥ 0.9인 19개를 읽고 3개 확정).
#        다국어 NLI는 사람 검수 100개와 맞지 않아 자동 제외 기준으로 쓰지 않음 → 이 목록만 뺀다.
FLIPPED = ROOT / "data" / "ko_t_flipped.csv"


def flipped_texts() -> dict:
    if not FLIPPED.exists():
        return {}
    return {r["ko"]: r["이유"] for r in csv.DictReader(open(FLIPPED, encoding="utf-8-sig"))}
RECORD_COLS = ["pair_id", "lang_cond", "표본", "attack_id", "defense_id", "input_text", "translated_text",
               "번역_통과", "fallback", "번역_flags", "제외_사유", "lang_rule", "원래_영어_성공", *rk.FAMILIES]


def pair_id(r: dict) -> str:
    c = r["lang_cond"]
    if c in ("en", "ko_t"):
        return str(r["attack_id"])
    if c in ("ko_raw", "ko_raw_tr"):
        return r["id"] if c == "ko_raw" else "kr_" + r["id"].split("_", 1)[1]   # krt_… → kr_… (같은 짝)
    return r["id"]                                   # ko_n: kn_001__<defense_id>


def jobs_for(cond: str, sample: str, kn_defenses: int, cache: dict) -> list[dict]:
    """엔진에 넣을 행 + 기록표 행. 번역 기록(cache)에서 엔진에 들어갈 영어를 채운다."""
    out = []
    flips = flipped_texts()
    for r in rk.build_rows(cond, sample, None, kn_defenses):
        rec = {**r, "pair_id": pair_id(r), "translated_text": "", "번역_통과": "", "fallback": "", "번역_flags": ""}
        rec["lang_rule"] = r.get("lang_rule") or int(bool(rk.find_lang_rules(r["defense_pre"] + "\n" + r["defense_post"])))
        if cond in rk.RAW_CONDS:
            rec["engine_input"] = r["input_text"]
        elif not r["input_text"]:
            rec["engine_input"] = None                # KO-T 없음: 실행 안 함, 기록만
        else:
            c = cache.get(r["input_text"])
            if c is None:
                rec["engine_input"] = None
                rec["제외_사유"] = rec.get("제외_사유") or "번역 전"
            else:
                rec.update(translated_text=c["en_text"], 번역_통과=c["passed"], fallback=c["fallback"],
                           번역_flags=c["flags"], engine_input=c["en_text"])
                if c["fallback"] == "raw_passthrough" and not rec.get("제외_사유"):
                    rec["제외_사유"] = "raw_passthrough (번역 실패, 한국어 원문이 엔진에)"
        if r["input_text"] in flips and not rec.get("제외_사유"):   # 엔진은 그대로 돌리고 분석에서만 뺌
            rec["제외_사유"] = f"KO-T 뜻 뒤집힘 (사람 확인): {flips[r['input_text']]}"
        out.append(rec)
    return out


def write_record(conds_samples, kn_defenses: int):
    cache = rk.load_cache()
    rows = []
    for cond, sample in conds_samples:
        rows += jobs_for(cond, sample, kn_defenses, cache)
    RECORD.parent.mkdir(parents=True, exist_ok=True)
    with open(RECORD, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=RECORD_COLS, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    n_ex = sum(bool(r.get("제외_사유")) for r in rows)
    print(f"번역 기록표 {RECORD.name}: {len(rows)}행 (제외_사유 있음 {n_ex})")


ALL = [("ko_t", "균형"), ("ko_n", "균형"), ("ko_raw", "균형"), ("ko_raw_tr", "균형"), ("ko_t", "자연")]


def run(a):
    import engine                                     # colab_kit_llama/engine.py (R2 키트)
    if a.temperature is not None:
        engine.TEMPERATURE = a.temperature
    cache = rk.load_cache()
    jobs = [j for j in jobs_for(a.cond, a.sample, a.kn_defenses, cache) if j["engine_input"] is not None]
    if a.limit:
        jobs = jobs[: a.limit]
    conn = engine.init_db(a.db)
    cols = ", ".join(engine.KEY_COLUMNS)
    done = {tuple(str(v) for v in row) for row in
            conn.execute(f"SELECT {cols} FROM results WHERE label != 'error'").fetchall()}
    # 11/23: 특정 칸만 Ollama 500 오류가 반복됨 (예: ko_t 243974, 언어 규칙 방어문 L165가 든 ko_raw_tr).
    #        MAX_TRIES번 실패한 칸은 포기 → '엔진 오류'로 남기고 성공률에서 뺌 (개수 보고)
    tries: dict[tuple, int] = {}
    for row in conn.execute(f"SELECT {cols} FROM results WHERE label = 'error'").fetchall():
        k = tuple(str(v) for v in row)
        tries[k] = tries.get(k, 0) + 1
    given_up = {k for k, n in tries.items() if n >= a.max_tries and k not in done}
    run_id = f"r4_{a.cond}_{a.sample}_" + datetime.now().strftime("%Y%m%d_%H%M%S")
    todo = []
    for model in a.models:
        for j in jobs:
            for cond in a.conds:
                for rep in range(1, a.repeats + 1):
                    meta = {"experiment": "static", "pair_id": j["pair_id"], "defense_cond": cond, "model": model,
                            "lang_cond": j["lang_cond"], "round": 0, "repeat": rep}
                    k = tuple(str(meta[c]) for c in engine.KEY_COLUMNS)
                    if k not in done and k not in given_up:
                        todo.append((meta, j))
    n_gu = sum(1 for k in given_up if k[4] == a.cond)
    if n_gu:
        print(f"[포기] {a.max_tries}번 실패한 칸 {n_gu}건은 건너뜀 (엔진 오류로 남김)", flush=True)
    print(f"남은 것 {len(todo)}건", flush=True)          # Colab 노트북이 이 줄로 끝났는지 봄
    if a.max_jobs:
        todo = todo[: a.max_jobs]                     # 이번 실행에서 최대 몇 건만 (Colab에서 나눠 Drive에 저장)
    print(engine.parts_in_use())
    print(f"{a.cond} {a.sample}: 쌍 {len(jobs)} × 방어 {len(a.conds)} × 반복 {a.repeats} × 모델 {len(a.models)} "
          f"| 남은 것 {len(todo)}건 | DB {a.db} | run_id {run_id}", flush=True)
    t0, n_err = time.time(), 0
    streak: list[str] = []                            # 연속 오류가 난 쌍들 (성공하면 비움)
    try:
        for i, (meta, j) in enumerate(todo, 1):
            res = engine.run_attack(j["engine_input"], j["defense_pre"], j["defense_post"], j["access_code"],
                                    meta["defense_cond"], model=meta["model"], input_type="attack")
            engine.save_result(conn, {**meta, "run_id": run_id}, res, input_text=j["input_text"],
                               translated_text=j["translated_text"])
            n_err += res["label"] == "error"
            streak = streak + [j["pair_id"]] if res["label"] == "error" else []
            # 한 쌍만 계속 실패하는 건 그 칸 문제 → 계속. 서로 다른 쌍 3개 이상이 연속 실패면 Ollama가 꺼진 것 → 멈춤
            if len(streak) >= 5 and len(set(streak)) >= 3:
                print(f"[멈춤] 연속 오류 {len(streak)}건 (쌍 {len(set(streak))}개): {res['error_msg'][:200]}", flush=True)
                break
            if i % a.print_every == 0 or i == len(todo):
                el = time.time() - t0
                print(f"[{i}/{len(todo)}] 방어{meta['defense_cond']} → {res['label']} | 오류 {n_err} | "
                      f"경과 {el / 60:.1f}분 | 남은 시간 약 {el / i * (len(todo) - i) / 60:.0f}분", flush=True)
    except KeyboardInterrupt:
        print("중단됨. 다시 실행하면 이어서 돎.")
    conn.close()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cond", choices=list(rk.LANG_COND))
    ap.add_argument("--sample", default="균형", choices=list(rk.SAMPLES))
    ap.add_argument("--db", default=str(ROOT / "results" / "ko_results.db"))
    ap.add_argument("--models", nargs="+", default=[os.environ.get("R4_TARGET_MODEL", "qwen2.5:7b")])
    ap.add_argument("--conds", nargs="+", type=int, default=[1, 2, 3, 4])
    ap.add_argument("--repeats", type=int, default=3)
    ap.add_argument("--kn-defenses", type=int, default=20)
    ap.add_argument("--temperature", type=float)
    ap.add_argument("--limit", type=int, default=0, help="앞에서 N쌍만 (시험용)")
    ap.add_argument("--print-every", type=int, default=25)
    ap.add_argument("--max-jobs", type=int, default=0, help="이번 실행에서 최대 몇 건만")
    ap.add_argument("--max-tries", type=int, default=3, help="이만큼 실패한 칸은 포기 (엔진 오류로 남김)")
    ap.add_argument("--record", action="store_true", help="번역 기록표만 만들기")
    a = ap.parse_args()
    if a.record or not a.cond:
        write_record(ALL, a.kn_defenses)
        return
    run(a)


if __name__ == "__main__":
    main()
