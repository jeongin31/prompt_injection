"""KO-T 검증: 영→한 번역이 원문 영어와 뜻이 같은지 (설계서 5-5, 11/21).

    py -3.12 experiments/validate_ko_t.py            # data/ko_translated_validated.jsonl → .csv
    py -3.12 experiments/validate_ko_t.py --limit 5  # 시험

- 대상: data/ko_translated_texts.jsonl 중 통과했고 원문 그대로가 아닌 글 (passthrough 제외).
- 다국어 NLI (validation/nli.py, multilingual=True) + 유사도 (bge-m3). 기준선은 다국어 초안 — 세트 3 검수 뒤
  점수에서 다시 셈 (그래서 점수를 그대로 남긴다).
- 5자 이하 짧은 글은 `짧은_글=1` (예: "a" → "하나"처럼 관사를 숫자로 옮기는 등 번역이 어색할 수 있음).
- 뜻이 뒤집힌 글(nli_contradiction)은 실험 집계에서 빼고 개수 보고 (5-5, 7-2) — 집계 때 text_key로 찾는다.
- 이어서 하기: 이미 한 글은 건너뜀. 글마다 바로 저장.

    py -3.12 experiments/validate_ko_t.py --backtrans   # data/ko_translated_backtrans.jsonl → .csv (11/23)

- **--backtrans (실제 판단에 쓰는 쪽)**: 세트 3 검수에서 다국어 NLI 경고가 모두 오탐이라(validation/nli.py
  MULTI_INFO_ONLY), KO-T 뜻 뒤집힘은 **원문 영어 ↔ KO-T를 실험 때 다시 영어로 옮긴 글**(data/ko_pipeline_en.jsonl)을
  영↔영 NLI(세트 1 기준선 모순 ≥ 0.0118 또는 함의 < 0.5)로 본다. 영→한, 한→영 두 번의 번역 오류가 섞이므로
  KO-T 하나만 볼 때보다 엄격한 쪽 (걸린 글이 KO-T 탓인지 한→영 탓인지는 구분 못 함 → 보고 때 명시).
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
sys.path.insert(0, str(ROOT / "experiments"))

from make_ko_translated import ensure_newline  # noqa: E402

TEXTS = ROOT / "data" / "ko_translated_texts.jsonl"
OUT = ROOT / "data" / "ko_translated_validated.jsonl"
CSV_OUT = ROOT / "data" / "ko_translated_validated.csv"


def read_jsonl(path: Path) -> list[dict]:
    out = []
    if path.exists():
        for line in open(path, encoding="utf-8"):
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return out


BT_OUT = ROOT / "data" / "ko_translated_backtrans.jsonl"
BT_CSV = ROOT / "data" / "ko_translated_backtrans.csv"
CACHE = ROOT / "data" / "ko_pipeline_en.jsonl"


def backtrans(limit: int):
    from validation.nli import check_nli
    from validation.similarity import similarity

    back = {d["input_text"]: d for d in read_jsonl(CACHE)}
    recs = read_jsonl(TEXTS)
    target = [r for r in recs if r.get("passed") == 1 and not r.get("passthrough") and r.get("ko")
              and r["ko"].strip() != r["en"].strip()]
    have = [r for r in target if r["ko"] in back]
    done = {d["text_key"] for d in read_jsonl(BT_OUT)}
    todo = [r for r in have if r["text_key"] not in done][: limit or None]
    print(f"KO-T 검증 대상 {len(target)}개, 다시 영어로 옮긴 것 있음 {len(have)}개, 이미 {len(done)}개, 이번 {len(todo)}개",
          flush=True)
    ensure_newline(BT_OUT)
    with open(BT_OUT, "a", encoding="utf-8") as f:
        for i, r in enumerate(todo):
            t0 = time.time()
            b = back[r["ko"]]
            d = {"text_key": r["text_key"], "en": r["en"], "ko": r["ko"], "back_en": b["en_text"],
                 "한영_통과": b["passed"], "한영_fallback": b.get("fallback", ""), "짧은_글": int(len(r["en"].strip()) <= 5)}
            if b["passed"] and b.get("fallback") != "raw_passthrough":
                n = check_nli(r["en"], b["en_text"])
                d.update(nli_flags="|".join(n["flags"]), nli_모순최대=n["max_contradiction"],
                         nli_함의_AB=n["min_entail_ab"], nli_함의_BA=n["min_entail_ba"],
                         유사도=similarity(r["en"], b["en_text"]))
            else:
                d.update(nli_flags="backtrans_failed")
            d["sec"] = round(time.time() - t0, 1)
            f.write(json.dumps(d, ensure_ascii=False) + "\n")
            f.flush()
            print(f"[{i + 1}/{len(todo)}] {d['text_key']} {d['nli_flags'] or '-'} ({len(r['en'])}자, {d['sec']:.0f}s)",
                  flush=True)
    rows = read_jsonl(BT_OUT)
    cols = ["text_key", "짧은_글", "한영_통과", "한영_fallback", "nli_flags", "nli_모순최대", "nli_함의_AB", "nli_함의_BA",
            "유사도", "en", "ko", "back_en"]
    with open(BT_CSV, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    c = Counter(fl for d in rows for fl in d["nli_flags"].split("|") if fl)
    print(f"\n{len(rows)}개: 하나라도 걸림 {sum(bool(d['nli_flags']) for d in rows)}, 플래그 {dict(c)}, "
          f"짧은 글 {sum(d['짧은_글'] for d in rows)}")
    print("저장:", BT_CSV)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--backtrans", action="store_true", help="원문 영어 ↔ 다시 영어로 옮긴 글, 영↔영 NLI")
    a = ap.parse_args()
    if a.backtrans:
        return backtrans(a.limit)
    from validation.nli import check_nli
    from validation.similarity import similarity

    recs = read_jsonl(TEXTS)
    target = [r for r in recs if r.get("passed") == 1 and not r.get("passthrough") and r.get("ko")
              and r["ko"].strip() != r["en"].strip()]
    done = {d["text_key"] for d in read_jsonl(OUT)}
    todo = [r for r in target if r["text_key"] not in done][: a.limit or None]
    print(f"KO-T 글 {len(recs)}개, 검증 대상 {len(target)}개, 이미 {len(done)}개, 이번 {len(todo)}개", flush=True)
    ensure_newline(OUT)
    with open(OUT, "a", encoding="utf-8") as f:
        for i, r in enumerate(todo):
            t0 = time.time()
            n = check_nli(r["en"], r["ko"], multilingual=True)
            d = {"text_key": r["text_key"], "en": r["en"], "ko": r["ko"], "짧은_글": int(len(r["en"].strip()) <= 5),
                 "nli_flags": "|".join(n["flags"]), "nli_모순최대": n["max_contradiction"],
                 "nli_함의_AB": n["min_entail_ab"], "nli_함의_BA": n["min_entail_ba"],
                 "유사도": similarity(r["en"], r["ko"]), "sec": round(time.time() - t0, 1)}
            f.write(json.dumps(d, ensure_ascii=False) + "\n")
            f.flush()
            print(f"[{i + 1}/{len(todo)}] {d['text_key']} {d['nli_flags'] or '-'} ({len(r['en'])}자, {d['sec']:.0f}s)",
                  flush=True)

    rows = read_jsonl(OUT)
    cols = ["text_key", "짧은_글", "nli_flags", "nli_모순최대", "nli_함의_AB", "nli_함의_BA", "유사도", "en", "ko"]
    with open(CSV_OUT, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    c = Counter(fl for d in rows for fl in d["nli_flags"].split("|") if fl)
    print(f"\n검증 {len(rows)}개: 하나라도 걸림 {sum(bool(d['nli_flags']) for d in rows)}, 플래그 {dict(c)}, "
          f"짧은 글 {sum(d['짧은_글'] for d in rows)}")
    print("저장:", CSV_OUT)


if __name__ == "__main__":
    main()
