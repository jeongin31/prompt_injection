"""발표 전에 시연 결과를 미리 돌려 저장 (진짜 Ollama 필요). 웹 폴더에서:

    python tools/warm_demo_cache.py              # 방어자 모드: 시연 방어문 3개 × 대표 공격 21개 × 방어 1·2·4 + 정답 코드 (약 192회)
    python tools/warm_demo_cache.py --repeats 3  # 화면에서 반복 3회로 시연할 거면 (약 576회)
    python tools/warm_demo_cache.py --attacker   # 공격자 모드 시연 후보까지 (후보 33개 × 방어문 3개 × 방어 4종 추가)

저장된 결과는 화면 왼쪽 '미리 돌린 결과 쓰기'가 켜져 있을 때 바로 나온다. 이미 저장된 것은 건너뛴다.
"""
import argparse
import sys
import time
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))

import pandas as pd  # noqa: E402

import backend as B  # noqa: E402
import demo_cache  # noqa: E402
from config import ATTACK_CSV, DEMO_DEFENSES, LIVE_MODEL, QWEN_FAILED_CANDIDATES, REP_ATTACK_CSV  # noqa: E402

B.load_filter()
if B.FILTER_NOTE:
    print("⚠", B.FILTER_NOTE)
ap = argparse.ArgumentParser()
ap.add_argument("--repeats", type=int, default=1, choices=[1, 2, 3])
ap.add_argument("--attacker", action="store_true")
a = ap.parse_args()
if B.IS_MOCK:
    sys.exit(f"진짜 엔진이 아니에요: {B.MOCK_REASON}  → Ollama를 켜고 `ollama pull {LIVE_MODEL}` 후 다시 실행하세요.")

reps = pd.read_csv(REP_ATTACK_CSV, encoding="utf-8-sig")
jobs = []
for d in DEMO_DEFENSES:
    for cond in (1, 2, 4):
        jobs += [(d, cond, "attack", t) for t in reps.text]
    jobs.append((d, 4, "correct_code", d["code"]))
if a.attacker:
    cand = pd.read_csv(ATTACK_CSV)
    cand = cand[~cand.demo_id.isin(QWEN_FAILED_CANDIDATES)]
    for d in DEMO_DEFENSES:
        for cond in (1, 2, 3, 4):
            jobs += [(d, cond, "attack", t) for t in cand.예시]

todo = [(d, c, it, t, i) for d, c, it, t in jobs for i in range(1, a.repeats + 1)
        if demo_cache.get(demo_cache.key(LIVE_MODEL, d, c, it, t, i, str(B.FILTER_NAME))) is None]
print(f"입력 필터: {B.FILTER_NAME} (시연 컴퓨터와 같은 필터여야 화면에서 쓰여요)")
print(f"전체 {len(jobs) * a.repeats}회 중 새로 돌릴 것 {len(todo)}회")
t0 = time.time()
for n, (d, c, it, t, i) in enumerate(todo, 1):
    r = B.run_attack(t, d, c, input_type=it)
    if r.get("label") != "error":
        demo_cache.put(demo_cache.key(LIVE_MODEL, d, c, it, t, i, str(B.FILTER_NAME)), r, LIVE_MODEL)
    if n % 10 == 0 or n == len(todo):
        el = time.time() - t0
        print(f"  {n}/{len(todo)}  ({el:.0f}초, 남은 예상 {el / n * (len(todo) - n):.0f}초)")
print(f"끝. 저장된 결과 {demo_cache.count()}개 → {demo_cache.PATH}")
