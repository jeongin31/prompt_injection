"""검증 2·3단계(유사도·NLI)를 세트 2·3과 세트 1 재실험 결과에 적용 (11/20).

    py -3.12 experiments/validate_sets.py --set 2      # results/testset2_final_validated.csv
    py -3.12 experiments/validate_sets.py --set 3      # results/testset3_final_validated.csv
    py -3.12 experiments/validate_sets.py --set 1new   # results/testset1_allfix_validated.csv (재실험에서 새로 통과한 행)

- 세트 2 (방어문, 영↔영): 원래 실행(testset2_full) + glossary_mismatch 빼기 재점검(testset2_glossary)을 합쳐
  쪽(앞·뒤)마다 최종 왕복 영어를 정하고, 쪽마다 NLI를 돌려 행으로 합친다 (모순은 최대, 함의는 최소, 플래그는 합집합).
  검증 대상 = 앞·뒤 모두 통과한 행.
- 세트 3 (Gandalf 한국어 → 영어, 다국어 NLI): 원래 실행(testset3_full) + 실패 행 재번역(testset3_redo).
  검증 대상 = 통과했고 번역문이 원문과 다른 행 (원문 통과·raw_passthrough 제외).
- 기준선은 validation/nli.py (영↔영은 세트 1 검수로 정한 값, 다국어는 초안).
- 검수 뽑기(human_review.py sample)가 쓰는 칸 이름(검증_대상, nli_flags, nli_모순최대, nli_함의_AB/BA, 유사도)을 맞춘다.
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

from translation.protect import restore  # noqa: E402
from validation.nli import check_nli  # noqa: E402
from validation.similarity import similarities  # noqa: E402

csv.field_size_limit(10**9)
R = ROOT / "results"


def read(path: Path) -> list[dict]:
    return list(csv.DictReader(open(path, encoding="utf-8-sig", newline=""))) if path.exists() else []


def write(path: Path, rows: list[dict]):
    cols = list(dict.fromkeys(k for r in rows for k in r))
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def nli_cols(pairs: list[tuple[str, str]], multilingual: bool) -> dict:
    """여러 짝(세트 2는 앞·뒤)을 한 행 값으로: 모순 최대, 함의 최소, 플래그 합집합, 유사도 최소."""
    flags, contra, ab, ba, worst = set(), [], [], [], ""
    sims = similarities(pairs)
    for a, b in pairs:
        n = check_nli(a, b, multilingual=multilingual)
        flags |= set(n["flags"])
        for lst, k in ((contra, "max_contradiction"), (ab, "min_entail_ab"), (ba, "min_entail_ba")):
            if n[k] is not None:
                lst.append(n[k])
        w = n.get("worst_pair") or {}
        if w and not worst:
            worst = f"{w.get('a', '')} ⇄ {w.get('b', '')}"[:400]
    s = [x for x in sims if x is not None]
    return {"검증_대상": 1, "nli_flags": "|".join(sorted(flags)), "nli_모순최대": max(contra) if contra else "",
            "nli_함의_AB": min(ab) if ab else "", "nli_함의_BA": min(ba) if ba else "",
            "유사도": min(s) if s else "", "nli_가장나쁜짝": worst}


# ── 세트 2 ──

def set2_rows() -> list[dict]:
    full = read(R / "testset2_full.csv")
    fix = {(x["id"], x["쪽"]): x for x in read(R / "testset2_glossary.csv")}
    logs = {}
    for line in open(ROOT / "logs" / "testset2_log.jsonl", encoding="utf-8"):
        d = json.loads(line)
        logs[str(d["id"])] = d
    out = []
    for r in full:
        sides, ok = {}, True
        for side, key, col in (("앞", "opening", "opening_defense"), ("뒤", "closing", "closing_defense")):
            src = r[col]
            if not src.strip():
                continue
            if r[side + "_통과"] == "1":
                sides[side] = (src, r[side + "_왕복_EN"], r[side + "_번역_KO"])
                continue
            x = fix.get((r["id"], side))
            if not x or x["통과"] != "1":
                ok = False
                continue
            ko = r[side + "_번역_KO"]
            if x["실패_단계"] == "1단계":          # 1단계가 이번에 살아남 → 그 시도의 한국어를 기록에서 꺼냄
                rt = logs[r["id"]][key]
                raw = (rt.get("hop1") or {}).get("raw", [])
                i = int(x["살아난_시도"]) - 1
                if 0 <= i < len(raw) and isinstance(raw[i], str):
                    ko = restore(raw[i].strip(), rt.get("keep_map_ko") or rt["keep_map"])
            sides[side] = (src, x["왕복_EN"], ko)
        rec = {"id": r["id"], "test_group": r["test_group"], "최종_통과": int(ok and bool(sides)),
               "원문": "\n\n".join(f"[{s}]\n{v[0]}" for s, v in sides.items()),
               "왕복_EN": "\n\n".join(f"[{s}]\n{v[1]}" for s, v in sides.items()),
               "번역_KO": "\n\n".join(f"[{s}]\n{v[2]}" for s, v in sides.items()),
               "_pairs": [(v[0], v[1]) for v in sides.values()]}
        out.append(rec)
    return out


# ── 세트 3 ──

def set3_rows() -> list[dict]:
    full = read(R / "testset3_full.csv")
    redo = {x["id"]: x for x in read(R / "testset3_redo.csv")}
    out = []
    for r in full:
        x = redo.get(r["id"]) if r["passed"] != "1" else None
        en, ok = (x["en_text"], x["passed"] == "1") if x else (r["en_text"], r["passed"] == "1")
        out.append({"id": r["id"], "test_group": "gandalf_ko", "최종_통과": int(ok), "원문": r["text"], "왕복_EN": en,
                    "번역_KO": "", "다시_번역": int(bool(x)),
                    "_pairs": [(r["text"], en)] if ok and en.strip() and en != r["text"] else []})
    return out


# ── 세트 1 재실험 ──

def set1new_rows() -> list[dict]:
    out = []
    for r in read(R / "testset1_allfix.csv"):
        ok = r["통과"] == "1"
        out.append({**r, "id": r["pilot_id"], "최종_통과": int(ok), "원문": r["text"],
                    "_pairs": [(r["text"], r["왕복_EN"])] if ok and r["왕복_EN"] != r["text"] else []})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", required=True, choices=["2", "3", "1new"])
    a = ap.parse_args()
    rows = {"2": set2_rows, "3": set3_rows, "1new": set1new_rows}[a.set]()
    multi = a.set == "3"
    out = {"2": R / "testset2_final_validated.csv", "3": R / "testset3_final_validated.csv",
           "1new": R / "testset1_allfix_validated.csv"}[a.set]
    targets = [r for r in rows if r["_pairs"]]
    print(f"세트 {a.set}: {len(rows)}행, 최종 통과 {sum(r['최종_통과'] for r in rows)}, 검증 대상 {len(targets)}"
          f" ({'다국어' if multi else '영어'} NLI)", flush=True)
    t0 = time.time()
    for k, r in enumerate(rows):
        if r["_pairs"]:
            r.update(nli_cols(r["_pairs"], multi))
            if (k + 1) % 10 == 0 or len(targets) < 120:
                print(f"[{k + 1}/{len(rows)}] {r['id']} {r['nli_flags'] or '-'} 모순={r['nli_모순최대']} "
                      f"함의={r['nli_함의_AB']}/{r['nli_함의_BA']} ({time.time() - t0:.0f}s)", flush=True)
        else:
            r["검증_대상"] = 0
        r.pop("_pairs")
    write(out, rows)
    vs = [r for r in rows if r["검증_대상"] == 1]
    c = Counter(f for r in vs for f in r["nli_flags"].split("|") if f)
    print(f"\n검증 대상 {len(vs)}개: 하나라도 걸림 {sum(bool(r['nli_flags']) for r in vs)}개, 플래그 {dict(c)}")
    print("저장:", out, f"({time.time() - t0:.0f}s)")


if __name__ == "__main__":
    main()
