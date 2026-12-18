"""큰 화면용 순위표 (발표장 스크린에 띄워 두기). 10초마다 저절로 새로 고침."""
import streamlit as st

import leaderboard as LB
import theme

theme.page("game")
st.markdown('<div class="g-logo">TRICK THE GUARD</div><div class="g-logo-kr">경비원을 속여라 · 실시간 순위</div>',
            unsafe_allow_html=True)


@st.fragment(run_every=10)
def board():
    t = LB.top(20)
    if len(t):
        theme.high_scores([(r.player, int(r.stages), int(r.score), float(r.time_sec)) for r in t.itertuples()], big=True)
    else:
        st.markdown('<div class="pi-press"><span class="pi-blink">WAITING FOR PLAYERS…</span></div>', unsafe_allow_html=True)
    st.caption(f"10초마다 새로 고침 · 저장: {LB.where()} · 점수 같으면 고른 시간 짧은 순"
               + (f" · {LB.error()}" if LB.error() else ""))


board()
