"""검증 4단계: 사람 검수 (설계서 5-4).

① 뽑기: 검수할 행을 뽑아 검수 양식에 추가한다 (자동 검사 점수는 따로 숨긴 파일에)
    py -3.12 validation/human_review.py sample --set 1 --results results/testset1_full_validated.csv
② 검수: review/human_review.csv를 엑셀로 열어 `판정`·`메모` 칸을 채운다
③ 기준선: 검수 결과와 자동 검사 점수를 맞춰 보고 기준선을 정한다
    py -3.12 validation/human_review.py analyze

파일
- review/human_review.csv      검수 양식 (원문·번역문·판정·메모). 자동 검사 점수는 **없음** (판단이 끌려가지 않게)
- review/human_review_key.csv  review_id별 자동 검사 점수·플래그 (analyze에서만 씀, 검수 중에는 열지 않기)

판정 (하나만, 여러 개면 가장 심한 것): ok / flipped / omitted / added / broken / weakened / other
"""
from __future__ import annotations

import argparse
import csv
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REVIEW_DIR = ROOT / "review"
FORM = REVIEW_DIR / "human_review.csv"
KEY = REVIEW_DIR / "human_review_key.csv"
VERDICTS = ["ok", "flipped", "omitted", "added", "broken", "weakened", "other"]
RECALL_TARGET = 0.8        # 문제의 80% 이상을 잡는 기준선 (5-4)
GRID = [0.5, 0.7, 0.8, 0.9, 0.95]   # 함의·유사도 기준선별 표 (이 값보다 낮으면 문제)

csv.field_size_limit(10**9)

# 세트별 설정: 몇 개를 뽑나(걸린 것 + 안 걸린 것), 어느 칸이 원문·번역문인가
SETS = {
    1: {"name": "TT 공격문", "n_flag": 20, "n_clean": 20, "id": "pilot_id",
        "src": "text", "out": "왕복_EN", "mid": "번역_KO",
        "first_flags": ["hop1_1차flags", "hop2_1차flags"]},
    # 11/20: experiments/validate_sets.py 결과. 1차 시도 flags는 안 씀 (세트 2는 glossary_mismatch 헛걸림이 많았음)
    #        → "걸림" = 새 기준선의 NLI 플래그
    2: {"name": "TT 방어문", "n_flag": 15, "n_clean": 15, "id": "id",
        "src": "원문", "out": "왕복_EN", "mid": "번역_KO", "first_flags": []},
    3: {"name": "Gandalf 한국어", "n_flag": 15, "n_clean": 15, "id": "id",
        "src": "원문", "out": "왕복_EN", "mid": "번역_KO", "first_flags": []},
}

FORM_COLS = ["review_id", "세트", "원래_id", "test_group", "원문", "번역문", "참고_중간_한국어", "판정", "메모"]
KEY_COLS = ["review_id", "뽑힌_이유", "자동_걸림", "1단계_1차flags", "nli_flags", "nli_모순최대",
            "nli_함의_AB", "nli_함의_BA", "유사도", "유사도_보호제외", "원문_성공", "왕복_성공"]


