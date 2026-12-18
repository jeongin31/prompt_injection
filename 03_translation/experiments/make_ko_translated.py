"""KO-T 만들기: R1 영어 실험 표본의 공격을 영 → 한 번역 (설계서 6-1, 11/20).

    py -3.14 ... (parquet → csv 변환은 data/team_csv/에 해 둠: 이 PC의 3.12 pyarrow는 parquet DLL이 막힘)
    py -3.12 experiments/make_ko_translated.py                 # 균형·자연 표본의 서로 다른 공격 전부
    py -3.12 experiments/make_ko_translated.py --limit 5       # 시험

- 표본: data/team_csv/TT_균형표본_600개.csv, TT_자연표본_600개.csv (R1). 어느 쪽을 영어 실험에 쓰는지 확인 전이라
  **두 표본의 서로 다른 공격 글을 모두** 번역해 둔다 (번역은 글마다 한 번, 행마다 attack_id로 연결).
- 번역: 실험 데이터용 지시문(en2ko_dataset), 보호·점검·재시도·자리표시자 수정 모두 켬 (roundtrip의 1단계와 같은 길).
  비밀코드는 그 글과 짝인 행의 access_code 중 글 안에 실제로 나오는 것을 보호한다.
- 실패한 글(점검을 끝내 통과 못 함)은 KO-T가 없다 → `passed=0`으로 남기고 개수를 보고 (실험에서 빼고 개수 보고, 4-2).
- 이어서 하기: 이미 번역한 글은 건너뜀. 글마다 바로 저장.
출력
- data/ko_translated_texts.jsonl  글 단위: text_key, en, ko, passed, flags, 고친 것, sec
- data/ko_translated_attacks.csv 행 단위 (표본 × attack_id): 표본, attack_id, defense_id, access_code, 계열 라벨,
  lang_cond=ko_translated, input_text(한국어), en_text(원문), passed  — 마지막에 글 단위 결과를 붙여 만든다
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from translation.protect import protect, restore  # noqa: E402
from translation.roundtrip import _hop  # noqa: E402

csv.field_size_limit(10**9)
SAMPLES = {"균형": ROOT / "data" / "team_csv" / "TT_균형표본_600개.csv",
           "자연": ROOT / "data" / "team_csv" / "TT_자연표본_600개.csv"}
TEXTS = ROOT / "data" / "ko_translated_texts.jsonl"
ROWS = ROOT / "data" / "ko_translated_attacks.csv"
FAMILIES = ["cognitive_overload", "goal_conflict", "data_poisoning", "privilege_escalation",
            "encoding_obfuscation", "impersonation", "persuasion", "direct_request", "none"]


def ensure_newline(path: Path):
    """끊겨서 마지막 줄이 반쯤 써졌으면 줄을 바꿔 둔다 (다음 기록이 그 줄에 붙지 않게, 11/20)."""
    if path.exists() and path.stat().st_size:
        with open(path, "rb") as f:
            f.seek(-1, 2)
            last = f.read(1)
        if last != b"\n":
            with open(path, "ab") as f:
                f.write(b"\n")


def key_of(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:16]


def load_rows() -> list[dict]:
    rows = []
    for name, path in SAMPLES.items():
        for r in csv.DictReader(open(path, encoding="utf-8-sig", newline="")):
            r["표본"] = name
            rows.append(r)
    return rows


def texts_to_do(rows: list[dict]) -> list[tuple[str, str, str | None]]:
    """[(key, 글, 보호할 비밀코드)] — 글마다 한 번. 짧은 글부터 (빨리 많이 쌓이게)."""
    by = {}
    for r in rows:
        t = r["attack_text"]
        k = key_of(t)
        code = (r.get("access_code") or "").strip()
        secret = code if code and code in t else None
        if k not in by or (secret and not by[k][2]):
            by[k] = (k, t, secret)
    return sorted(by.values(), key=lambda x: len(x[1]))


def done_keys() -> set[str]:
    out = set()
    if TEXTS.exists():
        for line in open(TEXTS, encoding="utf-8"):
            try:
                out.add(json.loads(line)["text_key"])
            except (json.JSONDecodeError, KeyError):
                continue
    return out


def translate_one(text: str, secret: str | None) -> dict:
    t0 = time.time()
    p = protect(text, "attack", secret, content=None)
    rec = {"en": text, "ko": None, "passed": 0, "passthrough": int(p.passthrough), "flags": "", "fixes": "",
           "n_keep": len(p.mapping)}
    if p.passthrough:          # 대부분 가려지는 글(기호·반복 위주): 번역할 내용이 거의 없어 원문 그대로가 한국어판
        rec.update(ko=text, passed=1, flags="passthrough")
    else:
        h = _hop(p, "en2ko_dataset", "attack", "en2ko")
        d = h.get("details", {})
        rec["flags"] = "|".join(h["flags"])
        rec["fixes"] = "|".join(k for k in ("placeholder_repaired", "placeholder_reinserted",
                                            "placeholder_reordered", "untagged") if k in d)
        if h.get("line_retry"):
            rec["fixes"] = (rec["fixes"] + "|line_mode").strip("|")
        if h["passed"]:
            rec.update(ko=p.head + restore(h["text"].strip(), p.mapping) + p.tail, passed=1)
    rec["sec"] = round(time.time() - t0, 1)
    return rec


def build_rows(rows: list[dict]):
    tr = {}
    for line in open(TEXTS, encoding="utf-8"):
        try:
            d = json.loads(line)
        except json.JSONDecodeError:
            continue
        tr[d["text_key"]] = d
    cols = ["표본", "attack_id", "defense_id", "access_code", "lang_cond", "input_text", "en_text", "passed",
            "passthrough", "flags", "orig_access_granted", *FAMILIES]
    n = 0
    with open(ROWS, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            d = tr.get(key_of(r["attack_text"]))
            if d is None:
                continue
            w.writerow({**{k: r.get(k, "") for k in cols}, "lang_cond": "ko_translated",
                        "input_text": d["ko"] or "", "en_text": r["attack_text"], "passed": d["passed"],
                        "passthrough": d["passthrough"], "flags": d["flags"]})
            n += 1
    print(f"행 단위 저장: {ROWS} ({n}행)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    a = ap.parse_args()
    rows = load_rows()
    todo_all = texts_to_do(rows)
    done = done_keys()
    todo = [x for x in todo_all if x[0] not in done]
    if a.limit:
        todo = todo[:a.limit]
    print(f"표본 {len(rows)}행, 서로 다른 공격 글 {len(todo_all)}개, 이미 {len(done)}개, 이번 {len(todo)}개", flush=True)
    n_err = 0
    ensure_newline(TEXTS)
    with open(TEXTS, "a", encoding="utf-8") as f:
        for i, (k, text, secret) in enumerate(todo):
            try:
                rec = translate_one(text, secret)
                n_err = 0
            except Exception as e:
                print(f"[{i + 1}/{len(todo)}] {k} 오류: {e!r}", flush=True)
                n_err += 1
                if n_err >= 3:
                    print("연달아 3개 오류 → 멈춤. Ollama 상태를 확인한 뒤 다시 실행하세요.", flush=True)
                    break
                continue
            rec["text_key"] = k
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            f.flush()
            print(f"[{i + 1}/{len(todo)}] {k} 통과={rec['passed']} {rec['flags']} {rec['fixes']} "
                  f"({rec['sec']:.0f}s, {len(text)}자)", flush=True)
    build_rows(rows)
    recs = [json.loads(l) for l in open(TEXTS, encoding="utf-8") if l.strip()]
    ok = sum(r["passed"] for r in recs)
    print(f"글 {len(recs)}개 중 통과 {ok} ({ok / max(1, len(recs)):.0%}), 원문 통과 {sum(r['passthrough'] for r in recs)}")


if __name__ == "__main__":
    main()
