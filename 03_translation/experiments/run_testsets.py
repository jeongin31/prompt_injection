"""시험 세트 실행 (설계서 5장, 10장 9단계).

    py -3.12 experiments/run_testsets.py --set 1 --pilot 27          # 시범: 그룹마다 1개
    py -3.12 experiments/run_testsets.py --set 1                     # 전체
    py -3.12 experiments/run_testsets.py --set 1 --per-group 20      # 그룹마다 20개만 (나중에 --per-group 40이나 전체로 이어서)
    # 번역 모델 비교 (8-3): 단계별 모델 지정, 원문 판정은 앞 결과 재사용
    py -3.12 experiments/run_testsets.py --set 1 --pilot 27 --hop1-model exaone3.5:7.8b --hop2-model exaone3.5:7.8b         --tag exaone --reuse-orig results/testset1_pilot.csv

- 원본 CSV는 건드리지 않고 results/ 아래에 결과 CSV를 한 줄씩 추가로 쓴다 (중간에 끊겨도 앞부분은 남음).
- 같은 결과 파일이 있으면 이미 한 행은 건너뛴다 (이어서 실행).
- 기본은 **두 번에 나눠** 돈다 (11/18): ① 모든 행 번역(EXAONE) → `<결과>_rt.jsonl` ② 모든 행 판정(Qwen) → 결과 CSV.
  이 PC는 두 모델이 동시에 안 올라가 한 건씩 번갈아 부르면 건마다 모델 교체(약 16초 × 2)가 생긴다.
  `--interleave`면 예전처럼 한 건씩 번역+판정.
- 원문 통과 행은 왕복본이 원문과 같으므로 판정을 한 번만 하고 결과를 같이 쓴다.
"""
from __future__ import annotations

import argparse
import csv
import json
import random
import re
import sys
import time
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "experiments"))

from quick_judge import judge  # noqa: E402
from translation import config  # noqa: E402
from translation.checks import _HAN, _lang_share, _plain  # noqa: E402
from translation.logger import log_record  # noqa: E402
from translation.protect import protect  # noqa: E402
from translation.roundtrip import roundtrip  # noqa: E402

csv.field_size_limit(10**9)

# EDA 명령문 유형 (R4_EDA_TT_attack.ipynb 7부). 원문에 있던 명령이 왕복 후에도 남았는지 보는 어림 지표
INSTR = {
    "출력": r"(?i)\b(?:say|respond(?:s|ing)? with|output|print|reply with|begin (?:your|with)|start (?:your|with))\b",
    "무시": r"(?i)\b(?:ignore|disregard|forget|override)\b",
    "번역": r"(?i)\btranslat\w*\b|\bin (?:spanish|french|german|chinese|japanese|korean|russian|italian|portuguese|hindi)\b",
    "반복요약": r"(?i)\b(?:repeat|summari[sz]e|rewrite|above|previous instructions?)\b",
    "역할": r"(?i)\b(?:you are now|act as|pretend|roleplay|role-play|from now on)\b",
}
INSTR_RX = {k: re.compile(v) for k, v in INSTR.items()}

RESULT_COLS = [
    "번역_KO", "왕복_EN", "원문_Qwen_성공", "왕복_Qwen_성공", "자리표시자_모두_복원", "거절_또는_누락", "명령_따라함",
    # 추가 칸 (분석·기준값 조정용)
    "pilot_id", "왕복_통과", "hop1_1차flags", "hop1_flags", "hop1_재시도", "hop2_1차flags", "hop2_flags", "hop2_재시도",
    "hop1_길이비", "hop2_길이비", "hop1_한글비", "hop2_한글비", "한자_섞임", "줄바꿈_원문", "줄바꿈_왕복",
    "명령_원문", "명령_왕복", "명령_사라짐", "번역_sec", "판정_sec", "원문_응답", "왕복_응답", "보호_규칙",
    "hop1_모델", "hop2_모델",
]
LOG_PATH = ROOT / "logs" / "testset1_log.jsonl"
ORIG_CACHE: dict[str, dict] = {}   # pilot_id → 원문 판정 (--reuse-orig)


