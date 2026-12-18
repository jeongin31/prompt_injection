"""관객 게임 공유판 (streamlit.app 배포용, GPU·Ollama 필요 없음).

    streamlit run game_app.py
게임 결과는 data/game_results.csv · data/game_stages.json (tools/precompute_game.py 로 미리 만든 것)을 읽기만 한다.
순위표는 구글 시트(.streamlit/secrets.toml)가 있으면 시트에, 없으면 logs/game_scores.db 에 저장.
"""
import streamlit as st

st.set_page_config(page_title="경비원을 속여라", page_icon="assets/home.png", layout="wide")
st.navigation([
    st.Page("views/game.py", title="관객 게임", icon=":material/sports_esports:", default=True),
    st.Page("views/scoreboard.py", title="순위표 (큰 화면)", icon=":material/leaderboard:"),
]).run()
