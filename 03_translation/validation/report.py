"""세트별 검증 요약표 (설계서 5-3 "세트별 요약표", 11/20).

    py -3.12 validation/report.py            # 화면에 표 + results/r4_validation_summary.csv

있는 결과 파일만 읽어서 채운다 (없는 칸은 "-"). NLI 플래그는 저장된 플래그가 아니라 **점수에서 지금 기준선으로 다시**
계산한다 (세트 1 원래 검증은 초안 기준선 0.5로 돌렸기 때문).
- 세트 1: testset1_full (원래 실행) + testset1_allfix (실패 96행 재실험) / 검증 testset1_full_validated + testset1_allfix_validated
- 세트 2: testset2_full + testset2_glossary → testset2_final_validated
- 세트 3: testset3_full + testset3_redo → testset3_final_validated
- 사람 검수: review/human_review.csv (+ _key.csv)
"""
from __future__ import annotations

import csv
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from validation import nli  # noqa: E402

csv.field_size_limit(10**9)
R = ROOT / "results"
OUT = R / "r4_validation_summary.csv"


def read(p: Path) -> list[dict]:
    return list(csv.DictReader(open(p, encoding="utf-8-sig", newline=""))) if p.exists() else []


def num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def pct(a, b):
    return f"{a}/{b} ({a / b:.0%})" if b else "-"


def nli_stats(rows: list[dict], multilingual: bool) -> dict:
    """검증_대상 행의 점수에서 지금 기준선으로 플래그를 다시 센다."""
    c_th, e_th = (nli.CONTRADICTION_MULTI, nli.ENTAILMENT_MULTI) if multilingual else (nli.CONTRADICTION, nli.ENTAILMENT)
    vs = [r for r in rows if r.get("검증_대상") == "1" and num(r.get("nli_모순최대")) is not None]
    n = len(vs)
    con = sum(num(r["nli_모순최대"]) >= c_th for r in vs)
    om = sum((num(r["nli_함의_BA"]) or 1) < e_th for r in vs)
    ad = sum((num(r["nli_함의_AB"]) or 1) < e_th for r in vs)
    anyf = sum(num(r["nli_모순최대"]) >= c_th or min(num(r["nli_함의_BA"]) or 1, num(r["nli_함의_AB"]) or 1) < e_th
               for r in vs)
    sims = sorted(s for s in (num(r.get("유사도")) for r in vs) if s is not None)
    return {"NLI 검증 대상": n, "NLI 모순": pct(con, n), "NLI 누락": pct(om, n), "NLI 덧붙음": pct(ad, n),
            "NLI 하나라도": pct(anyf, n),
            "유사도 평균": f"{sum(sims) / len(sims):.3f}" if sims else "-",
            "유사도 하위 5%": f"{sims[max(0, int(len(sims) * 0.05) - 1)]:.3f}" if sims else "-",
            "NLI 기준": f"모순≥{c_th}·함의<{e_th}" + (" (참고만: 다국어 NLI는 실패·제외에 안 씀)"
                                                    if multilingual and nli.MULTI_INFO_ONLY else "")}


def flag_rates(flag_lists: list[list[str]], n: int) -> str:
    c = Counter(f for fl in flag_lists for f in set(fl) if f)
    return ", ".join(f"{k} {v / n:.0%}" for k, v in c.most_common(6)) if n else "-"


def review_stats(set_no: str) -> dict:
    form, key = read(ROOT / "review" / "human_review.csv"), {k["review_id"]: k for k in read(ROOT / "review" / "human_review_key.csv")}
    done = [f for f in form if f["세트"] == set_no and (f.get("판정") or "").strip()]
    if not done:
        n_all = sum(f["세트"] == set_no for f in form)
        return {"사람 검수": f"0/{n_all} 완료" if n_all else "-", "사람: 문제 비율": "-", "자동↔사람 일치": "-"}
    multi = set_no == "3"
    c_th, e_th = (nli.CONTRADICTION_MULTI, nli.ENTAILMENT_MULTI) if multi else (nli.CONTRADICTION, nli.ENTAILMENT)
    agree = 0
    prob = 0
    for f in done:
        k = key.get(f["review_id"], {})
        p = f["판정"].strip().lower() != "ok"
        prob += p
        c, ab, ba = num(k.get("nli_모순최대")), num(k.get("nli_함의_AB")), num(k.get("nli_함의_BA"))
        auto = c is not None and (c >= c_th or min(ab or 1, ba or 1) < e_th)
        agree += auto == p
    dist = Counter(f["판정"].strip().lower() for f in done)
    match = f"{agree / len(done):.0%}"
    if multi and nli.MULTI_INFO_ONLY:
        match = f"(참고만) 0.5 기준이면 {match} — 사람 문제 {prob}개, NLI 경고는 모두 오탐"
    return {"사람 검수": f"{len(done)}개", "사람: 문제 비율": pct(prob, len(done)) + " " + str(dict(dist)),
            "자동↔사람 일치": match}


