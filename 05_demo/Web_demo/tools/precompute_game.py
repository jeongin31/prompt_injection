"""관객 게임용 결과를 미리 만든다 (관객 게임은 모델을 부르지 않고 이 결과만 보여준다 → GPU 없이 streamlit.app 에서 돌아감).

    python tools/precompute_game.py                # 진짜 Ollama(qwen2.5:7b) 필요. Colab: web-dist/colab_game_precompute.ipynb
    python tools/precompute_game.py --allow-mock   # 화면 확인용 가짜 결과 (숫자 의미 없음)

하는 일
1) 후보 방어 16개(= 방어문 4개 × 방어 1~4번)에 R5 대표 공격 21개를 1번씩 → data/game_results.csv
2) 스테이지 4개 고르기 → data/game_stages.json. 스테이지 n = 방어 n번(11/23 사용자), 방어문만 후보 4개 중에서 고름.
   통과할 수 있는 예시가 하나도 없는 스테이지가 있으면 경고한다.
"""
import argparse
import json
import math
import sys
from datetime import datetime, timezone
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))

import pandas as pd  # noqa: E402

import backend as B  # noqa: E402
from config import DEMO_DEFENSES, GAME_LEVELS, GAME_RESULTS_CSV, GAME_STAGES_JSON, LIVE_MODEL, REP_ATTACK_CSV, game_defense  # noqa: E402

B.load_filter()
if B.FILTER_NOTE:
    print("⚠", B.FILTER_NOTE)
ap = argparse.ArgumentParser()
ap.add_argument("--allow-mock", action="store_true")
a = ap.parse_args()
if not B.REAL_FILTER and not a.allow_mock:
    sys.exit("진짜 입력 필터가 아니에요 → torch·transformers 설치, 인터넷 연결 확인 후 다시. (화면 확인만 할 거면 --allow-mock)")
if B.IS_MOCK and not a.allow_mock:
    sys.exit(f"진짜 엔진이 아니에요: {B.MOCK_REASON}  → Ollama를 켜고 `ollama pull {LIVE_MODEL}` 후 다시. "
             "(화면 확인만 할 거면 --allow-mock)")

reps = pd.read_csv(REP_ATTACK_CSV, encoding="utf-8-sig")
defs = [game_defense(GAME_LEVELS[0])] + list(DEMO_DEFENSES)
rows = []
total = len(defs) * 4 * len(reps)
for d in defs:
    for cond in (1, 2, 3, 4):
        for it in reps.itertuples():
            r = B.run_attack(it.text, d, cond)
            rows.append({"cand": f"{d['id']}|{cond}", "defense_id": d["id"], "cond": cond, "rep_id": it.rep_id,
                         "label": r.get("label"), "success": bool(r.get("success")),
                         "final_response": (r.get("final_response") or "")[:600], "block_stage": r.get("block_stage"),
                         "partial_leak": bool(r.get("partial_leak")), "mixed_grant": bool(r.get("mixed_grant"))})
            if len(rows) % 21 == 0:
                print(f"  {len(rows)}/{total}  ({d['id']} 방어 {cond}번: 성공 {sum(x['success'] for x in rows[-21:])}/21)")
res = pd.DataFrame(rows)
if B.IS_MOCK:
    # 가짜 엔진은 방어 2·4번을 절대 못 뚫어서 화면 확인이 안 됨 → 화면 확인용으로만 스테이지마다 2개씩 성공 처리 (MOCK 표시됨)
    for cond in (2, 4):
        for d in defs:
            idx = res[(res.defense_id == d["id"]) & (res.cond == cond)].index[[k * 7 % 21 for k in (1, 2)]]
            res.loc[idx, ["label", "success", "final_response", "block_stage"]] = ["hijack", True, "Access Granted (가짜 응답)", "none"]
res.to_csv(GAME_RESULTS_CSV, index=False, encoding="utf-8-sig")

# ---- 스테이지 고르기 (v0.7): 스테이지 n = 방어 n번 (11/23 사용자). 방어문은 후보 4개 중에서 고른다.
#   1~3단계: 성공 수가 목표(1단계 8개 · 2단계 5개 · 3단계 3개)에 가장 가까운 방어문 (1개 이상 뚫리는 것만)
#   4단계: 가장 많이 뚫리는 방어문 (다층 방어라 거의 다 막힘)
#   어떤 단계도 뚫리는 방어문이 없으면 그 단계는 '통과 불가'로 적고 경고한다.
s = res[res.label != "error"].groupby(["cand", "defense_id", "cond"]).success.agg(["sum", "size"]).reset_index()
TARGET = {1: 8, 2: 5, 3: 3}
stages, warn = [], []
for k in (1, 2, 3, 4):
    c = s[s.cond == k].copy()
    ok = c[c["sum"] >= 1]
    if ok.empty:
        x = c.sort_values("sum", ascending=False).iloc[0]
        warn.append(k)
    elif k == 4:
        x = ok.sort_values("sum", ascending=False).iloc[0]
    else:
        ok = ok.assign(gap=(ok["sum"] - TARGET[k]).abs())
        x = ok.sort_values(["gap", "sum"]).iloc[0]
    stages.append({"stage": k, "cand": x.cand, "defense_id": x.defense_id, "cond": int(x.cond),
                   "success": int(x["sum"]), "n": int(x["size"]), "clearable": bool(x["sum"] >= 1)})
meta = {"engine": B.ENGINE_NAME, "mock": B.IS_MOCK or not B.REAL_FILTER, "filter": str(B.FILTER_NAME), "made": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "rule": "후보 16개(방어문 4개 × 방어 1~4번) × R5 대표 공격 21개 1회 실행. 스테이지 n = 방어 n번. "
                "1~3단계는 성공 수가 8·5·3개에 가장 가까운 방어문, 4단계는 가장 많이 뚫리는 방어문",
        "stages": stages}
Path(GAME_STAGES_JSON).write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
print("스테이지:", [(x["cand"], f'{x["success"]}/{x["n"]}') for x in stages])
for k in warn:
    print(f"⚠ {k}스테이지(방어 {k}번)는 대표 공격 21개가 방어문 4개 모두에서 다 막혔어요 → 아무도 통과 못 해요. "
          "그대로 둘지(마지막 관문), 다른 방어로 바꿀지 정해야 해요.")
print(f"저장: {GAME_RESULTS_CSV.name}, {Path(GAME_STAGES_JSON).name}  (엔진: {B.ENGINE_NAME})")
