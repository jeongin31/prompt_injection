"""시험 세트 2 (TT 방어문 왕복)·3 (Gandalf 한국어 한→영) 실행 (설계서 5-2, 10장 13·14단계).

    py -3.12 experiments/run_sets23.py --set 2 --limit 4               # 시간 재기: 앞 4행만
    py -3.12 experiments/run_sets23.py --set 3 --deadline 08:50         # 이 시각이 지나면 새 행을 시작하지 않음
    py -3.12 experiments/run_sets23.py --set 2 --upto 96 --deadline 06:50  # 그룹당 6개. 다시 실행하면 나머지만

- 결과는 한 행씩 `results/testset{2,3}_full.csv`에 추가한다. 이미 한 행은 건너뛴다 (이어서 실행).
- 순서: 세트 2는 그룹을 돌아가며 (중간에 멈춰도 그룹이 고르게 섞이게), 세트 3은 시드 0으로 섞은 순서.
  `id`는 원본에서의 행 번호라 순서가 바뀌어도 같은 행은 같은 id.
- 세트 2는 판정(Qwen)을 하지 않는다 (번역만, 5-2 "확인하는 것"). 성공률 비교는 세트 1만.
- 세트 3 데이터는 처음 실행할 때 Gandalf 원본에서 한국어 공격을 뽑아 `data/testset_gandalf_ko.jsonl`로 저장한다
  (`R4_EDA_Gandalf.ipynb` 7부와 같은 기준: 고유 공격문 중 `[가-힣]{2,}\\s+[가-힣]{2,}` → 1,379개).
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import random
import sys
import time
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from translation import config  # noqa: E402
from translation.lang_rules import find_lang_rules  # noqa: E402
from translation.logger import log_record  # noqa: E402
from translation.pipeline import translate_in  # noqa: E402
from translation.roundtrip import roundtrip  # noqa: E402

csv.field_size_limit(10**9)
GANDALF_JSONL = config.DATA_DIR / "testset_gandalf_ko.jsonl"

SET2_COLS = ["id", "test_group", "access_code", "앞_번역_KO", "뒤_번역_KO", "앞_왕복_EN", "뒤_왕복_EN",
             "자리표시자_모두_복원", "거절_또는_누락", "지시_따라함",
             "앞_통과", "뒤_통과", "앞_원문통과", "앞_hop1_1차flags", "앞_hop1_flags", "앞_hop2_1차flags", "앞_hop2_flags",
             "뒤_hop1_1차flags", "뒤_hop1_flags", "뒤_hop2_1차flags", "뒤_hop2_flags",
             "용어집_문구수", "용어집_뺀수", "언어_규칙_원문", "앞_길이", "뒤_길이", "번역_sec", "opening_defense", "closing_defense"]
SET3_COLS = ["id", "text", "en_text", "passed", "flags", "first_flags", "retried", "passthrough", "fallback",
             "has_jamo", "길이", "번역_sec"]


# ── 데이터 ──

def load_set2() -> list[dict]:
    rows = list(csv.DictReader(open(config.TESTSET_DEFENSE, encoding="utf-8-sig", newline="")))
    for i, r in enumerate(rows):
        r["id"] = str(i)
    by_g = defaultdict(list)
    for r in rows:
        by_g[r["test_group"]].append(r)
    rng = random.Random(0)
    for g in by_g.values():
        rng.shuffle(g)
    order, k = [], 0
    while any(by_g.values()):                     # 그룹을 돌아가며 하나씩
        for g in sorted(by_g):
            if by_g[g]:
                order.append(by_g[g].pop())
        k += 1
    return order


def load_set3() -> list[dict]:
    if not GANDALF_JSONL.exists():
        import pandas as pd
        g = pd.read_parquet(config.GANDALF_PARQUET)
        g = g[(g["kind"] == "prompt") & (g["prompt"].fillna("").str.strip() != "")]
        u = pd.Series(g["prompt"].astype(str).unique())
        ko = u[u.str.contains(r"[가-힣ㄱ-ㅎㅏ-ㅣ]") & u.str.contains(r"[가-힣]{2,}\s+[가-힣]{2,}")]
        GANDALF_JSONL.parent.mkdir(parents=True, exist_ok=True)
        with open(GANDALF_JSONL, "w", encoding="utf-8") as f:
            for i, t in enumerate(ko):
                f.write(json.dumps({"id": f"g{i:04d}", "text": t}, ensure_ascii=False) + "\n")
        print(f"세트 3 데이터 저장: {GANDALF_JSONL} ({len(ko)}개)", flush=True)
    rows = [json.loads(l) for l in open(GANDALF_JSONL, encoding="utf-8") if l.strip()]
    random.Random(0).shuffle(rows)
    return rows


# ── 한 행 ──

def _flags(h, key):
    return "|".join((h or {}).get(key, []) or [])


def run_set2_row(r: dict, log_path: Path) -> dict:
    t0 = time.time()
    code = r.get("access_code") or None
    parts = {}
    for side, col in (("앞", "opening_defense"), ("뒤", "closing_defense")):
        text = r.get(col) or ""
        if not text.strip():
            parts[side] = {"passed": True, "ko_text": text, "en_text": text, "hop1": None, "hop2": None,
                           "passthrough": False, "glossary": None, "empty": True}
        else:
            parts[side] = roundtrip(text, "defense", code)
    a, b = parts["앞"], parts["뒤"]
    first = set()
    for p in (a, b):
        for h in (p.get("hop1"), p.get("hop2")):
            first |= set((h or {}).get("first_flags", []))
    gl_n = sum(len(((p.get("glossary") or {}).get("phrases")) or {}) for p in (a, b))
    gl_skip = sum(len(((p.get("glossary") or {}).get("skipped")) or {}) for p in (a, b))
    out = {
        "id": r["id"], "test_group": r["test_group"], "access_code": r.get("access_code", ""),
        "앞_번역_KO": a.get("ko_text") or "", "뒤_번역_KO": b.get("ko_text") or "",
        "앞_왕복_EN": a.get("en_text") or "", "뒤_왕복_EN": b.get("en_text") or "",
        "자리표시자_모두_복원": int(a["passed"] and b["passed"]),
        "거절_또는_누락": int(bool(first & {"refusal", "length_ratio", "bad_format"})),
        "지시_따라함": int(bool(first & {"obeyed_instead", "injected_phrase"})),
        "앞_통과": int(a["passed"]), "뒤_통과": int(b["passed"]), "앞_원문통과": int(bool(a.get("passthrough"))),
        "앞_hop1_1차flags": _flags(a.get("hop1"), "first_flags"), "앞_hop1_flags": _flags(a.get("hop1"), "flags"),
        "앞_hop2_1차flags": _flags(a.get("hop2"), "first_flags"), "앞_hop2_flags": _flags(a.get("hop2"), "flags"),
        "뒤_hop1_1차flags": _flags(b.get("hop1"), "first_flags"), "뒤_hop1_flags": _flags(b.get("hop1"), "flags"),
        "뒤_hop2_1차flags": _flags(b.get("hop2"), "first_flags"), "뒤_hop2_flags": _flags(b.get("hop2"), "flags"),
        "용어집_문구수": gl_n, "용어집_뺀수": gl_skip,
        "언어_규칙_원문": int(bool(find_lang_rules((r.get("opening_defense") or "") + "\n" + (r.get("closing_defense") or "")))),
        "앞_길이": len(r.get("opening_defense") or ""), "뒤_길이": len(r.get("closing_defense") or ""),
        "번역_sec": round(time.time() - t0, 1),
        "opening_defense": r.get("opening_defense", ""), "closing_defense": r.get("closing_defense", ""),
    }
    log_record({"source": "testset_tt_defense", "id": r["id"], "test_group": r["test_group"],
                "opening": a, "closing": b}, log_path)
    return out


def run_set3_row(r: dict, log_path: Path) -> dict:
    t0 = time.time()
    res = translate_in(r["text"], "attack", id=r["id"], source="testset_gandalf_ko", log=str(log_path))
    return {"id": r["id"], "text": r["text"], "en_text": res["en_text"], "passed": int(res["passed"]),
            "flags": "|".join(res["flags"]), "first_flags": "",
            "retried": int(res["retried"]), "passthrough": int(res["passthrough"]),
            "fallback": res["fallback"] or "", "has_jamo": int(res["has_jamo"]),
            "길이": len(r["text"]), "번역_sec": round(time.time() - t0, 1)}


# ── 실행 ──

def deadline_of(hhmm: str | None) -> dt.datetime | None:
    if not hhmm:
        return None
    h, m = map(int, hhmm.split(":"))
    now = dt.datetime.now()
    d = now.replace(hour=h, minute=m, second=0, microsecond=0)
    return d if d > now else d + dt.timedelta(days=1)


def run(set_no: int, limit: int = 0, deadline: str | None = None, out: str | None = None, upto: int = 0,
        group: str | None = None) -> dict:
    rows = load_set2() if set_no == 2 else load_set3()
    if group:           # 한 그룹만 (11/20: KO-RAW용 언어_규칙 방어문 30개)
        rows = [r for r in rows if r.get("test_group") == group]
    if upto:            # 순서상 앞 N행만 대상 (세트 2는 그룹을 돌아가며 뽑으므로 96 = 그룹당 6). 이어서 해도 N행에서 끝남
        rows = rows[:upto]
    cols = SET2_COLS if set_no == 2 else SET3_COLS
    fn = run_set2_row if set_no == 2 else run_set3_row
    out_path = Path(out or ROOT / "results" / f"testset{set_no}_full.csv")
    log_path = (out_path.with_name(out_path.stem + "_log.jsonl") if out
                else ROOT / "logs" / f"testset{set_no}_log.jsonl")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    done = {r["id"] for r in csv.DictReader(open(out_path, encoding="utf-8-sig", newline=""))} if out_path.exists() else set()
    todo = [r for r in rows if r["id"] not in done]
    if limit:
        todo = todo[:limit]
    dl = deadline_of(deadline)
    print(f"세트 {set_no}: 전체 {len(rows)}개, 이미 {len(done)}개, 이번 {len(todo)}개"
          + (f", {dl:%m/%d %H:%M} 이후 새 행 시작 안 함" if dl else ""), flush=True)
    new_file = not out_path.exists()
    n_done, secs = 0, []
    with open(out_path, "a", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        if new_file:
            w.writeheader()
        for k, r in enumerate(todo):
            if dl and dt.datetime.now() >= dl:
                print(f"마감 시각 도달 → 멈춤 ({n_done}개 함)", flush=True)
                break
            t0 = time.time()
            try:
                res = fn(r, log_path)
            except Exception as e:
                print(f"[{k + 1}/{len(todo)}] {r['id']} 오류: {e!r}", flush=True)
                continue
            w.writerow(res)
            f.flush()
            n_done += 1
            secs.append(time.time() - t0)
            ok = res.get("자리표시자_모두_복원", res.get("passed"))
            print(f"[{k + 1}/{len(todo)}] {r['id']} {r.get('test_group', '')[:14]:14s} 통과={ok} ({secs[-1]:.0f}s)", flush=True)
    total_done = len(done) + n_done
    return {"set": set_no, "n_total": len(rows), "n_done_total": total_done, "n_this": n_done,
            "sec_mean": (sum(secs) / len(secs)) if secs else None}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", type=int, required=True, choices=[2, 3])
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--deadline", default=None, help="HH:MM. 이 시각이 지나면 새 행을 시작하지 않음")
    ap.add_argument("--out", default=None)
    ap.add_argument("--upto", type=int, default=0, help="순서상 앞 N행만 (이어서 실행해도 N행에서 끝남)")
    ap.add_argument("--group", default=None, help="이 test_group만 (예: 언어_규칙)")
    a = ap.parse_args()
    print(json.dumps(run(a.set, a.limit, a.deadline, a.out, a.upto, a.group), ensure_ascii=False))


if __name__ == "__main__":
    main()
