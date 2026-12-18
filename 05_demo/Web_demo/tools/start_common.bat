@echo off
rem 공통 시작 스크립트. start_demo.bat / start_meta.bat 이 WEB_EDITION 을 정하고 부른다.
chcp 65001 >nul
cd /d "%~dp0\.."
set PY=python
where python >nul 2>nul || set PY=py
where %PY% >nul 2>nul || (echo [!] 파이썬이 없어요. https://www.python.org/downloads/ 에서 설치하세요. & pause & exit /b 1)

echo ==== 1/5 Ollama 확인 ====
where ollama >nul 2>nul
if errorlevel 1 (
  echo [!] Ollama가 설치돼 있지 않아요. 브라우저에서 설치 페이지를 엽니다. 설치 후 이 파일을 다시 실행하세요.
  echo     지금은 가짜 응답 MOCK 으로 켭니다.
  start "" https://ollama.com/download
  goto deps
)
ollama list >nul 2>nul
if errorlevel 1 (
  echo     Ollama가 꺼져 있어서 켭니다...
  start "" /min ollama serve
  timeout /t 6 /nobreak >nul
)

echo ==== 2/5 모델 확인 ====
ollama list | findstr /c:"qwen2.5:7b" >nul
if errorlevel 1 (
  echo     qwen2.5:7b 가 없어서 받습니다. 약 4.7GB, 처음 한 번만...
  ollama pull qwen2.5:7b
) else (
  echo     qwen2.5:7b 있음
)
ollama list | findstr /c:"exaone3.5:7.8b" >nul
if errorlevel 1 (
  echo     번역 모델 exaone3.5:7.8b 가 없어요. 없으면 Qwen이 대신 번역합니다.
  choice /c yn /t 15 /d n /m "    지금 받을까요? 약 4.8GB, 15초 안에 안 누르면 건너뜀"
  if not errorlevel 2 ollama pull exaone3.5:7.8b
) else (
  echo     exaone3.5:7.8b 있음
)

:deps
echo ==== 3/5 파이썬 패키지 확인 ====
set PYVER=
for /f "tokens=2" %%v in ('%PY% --version 2^>^&1') do set PYVER=%%v
echo     파이썬 %PYVER%
echo %PYVER%| findstr /b /l "3.14 3.15 3.16" >nul
if not errorlevel 1 (
  echo [!] 파이썬 %PYVER% 는 아주 새 버전이라 진짜 입력 필터 torch 설치가 안 될 수 있어요.
  echo     발표 PC에는 3.12 또는 3.13을 권해요: https://www.python.org/downloads/
  echo     그래도 계속 진행합니다...
)
%PY% -c "import streamlit, pandas, numpy, altair, requests, sklearn, scipy, joblib, pyarrow, gspread" >nul 2>nul
if errorlevel 1 (
  echo     필요한 패키지를 설치합니다. 처음 한 번만, 몇 분 걸려요...
  %PY% -m pip install -r requirements.txt
  if errorlevel 1 (
    echo.
    echo [!] 패키지 설치가 실패했어요. 바로 위 빨간 글씨의 마지막 몇 줄이 이유예요. 사진으로 찍어 보내 주세요.
    echo     아무 키나 누르면 그래도 계속 진행해요. 일부 기능이 안 될 수 있어요.
    pause >nul
  )
)

echo ==== 4/5 진짜 입력 필터 준비 (protectai deberta, 팀 실험과 같은 것) ====
%PY% -c "import torch, transformers, sentencepiece" >nul 2>nul
if errorlevel 1 (
  echo     torch CPU판과 transformers를 설치합니다. 처음 한 번만, 몇 분 걸려요...
  %PY% -m pip install torch --index-url https://download.pytorch.org/whl/cpu
  if errorlevel 1 echo [!] torch 설치 실패. 바로 위 빨간 글씨 마지막 줄이 이유예요. 웹은 흉내 필터로 켜져요.
  %PY% -m pip install -r requirements-filter.txt
  if errorlevel 1 echo [!] transformers 설치 실패. 바로 위 빨간 글씨 마지막 줄이 이유예요.
)
echo     필터 모델을 불러옵니다. 처음 한 번은 Hugging Face에서 약 0.7GB를 받아요...
%PY% -c "import sys; sys.path.insert(0, 'team'); import input_filter as f; f.get_filter(); print('    filter OK')"
if errorlevel 1 (
  echo.
  echo [!] 필터를 못 불러왔어요. 바로 위 마지막 줄이 이유예요.
  echo     No module named torch 같은 말이면 설치 실패, ConnectionError나 huggingface가 보이면 인터넷 접속 문제예요.
  echo     웹은 흉내 필터로 켜지고, 화면 노란 FILTER 상자에 같은 이유가 나와요.
)

echo ==== 5/5 점검 후 실행 (%WEB_EDITION%) ====
%PY% check_engine.py
%PY% -m streamlit run app.py
pause
