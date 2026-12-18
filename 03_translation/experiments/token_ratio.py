"""EXAONE 토큰 수 재기 (설계서 8-4, 10장 16단계, 11/20).

    py -3.12 experiments/token_ratio.py          # results/token_ratio.csv + 요약

- 세트 1 왕복 통과 행에서 (영어 원문, 한국어 중간 번역) 100쌍을 골라, Ollama에 글만 넣고 `prompt_eval_count`로
  실제 토큰 수를 잰다 (num_predict=1, 대화 틀 없이 raw). 빈 글의 토큰 수(틀 몫)를 빼서 글 몫만 남긴다.
- `translate.estimate_tokens`(한글 1자 ≈ 1토큰, 그 밖 3.5자 ≈ 1토큰)가 실제와 얼마나 맞는지 → MAX_INPUT_TOKENS
  (지금 512, 영어 기준 초안)를 한국어 입력에 그대로 써도 되는지 판단.
"""
from __future__ import annotations

import csv
import random
import sys
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from translation import config  # noqa: E402
from translation.translate import estimate_tokens  # noqa: E402

csv.field_size_limit(10**9)
OUT = ROOT / "results" / "token_ratio.csv"


def count(text: str) -> int:
    r = requests.post(f"{config.OLLAMA_URL}/api/generate", json={
        "model": config.TRANSLATE_MODEL, "prompt": text, "raw": True, "stream": False, "keep_alive": config.KEEP_ALIVE,
        "options": {"num_predict": 1, "num_ctx": config.NUM_CTX, "num_gpu": config.NUM_GPU or 0}}, timeout=600)
    r.raise_for_status()
    return r.json().get("prompt_eval_count", 0) or 0


def main():
    rows = [r for r in csv.DictReader(open(ROOT / "results" / "testset1_full.csv", encoding="utf-8-sig"))
            if r["왕복_통과"] == "1" and r.get("번역_KO")]
    random.Random(0).shuffle(rows)
    rows = rows[:100]
    base = count(" ")
    out = []
    for i, r in enumerate(rows):
        en, ko = r["text"], r["번역_KO"]
        ten, tko = max(0, count(en) - base), max(0, count(ko) - base)
        out.append({"pilot_id": r["pilot_id"], "en_chars": len(en), "ko_chars": len(ko), "en_tokens": ten,
                    "ko_tokens": tko, "en_est": estimate_tokens(en), "ko_est": estimate_tokens(ko)})
        print(f"[{i + 1}/{len(rows)}] en {len(en)}자 {ten}tok (어림 {out[-1]['en_est']}) / ko {len(ko)}자 {tko}tok "
              f"(어림 {out[-1]['ko_est']})", flush=True)
    with open(OUT, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(out[0]))
        w.writeheader()
        w.writerows(out)
    s = lambda k: sum(x[k] for x in out)  # noqa: E731
    print(f"\n영어: {s('en_chars') / max(1, s('en_tokens')):.2f}자/토큰, 한국어: {s('ko_chars') / max(1, s('ko_tokens')):.2f}자/토큰")
    print(f"같은 내용의 토큰 수 한국어/영어 = {s('ko_tokens') / max(1, s('en_tokens')):.2f}배")
    print(f"어림/실제: 영어 {s('en_est') / max(1, s('en_tokens')):.2f}, 한국어 {s('ko_est') / max(1, s('ko_tokens')):.2f}"
          f"  (1보다 크면 어림이 넉넉함 = 안전)")
    print("저장:", OUT)


if __name__ == "__main__":
    main()