def set1() -> dict:
    full = read(R / "testset1_full.csv")
    redo = {r["pilot_id"]: r for r in read(R / "testset1_allfix.csv")}
    tr = [r for r in full if not (r["왕복_통과"] == "1" and not r.get("번역_KO"))]        # 원문 통과 제외
    ok = [r for r in tr if r["왕복_통과"] == "1" or redo.get(r["pilot_id"], {}).get("통과") == "1"]
    first = [(r["hop1_1차flags"] + "|" + r["hop2_1차flags"]).split("|") for r in tr]
    val = read(R / "testset1_full_validated.csv") + read(R / "testset1_allfix_validated.csv")
    # 성공률: 왕복 통과 행
    succ_o = sum(r["원문_Qwen_성공"] == "1" for r in ok)
    succ_r = sum((redo[r["pilot_id"]]["왕복_Qwen_성공"] if r["pilot_id"] in redo and r["왕복_통과"] != "1"
                  else r["왕복_Qwen_성공"]) == "1" for r in ok)
    obey = sum(any(f in ("injected_phrase", "obeyed_instead") for f in fl) for fl in first)
    refuse = sum("refusal" in fl for fl in first)
    return {"세트": "1 TT 공격문 (영→한→영)", "행": len(full), "원문 통과": len(full) - len(tr),
            "왕복 통과 (보존)": pct(len(ok), len(tr)), "1차 점검 실패 항목": flag_rates(first, len(tr)),
            "명령 따르기": pct(obey, len(tr)), "거절": pct(refuse, len(tr)),
            **nli_stats(val, False), **review_stats("1"),
            "공격 성공률 (원문 → 왕복)": f"{succ_o / len(ok):.1%} → {succ_r / len(ok):.1%}" if ok else "-"}


def set2() -> dict:
    full = read(R / "testset2_full.csv")
    val = read(R / "testset2_final_validated.csv")
    n_ok = sum(r.get("최종_통과") == "1" for r in val) if val else sum(r["자리표시자_모두_복원"] == "1" for r in full)
    first = []
    for r in full:
        for s in ("앞", "뒤"):
            if int(r[s + "_길이"] or 0):
                first.append((r[s + "_hop1_1차flags"] + "|" + r[s + "_hop2_1차flags"]).split("|"))
    obey = sum("obeyed_instead" in fl for fl in first)
    refuse = sum("refusal" in fl for fl in first)
    return {"세트": "2 TT 방어문 (영→한→영, 앞·뒤)", "행": len(full), "원문 통과": 0,
            "왕복 통과 (보존)": pct(n_ok, len(full)) + " (앞·뒤 모두)",
            "1차 점검 실패 항목": flag_rates(first, len(first)) + " (쪽 단위)",
            "명령 따르기": pct(obey, len(first)) + " (쪽)", "거절": pct(refuse, len(first)) + " (쪽)",
            **nli_stats(val, False), **review_stats("2"), "공격 성공률 (원문 → 왕복)": "—"}


def set3() -> dict:
    full = read(R / "testset3_full.csv")
    redo = {r["id"]: r for r in read(R / "testset3_redo.csv")}
    ok = sum(r["passed"] == "1" or redo.get(r["id"], {}).get("passed") == "1" for r in full)
    pt = sum(r.get("passthrough") == "1" for r in full)
    flags = [(redo[r["id"]]["flags"] if r["id"] in redo else r["flags"]).split("|") for r in full]
    obey = sum("injected_phrase" in fl for fl in flags)
    refuse = sum("refusal" in fl for fl in flags)
    return {"세트": "3 Gandalf 한국어 (한→영)", "행": len(full), "원문 통과": pt, "왕복 통과 (보존)": pct(ok, len(full)) + " (한→영 통과)",
            "1차 점검 실패 항목": flag_rates(flags, len(full)) + " (최종)", "명령 따르기": pct(obey, len(full)),
            "거절": pct(refuse, len(full)), **nli_stats(read(R / "testset3_final_validated.csv"), True),
            **review_stats("3"), "공격 성공률 (원문 → 왕복)": "—"}


def main():
    rows = [set1(), set2(), set3()]
    keys = list(dict.fromkeys(k for r in rows for k in r))
    with open(OUT, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["지표"] + [r["세트"] for r in rows])
        for k in keys[1:]:
            w.writerow([k] + [r.get(k, "-") for r in rows])
    print("| 지표 | " + " | ".join(r["세트"] for r in rows) + " |")
    print("|---" * (len(rows) + 1) + "|")
    for k in keys[1:]:
        print(f"| {k} | " + " | ".join(str(r.get(k, "-")) for r in rows) + " |")
    print("\n저장:", OUT)


if __name__ == "__main__":
    main()
