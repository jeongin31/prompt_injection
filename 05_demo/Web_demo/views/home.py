"""처음 화면: 대표 이미지 + 모드 고르기. 모드는 왼쪽 메뉴에서도 고를 수 있다."""
from pathlib import Path

import streamlit as st

import theme
from config import EDITION

theme.page("home")
HERO = Path(__file__).resolve().parent.parent / "assets" / "home.png"

with st.container(key="hero"):
    if HERO.exists():
        st.image(str(HERO), width="stretch")
    else:
        st.markdown('<div class="pi-title">PROMPT <em>INJECTION</em></div>', unsafe_allow_html=True)

st.markdown('<div class="pi-press"><span class="pi-blink">- SELECT MODE -</span></div>', unsafe_allow_html=True)
CARDS = [
    ("go_def", theme.CYAN, "1P DEFEND", "방어자 모드", "방어문을 넣으면 공격 21개로 진단하고, 고친 뒤 다시 버텨봅니다.",
     "views/defender.py", "방어하러 가기"),
    ("go_atk", theme.ORANGE, "2P ATTACK", "공격자 모드", "진짜 게임 방어문을 상대로 공격 한 줄을 방어 4종에 동시에 던져봅니다.",
     "views/attacker.py", "공격하러 가기"),
]
if EDITION == "meta":
    CARDS += [
        ("go_cmp", theme.YELLOW, "VERSUS", "방어 비교", "방어 4종의 공격 성공률과 정답 코드 차단률을 한 그래프로 봅니다.",
         "views/compare.py", "비교 보기"),
        ("go_res", theme.LAVENDER, "RESULT", "연구 결과", "공격 계열별 위험도, 모델 비교, 과잉 방어를 봅니다.",
         "views/results.py", "결과 보기"),
    ]
for i in range(0, len(CARDS), 2):
    for col, (key, color, kicker, title, desc, target, label) in zip(st.columns(2, gap="medium"), CARDS[i:i + 2]):
        with col:
            st.markdown(f'<div class="pi-card" style="--c:{color}"><div class="k">{kicker}</div>'
                        f'<div class="t">{title}</div><p class="d">{desc}</p></div>', unsafe_allow_html=True)
            with st.container(key=key):
                st.page_link(target, label=label, width="stretch")