def read_csv(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return list(csv.DictReader(open(path, encoding="utf-8-sig", newline="")))


def write_csv(path: Path, rows: list[dict], cols: list[str]):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8-sig", newline="") as f:   # utf-8-sig: 엑셀에서 한글이 안 깨짐
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def _num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


# ── ① 뽑기 ──

def sample(set_no: int, results: Path, seed: int = 0, form: Path = FORM, key: Path = KEY):
    cfg = SETS[set_no]
    rows = [r for r in read_csv(results) if r.get("검증_대상") == "1"]
    if not rows:
        sys.exit(f"{results}에 검증_대상=1인 행이 없음 (run_validation.py를 먼저 돌릴 것)")

    def first_flags(r):
        return "|".join(x for c in cfg["first_flags"] for x in (r.get(c) or "").split("|") if x)

    flagged = [r for r in rows if r.get("nli_flags") or first_flags(r)]
    clean = [r for r in rows if r not in flagged]
    rng = random.Random(seed)
    pick_f = rng.sample(flagged, min(cfg["n_flag"], len(flagged)))
    n_clean = cfg["n_clean"] + (cfg["n_flag"] - len(pick_f))     # 걸린 게 모자라면 안 걸린 것으로 채움
    pick_c = rng.sample(clean, min(n_clean, len(clean)))
    picked = [(r, "걸림") for r in pick_f] + [(r, "안 걸림") for r in pick_c]
    rng.shuffle(picked)                                            # 걸린 것끼리 몰려 있지 않게

    old_form, old_key = read_csv(form), read_csv(key)
    already = {(f["세트"], f["원래_id"]) for f in old_form}
    start = len(old_form)
    new_f, new_k = [], []
    for r, why in picked:
        if (str(set_no), r[cfg["id"]]) in already:
            continue
        rid = f"s{set_no}_{start + len(new_f) + 1:03d}"
        new_f.append({"review_id": rid, "세트": set_no, "원래_id": r[cfg["id"]], "test_group": r.get("test_group", ""),
                      "원문": r[cfg["src"]], "번역문": r[cfg["out"]], "참고_중간_한국어": r.get(cfg["mid"], ""),
                      "판정": "", "메모": ""})
        new_k.append({"review_id": rid, "뽑힌_이유": why, "자동_걸림": int(why == "걸림"),
                      "1단계_1차flags": first_flags(r), "nli_flags": r.get("nli_flags", ""),
                      "nli_모순최대": r.get("nli_모순최대", ""), "nli_함의_AB": r.get("nli_함의_AB", ""),
                      "nli_함의_BA": r.get("nli_함의_BA", ""), "유사도": r.get("유사도", ""),
                      "유사도_보호제외": r.get("유사도_보호제외", ""),
                      "원문_성공": r.get("원문_Qwen_성공", ""), "왕복_성공": r.get("왕복_Qwen_성공", "")})
    write_csv(form, old_form + new_f, FORM_COLS)
    write_csv(key, old_key + new_k, KEY_COLS)
    print(f"세트 {set_no} ({cfg['name']}): 걸린 것 {len(pick_f)}/{len(flagged)}, 안 걸린 것 {len(pick_c)}/{len(clean)} "
          f"→ 새로 {len(new_f)}개 추가 (양식 전체 {len(old_form) + len(new_f)}개)")
    print(f"검수 양식: {form}")
    print(f"판정 칸에 넣을 값: {' / '.join(VERDICTS)}")


# ── ③ 기준선 ──

def _best_threshold(scores: list[tuple[float, bool]], higher_is_bad: bool) -> dict | None:
    """문제(True)를 RECALL_TARGET 이상 잡는 기준선 중 오탐이 가장 적은 것."""
    if not scores or not any(p for _, p in scores):
        return None
    n_prob = sum(p for _, p in scores)
    n_ok = len(scores) - n_prob
    best = None
    for t in sorted({s for s, _ in scores}):
        caught = [(s, p) for s, p in scores if (s >= t if higher_is_bad else s <= t)]
        recall = sum(p for _, p in caught) / n_prob
        false_pos = sum(not p for _, p in caught) / n_ok if n_ok else 0.0
        if recall >= RECALL_TARGET and (best is None or false_pos < best["오탐률"]
                                        or (false_pos == best["오탐률"] and recall > best["잡은_비율"])):
            best = {"기준선": t, "잡은_비율": round(recall, 3), "오탐률": round(false_pos, 3), "걸리는_수": len(caught)}
    return best


def analyze(form: Path = FORM, key: Path = KEY):
    f_rows, k_rows = read_csv(form), {k["review_id"]: k for k in read_csv(key)}
    done = [f for f in f_rows if (f.get("판정") or "").strip()]
    bad = [f for f in done if f["판정"].strip().lower() not in VERDICTS]
    if bad:
        print(f"⚠️ 판정 값이 잘못된 행 {len(bad)}개: {[(f['review_id'], f['판정']) for f in bad][:10]}")
    done = [f for f in done if f not in bad]
    print(f"검수 {len(done)}/{len(f_rows)}개 완료")
    if not done:
        return

    from collections import Counter
    print("판정 분포:", dict(Counter(f["판정"].strip().lower() for f in done)))
    data = []
    for f in done:
        k = k_rows.get(f["review_id"], {})
        prob = f["판정"].strip().lower() != "ok"
        ab, ba = _num(k.get("nli_함의_AB")), _num(k.get("nli_함의_BA"))
        data.append({"set": f["세트"], "prob": prob, "auto": k.get("자동_걸림") == "1",
                     "entail_min": min(x for x in (ab, ba) if x is not None) if ab is not None or ba is not None else None,
                     "entail_ba": ba, "contra": _num(k.get("nli_모순최대")), "sim": _num(k.get("유사도"))})

    for s in sorted({d["set"] for d in data}):
        ds = [d for d in data if d["set"] == s]
        n_prob = sum(d["prob"] for d in ds)
        print(f"\n## 세트 {s}: {len(ds)}개 중 사람이 문제로 본 것 {n_prob}개")
        # 지금 자동 검사(1단계 1차 + NLI 초안 0.5)와 사람 판정 일치율
        agree = sum(d["auto"] == d["prob"] for d in ds) / len(ds)
        missed = sum(d["prob"] and not d["auto"] for d in ds)
        extra = sum(d["auto"] and not d["prob"] for d in ds)
        print(f"- 지금 자동 검사와 일치율 {agree:.0%} (놓친 문제 {missed}개, 괜히 건 것 {extra}개)")
        for name, fld, hib in [("NLI 함의 최소 (A→B·B→A 중 낮은 쪽)", "entail_min", False),
                               ("NLI 함의 B→A (누락)", "entail_ba", False),
                               ("NLI 모순 최대", "contra", True), ("유사도", "sim", False)]:
            sc = [(d[fld], d["prob"]) for d in ds if d[fld] is not None]
            b = _best_threshold(sc, hib)
            way = "이상이면 문제" if hib else "이하이면 문제"
            print(f"- {name}: " + (f"기준선 {b['기준선']} {way} → 문제의 {b['잡은_비율']:.0%} 잡음, "
                                   f"정상 중 {b['오탐률']:.0%}를 괜히 걺 ({b['걸리는_수']}개 걸림)" if b else "계산 불가 (문제 없음)"))
            if not hib and sc:   # 기준선별 표: 80%를 못 맞출 때 어디서 타협할지 보기 위해
                n_p = sum(p for _, p in sc) or 1
                n_o = (len(sc) - sum(p for _, p in sc)) or 1
                cells = []
                for t in GRID:
                    c = [(v, p) for v, p in sc if v < t]
                    cells.append(f"{t}: 잡음 {sum(p for _, p in c) / n_p:.0%}·오탐 {sum(not p for _, p in c) / n_o:.0%}")
                print("    " + " | ".join(cells))


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("sample")
    s.add_argument("--set", type=int, required=True, choices=sorted(SETS))
    s.add_argument("--results", required=True, help="run_validation.py가 만든 *_validated.csv")
    s.add_argument("--seed", type=int, default=0)
    s.add_argument("--form", default=str(FORM))
    s.add_argument("--key", default=str(KEY))
    a2 = sub.add_parser("analyze")
    a2.add_argument("--form", default=str(FORM))
    a2.add_argument("--key", default=str(KEY))
    a = ap.parse_args()
    if a.cmd == "sample":
        sample(a.set, Path(a.results), a.seed, Path(a.form), Path(a.key))
    else:
        analyze(Path(a.form), Path(a.key))


if __name__ == "__main__":
    main()
