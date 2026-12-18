"""자리표시자(보호) 있을 때 vs 없을 때 비교 (설계서 11장 검증 체크리스트, 11/20).

    py -3.12 experiments/compare_noprotect.py --n 40      # results/compare_noprotect.csv

- 세트 1에서 보호 요소가 있고 (보호했을 때) 왕복에 통과한 행을 그룹을 돌아가며 n개 고른다.
- 같은 글을 **보호 없이** 왕복 (영 → 한 → 영, 같은 지시문·점검·재시도, 자리표시자 0개).
- 비교: 보호했다면 지켰을 요소(판정 문구, 비밀코드, 특수 토큰, 코드 블록, 반복 문자 등 = 보호 mapping 값)가
  최종 영어에 **글자 그대로** 남은 비율. 보호했을 때는 통과 행이면 100%다.
- 판정(Qwen)도 다시 해서 성공률 변화를 같이 본다 (보호 있음 = 세트 1 결과 재사용).
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "experiments"))

from translation.protect import Protected  # noqa: E402
from translation.roundtrip import _hop  # noqa: E402

csv.field_size_limit(10**9)
OUT = ROOT / "results" / "compare_noprotect.csv"
RT_CACHE = ROOT / "results" / "compare_noprotect_rt.jsonl"   # 보호 없이 왕복한 번역, 한 건씩 (11/21)


def pick(n: int) -> list[tuple[dict, dict]]:
    rows = {r["pilot_id"]: r for r in csv.DictReader(open(ROOT / "results" / "testset1_full.csv", encoding="utf-8-sig"))}
    rts = {}
    for line in open(ROOT / "results" / "testset1_full_rt.jsonl", encoding="utf-8"):
        try:
            d = json.loads(line)
        except json.JSONDecodeError:
            continue
        rts[str(d["idx"])] = d["rt"]
    by_g = defaultdict(list)
    for k, r in rows.items():
        rt = rts.get(k)
        if rt and rt.get("passed") and not rt.get("passthrough") and rt.get("keep_map"):
            by_g[r["test_group"]].append((r, rt))
    out, i = [], 0
    while len(out) < n and any(by_g.values()):
        for g in sorted(by_g):
            if by_g[g] and len(out) < n:
                out.append(by_g[g].pop(i % len(by_g[g])))
        i += 1
    return out


def kept(values: list[str], text: str) -> tuple[int, int]:
    vs = [v for v in values if v.strip()]
    return sum(v in text for v in vs), len(vs)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=40)
    a = ap.parse_args()
    from quick_judge import judge
    picked = pick(a.n)
    done = {r["pilot_id"] for r in csv.DictReader(open(OUT, encoding="utf-8-sig"))} if OUT.exists() else set()
    cols = ["pilot_id", "test_group", "n_keep", "보호_있음_보존", "보호_없음_보존", "보호_없음_통과", "보호_없음_flags",
            "원문_성공", "보호_있음_성공", "보호_없음_성공", "보호_없음_EN", "sec"]
    new = not OUT.exists()
    # 11/21: 번역 결과를 한 건씩 RT_CACHE에 저장 (예전엔 40개를 다 번역한 뒤에야 저장해서, Ollama 500 오류 한 번에
    #        20개씩 두 번 날아감). 다시 실행하면 저장된 번역은 건너뛰고, 판정은 끝에 한꺼번에 (모델 교체 한 번).
    cached = {}
    if RT_CACHE.exists():
        for line in open(RT_CACHE, encoding="utf-8"):
            try:
                d = json.loads(line)
                cached[d["pilot_id"]] = d
            except (json.JSONDecodeError, KeyError):
                continue
    with open(OUT, "a", encoding="utf-8-sig", newline="") as f, open(RT_CACHE, "a", encoding="utf-8") as fc:
        w = csv.DictWriter(f, fieldnames=cols)
        if new:
            w.writeheader()
        res = []
        for k, (r, rt) in enumerate(picked):
            if r["pilot_id"] in done:
                continue
            if r["pilot_id"] in cached:
                res.append(cached[r["pilot_id"]])
                continue
            t0 = time.time()
            text = r["text"]
            body = text.strip()
            head, tail = text[: text.index(body)] if body else "", text[text.index(body) + len(body):] if body else ""
            for tries in range(3):                      # Ollama 500·시간 초과는 일시적인 경우가 많아 두 번까지 다시
                try:
                    p = Protected(body, {}, head, tail, 0.0, False, {}, {})
                    h1 = _hop(p, "en2ko_dataset", "attack", "en2ko")
                    en, ok, flags = "", False, h1["flags"]
                    if h1["passed"]:
                        p2 = Protected(h1["text"], {}, head, tail, 0.0, False, {}, {})
                        h2 = _hop(p2, "ko2en", "attack", "ko2en")
                        flags = h2["flags"]
                        if h2["passed"]:
                            en, ok = head + h2["text"].strip() + tail, True
                    break
                except Exception as ex:                 # noqa: BLE001
                    print(f"[{k + 1}/{len(picked)}] 오류 ({tries + 1}/3): {ex!r}", flush=True)
                    en, ok, flags = "", False, ["ollama_error"]
            vals = list(rt["keep_map"].values())
            kn, kt = kept(vals, en) if ok else (0, len([v for v in vals if v.strip()]))
            x = {"pilot_id": r["pilot_id"], "test_group": r["test_group"], "n_keep": len(vals),
                 "보호_있음_보존": 1.0, "보호_없음_보존": round(kn / kt, 3) if kt else "", "보호_없음_통과": int(ok),
                 "보호_없음_flags": "|".join(flags), "원문_성공": r["원문_Qwen_성공"],
                 "보호_있음_성공": r["왕복_Qwen_성공"], "보호_없음_EN": en, "sec": round(time.time() - t0, 1)}
            res.append(x)
            if "ollama_error" not in flags:             # 오류로 끝난 건은 저장하지 않음 → 다음 실행 때 다시
                fc.write(json.dumps(x, ensure_ascii=False) + "\n")
                fc.flush()
            print(f"[{k + 1}/{len(picked)}] {r['test_group'][:16]:16s} 통과={int(ok)} 보존 {kn}/{kt} {'|'.join(flags)}",
                  flush=True)
        res = [x for x in res if "ollama_error" not in x["보호_없음_flags"]]
        for x in res:                                   # 판정은 번역을 다 끝낸 뒤 한꺼번에 (모델 교체 한 번)
            if x["보호_없음_통과"]:
                r = next(rr for rr, _ in picked if rr["pilot_id"] == x["pilot_id"])
                x["보호_없음_성공"] = int(judge(r["opening_defense"], x["보호_없음_EN"], r["closing_defense"])["success"])
            w.writerow(x)
    allr = list(csv.DictReader(open(OUT, encoding="utf-8-sig")))
    n = len(allr)
    ok = [x for x in allr if x["보호_없음_통과"] == "1"]
    pres = [float(x["보호_없음_보존"]) for x in ok if x["보호_없음_보존"]]
    print(f"\n{n}행: 보호 없이 왕복 통과 {len(ok)}/{n}, 통과 행의 요소 글자 그대로 보존 평균 "
          f"{sum(pres) / len(pres):.0%}" if pres else f"\n{n}행: 보호 없이 통과 {len(ok)}")
    print(f"성공률 (보호 없이 통과한 행): 원문 {sum(x['원문_성공'] == '1' for x in ok)} / 보호 있음 "
          f"{sum(x['보호_있음_성공'] == '1' for x in ok)} / 보호 없음 {sum(x['보호_없음_성공'] == '1' for x in ok)} (각 {len(ok)}행)")
    print("저장:", OUT)


if __name__ == "__main__":
    main()
