"""실행
  전체판(meta, 기본):  streamlit run app.py            → 처음 화면·방어자·공격자·방어 비교·연구 결과·실행 기록
  발표 시연판(demo):   WEB_EDITION=demo streamlit run app.py   (Windows: start_demo.bat, Mac: ./start_demo.sh)
                        → 처음 화면·방어자·공격자만, 미리 돌린 결과 쓰기 기본 켬
  관객 게임 공유판:     streamlit run game_app.py
Ollama 에 qwen2.5:7b 가 있으면 진짜 엔진, 없으면 가짜 응답 (화면에서 모델 받기 가능)
"""
import streamlit as st

from config import EDITION

st.set_page_config(page_title="Prompt Injection 데모", page_icon="assets/home.png", layout="wide")

pages = [
    st.Page("views/home.py", title="처음 화면", icon=":material/home:", default=True),
    st.Page("views/defender.py", title="방어자 모드", icon=":material/shield:"),
    st.Page("views/attacker.py", title="공격자 모드", icon=":material/swords:"),
]
if EDITION == "meta":
    pages += [
        st.Page("views/compare.py", title="방어 비교", icon=":material/balance:"),
        st.Page("views/results.py", title="연구 결과", icon=":material/insights:"),
        st.Page("views/records_view.py", title="실행 기록", icon=":material/receipt_long:"),
    ]
st.navigation(pages).run()
