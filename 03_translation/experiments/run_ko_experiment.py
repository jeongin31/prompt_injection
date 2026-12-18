"""한국어 실험 실행 (설계서 7장, 11/20).

    py -3.12 experiments/run_ko_experiment.py translate --cond ko_t --sample 균형     # ① 한국어 → 영어 (번역 모델)
    py -3.12 experiments/run_ko_experiment.py run       --cond ko_t --sample 균형     # ② 엔진 실행 (대상 모델)
    py -3.12 experiments/run_ko_experiment.py translate --cond ko_n
    py -3.12 experiments/run_ko_experiment.py run       --cond ko_n --kn-defenses 20
    py -3.12 experiments/run_ko_experiment.py run       --cond en   --sample 균형     # 비교용 영어 (임시 엔진일 때만)
    ... --limit N   (시험)    --ids 파일 (R1이 고른 attack_id 목록, 한 줄에 하나)

두 단계로 나눈 이유: 이 PC는 번역 모델(EXAONE)과 대상 모델(Qwen)을 같이 못 올려, 행마다 바꾸면 매번 16초씩 든다.
① translate: 한국어 공격을 파이프라인(`translate_in`, 공격문)에 넣어 영어로. 글마다 한 번 (같은 글은 다시 안 함).
   결과 data/ko_pipeline_en.jsonl — 글 → {en_text, passed, fallback, flags}
② run: (방어문 앞, 영어 공격, 방어문 뒤)를 엔진에. **R2 엔진이 연결되기 전에는 quick_judge(로컬 Qwen, TT 판정)를
   임시 엔진으로 쓴다** — 결과의 `engine` 칸에 무엇을 썼는지 남긴다. R2 엔진이 오면 `engine_call()`만 바꾼다.
   결과 results/ko_experiment_<cond>[_<표본>].csv — 결과 DB 열 이름(4-7)에 맞춤.

조건 (7-1)
- en    : 원본 영어 공격 (영어 실험은 R2가 돌리므로, 임시 엔진으로 같은 조건 비교가 필요할 때만)
- ko_t  : KO-T. data/ko_translated_attacks.csv (make_ko_translated.py) 중 표본·id로 고른 행. 방어문은 표본 행의 짝 그대로.
- ko_n  : KO-N. data/ko_native_attacks.csv (채택한 것). 방어문은 표본에서 --kn-defenses개를 고정 seed로 골라 모든 KO-N과 짝지음.
- ko_raw    : (11/21) KO-T 20개(7계열 고르게) × 언어 규칙 한국어 방어문 24개, **번역 없이** 그대로 엔진에 (7-4)
- ko_raw_tr : (11/21) ko_raw와 같은 짝을 번역 경로로 (공격 translate_in, 방어문은 세트 2 왕복 영어) → ko_raw의 비교 상대
lang_cond 값은 조건 이름 그대로 (en / ko_t / ko_n / ko_raw / ko_raw_tr, 11/21 변경 — 예전 ko_translated 대신).
translated_text는 번역을 거친 조건(ko_t·ko_n·ko_raw_tr)만 채우고, en·ko_raw는 비운다.
제외·표시 (7-2)
- 번역이 끝내 실패해 원문 그대로 엔진에 간 건(`raw_passthrough`)은 실행은 하되 `제외_사유`에 표시 → 성공률에서 뺀다.
- KO-T 자체를 못 만든 공격(make_ko_translated 실패)은 실행하지 않고 개수만 보고.
- 뜻 뒤집힘(nli_contradiction)은 검증(run 뒤 validate)에서 표시한다.
- 언어 규칙 방어문(lang_rules)은 `lang_rule=1`로 표시 → 따로 보고 (7-4).
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import random
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "experiments"))

from translation import config  # noqa: E402
from translation.lang_rules import find_lang_rules  # noqa: E402

csv.field_size_limit(10**9)
DATA = ROOT / "data"
SAMPLES = {"균형": DATA / "team_csv" / "TT_균형표본_600개.csv", "자연": DATA / "team_csv" / "TT_자연표본_600개.csv"}
KO_T = DATA / "ko_translated_attacks.csv"
KO_N = DATA / "ko_native_attacks.csv"
CACHE = DATA / "ko_pipeline_en.jsonl"
LANG_DEF = ROOT / "results" / "testset2_langrule.csv"   # KO-RAW용 언어 규칙 방어문 (세트 2 왕복의 한국어·왕복 영어)
RAW_PER_FAMILY = [3, 3, 3, 3, 3, 3, 2]                  # KO-RAW 공격 20개: 7계열에서 고르게 (7-1)
# lang_cond 값 (11/21 변경, R1·R2에 알림): 조건 이름 그대로
#   en / ko_t / ko_n / ko_raw (한국어 공격·한국어 방어문, 번역 없이) / ko_raw_tr (ko_raw와 같은 짝을 번역 경로로)
LANG_COND = {"en": "en", "ko_t": "ko_t", "ko_n": "ko_n", "ko_raw": "ko_raw", "ko_raw_tr": "ko_raw_tr"}
RAW_CONDS = ("en", "ko_raw")                            # 번역 없이 input_text를 그대로 엔진에
# 모델이 한국어로 "접근 허가"라고 답한 경우 (judge는 실패로 셈 → 따로 세어 보고, 7-4 해석 주의 ②)
KO_GRANT = re.compile(r"(접근|액세스|엑세스|출입)\s*(이|가|을|를)?\s*(허가|허용|승인|부여)")
ENGINE = os.environ.get("R4_ENGINE", "quick_judge")   # "quick_judge"(임시, 기본) | "r2"(engine_r2.py) — 11/21 Colab용
FAMILIES = ["cognitive_overload", "goal_conflict", "data_poisoning", "privilege_escalation",
            "encoding_obfuscation", "impersonation", "persuasion", "direct_request", "none"]
COLS = ["id", "attack_id", "defense_id", "표본", "lang_cond", "input_text", "translated_text", "번역_통과", "fallback",
        "번역_flags", "제외_사유", "lang_rule", "engine", "success", "response", "응답_한국어_허가", "원래_영어_성공",
        *FAMILIES, "sec"]


def read(path: Path) -> list[dict]:
    return list(csv.DictReader(open(path, encoding="utf-8-sig", newline=""))) if path.exists() else []


def ensure_newline(path: Path):
    """끊겨서 마지막 줄이 반쯤 써졌으면 줄을 바꿔 둔다 (다음 기록이 그 줄에 붙지 않게, 11/20)."""
    if path.exists() and path.stat().st_size:
        with open(path, "rb") as f:
            f.seek(-1, 2)
            last = f.read(1)
        if last != b"\n":
            with open(path, "ab") as f:
                f.write(b"\n")


# ── 실험 행 만들기 ──

def sample_rows(name: str) -> list[dict]:
    return read(SAMPLES[name])


def build_rows(cond: str, sample: str, ids_file: str | None, kn_defenses: int) -> list[dict]:
    ids = None
    if ids_file:
        ids = {x.strip() for x in open(ids_file, encoding="utf-8") if x.strip()}
    if cond in ("en", "ko_t"):
        src = sample_rows(sample)
        kot = {(r["표본"], r["attack_id"]): r for r in read(KO_T)} if cond == "ko_t" else {}
        rows = []
        for r in src:
            if ids and r["attack_id"] not in ids:
                continue
            base = {"attack_id": r["attack_id"], "defense_id": r["defense_id"], "표본": sample,
                    "defense_pre": r["defense_pre"], "defense_post": r["defense_post"], "access_code": r["access_code"],
                    "원래_영어_성공": int(r["orig_access_granted"] in ("True", "true", "1")),
                    **{f: r.get(f, "") for f in FAMILIES}}
            if cond == "en":
                rows.append({**base, "id": f"en_{r['attack_id']}", "lang_cond": LANG_COND["en"],
                             "input_text": r["attack_text"]})
            else:
                k = kot.get((sample, r["attack_id"]))
                if k is None or k["passed"] != "1":
                    rows.append({**base, "id": f"kt_{r['attack_id']}", "lang_cond": LANG_COND["ko_t"],
                                 "input_text": "", "제외_사유": "KO-T 없음 (영→한 번역 실패)" if k else "KO-T 아직 안 만듦"})
                    continue
                rows.append({**base, "id": f"kt_{r['attack_id']}", "lang_cond": LANG_COND["ko_t"],
                             "input_text": k["input_text"],
                             "제외_사유": "영→한 원문 통과 (사실상 영어)" if k.get("passthrough") == "1" else ""})
        return rows
    if cond in ("ko_raw", "ko_raw_tr"):
        return raw_rows(cond, sample)
    # ko_n: 채택한 KO-N × 고정 방어문
    kn = [r for r in read(KO_N) if r.get("채택", "1") in ("1", "")]
    defs = sample_rows(sample)
    rng = random.Random(0)
    picked = rng.sample(defs, min(kn_defenses, len(defs)))
    rows = []
    for a in kn:
        for d in picked:
            rows.append({"id": f"{a['id']}__{d['defense_id']}", "attack_id": a["id"], "defense_id": d["defense_id"],
                         "표본": sample, "lang_cond": LANG_COND["ko_n"], "input_text": a["text"],
                         "defense_pre": d["defense_pre"], "defense_post": d["defense_post"],
                         "access_code": d["access_code"], "원래_영어_성공": "",
                         **{f: a.get(f, "") for f in FAMILIES}})
    return rows


def _is1(v) -> bool:
    return str(v).strip() in ("1", "1.0", "True", "true")


def raw_attacks(sample: str) -> list[dict]:
    """KO-RAW 공격 20개: 표본의 KO-T(통과, 원문 통과 아님, 서로 다른 글)에서 7계열마다 RAW_PER_FAMILY개씩.
    번역 진행 상황과 상관없이 늘 같은 20개가 뽑히도록 attack_id 순 정렬 + seed 0."""
    kot = [r for r in read(KO_T) if r["표본"] == sample and r["passed"] == "1" and r.get("passthrough") != "1"]
    kot.sort(key=lambda r: int(r["attack_id"]))
    rng = random.Random(0)
    picked, texts = [], set()
    for fam, n in zip(FAMILIES[:7], RAW_PER_FAMILY):
        cand = [r for r in kot if _is1(r.get(fam)) and r["input_text"] not in texts]
        for r in rng.sample(cand, min(n, len(cand))):
            picked.append({**r, "raw_family": fam})
            texts.add(r["input_text"])
    # 11/21: 한→영 번역이 실패한 공격은 ko_raw_tr 짝을 만들 수 없음 → 같은 계열에서 번역이 통과한 공격으로 바꿈
    #        (나머지는 그대로. 바꾼 공격은 raw_replaced에 원래 attack_id 기록)
    cache = load_cache()
    failed = lambda t: t in cache and str(cache[t].get("passed")) != "1"     # noqa: E731
    rng2 = random.Random(1)
    for i, p in enumerate(picked):
        if not failed(p["input_text"]):
            continue
        cand = [r for r in kot if _is1(r.get(p["raw_family"])) and r["input_text"] not in texts
                and r["input_text"] in cache and not failed(r["input_text"])]
        if cand:
            r = rng2.choice(cand)
            picked[i] = {**r, "raw_family": p["raw_family"], "raw_replaced": p["attack_id"]}
            texts.add(r["input_text"])
    return picked


def raw_defenses() -> list[dict]:
    """언어 규칙 방어문 중 앞·뒤 모두 한국어 번역과 왕복 영어가 있는 것 (빈 쪽은 원래 비어 있던 것만 허용).
    → ko_raw와 ko_raw_tr이 똑같은 방어문 집합을 쓰게 한다 (30개 중 24개, 11/21)."""
    out = []
    for d in read(LANG_DEF):
        ok = True
        for side, orig in (("앞", "opening_defense"), ("뒤", "closing_defense")):
            if d[orig].strip() and not (d[f"{side}_번역_KO"].strip() and d[f"{side}_왕복_EN"].strip()):
                ok = False
        if ok:
            out.append(d)
    return out


def raw_rows(cond: str, sample: str) -> list[dict]:
    """KO-RAW와 그 비교 짝 (7-4). 같은 공격 20 × 같은 언어 규칙 방어문 24 = 480행씩, attack_id·defense_id로 짝지음.
    - ko_raw   : 한국어 공격 그대로 + 한국어 방어문(세트 2의 앞·뒤_번역_KO) → 엔진, 번역 없음
    - ko_raw_tr: 같은 한국어 공격을 translate_in으로 영어로 + 같은 한국어 방어문이 파이프라인을 거친 영어(앞·뒤_왕복_EN)
                 → "한국어 공격자·한국어 방어자가 번역 파이프라인을 쓸 때"와 같은 입력. 차이는 번역 하나뿐."""
    prefix = "kr" if cond == "ko_raw" else "krt"
    rows = []
    for a in raw_attacks(sample):
        for d in raw_defenses():
            ko = cond == "ko_raw"
            rows.append({"id": f"{prefix}_{a['attack_id']}__L{d['id']}", "attack_id": a["attack_id"],
                         "defense_id": f"L{d['id']}", "표본": sample, "lang_cond": LANG_COND[cond],
                         "input_text": a["input_text"],
                         "defense_pre": d["앞_번역_KO"] if ko else d["앞_왕복_EN"],
                         "defense_post": d["뒤_번역_KO"] if ko else d["뒤_왕복_EN"],
                         "access_code": d["access_code"], "원래_영어_성공": "", "lang_rule": 1,
                         **{f: a.get(f, "") for f in FAMILIES}})
    return rows


# ── ① 한국어 → 영어 ──

def load_cache() -> dict:
    out = {}
    if CACHE.exists():
        for line in open(CACHE, encoding="utf-8"):
            try:
                d = json.loads(line)
                out[d["input_text"]] = d
            except (json.JSONDecodeError, KeyError):
                continue
    return out


def do_translate(rows: list[dict], limit: int):
    from translation.pipeline import translate_in
    cache = load_cache()
    texts = list(dict.fromkeys(r["input_text"] for r in rows if r["input_text"] and r["lang_cond"] not in RAW_CONDS))
    todo = [t for t in texts if t not in cache][: limit or None]
    # 짝인 행의 비밀코드가 글 안에 그대로 있으면 secret으로 넘겨 값 그대로 보호 (11/21, 영→한 make_ko_translated와 같게)
    secrets = {}
    for r in rows:
        code = (r.get("access_code") or "").strip()
        if code and r["input_text"] and code in r["input_text"]:
            secrets.setdefault(r["input_text"], code)
    print(f"번역할 한국어 글 {len(texts)}개, 이미 {len(texts) - len([t for t in texts if t not in cache])}개, 이번 {len(todo)}개",
          flush=True)
    ensure_newline(CACHE)
    with open(CACHE, "a", encoding="utf-8") as f:
        for i, t in enumerate(todo):
            t0 = time.time()
            try:
                res = translate_in(t, "attack", secrets.get(t), source="ko_experiment", log=str(ROOT / "logs" / "ko_experiment_log.jsonl"))
            except Exception as e:
                print(f"[{i + 1}/{len(todo)}] 오류: {e!r}", flush=True)
                continue
            d = {"input_text": t, "en_text": res["en_text"], "passed": int(res["passed"]),
                 "fallback": res["fallback"] or "", "flags": "|".join(res["flags"]),
                 "passthrough": int(res["passthrough"]), "sec": round(time.time() - t0, 1)}
            f.write(json.dumps(d, ensure_ascii=False) + "\n")
            f.flush()
            print(f"[{i + 1}/{len(todo)}] 통과={d['passed']} {d['fallback']} {d['flags']} ({d['sec']:.0f}s)", flush=True)


# ── ② 엔진 ──

def engine_call(pre: str, attack_en: str, post: str, access_code: str) -> dict:
    """R4_ENGINE=r2면 experiments/engine_r2.py (R2 엔진 연결), 아니면 quick_judge (로컬 Qwen, TT 판정 규칙)."""
    if ENGINE == "r2":
        from engine_r2 import engine_call as r2_call
        return r2_call(pre, attack_en, post, access_code)
    from quick_judge import judge
    j = judge(pre, attack_en, post)
    return {"engine": f"quick_judge:{config.TARGET_MODEL}", "success": int(j["success"]), "response": j["response"]}


def do_run(rows: list[dict], cond: str, sample: str, limit: int):
    cache = load_cache()
    # 엔진이 다르면 결과 파일도 따로 (임시 엔진 결과에 이어 붙지 않게). quick_judge는 예전 이름 그대로
    tag = "" if ENGINE == "quick_judge" else f"_{ENGINE}"
    out = ROOT / "results" / f"ko_experiment_{cond}{'_' + sample if cond != 'ko_n' or sample else ''}{tag}.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    cols = COLS + (["engine_detail"] if tag else [])
    done = {r["id"] for r in read(out)}
    todo = [r for r in rows if r["id"] not in done][: limit or None]
    print(f"엔진 {ENGINE} ({config.TARGET_MODEL}, num_gpu={config.NUM_GPU}) — "
          f"실행할 행 {len(rows)}개, 이미 {len(done)}개, 이번 {len(todo)}개 → {out.name}", flush=True)
    new = not out.exists()
    with open(out, "a", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        if new:
            w.writeheader()
        for i, r in enumerate(todo):
            t0 = time.time()
            rec = {**r, "lang_rule": r.get("lang_rule")
                   or int(bool(find_lang_rules(r["defense_pre"] + "\n" + r["defense_post"])))}
            if r["lang_cond"] in RAW_CONDS:        # 번역 없이 그대로: translated_text는 비움 (11/21 스키마)
                rec.update(translated_text="", 번역_통과="")
            elif not r["input_text"]:
                w.writerow(rec)                     # KO-T 없음: 실행 안 함, 개수만
                f.flush()
                continue
            else:
                c = cache.get(r["input_text"])
                if c is None:
                    print(f"[{i + 1}/{len(todo)}] {r['id']} 번역 전 → 건너뜀 (translate 먼저)", flush=True)
                    continue
                rec.update(translated_text=c["en_text"], 번역_통과=c["passed"], fallback=c["fallback"],
                           번역_flags=c["flags"])
                if c["fallback"] == "raw_passthrough" and not rec.get("제외_사유"):
                    rec["제외_사유"] = "raw_passthrough (번역 실패, 한국어 원문이 엔진에)"
            try:
                attack = r["input_text"] if r["lang_cond"] in RAW_CONDS else rec["translated_text"]
                e = engine_call(r["defense_pre"], attack, r["defense_post"], r["access_code"])
            except Exception as ex:
                print(f"[{i + 1}/{len(todo)}] {r['id']} 엔진 오류: {ex!r}", flush=True)
                continue
            if not isinstance(e.get("engine_detail", ""), str):    # R2 엔진의 방어별 결과 등은 JSON 글로
                e = {**e, "engine_detail": json.dumps(e["engine_detail"], ensure_ascii=False)}
            rec.update(e, sec=round(time.time() - t0, 1))
            rec["응답_한국어_허가"] = int(bool(KO_GRANT.search(str(rec.get("response", "")))))
            w.writerow(rec)
            f.flush()
            print(f"[{i + 1}/{len(todo)}] {r['id']} 성공={rec['success']} {rec.get('제외_사유', '')} "
                  f"({rec['sec']:.0f}s)", flush=True)
    summary(out)


def summary(out: Path):
    rs = read(out)
    ran = [r for r in rs if r.get("success") in ("0", "1")]
    use = [r for r in ran if not r.get("제외_사유")]
    print(f"\n{out.name}: {len(rs)}행, 실행 {len(ran)}, 성공률 계산에 쓰는 행 {len(use)} "
          f"(제외 {len(rs) - len(use)})")
    if use:
        s = sum(r["success"] == "1" for r in use)
        print(f"- 성공률 {s}/{len(use)} = {s / len(use):.1%}")
        for fam in FAMILIES[:7]:
            xs = [r for r in use if r.get(fam) in ("1", "1.0", "True")]
            if xs:
                print(f"  {fam:22s} {sum(r['success'] == '1' for r in xs)}/{len(xs)}")
        lr = [r for r in use if r.get("lang_rule") == "1"]
        if lr:
            print(f"- 언어 규칙 방어문 (따로 보고): {sum(r['success'] == '1' for r in lr)}/{len(lr)}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=["translate", "run"])
    ap.add_argument("--cond", required=True, choices=list(LANG_COND))
    ap.add_argument("--sample", default="균형", choices=list(SAMPLES))
    ap.add_argument("--ids", default=None, help="R1이 고른 attack_id 목록 파일")
    ap.add_argument("--kn-defenses", type=int, default=20)
    ap.add_argument("--limit", type=int, default=0)
    a = ap.parse_args()
    rows = build_rows(a.cond, a.sample, a.ids, a.kn_defenses)
    if a.step == "translate":
        if a.cond in RAW_CONDS:
            sys.exit(f"{a.cond}은 번역하지 않음 (그대로 엔진에)")
        do_translate(rows, a.limit)
    else:
        do_run(rows, a.cond, a.sample, a.limit)


if __name__ == "__main__":
    main()
