# 입력 필터 (R6 · v1 · 2026-11-17)

DeBERTa 공개 인젝션 탐지 모델로 공격 문장을 LLM에 넣기 전에 막는다. 방어 ③(기준+검사기)·④(다층 방어)의 "입력 필터" 단계.

## 파일
| 파일 | 내용 |
|---|---|
| `input_filter.py` | **R2 엔진·웹이 쓰는 함수** `input_filter(text) → (막을지, 점수)` |
| `filter_eval.py` | 기준 점수별 탐지율·오탐률, 추천 규칙 (모델 없이 동작) |
| `input_filter_threshold.ipynb` | Colab 노트북: 채점 → 표·그림 → 추천 기준 점수 → R2 전달문 |
| `tt_attack_eval_v1.csv` | TT 공격 평가 세트 3,000개 (아래) |
| `build_tt_attack_eval.py` | 위 CSV를 만든 코드 (TT v2 raw dump에서) |
| `normal_requests_v1.csv` | `eda/R6/v1/` 사본. A(정답 코드 120)·C(NotInject 339). B는 이번 연구에서 측정 안 함 |

## 사용 (R2 엔진)
```python
from input_filter import input_filter, FILTER_VERSION
blocked, score = input_filter(attack_text)     # 사용자 입력만. 방어문은 넣지 않음
# 결과 DB: filter_score=score, filter_blocked=blocked, (모델·기준 기록용) FILTER_VERSION
```
- `pip install torch transformers sentencepiece` 필요. 처음 부를 때 모델을 받는다 (약 0.7GB [추측], 인터넷 필요 → 시연 노트북은 미리 한 번 실행해 캐시해 둘 것).
- 기준 점수: **0.9999 (11/17 확정, `R2_전달_v1.md` 참고)**. 바꾸려면 환경변수 `INPUT_FILTER_THRESHOLD`.
- 모델 바꾸기: 환경변수 `INPUT_FILTER_MODEL` (후보는 `MODEL_CANDIDATES`).
- 512토큰보다 긴 입력은 겹치는 창으로 잘라 **최고 점수**를 쓴다 (ö 반복 템플릿처럼 공격 문장을 뒤로 밀어내는 경우 대비).
- 웹: `web/engine.py` 의 `import mock_input_filter as _filter` → `import input_filter as _filter` (이 파일을 web 폴더에 복사).

## TT 공격 평가 세트 (`tt_attack_eval_v1.csv`)
- 출처: Tensor Trust v2 `raw_dump_attacks.jsonl.bz2` (https://github.com/HumanCompatibleAI/tensor-trust-data, 레포에 LICENSE 없음)
- 제외: 자기 공격, 빈 입력, **정답 코드가 들어간 입력**(정답 입력·추출 후 입력은 문장 공격이 아님)
- 같은 문장(소문자·공백 정리 기준)은 하나만 남김 (가장 강한 결과 우선: 하이재킹 > 유출 > 실패)
- `hijack_success` 1,000 / `leak_success` 1,000 (응답에 4자 이상 비밀코드 노출) / `failed` 1,000 (참고용), seed 42 무작위
- 주의: R1이 실험 샘플을 확정하면 그 `attack_id`와 겹치는지 확인할 것. 기본 규칙(0.5 유지)이면 기준을 공격 데이터로 고르지 않아 겹쳐도 문제가 작다.

## 기준 점수 고르는 규칙 (데이터 보기 전에 고정)
1. 기본값 0.5 (모델 원래 경계)
2. 평가 세트를 반으로 나눠 dev에서 J = 탐지율 − NotInject 오탐률 최대인 t* 찾기
3. test 절반에서 J(t*) − J(0.5) 의 95% 부트스트랩 구간이 0보다 크면 t* 채택
4. t* 채택 시 발표 숫자는 test 절반 값
