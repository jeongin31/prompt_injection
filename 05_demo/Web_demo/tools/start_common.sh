#!/usr/bin/env bash
# 공통 시작 스크립트 (Mac/리눅스). start_demo.sh / start_meta.sh 가 WEB_EDITION 을 정하고 부른다.
cd "$(dirname "$0")/.." || exit 1
PY=$(command -v python3 || command -v python) || { echo "[!] 파이썬이 없어요."; exit 1; }

echo "==== 1/5 Ollama 확인 ===="
if ! command -v ollama >/dev/null; then
  echo "[!] Ollama가 없어요. https://ollama.com/download 에서 설치 후 다시 실행하세요. 지금은 가짜 응답(MOCK)으로 켭니다."
else
  if ! ollama list >/dev/null 2>&1; then
    echo "    Ollama가 꺼져 있어서 켭니다..."
    (ollama serve >/dev/null 2>&1 &)
    for _ in $(seq 1 15); do ollama list >/dev/null 2>&1 && break; sleep 1; done
  fi
  echo "==== 2/5 모델 확인 ===="
  if ollama list | grep -q "qwen2.5:7b"; then echo "    qwen2.5:7b 있음"
  else echo "    qwen2.5:7b 가 없어서 받습니다 (약 4.7GB, 처음 한 번만)..."; ollama pull qwen2.5:7b; fi
  if ollama list | grep -q "exaone3.5:7.8b"; then echo "    exaone3.5:7.8b 있음"
  else
    echo "    번역 모델 exaone3.5:7.8b 가 없어요. 없으면 Qwen이 대신 번역합니다."
    read -r -t 15 -p "    지금 받을까요? (약 4.8GB) [y/N, 15초 뒤 건너뜀] " ans || true; echo
    [[ "$ans" =~ ^[Yy]$ ]] && ollama pull exaone3.5:7.8b
  fi
fi

echo "==== 3/5 파이썬 패키지 확인 ===="
PYVER=$("$PY" -c 'import sys; print("%d.%d" % sys.version_info[:2])')
echo "    파이썬 $PYVER"
case "$PYVER" in 3.14|3.15|3.16)
  echo "[!] 파이썬 $PYVER 는 아주 새 버전이라 진짜 입력 필터(torch) 설치가 안 될 수 있어요. 발표 PC에는 3.12 또는 3.13을 권해요.";;
esac
if ! "$PY" -c "import streamlit, pandas, numpy, altair, requests, sklearn, scipy, joblib, pyarrow, gspread" 2>/dev/null; then
  echo "    필요한 패키지를 설치합니다 (처음 한 번만, 몇 분)..."
  if ! "$PY" -m pip install -r requirements.txt; then
    echo "[!] 패키지 설치가 실패했어요. 바로 위 마지막 몇 줄이 이유예요. Enter를 누르면 그래도 계속 진행해요."
    read -r _ || true
  fi
fi

echo "==== 4/5 진짜 입력 필터 준비 (protectai deberta, 팀 실험과 같은 것) ===="
if ! "$PY" -c "import torch, transformers, sentencepiece" 2>/dev/null; then
  echo "    torch와 transformers를 설치합니다 (처음 한 번만, 몇 분)..."
  "$PY" -m pip install torch || echo "[!] torch 설치 실패. 바로 위 마지막 줄이 이유예요. 웹은 흉내 필터로 켜져요."
  "$PY" -m pip install -r requirements-filter.txt || echo "[!] transformers 설치 실패. 바로 위 마지막 줄이 이유예요."
fi
echo "    필터 모델을 불러옵니다 (처음 한 번은 Hugging Face에서 약 0.7GB)..."
"$PY" -c "import sys; sys.path.insert(0, 'team'); import input_filter as f; f.get_filter(); print('    filter OK')" \
  || echo "[!] 필터를 못 불러왔어요. 바로 위 마지막 줄이 이유예요 (No module named torch = 설치 실패, ConnectionError/huggingface = 인터넷 문제). 웹은 흉내 필터로 켜지고 화면 FILTER 상자에 이유가 나와요."

echo "==== 5/5 점검 후 실행 ($WEB_EDITION) ===="
"$PY" check_engine.py
exec "$PY" -m streamlit run app.py