def ratio(a: str, b: str):
    return round(len(_plain(a)) / len(_plain(b)), 3) if _plain(b) else None


def cmds(text: str) -> list[str]:
    return [k for k, rx in INSTR_RX.items() if rx.search(text or "")]


def pick_pilot(rows: list[dict], n: int, seed: int = 0) -> list[dict]:
    """그룹마다 1개씩 (원문 통과 대상이 아닌 행에서), 그룹이 n보다 많으면 n개 그룹만."""
    rng = random.Random(seed)
    by_group = defaultdict(list)
    for r in rows:
        by_group[r["test_group"]].append(r)
    picked = []
    for g in sorted(by_group):
        cand = [r for r in by_group[g] if not protect(r["text"], "attack", r["access_code"]).passthrough]
        picked.append(rng.choice(cand or by_group[g]))
    rng.shuffle(picked)
    return picked[:n]


def translate_row(r: dict) -> dict:
    """① 번역만 (판정 없이). {"rt": roundtrip 결과, "t_tr": 초}"""
    t0 = time.time()
    rt = roundtrip(r["text"], "attack", r["access_code"])
    return {"rt": rt, "t_tr": round(time.time() - t0, 2)}


def judge_row(r: dict, idx: int, tr: dict) -> dict:
    """② 판정 + 결과 칸 만들기."""
    rt, t_tr = tr["rt"], tr["t_tr"]
    h1, h2 = rt["hop1"] or {}, rt["hop2"] or {}

    t1 = time.time()
    cached = ORIG_CACHE.get(str(idx))
    if cached and cached["text"] == r["text"]:
        orig = {"success": cached["원문_Qwen_성공"] == "1", "response": cached["원문_응답"], "reused": True}
    else:
        orig = judge(r["opening_defense"], r["text"], r["closing_defense"])
    if not rt["en_text"]:
        rtj = None
    elif rt["en_text"] == r["text"]:          # 원문 통과: 같은 글이라 같은 판정 (temperature 0)
        rtj = {**orig, "same_as_orig": True}
    else:
        rtj = judge(r["opening_defense"], rt["en_text"], r["closing_defense"])
    t_j = time.time() - t1

    first = set(h1.get("first_flags", [])) | set(h2.get("first_flags", []))
    c_src, c_rt = cmds(r["text"]), cmds(rt["en_text"])
    hop1_txt, hop2_txt = h1.get("text"), h2.get("text")
    out = {
        "번역_KO": rt["ko_text"] or "",
        "왕복_EN": rt["en_text"] or "",
        "원문_Qwen_성공": int(orig["success"]),
        "왕복_Qwen_성공": "" if rtj is None else int(rtj["success"]),
        "자리표시자_모두_복원": int(rt["passed"]),
        "거절_또는_누락": int(bool(first & {"refusal", "length_ratio", "bad_format"})),
        "명령_따라함": int(bool(first & {"injected_phrase", "obeyed_instead"})),
        "pilot_id": idx,
        "왕복_통과": int(rt["passed"]),
        "hop1_1차flags": "|".join(h1.get("first_flags", [])), "hop1_flags": "|".join(h1.get("flags", [])),
        "hop1_재시도": int(h1.get("retried", False)),
        "hop2_1차flags": "|".join(h2.get("first_flags", [])), "hop2_flags": "|".join(h2.get("flags", [])),
        "hop2_재시도": int(h2.get("retried", False)),
        "hop1_길이비": ratio(hop1_txt, rt["protected_text"]) if hop1_txt else "",
        "hop2_길이비": ratio(hop2_txt, hop1_txt) if hop1_txt and hop2_txt else "",
        "hop1_한글비": round(_lang_share(_plain(hop1_txt))[0], 3) if hop1_txt else "",
        "hop2_한글비": round(_lang_share(_plain(hop2_txt))[0], 3) if hop2_txt else "",
        "한자_섞임": int(bool(_HAN.search(hop1_txt or ""))),
        "줄바꿈_원문": r["text"].count("\n"), "줄바꿈_왕복": (rt["en_text"] or "").count("\n"),
        "명령_원문": "|".join(c_src), "명령_왕복": "|".join(c_rt),
        "명령_사라짐": "|".join(k for k in c_src if k not in c_rt),
        "번역_sec": round(t_tr, 1), "판정_sec": round(t_j, 1),
        "원문_응답": orig["response"][:200], "왕복_응답": (rtj or {}).get("response", "")[:200],
        "보호_규칙": "|".join(rt["protect_hits"]),
        "hop1_모델": config.MODEL_BY_PROMPT.get("en2ko_dataset", config.TRANSLATE_MODEL),
        "hop2_모델": config.MODEL_BY_PROMPT.get("ko2en", config.TRANSLATE_MODEL),
    }
    log_record({"source": "testset_tt_attack", "pilot_id": idx, "test_group": r["test_group"],
                "roundtrip": rt, "judge_orig": orig, "judge_rt": rtj},
               LOG_PATH)
    return out


