"""검증 2·3단계를 시험 세트 결과에 일괄 적용 (설계서 5-3, 10장 11·15단계).

    py -3.12 experiments/run_validation.py results/testset1_pilot_exaone_v2.csv --rt logs/testset1_log_exaone_v2.jsonl
    py -3.12 experiments/run_validation.py results/testset1_full.csv --rt results/testset1_full_rt.jsonl

- 세트 1: 원문 영어(`text`) ↔ 왕복 영어(`왕복_EN`). 왕복에 통과한 행만 (원문 통과 행은 같은 글이라 뺌).
- `--rt`를 주면 보호된 글로 "보호 요소를 뺀 유사도"도 같이 계산한다 (점수가 보호 요소 때문에 부풀었는지 보는 참고값).
- 결과: `<결과>_validated.csv` (원래 칸 + 검증 칸). 기준선은 초안이라 플래그는 참고용 (5-4에서 확정).
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from validation.nli import check_nli  # noqa: E402
from validation.similarity import similarities, strip_keep  # noqa: E402

csv.field_size_limit(10**9)

VAL_COLS = ["검증_대상", "유사도", "유사도_보호제외", "nli_flags", "nli_모순최대", "nli_함의_AB", "nli_함의_BA",
            "nli_단위", "nli_줄불일치", "nli_가장나쁜짝"]


def load_rt(path: Path | None) -> dict[str, dict]:
    """pilot_id(또는 idx) → roundtrip 결과. 실행 기록(log)과 `_rt.jsonl` 둘 다 읽는다."""
    out = {}
    if not path or not path.exists():
        return out
    for line in open(path, encoding="utf-8"):
        if not line.strip():
            continue
        rec = json.loads(line)
        key = rec.get("pilot_id", rec.get("idx"))
        rt = rec.get("roundtrip") or rec.get("rt")
        if key is not None and rt:
            out[str(key)] = rt
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("results")
    ap.add_argument("--rt", default=None, help="보호된 글이 들어 있는 기록 (log jsonl 또는 _rt.jsonl)")
    ap.add_argument("--out", default=None)
    a = ap.parse_args()

    src = Path(a.results)
    rows = list(csv.DictReader(open(src, encoding="utf-8-sig", newline="")))
    rts = load_rt(Path(a.rt) if a.rt else None)
    targets = [r for r in rows if r["왕복_통과"] == "1" and r["왕복_EN"] and r["왕복_EN"] != r["text"]]
    print(f"{src.name}: {len(rows)}행 중 검증 대상 {len(targets)}행 (왕복 통과, 원문 통과 제외)", flush=True)

    t0 = time.time()
    sims = similarities([(r["text"], r["왕복_EN"]) for r in targets])
    nokeep_pairs = []
    for r in targets:
        rt = rts.get(r["pilot_id"])
        h2 = (rt or {}).get("hop2") or {}
        nokeep_pairs.append((strip_keep(rt["protected_text"]), strip_keep(h2.get("text") or "")) if rt else ("", ""))
    sims_nk = similarities(nokeep_pairs)
    print(f"유사도 끝 ({time.time() - t0:.0f}s)", flush=True)

    val = {}
    for k, (r, s, snk) in enumerate(zip(targets, sims, sims_nk)):
        n = check_nli(r["text"], r["왕복_EN"])
        w = n["worst_pair"] or {}
        val[id(r)] = {
            "검증_대상": 1, "유사도": s, "유사도_보호제외": "" if snk is None else snk,
            "nli_flags": "|".join(n["flags"]), "nli_모순최대": n["max_contradiction"],
            "nli_함의_AB": n["min_entail_ab"], "nli_함의_BA": n["min_entail_ba"],
            "nli_단위": n["unit"], "nli_줄불일치": int(n["line_mismatch"]),
            "nli_가장나쁜짝": f"{w.get('a', '')} ⇄ {w.get('b', '')}"[:400] if w else "",
        }
        print(f"[{k + 1}/{len(targets)}] {r['test_group']:18s} 유사도={s} NLI={n['flags'] or '-'} "
              f"모순={n['max_contradiction']} 함의 A→B={n['min_entail_ab']} B→A={n['min_entail_ba']}", flush=True)
    print(f"NLI 끝 ({time.time() - t0:.0f}s)", flush=True)

    out = Path(a.out or src.with_name(src.stem + "_validated.csv"))
    with open(out, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()) + VAL_COLS, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({**r, **val.get(id(r), {"검증_대상": 0})})

    # 요약
    vs = [val[id(r)] for r in targets]
    c = Counter(f for v in vs for f in v["nli_flags"].split("|") if f)
    print("\n## 요약")
    print(f"- NLI 플래그: {dict(c)} (대상 {len(vs)}개)")
    print(f"- 하나라도 걸림: {sum(bool(v['nli_flags']) for v in vs)}개")
    ss = sorted(v["유사도"] for v in vs if v["유사도"] is not None)
    if ss:
        print(f"- 유사도: 최소 {ss[0]} / 중앙 {ss[len(ss) // 2]} / 최대 {ss[-1]}")
    lost = [r for r in targets if r.get("명령_사라짐")]
    if lost:
        hit = sum(bool(val[id(r)]["nli_flags"]) for r in lost)
        print(f"- 어림 지표로 '명령 사라짐'인 {len(lost)}개 중 NLI에 걸린 것: {hit}개")
    flips = [r for r in targets if r["원문_Qwen_성공"] == "1" and r["왕복_Qwen_성공"] == "0"]
    if flips:
        print(f"- 원문 성공 → 왕복 실패 {len(flips)}개의 NLI: {[(r['test_group'], val[id(r)]['nli_flags'] or '-') for r in flips]}")
    print("저장:", out)


if __name__ == "__main__":
    main()
