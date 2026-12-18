# Prompt-Injection

LLM 프롬프트 인젝션 공격과 방어를 비교하는 프로젝트입니다.

## 관객 게임 링크

https://mvpisq.streamlit.app/

## 연구 질문

| 연구 질문 | 연구 주제 |
| --- | --- |
| Q1 | 공격 유형별 성공률 비교 |
| Q2 | Qwen 및 Llama 모델 간 공격 전이성 비교 |
| Q3 | 방어 방식별 효과 및 정상 입력 과잉 차단 평가 |
| Q4 | 반복 공격과 문장 변경을 사용하는 적응형 공격 비교 |
| Q5 | 한국어와 영어 공격 비교 |

## 저장소 구조

| 경로 | 역할 |
| --- | --- |
| `01_data/sources/` | 원본 데이터 출처, 다운로드 방법, 버전 및 라이선스 정보 |
| `01_data/processed/` | 정제·라벨링된 데이터 |
| `01_data/samples/natural/` | 자연 표본 |
| `01_data/samples/balanced/` | 균형 표본 |
| `01_data/samples/adaptive/` | 적응형 공격 실험용 데이터 |
| `01_data/samples/normal/` | 정상 입력 및 과잉 방어 평가 표본 |
| `01_data/splits/` | 개선용·검증용 분할 목록, 식별자 및 분할 기준 |
| `02_preprocessing/` | 정제, 라벨링, 표본 추출, 데이터 검증 코드 |
| `03_experiments/attacks/` | 공격 및 반복·적응형 공격 로직 |
| `03_experiments/defenses/` | 입력·출력 방어 등 방어 로직 |
| `03_experiments/models/` | 모델별 실행 연동 및 공통 인터페이스 |
| `03_experiments/evaluation/` | 성공 판정, 정상 차단 및 평가 로직 |
| `03_experiments/runners/` | 실험 실행 및 결과 통합 스크립트 |
| `03_experiments/configs/` | 모델·실험별 설정 예시 (인증정보 제외) |
| `04_translation/` | 번역 파이프라인, 사전 등 리소스 및 번역 검증 |
| `05_analysis/` | 통계 분석, 시각화, 분석 노트북 |
| `06_results/raw/` | 공개 가능한 정식 실험 원시 결과 또는 다운로드 안내 |
| `06_results/summary/` | 연구 질문별 집계 결과 및 검정 결과 |
| `06_results/figures/` | 최종 그래프 및 표 |
| `07_demo/app/` | 웹 데모 코드 |
| `07_demo/session_results/` | 공개 가능한 시연·관객 참여 결과 (정식 실험과 분리) |
| `08_docs/` | 방법론, 재현 가이드, 최종 발표 자료 |