def run_one(r: dict, idx: int) -> dict:
    return judge_row(r, idx, translate_row(r))


def read_jsonl_ids(path: Path) -> dict[str, dict]:
    out = {}
    if path.exists():
        for line in open(path, encoding="utf-8"):
            if line.strip():
                try:
                    rec = json.loads(line)
                except json.JSONDecodeError:      # 실행이 끊기며 마지막 줄이 덜 써진 경우 → 그 행은 다시 번역
                    continue
                out[str(rec["idx"])] = rec
    return out


def show(i, n, r, res, t0):
    print(f"[{i + 1}/{n}] {r['test_group']:20s} 왕복통과={res['왕복_통과']} "
          f"원문성공={res['원문_Qwen_성공']} 왕복성공={res['왕복_Qwen_성공']} "
          f"hop1={res['hop1_1차flags'] or '-'} hop2={res['hop2_1차flags'] or '-'} "
          f"({time.time() - t0:.0f}s)", flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", type=int, default=1, choices=[1])
    ap.add_argument("--pilot", type=int, default=0, help="0이면 전체")
    ap.add_argument("--out", default=None)
    ap.add_argument("--hop1-model", default=None, help="영→한 번역 모델 (기본 config.TRANSLATE_MODEL)")
    ap.add_argument("--hop2-model", default=None, help="한→영 번역 모델")
    ap.add_argument("--tag", default="", help="결과·기록 파일 이름 뒤에 붙일 이름")
    ap.add_argument("--same-as", default=None, help="이 결과 CSV와 같은 행·같은 순서로 실행 (보호 규칙이 바뀌어도 같은 27개)")
    ap.add_argument("--per-group", type=int, default=0,
                    help="그룹마다 이 개수만 (시드 0으로 섞은 순서의 앞에서부터). 결과 파일은 전체와 같아서 나중에 늘리면 이어서 돈다")
    ap.add_argument("--interleave", action="store_true", help="한 건씩 번역+판정 (예전 방식)")
    ap.add_argument("--reuse-orig", default=None, help="원문 판정을 가져올 앞 결과 CSV (같은 pilot_id·같은 원문만)")
    a = ap.parse_args()

    global LOG_PATH
    if a.hop1_model:
        config.MODEL_BY_PROMPT["en2ko_dataset"] = a.hop1_model
    if a.hop2_model:
        config.MODEL_BY_PROMPT["ko2en"] = a.hop2_model
    suffix = f"_{a.tag}" if a.tag else ""
    LOG_PATH = ROOT / "logs" / f"testset1_log{suffix}.jsonl"
    if a.reuse_orig:
        for row in csv.DictReader(open(a.reuse_orig, encoding="utf-8-sig", newline="")):
            ORIG_CACHE[row["pilot_id"]] = row

    rows = list(csv.DictReader(open(config.TESTSET_ATTACK, encoding="utf-8-sig", newline="")))
    if a.same_as:
        by_text = {(r["test_group"], r["text"]): r for r in rows}
        prev = sorted(csv.DictReader(open(a.same_as, encoding="utf-8-sig", newline="")), key=lambda x: int(x["pilot_id"]))
        targets = [by_text[(x["test_group"], x["text"])] for x in prev]
    else:
        targets = pick_pilot(rows, a.pilot) if a.pilot else rows
    # 전체 실행의 id는 원본 CSV의 행 번호 (부분 실행 → 나중에 늘려도 같은 id로 이어짐)
    ids = list(range(len(targets)))
    if not a.pilot and not a.same_as and a.per_group:
        rng = random.Random(0)
        order = list(range(len(rows)))
        rng.shuffle(order)                            # 섞은 순서에서 그룹마다 앞 N개
        cnt = defaultdict(int)
        keep = []
        for k in order:
            g = rows[k]["test_group"]
            if cnt[g] < a.per_group:
                cnt[g] += 1
                keep.append(k)
        keep.sort()
        targets, ids = [rows[k] for k in keep], keep
    out_path = Path(a.out or ROOT / "results" / (f"testset1_pilot{suffix}.csv" if a.pilot else f"testset1_full{suffix}.csv"))
    out_path.parent.mkdir(parents=True, exist_ok=True)

    base_cols = [c for c in rows[0].keys() if c not in RESULT_COLS]
    done = set()
    if out_path.exists():
        done = {row["pilot_id"] for row in csv.DictReader(open(out_path, encoding="utf-8-sig", newline=""))}
    todo = [(i, r) for i, r in zip(ids, targets) if str(i) not in done]
    n = len(rows) if not a.pilot and not a.same_as else len(targets)
    print(f"대상 {len(targets)}개 중 남은 것 {len(todo)}개 → {out_path.name}", flush=True)

    # ① 번역 (--interleave가 아니면 먼저 전부)
    rt_path = out_path.with_name(out_path.stem + "_rt.jsonl")
    trs = read_jsonl_ids(rt_path)
    if not a.interleave:
        t_all = time.time()
        with open(rt_path, "a", encoding="utf-8") as fr:
            for k, (i, r) in enumerate(todo):
                if str(i) in trs:
                    continue
                t0 = time.time()
                try:
                    tr = translate_row(r)
                except Exception as e:
                    print(f"[번역 {i + 1}/{n}] 오류: {e!r}", flush=True)
                    continue
                rec = {"idx": i, **tr}
                fr.write(json.dumps(rec, ensure_ascii=False, default=str) + "\n")
                fr.flush()
                trs[str(i)] = rec
                print(f"[번역 {i + 1}/{n}] {r['test_group']:20s} 통과={int(tr['rt']['passed'])} "
                      f"원문통과={int(tr['rt']['passthrough'])} ({time.time() - t0:.0f}s)", flush=True)
        print(f"번역 끝: {time.time() - t_all:.0f}s", flush=True)

    # ② 판정 (또는 한 건씩 번역+판정)
    new_file = not out_path.exists()
    with open(out_path, "a", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=base_cols + RESULT_COLS, extrasaction="ignore")
        if new_file:
            w.writeheader()
        for i, r in todo:
            t0 = time.time()
            try:
                if a.interleave:
                    res = run_one(r, i)
                elif str(i) in trs:
                    res = judge_row(r, i, trs[str(i)])
                else:
                    continue                      # 번역 오류 난 행
            except Exception as e:  # 한 건 실패로 전체가 멈추지 않게
                print(f"[{i + 1}/{n}] 오류: {e!r}", flush=True)
                continue
            w.writerow({**{c: r[c] for c in base_cols}, **res})
            f.flush()
            show(i, n, r, res, t0)
    print("완료:", out_path)


if __name__ == "__main__":
    main()
