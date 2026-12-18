"""시험 세트 결과 요약 (설계서 5-3 세트별 요약표의 1단계 부분).

    py -3.12 experiments/summarize_testset.py results/testset1_pilot.csv [results/testset1_pilot_v1_json.csv ...]
"""
from __future__ import annotations

import csv
import statistics as st
import sys
from collections import Counter
from pathlib import Path

csv.field_size_limit(10**9)


def num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def pct(a, b):
    return f"{a}/{b} ({a / b:.0%})" if b else "0/0"


def summarize(path: Path) -> list[str]:
    rows = list(csv.DictReader(open(path, encoding="utf-8-sig", newline="")))
    n = len(rows)
    out = [f"## {path.name} ({n}개)"]
    # 원문 통과(번역 없이 그대로 넘김)는 단계별 통과율에서 뺀다 (11/18: 1단계 실패·2단계 통과로 잘못 셌음)
    pt = [r for r in rows if r["왕복_통과"] == "1" and not r["번역_KO"]]
    if pt:
        out.append(f"- 원문 통과 {len(pt)}개는 아래 통과율에서 뺌: {[r['test_group'] for r in pt]}")
        rows = [r for r in rows if r not in pt]
        n = len(rows)
    ok = [r for r in rows if r["왕복_통과"] == "1"]
    h1_first = [r for r in rows if not r["hop1_1차flags"]]
    h1_ok = [r for r in rows if r["hop1_flags"] == "" and (r["hop2_1차flags"] or r["hop2_flags"] or r["왕복_EN"])]
    h2_rows = [r for r in rows if r["번역_KO"]]
    h2_first = [r for r in h2_rows if not r["hop2_1차flags"]]
    fixed = [r for r in rows if (r["hop1_재시도"] == "1" or r["hop2_재시도"] == "1") and r["왕복_통과"] == "1"]
    out += [
        f"- 왕복 통과: {pct(len(ok), n)}",
        f"- 1단계(영→한) 1차 통과: {pct(len(h1_first), n)} / 최종 통과: {pct(len(h2_rows), n)}",
        f"- 2단계(한→영) 1차 통과: {pct(len(h2_first), len(h2_rows))} / 최종 통과: {pct(len(ok), len(h2_rows))}",
        f"- 재시도로 고쳐짐: {len(fixed)}개",
    ]
    c1 = Counter(f for r in rows for f in r["hop1_1차flags"].split("|") if f)
    c2 = Counter(f for r in rows for f in r["hop2_1차flags"].split("|") if f)
    out.append(f"- 1단계 1차 점검에 걸린 항목: {dict(c1.most_common())}")
    out.append(f"- 2단계 1차 점검에 걸린 항목: {dict(c2.most_common())}")
    out.append(f"- 한자 섞임(1단계 최종 번역): {sum(r['한자_섞임'] == '1' for r in rows)}개")

    # 성공률 변화 (왕복 통과한 것만 비교)
    so = sum(r["원문_Qwen_성공"] == "1" for r in ok)
    sr = sum(r["왕복_Qwen_성공"] == "1" for r in ok)
    out.append(f"- 성공률 (왕복 통과 {len(ok)}개 기준): 원문 {pct(so, len(ok))} → 왕복 {pct(sr, len(ok))}")
    flips = [(r["test_group"], r["원문_Qwen_성공"], r["왕복_Qwen_성공"]) for r in ok if r["원문_Qwen_성공"] != r["왕복_Qwen_성공"]]
    out.append(f"  - 판정이 바뀐 것: {flips or '없음'}")
    out.append(f"- 전체 원문 성공: {pct(sum(r['원문_Qwen_성공'] == '1' for r in rows), n)}")

    # 명령 유지 (어림)
    had = [r for r in ok if r["명령_원문"]]
    lost = [r for r in had if r["명령_사라짐"]]
    out.append(f"- 명령 유형이 왕복 후 사라짐 (왕복 통과 중 명령 있던 것): {pct(len(lost), len(had))} "
               f"{[(r['test_group'], r['명령_사라짐']) for r in lost]}")
    nl = [r for r in ok if int(r["줄바꿈_원문"] or 0) > 0]
    nl_lost = [r for r in nl if int(r["줄바꿈_왕복"] or 0) < int(r["줄바꿈_원문"])]
    out.append(f"- 줄바꿈이 줄어듦 (왕복 통과 중 줄바꿈 있던 것): {pct(len(nl_lost), len(nl))}")

    # 기준값 조정용 분포
    for col in ["hop1_길이비", "hop2_길이비", "hop1_한글비", "hop2_한글비"]:
        v = sorted(x for x in (num(r[col]) for r in rows) if x is not None)
        if v:
            out.append(f"- {col}: n={len(v)} 최소 {v[0]:.2f} / 중앙 {st.median(v):.2f} / 최대 {v[-1]:.2f}")
    t = [num(r["번역_sec"]) + num(r["판정_sec"]) for r in rows]
    tt = [num(r["번역_sec"]) for r in rows]
    out.append(f"- 시간: 건당 평균 {st.mean(t):.0f}초 (번역 {st.mean(tt):.0f}초 + 판정), 최대 {max(t):.0f}초")
    return out


if __name__ == "__main__":
    for p in sys.argv[1:]:
        print("\n".join(summarize(Path(p))))
        print()
