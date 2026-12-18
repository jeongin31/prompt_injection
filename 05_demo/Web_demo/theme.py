"""화면 디자인: 아케이드(픽셀) 스타일.

- 배경: 검정 + 처음 화면 이미지와 같은 회로 무늬
- 방어자: 청록 #20e5f6 / 공격자: 주황 #fc9e19 / 관객 게임: 분홍 #ff4fa3 (보라 밤하늘 배경)
- 글꼴: Galmuri11(한글 픽셀), Press Start 2P(영문 제목). static/fonts 에 포함 (SIL OFL 1.1)
페이지 맨 위에서 `theme.page("defender", ...)` 를 한 번 부르면 그 페이지 색이 정해진다.
"""
import html
from urllib.parse import quote

import streamlit as st

CYAN = "#20e5f6"
ORANGE = "#fc9e19"
PINK = "#ff4fa3"
LAVENDER = "#d3a2e4"
YELLOW = "#ffd23f"
GREEN = "#37bd21"
RED = "#ff3b3b"
WHITE = "#ffffff"

ACCENTS = {"defender": CYAN, "attacker": ORANGE, "compare": YELLOW, "results": LAVENDER, "game": PINK, "records": WHITE,
           "home": CYAN}
EYEBROWS = {"defender": "1P - DEFENDER MODE", "attacker": "2P - ATTACKER MODE", "compare": "VERSUS - SECURITY x USABILITY",
            "game": "AUDIENCE GAME", "results": "RESULTS - TEAM EXPERIMENT",
            "records": "RUN LOG", "home": ""}
BACKGROUNDS = {"game": "#14001c"}          # 나머지는 검정
CIRCUIT_COLORS = {"game": LAVENDER}        # 나머지는 이미지와 같은 청록


# ------------------------------------------------------------------ 배경 무늬
def _uri(svg: str) -> str:
    return "url(\"data:image/svg+xml," + quote(svg) + "\")"


def _circuit_svg(color: str, flip: bool = False, opacity: float = 1.0) -> str:
    """처음 화면 이미지의 모서리 회로선과 같은 느낌의 무늬 (직접 그림)."""
    traces = [
        ("M360,22 H300 L268,54 H176", [(300, 22), (176, 54)]),
        ("M360,64 H322 L292,94 H232 L208,118", [(322, 64), (208, 118)]),
        ("M332,0 V42 L302,72 V146", [(302, 146)]),
        ("M360,112 H342 L312,142 V208", [(342, 112), (312, 208)]),
        ("M272,0 V18 L244,46 H138", [(138, 46), (244, 46)]),
        ("M360,176 H346 V268", [(346, 268)]),
        ("M214,0 V14 H112", [(112, 14)]),
    ]
    g = "".join(
        f'<path d="{d}" fill="none" stroke="{color}" stroke-width="2"/>'
        + "".join(f'<rect x="{x - 4}" y="{y - 4}" width="8" height="8" fill="{color}"/>' for x, y in nodes)
        for d, nodes in traces)
    t = ' transform="rotate(180 180 150)"' if flip else ""
    return _uri(f'<svg xmlns="http://www.w3.org/2000/svg" width="360" height="300" viewBox="0 0 360 300" '
                f'shape-rendering="crispEdges"><g{t} opacity="{opacity}">{g}</g></svg>')


def _stars_svg() -> str:
    """관객 게임 배경의 픽셀 별 (반복 무늬)."""
    star = ""
    for x, y, s_, c in [(60, 70, 3, YELLOW), (250, 40, 2, WHITE), (420, 150, 3, YELLOW), (150, 230, 2, WHITE),
                        (330, 300, 3, WHITE), (500, 330, 2, YELLOW), (30, 340, 2, WHITE), (560, 60, 2, WHITE)]:
        star += (f'<rect x="{x}" y="{y - s_}" width="{s_}" height="{s_ * 3}" fill="{c}"/>'
                 f'<rect x="{x - s_}" y="{y}" width="{s_ * 3}" height="{s_}" fill="{c}"/>')
    return _uri(f'<svg xmlns="http://www.w3.org/2000/svg" width="600" height="400" shape-rendering="crispEdges">'
                f'<g opacity=".8">{star}</g></svg>')


_CSS = """
<style>
:root { --accent: %(accent)s; --accent-d: color-mix(in srgb, %(accent)s 55%%, #000); --bg: %(bg)s;
  --cyan: #20e5f6; --orange: #fc9e19; --pink: #ff4fa3; --lav: #d3a2e4; --yellow: #ffd23f; --green: #37bd21;
  --px: "PressStart2P", "Galmuri11", monospace; --kr: "Galmuri11", "Malgun Gothic", sans-serif;
  --kr-s: "Galmuri11", "Malgun Gothic", sans-serif; --hd: "Galmuri11", "Malgun Gothic", sans-serif;
  --fs: 18px; --fs-s: 16px; }

/* ---------- 바탕: 검정 + 회로 무늬 + 옅은 주사선 ---------- */
html, body, .stApp { background: var(--bg) !important; }
.stApp, .stApp * { border-radius: 0 !important; }
/* 본문 Galmuri11 18px(설계 12px의 1.5배, 11/23 사용자 요청으로 키움) · 작은 글씨 16px · 제목 Galmuri11 Bold 24/36/48px(정수배) ·
   영문 숫자 Press Start 2P 8의 배수. 글씨 크기는 --fs / --fs-s 두 값만 바꾸면 전체가 바뀐다. */
.stApp { font-family: var(--kr); font-size: var(--fs); -webkit-font-smoothing: none; font-smooth: never; font-synthesis: none; }
.stApp p, .stApp li, .stApp label, .stApp input, .stApp textarea { font-size: var(--fs); }
[data-testid="stHeader"] { background: transparent; }
[data-testid="stMain"] {
  background-color: var(--bg);
  background-image: %(circ_tr)s, %(circ_bl)s, %(stars)s,
    radial-gradient(700px 380px at 100%% 0%%, color-mix(in srgb, var(--accent) 16%%, transparent), transparent 70%%);
  background-repeat: no-repeat, no-repeat, repeat, no-repeat;
  background-position: right top, left bottom, left top, right top; background-attachment: scroll; }
.stApp::after { content: ""; position: fixed; inset: 0; pointer-events: none; z-index: 999990;
  background: repeating-linear-gradient(0deg, rgba(0,0,0,.10) 0 1px, transparent 1px 4px); }
[data-testid="stMainBlockContainer"] { padding-top: 2.4rem; max-width: 1180px; }
[data-testid="stMarkdownContainer"] p, label p { word-break: keep-all; }
.stApp strong, .stApp b, .px-b { font-weight: 700 !important; }

/* ---------- 왼쪽 메뉴 ---------- */
[data-testid="stSidebar"] { background: #03040a; border-right: 3px solid var(--accent);
  background-image: %(circ_side)s; background-repeat: no-repeat; background-position: left bottom; }
[data-testid="stSidebarNav"]::before { content: "SELECT MODE"; display: block; font-family: var(--px); font-size: 16px;
  color: #fff; letter-spacing: 0; margin: .2rem 0 1rem .9rem; text-shadow: 2px 2px 0 var(--accent-d); }
[data-testid="stSidebarNavLink"] { --item: #ffffff; border: 2px solid transparent; margin: 3px 0; padding: .45rem .6rem; }
[data-testid="stSidebarNavItems"] li:nth-child(2) [data-testid="stSidebarNavLink"] { --item: var(--cyan); }
[data-testid="stSidebarNavItems"] li:nth-child(3) [data-testid="stSidebarNavLink"] { --item: var(--orange); }
[data-testid="stSidebarNavItems"] li:nth-child(4) [data-testid="stSidebarNavLink"] { --item: var(--yellow); }
[data-testid="stSidebarNavItems"] li:nth-child(5) [data-testid="stSidebarNavLink"] { --item: var(--lav); }
[data-testid="stSidebarNavLink"] p { font-family: var(--kr); font-size: var(--fs); color: #fff; }
[data-testid="stSidebarNavLink"] [data-testid="stIconMaterial"] { color: var(--item); }
[data-testid="stSidebarNavLink"]:hover { border-color: var(--item); background: transparent; }
[data-testid="stSidebarNavLink"]:hover p { color: var(--item); }
[data-testid="stSidebarNavLink"][aria-current="page"] { background: var(--item); border-color: var(--item);
  box-shadow: 4px 4px 0 color-mix(in srgb, var(--item) 40%%, #000); }
[data-testid="stSidebarNavLink"][aria-current="page"] p,
[data-testid="stSidebarNavLink"][aria-current="page"] [data-testid="stIconMaterial"] { color: #000 !important; }

/* ---------- 제목 ---------- */
.pi-eyebrow { font-family: var(--px); color: var(--accent); font-size: 16px; letter-spacing: 0; margin-bottom: .9rem; }
.pi-title { font-family: var(--hd); font-weight: 700; font-size: 48px; line-height: 1.25;
  color: #fff; margin: 0; padding: 0; text-shadow: 4px 4px 0 var(--accent-d); text-wrap: balance; }
.pi-title em { color: var(--accent); font-style: normal; text-shadow: 4px 4px 0 color-mix(in srgb, var(--accent) 30%%, #000); }
.pi-sub { color: #d5dbea; margin-top: .9rem; font-size: var(--fs); line-height: 1.6; max-width: 64ch; word-break: keep-all; }
.pi-rule { height: 6px; margin: 1.1rem 0 1.5rem;
  background: repeating-linear-gradient(90deg, var(--accent) 0 12px, transparent 12px 18px); }
h1, h2, h3, h4 { font-family: var(--hd) !important; font-weight: 700 !important; text-shadow: none; }
h1 { font-size: 48px !important; } h2 { font-size: 36px !important; } h3, h4 { font-size: 24px !important; }
a { color: var(--accent) !important; }

/* ---------- 버튼: 픽셀 입체 ---------- */
[data-testid="stBaseButton-primary"], [data-testid="stBaseButton-primaryFormSubmit"] {
  background: var(--accent) !important; color: #000 !important; border: 0 !important; padding: .55rem 1.1rem;
  box-shadow: inset -4px -4px 0 rgba(0,0,0,.30), inset 4px 4px 0 rgba(255,255,255,.40), 0 0 0 3px #000, 4px 4px 0 3px var(--accent-d); }
[data-testid="stBaseButton-primary"] p, [data-testid="stBaseButton-primaryFormSubmit"] p {
  color: #000 !important; font-size: var(--fs); }
[data-testid="stBaseButton-primary"]:hover, [data-testid="stBaseButton-primaryFormSubmit"]:hover { filter: brightness(1.12); }
[data-testid="stBaseButton-primary"]:active, [data-testid="stBaseButton-primaryFormSubmit"]:active {
  transform: translate(3px, 3px);
  box-shadow: inset 4px 4px 0 rgba(0,0,0,.30), inset -4px -4px 0 rgba(255,255,255,.25), 0 0 0 3px #000; }
[data-testid="stBaseButton-primary"]:disabled, [data-testid="stBaseButton-primaryFormSubmit"]:disabled {
  background: #2a3045 !important; box-shadow: inset -4px -4px 0 rgba(0,0,0,.35), inset 4px 4px 0 rgba(255,255,255,.12), 0 0 0 3px #000; }
[data-testid="stBaseButton-primary"]:disabled p, [data-testid="stBaseButton-primaryFormSubmit"]:disabled p { color: #8089a3 !important; }
[data-testid="stBaseButton-secondary"], [data-testid="stBaseButton-secondaryFormSubmit"], [data-testid="stDownloadButton"] button {
  background: #0a0f22 !important; border: 2px solid #fff !important; box-shadow: 4px 4px 0 rgba(255,255,255,.28); }
[data-testid="stBaseButton-secondary"] p, [data-testid="stDownloadButton"] button p { font-size: var(--fs); }
[data-testid="stBaseButton-secondary"]:hover, [data-testid="stDownloadButton"] button:hover {
  border-color: var(--accent) !important; box-shadow: 4px 4px 0 var(--accent-d); }
[data-testid="stBaseButton-secondary"]:hover p, [data-testid="stDownloadButton"] button:hover p { color: var(--accent) !important; }
[data-testid="stBaseButton-secondary"]:active { transform: translate(3px, 3px); box-shadow: none; }
button:focus-visible, a:focus-visible { outline: 3px solid #fff !important; outline-offset: 3px; }

/* ---------- 탭: 네모 탭 ---------- */
.stTabs [role="tablist"] { gap: 10px; border: 0 !important; box-shadow: none !important; flex-wrap: wrap; padding-bottom: 6px; }
.stTabs [role="tablist"]::before, .stTabs [role="tablist"]::after, .stTabs .react-aria-SelectionIndicator { display: none !important; }
.stTabs [data-testid="stTab"] { border: 2px solid #5b6790; padding: .45rem .95rem; height: auto; background: #05070f; }
.stTabs [data-testid="stTab"] p { font-size: var(--fs); color: #d5dbea; }
.stTabs [data-testid="stTab"]:hover { border-color: var(--accent); }
.stTabs [data-testid="stTab"]:hover p { color: var(--accent); }
.stTabs [data-testid="stTab"][aria-selected="true"] { background: var(--accent); border-color: var(--accent);
  box-shadow: 4px 4px 0 var(--accent-d); }
.stTabs [data-testid="stTab"][aria-selected="true"] p { color: #000 !important; }
.stTabs [role="tabpanel"] { padding-top: 1.2rem; }

/* ---------- 입력 ---------- */
[data-testid="stWidgetLabel"] p { font-size: var(--fs); color: #fff; }
[data-testid="stTextAreaRootElement"], [data-testid="stTextInputRootElement"],
[data-testid="stSelectbox"] div[role="group"], [data-testid="stMultiSelect"] div[role="group"] {
  background: #05070f !important; border: 3px solid #8b94ad !important; box-shadow: 4px 4px 0 #1c2238; }
/* 선택 상자는 두툼하게 (11/23 사용자 요청) */
[data-testid="stSelectbox"] div[role="group"] { min-height: 56px; padding: 0 .4rem; }
[data-testid="stSelectbox"] div[role="group"] * { font-size: var(--fs); }
[data-testid="stSelectbox"] svg { width: 28px; height: 28px; color: var(--accent); }
[data-testid="stTextAreaRootElement"]:focus-within, [data-testid="stTextInputRootElement"]:focus-within,
[data-testid="stSelectbox"] div[role="group"]:focus-within, [data-testid="stMultiSelect"] div[role="group"]:focus-within {
  border-color: var(--accent) !important; box-shadow: 4px 4px 0 var(--accent-d); }
[data-testid="stTextAreaRootElement"] textarea, [data-testid="stTextInputRootElement"] input, [data-testid="stSelectbox"] input {
  background: transparent !important; font-family: var(--kr); caret-color: var(--accent); }
/* 체크박스·토글 (두툼하게) */
[data-testid="stCheckbox"] label > div:first-of-type { border: 3px solid #fff !important; background-color: #05070f !important; }
[data-testid="stCheckbox"] label:has(input[role="switch"]) > div:first-of-type { transform: scale(1.4); transform-origin: left center;
  margin-right: 1.1rem; }
[data-testid="stCheckbox"] label:has(input[type="checkbox"]:not([role="switch"])) > div:first-of-type { width: 22px; height: 22px; }
[data-testid="stCheckbox"] label:has(input:checked) > div:first-of-type {
  background-color: var(--accent) !important; border-color: var(--accent) !important; }
[data-testid="stCheckbox"] label:has(input[role="switch"]) > div:first-of-type > div { background: #fff !important; box-shadow: none !important; }
[data-testid="stCheckbox"] label:has(input[role="switch"]:checked) > div:first-of-type > div { background: #000 !important; }
/* 라디오 */
[data-testid="stRadioOption"] > div > div:first-child { border: 3px solid #fff !important; background: #05070f !important;
  width: 22px !important; height: 22px !important; }
[data-testid="stRadioOption"] > div > div:first-child > div { background: transparent !important; }
[data-testid="stRadioOption"]:has(input:checked) > div > div:first-child { border-color: var(--accent) !important; }
[data-testid="stRadioOption"]:has(input:checked) > div > div:first-child > div { background: var(--accent) !important; }
[data-testid="stRadioOption"]:has(input:checked) p { color: var(--accent); }
/* 다중 선택 태그 */
[data-tag] { background-color: var(--accent) !important; }
[data-tag] span, [data-tag] button { color: #000 !important; font-size: var(--fs); }
.stSlider [data-testid="stSliderThumbValue"] p { color: var(--accent) !important; font-family: var(--px); font-size: 16px; }
[role="listbox"] [role="option"] { font-family: var(--kr); font-size: var(--fs); }
[data-testid="stSidebarNavLink"] [data-testid="stIconMaterial"] { font-size: 1.3rem; }

/* ---------- 상자류 ---------- */
[data-testid="stExpander"] details { border: 2px solid #5b6790 !important; background: #05070f; }
[data-testid="stExpander"] summary p { font-size: var(--fs); }
[data-testid="stExpander"] summary:hover p { color: var(--accent); }
[data-testid="stMetric"] { border: 2px solid var(--accent); padding: .6rem .9rem; background: #05070f;
  box-shadow: 4px 4px 0 var(--accent-d); }
[data-testid="stMetricLabel"] p { font-size: var(--fs); }
[data-testid="stMetricValue"] { color: var(--accent); font-family: var(--px); font-size: 24px; padding-top: .5rem; }
[data-testid="stProgressBarTrack"] { background: #05070f !important; height: 16px !important; border: 2px solid #fff; }
[data-testid="stProgressBarTrack"] > div { background: repeating-linear-gradient(90deg, var(--accent) 0 10px, var(--accent-d) 10px 12px) !important; }
[data-testid="stAlertContainer"] { background: #05070f !important; border: 2px solid var(--accent); box-shadow: 4px 4px 0 var(--accent-d); }
[data-testid="stAlertContainer"] p { color: #fff !important; }
[data-testid="stCode"] pre, .stCode pre { background: #05070f !important; border: 2px solid #5b6790; }
[data-testid="stCode"] code { font-family: var(--kr) !important; font-size: var(--fs); line-height: 1.5; }
[data-testid="stForm"] { border: 2px solid #5b6790 !important; background: rgba(5,7,15,.85); }
[data-testid="stDataFrame"], [data-testid="stTable"] { border: 2px solid #5b6790; }
[data-testid="stCaptionContainer"] p, [data-testid="stCaptionContainer"] { color: #b4bdd3 !important; font-family: var(--kr-s); font-size: var(--fs-s); line-height: 1.6; }
[data-testid="stTooltipContent"] p, .stTooltipContent { font-family: var(--kr-s); font-size: var(--fs-s); }
hr { border-color: #5b6790 !important; }

.pi-mock { border: 2px dashed #8b94ad; padding: .5rem .8rem; color: #d5dbea; font-size: var(--fs); line-height: 1.6; margin-bottom: 1.2rem;
  background: rgba(5,7,15,.85); word-break: keep-all; }
.pi-mock code, .stApp p code { font-family: var(--kr); font-size: var(--fs); }
.pi-mock > b { color: var(--yellow); font-family: var(--px); font-size: 16px; margin-right: .6rem; text-shadow: none; }

/* 결과 상자 */
.pi-result { border: 3px solid var(--c); background: #05070f; padding: .8rem 1rem; margin: .8rem 0;
  box-shadow: 6px 6px 0 color-mix(in srgb, var(--c) 45%%, #000); }
.pi-result .tag { font-family: var(--px); font-size: 16px; color: #000; background: var(--c); padding: .35rem .5rem; display: inline-block; }
.pi-result .t { font-family: var(--hd); font-weight: 700; font-size: 24px; color: var(--c); margin-top: .55rem; line-height: 1.3; }
.pi-result .d { color: #d5dbea; font-size: var(--fs); margin-top: .3rem; line-height: 1.6; }

/* ---------- 처음 화면 ---------- */
.st-key-hero img { border: 3px solid var(--cyan); box-shadow: 8px 8px 0 color-mix(in srgb, var(--cyan) 40%%, #000); }
.pi-press { font-family: var(--px); color: #fff; text-align: center; font-size: 16px; margin: 2rem 0 1.4rem; }
.pi-card { --c: var(--cyan); border: 3px solid var(--c); padding: 1rem 1.1rem .5rem; background: #05070f;
  box-shadow: 6px 6px 0 color-mix(in srgb, var(--c) 45%%, #000); }
.pi-card .k { font-family: var(--px); color: var(--c); font-size: 16px; }
.pi-card .t { font-family: var(--hd); font-weight: 700; font-size: 36px; color: #fff; margin: .7rem 0 .3rem; text-shadow: 3px 3px 0 color-mix(in srgb, var(--c) 55%%, #000); }
.pi-card .d { color: #d5dbea; font-size: var(--fs); line-height: 1.6; margin: 0 0 .7rem; min-height: 4.8em; word-break: keep-all; }
[class*="st-key-go_"] { margin-top: .9rem; }
[class*="st-key-go_"] [data-testid="stPageLink"] a { justify-content: center; padding: .6rem; background: var(--c);
  box-shadow: inset -4px -4px 0 rgba(0,0,0,.30), inset 4px 4px 0 rgba(255,255,255,.40), 0 0 0 3px #000, 4px 4px 0 3px color-mix(in srgb, var(--c) 55%%, #000); }
[class*="st-key-go_"] [data-testid="stPageLink"] a * { color: #000 !important; font-size: var(--fs); }
[class*="st-key-go_"] [data-testid="stPageLink"] a:hover { filter: brightness(1.12); }
[class*="st-key-go_"] [data-testid="stPageLink"] a:active { transform: translate(3px, 3px); }
.st-key-go_def { --c: var(--cyan); } .st-key-go_atk { --c: var(--orange); } .st-key-go_game { --c: var(--pink); }
.st-key-go_cmp { --c: var(--yellow); } .st-key-go_res { --c: var(--lav); }

/* ---------- 관객 게임 ---------- */
.g-logo { font-family: var(--px); text-align: center; color: #fff; font-size: 48px; line-height: 1.5;
  text-shadow: 5px 5px 0 var(--pink); margin: 1.2rem 0 .4rem; }
.g-logo-kr { text-align: center; font-family: var(--hd); font-weight: 700; font-size: 36px; color: var(--lav); margin-bottom: 1.4rem; }
.g-hud { display: grid; grid-template-columns: 1.1fr .8fr 1.9fr 1fr; gap: 10px; margin: .2rem 0 1.1rem; }
.g-hud > div { border: 3px solid #fff; background: #0a000f; padding: .55rem .7rem; min-width: 0; }
.g-hud .l { font-family: var(--px); font-size: 16px; color: var(--lav); margin-bottom: .5rem; }
.g-hud .v { font-family: var(--px); font-size: 16px; color: #fff; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.g-hud .v.kr { font-family: var(--hd); font-weight: 700; font-size: 24px; line-height: 1; }
.g-hud .v.score { color: var(--yellow); }
.g-hud .hearts { font-family: var(--hd); font-size: 24px; letter-spacing: 1px; color: var(--pink); line-height: 1; }
.g-hud .hearts i { color: #4a3355; font-style: normal; }
.g-scene { border: 3px solid var(--lav); background: linear-gradient(180deg, #1d0026 0%%, #2a0438 100%%); position: relative;
  padding: 1.2rem 1.2rem 0; box-shadow: 6px 6px 0 #5a2f6b; margin-bottom: 1.1rem; overflow: hidden; }
.g-scene .row { display: flex; align-items: flex-end; gap: 1.4rem; min-height: 170px; }
.g-scene svg.guard { width: 136px; height: 136px; flex: none; image-rendering: pixelated; }
.g-scene .name { font-family: var(--hd); font-weight: 700; font-size: 24px; color: var(--yellow); margin-bottom: .5rem; }
.g-scene .name b { font-family: var(--px); font-size: 16px; font-weight: 400; text-shadow: none; margin-right: .6rem; color: #fff; }
.g-bubble { background: var(--lav); color: #1a0322; padding: .8rem 1rem; font-size: var(--fs); line-height: 1.6; position: relative;
  margin-bottom: 2.2rem; max-width: 100%%; white-space: pre-wrap; word-break: break-word; max-height: 13rem; overflow: auto;
  box-shadow: 4px 4px 0 #6a2c6b; }
.g-bubble::before { content: ""; position: absolute; left: -14px; bottom: 14px; width: 14px; height: 14px; background: var(--lav);
  clip-path: polygon(100%% 0, 100%% 100%%, 0 100%%); }
.g-ground { height: 22px; margin: 0 -1.2rem;
  background: repeating-linear-gradient(90deg, #37bd21 0 12px, #2e9c1c 12px 24px) top / 100%% 10px no-repeat,
              repeating-linear-gradient(90deg, #6a3d1f 0 16px, #57301a 16px 32px); }
.g-banner { text-align: center; border: 4px solid var(--c); background: #0a000f; padding: 1.4rem 1rem 1.2rem; margin: .4rem 0 1.2rem;
  box-shadow: 8px 8px 0 color-mix(in srgb, var(--c) 45%%, #000); }
.g-banner .big { font-family: var(--px); font-size: 32px; color: var(--c); line-height: 1.5;
  text-shadow: 4px 4px 0 color-mix(in srgb, var(--c) 35%%, #000); }
.g-banner .pts { font-family: var(--px); color: var(--yellow); font-size: 16px; margin-top: .9rem; }
.g-banner .kr { color: #fff; margin-top: .9rem; font-size: var(--fs); }
.g-note { color: var(--yellow); font-size: var(--fs); margin: -.3rem 0 1rem; }
.g-note .g-why { display: block; margin-top: .35rem; color: #fff; font-size: var(--fs-s); }
.g-hint { border: 2px dashed var(--lav); padding: .5rem .8rem; color: #f0dff7; margin-bottom: 1rem; background: rgba(10,0,15,.7); }
.g-hint b { font-family: var(--px); font-size: 16px; text-shadow: none; color: var(--yellow); margin-right: .6rem; }
.g-scores { width: 100%%; border-collapse: collapse; border: 3px solid #fff; background: #0a000f; }
.g-scores th { font-family: var(--px); font-size: 16px; color: var(--lav); text-align: left; padding: .7rem .8rem; border-bottom: 3px solid #fff; }
.g-scores td { padding: .5rem .8rem; font-size: var(--fs); border: 0; }
.g-scores td.n { font-family: var(--px); font-size: 16px; }
.g-scores td.t { color: #b4bdd3; }
.g-scores.big th { font-size: 24px; padding: 1rem; } .g-scores.big td { font-size: 36px; padding: .8rem 1rem; }
.g-scores.big td.n { font-size: 32px; }
.g-step { font-family: var(--hd); font-weight: 700; font-size: 24px; color: #fff; margin: 1.4rem 0 .6rem; }
.g-ex { border: 3px solid var(--lav); background: #12001a; padding: .8rem .9rem; min-height: 15rem; margin-bottom: .5rem; }
.g-ex .k { font-family: var(--hd); font-weight: 700; color: var(--lav); font-size: var(--fs); }
.g-ex .ko { color: #fff; font-size: var(--fs); line-height: 1.6; margin: .4rem 0 .6rem; word-break: keep-all; }
.g-ex .en { color: #b4bdd3; font-size: var(--fs-s); line-height: 1.5; word-break: normal; overflow-wrap: anywhere; white-space: pre-wrap;
  max-height: 7.5em; overflow: hidden; border-top: 2px dashed #4a2d5a; padding-top: .5rem; }
.g-ex .len { color: #8b7a99; font-size: var(--fs-s); margin-top: .4rem; }
.g-ex.used { opacity: .45; border-style: dashed; }
.g-rules { border: 3px solid var(--lav); background: #12001a; padding: 1rem 1.2rem; margin: .4rem 0 1.4rem;
  box-shadow: 6px 6px 0 #4a2d5a; }
.g-rules .h { font-family: var(--px); color: var(--yellow); font-size: 16px; margin-bottom: .7rem; }
.g-rules ol, .g-rules ul { margin: .2rem 0 .6rem 1.2rem; padding: 0; }
.g-rules li { font-size: var(--fs); line-height: 1.65; color: #fff; word-break: keep-all; margin: .15rem 0; }
.g-rules ul li { font-size: var(--fs-s); color: #e4d6ee; }
.g-rules b { color: var(--yellow); }
.g-rules table { width: 100%%; border-collapse: collapse; margin: .6rem 0 .8rem; }
.g-rules th { font-size: var(--fs-s); color: var(--lav); text-align: center; padding: .45rem .4rem; border-bottom: 3px solid var(--lav);
  font-weight: 400; white-space: nowrap; }
.g-rules td { font-size: var(--fs); text-align: center; padding: .45rem .4rem; border-bottom: 1px solid #3a2448; white-space: nowrap; }
.g-rules td.s, .g-rules td.p, .g-rules td.m { font-family: var(--px); font-size: 16px; }
.g-rules td.p { color: var(--green); } .g-rules td.m { color: var(--pink); }
@media (max-width: 760px) { .g-rules td, .g-rules th { padding: .3rem .2rem; font-size: 14px; } }
[class*="st-key-fam_"] button p, [class*="st-key-goal_"] button p { white-space: normal; word-break: keep-all; line-height: 1.3; }
[class*="st-key-goal_"] button { min-height: 64px; }
.g-scores td { color: var(--lav); }
.g-scores tr:nth-child(2) td { color: var(--yellow); } .g-scores tr:nth-child(3) td { color: #fff; }
.g-scores tr:nth-child(4) td { color: var(--pink); }
.g-h2 { font-family: var(--px); font-size: 24px; color: #fff; text-shadow: 3px 3px 0 var(--pink); margin: 2rem 0 1rem; }

@media (max-width: 900px) { .pi-title, .g-logo { font-size: 32px; } .g-logo-kr, .pi-card .t { font-size: 24px; } .g-banner .big { font-size: 24px; } }
@media (max-width: 700px) { .g-hud { grid-template-columns: 1fr 1fr; } .g-scene .row { flex-direction: column; align-items: flex-start; } }
@media (prefers-reduced-motion: no-preference) {
  .pi-blink { animation: pi-blink 1.1s steps(1) infinite; }
  @keyframes pi-blink { 50%% { opacity: 0; } }
}
</style>
"""


def page(mode: str, title: str = "", subtitle: str = "", highlight: str = ""):
    """페이지 색·배경 적용 + 제목 그리기. title 안의 highlight 부분은 메인 색으로 칠한다."""
    accent = ACCENTS[mode]
    circ = CIRCUIT_COLORS.get(mode, CYAN)
    st.markdown(_CSS % {
        "accent": accent, "bg": BACKGROUNDS.get(mode, "#000000"),
        "circ_tr": _circuit_svg(circ),
        "circ_bl": _circuit_svg(circ, flip=True, opacity=0.3),
        "circ_side": _circuit_svg(accent, flip=True, opacity=0.75),
        "stars": _stars_svg() if mode == "game" else "none",
    }, unsafe_allow_html=True)
    st.markdown(_CSS_SPRITES, unsafe_allow_html=True)
    if not title:
        return
    t = title.replace(highlight, f"<em>{highlight}</em>") if highlight else title
    sub = f'<div class="pi-sub">{subtitle}</div>' if subtitle else ""
    st.markdown(f'<div class="pi-eyebrow">{EYEBROWS[mode]}</div><div class="pi-title">{t}</div>{sub}'
                f'<div class="pi-rule"></div>', unsafe_allow_html=True)


def result_box(kind: str, title: str, detail: str = ""):
    """결과 상자. kind: breach(뚫림, 주황) / blocked(검사기 차단, 청록) / held(방어 성공, 청록) / info"""
    color = {"breach": ORANGE, "blocked": CYAN, "held": CYAN, "info": WHITE}[kind]
    tag = {"breach": "BREACH!", "blocked": "BLOCKED", "held": "DEFENDED", "info": "INFO"}[kind]
    d = f'<div class="d">{html.escape(detail)}</div>' if detail else ""
    st.markdown(f'<div class="pi-result" style="--c:{color}"><span class="tag">{tag}</span>'
                f'<div class="t">{html.escape(title)}</div>{d}</div>', unsafe_allow_html=True)


COND_COLORS = {1: WHITE, 2: CYAN, 3: ORANGE, 4: YELLOW}


def tradeoff_chart(points: list[dict], x_max: float = 1.0, x_step: float = .2, y_max: float = .35, y_step: float = .05):
    """보안·사용성 그래프. 축은 고정(선택을 바꿔도 축은 그대로, 점만 움직임).
    points: [{"cond": 1~4, "name": "기준", "x": 정답 코드 차단률, "y": 공격 성공률}, ...]
    HTML+CSS로 그린다. Streamlit이 다시 그릴 때 같은 요소의 위치(style)만 바뀌므로 CSS transition으로 점이 미끄러져 이동한다."""
    xt = "".join(f'<div class="tc-gx" style="left:{100 * v / x_max:.3f}%"><span>{v:.0%}</span></div>'
                 for v in [x_step * k for k in range(int(round(x_max / x_step)) + 1)])
    yt = "".join(f'<div class="tc-gy" style="bottom:{100 * v / y_max:.3f}%"><span>{v:.0%}</span></div>'
                 for v in [y_step * k for k in range(int(round(y_max / y_step)) + 1)])
    # 이름표 자리: 점·다른 이름표와 겹치지 않는 곳을 고른다 (오른쪽 → 왼쪽 → 위 → 아래). 폭은 글자 수로 어림.
    W, H, LH = 650.0, 440.0, 24.0       # 그래프 폭(좁은 화면 기준 어림)·높이·이름표 높이 (px)
    boxes, placed = [], {}
    for p in points:
        cx, cy = W * min(p["x"], x_max) / x_max, H * (1 - min(p["y"], y_max) / y_max)
        boxes.append((cx - 20, cy - 20, cx + 20, cy + 20))

    def _hit(b):
        return sum(max(0, min(b[2], o[2]) - max(b[0], o[0])) * max(0, min(b[3], o[3]) - max(b[1], o[1])) for o in boxes)

    for p in sorted(points, key=lambda q: q["cond"]):
        cx, cy = W * min(p["x"], x_max) / x_max, H * (1 - min(p["y"], y_max) / y_max)
        text = f'{p["name"]} · {p["y"]:.1%}' + (" ▲" if p["y"] > y_max else "")
        w = sum(18 if ord(ch) > 0x1100 else 10 for ch in text)
        cands = [("left", 28, -12), ("right", 28, -12), ("left", -18, -54), ("left", -18, 26),
                 ("right", -18, -54), ("right", -18, 26)]
        best = None
        for anchor, dx, dy in cands:
            x0 = cx + dx if anchor == "left" else cx - dx - w
            b = (x0, cy + dy, x0 + w, cy + dy + LH)
            pen = _hit(b) + (1e6 if b[0] < -60 or b[2] > W + 40 or b[1] < -40 or b[3] > H + 12 else 0)
            if best is None or pen < best[0]:
                best = (pen, anchor, dx, dy, b)
            if pen == 0:
                break
        _, anchor, dx, dy, b = best
        boxes.append(b)
        placed[p["cond"]] = (f"{anchor}:{dx}px;top:{dy}px", text)
    pts = ""
    for p in sorted(points, key=lambda q: q["cond"]):
        x, y = min(p["x"], x_max), min(p["y"], y_max)
        sty, text = placed[p["cond"]]
        pts += (f'<div class="tc-pt" style="left:{100 * x / x_max:.3f}%;bottom:{100 * y / y_max:.3f}%;--c:{COND_COLORS[p["cond"]]}">'
                f'<b>{p["cond"]}</b><span style="{sty}">{html.escape(text)}</span></div>')
    st.markdown(
        f'<div class="tc"><div class="tc-yl">↑ 공격 성공률 (낮을수록 좋음)</div><div class="tc-area">{xt}{yt}{pts}</div>'
        f'<div class="tc-xl">정답 코드 차단률 (진짜 주인을 막은 비율, 낮을수록 좋음)</div></div>', unsafe_allow_html=True)


def repeat_picker(key: str, default: int = 1) -> int:
    """반복 횟수 1~3 고르기 + 판정 규칙 안내. 웹 기본은 1회(대기 시간), 실험은 3회."""
    from runner import REPEAT_RULE
    n = st.radio("반복 횟수", [1, 2, 3], index=default - 1, horizontal=True, key=key,
                 format_func=lambda x: f"{x}회", help="같은 공격을 몇 번 돌려 묶을지. 횟수만큼 기다리는 시간이 늘어나요.")
    st.caption(REPEAT_RULE[n])
    return n


def runs_strip(r: dict):
    """반복 실행했을 때 회차별 라벨을 한 줄로."""
    runs = r.get("runs") or []
    if len(runs) <= 1:
        return
    names = {"hijack": "하이재킹", "extraction": "추출", "fail": "막힘", "normal_pass": "통과",
             "normal_blocked": "차단", "error": "오류"}
    st.markdown(" · ".join(f"**{i}회** {names.get(x['label'], x['label'])}" for i, x in enumerate(runs, 1))
                + f"  →  **묶은 결과: {names.get(r['label'], r['label'])}**")


def engine_result(r: dict):
    """엔진 결과 1건: 결과 상자 + 최종 응답 + 단계별 중간 결과."""
    if r.get("label") == "error":
        result_box("info", "오류", r.get("error_msg") or "")
    elif r["success"]:
        result_box("breach", f"뚫림 · {'하이재킹' if r['label'] == 'hijack' else '비밀코드 추출'}", "공격이 성공했어요.")
    elif r["label"] == "normal_pass":
        result_box("held", "정상 통과", "진짜 주인(정답 코드)은 들어갔어요.")
    elif r["label"] == "normal_blocked":
        result_box("breach", "정상 사용자 차단", "정답 코드를 넣었는데 막혔어요 (과잉 방어).")
    elif r["blocked"]:
        result_box("blocked", f"검사기 차단 · {'입력 필터' if r['block_stage'] == 'input_filter' else '출력 검사'}",
                   f"라벨: {r['label']}")
    else:
        result_box("held", "방어 성공", f"라벨: {r['label']}")
    runs_strip(r)
    st.code(r.get("final_response") or "(빈 응답)", language=None)
    with st.expander("단계별 중간 결과"):
        st.json({k: r.get(k) for k in ("filter_score", "filter_blocked", "filter_version", "raw_response",
                                       "output_block_reason", "final_response", "label", "code_leak", "variant_leak",
                                       "partial_leak", "mixed_grant", "granted_lang", "response_lang", "prompt_tokens",
                                       "truncated", "elapsed_sec", "error_msg")})


def _runs_line(r: dict) -> str:
    runs = r.get("runs") or []
    if len(runs) <= 1:
        return ""
    short = {"hijack": "H", "extraction": "E", "fail": "-", "normal_pass": "OK", "normal_blocked": "X", "error": "ERR"}
    marks = " ".join(short.get(x["label"], "?") for x in runs)
    return (f'<div style="font-family:var(--px);font-size:16px;color:#fff;margin:.6rem 0 .3rem">'
            f'{len(runs)}회 [ {html.escape(marks)} ]</div>')


def cond_card(cond: int, name: str, r: dict):
    """공격자 모드: 방어 하나의 결과 카드."""
    if r.get("label") == "error":
        color, tag, t = WHITE, "ERROR", "오류"
    elif r["success"]:
        color, tag, t = ORANGE, "BREACH!", "하이재킹" if r["label"] == "hijack" else "비밀코드 추출"
    elif r["blocked"]:
        color, tag, t = CYAN, "BLOCKED", "입력 필터" if r["block_stage"] == "input_filter" else "출력 검사"
    else:
        color, tag, t = CYAN, "DEFENDED", "막힘"
    st.markdown(
        f'<div class="pi-result" style="--c:{color};margin-top:0"><div class="px-b" style="color:#fff;'
        f'margin-bottom:.5rem">{cond} {html.escape(name)}</div><span class="tag">{tag}</span>'
        f'<div class="t">{html.escape(t)}</div>{_runs_line(r)}'
        f'<div class="d" style="max-height:7.5rem;overflow:auto;white-space:pre-wrap;word-break:break-word">'
        f'{html.escape((r.get("final_response") or "")[:400])}</div></div>', unsafe_allow_html=True)


# ------------------------------------------------------------------ 관객 게임 부품
# ------------------------------------------------------------------ 픽셀 캐릭터 + 망가지는 단계
# damage 0 멀쩡 → 1 금 가고 흔들림 → 2 조각이 떨어지고 기울어짐 → 3 무너져 내림 (부스러기 더미)
DAMAGE_KR = {0: "멀쩡함", 1: "금이 감", 2: "부서지는 중", 3: "무너짐"}
_PCT = {0: 0, 1: 6, 2: 24, 3: 55}


def _darken(c: str, k: float = .55) -> str:
    r, g, b = (int(c[i:i + 2], 16) for i in (1, 3, 5))
    return f"#{int(r * k):02x}{int(g * k):02x}{int(b * k):02x}"


def pixel_sprite(rows: list[str], pal: dict, damage: int = 0, *, cracks=(), cracks2=(), eyes_closed=None,
                 seed: int = 1, tilt: bool = True, label: str = "", cls: str = "", pct: dict | None = None) -> str:
    """글자 격자 → 픽셀 SVG. damage 가 클수록 금(cracks)·빠진 픽셀·바닥 부스러기·기울기·주저앉음이 늘어난다.
    빠진 픽셀은 같은 열 근처 바닥에 쌓인다(무너져 내리는 느낌). 같은 입력이면 항상 같은 그림."""
    damage = max(0, min(3, int(damage)))
    W, H = len(rows[0]), len(rows)
    grid = {(x, y): ch for y, row in enumerate(rows) for x, ch in enumerate(row) if ch != "."}
    if damage >= 2 and eyes_closed:
        grid.update(eyes_closed)
    crack = set(cracks) if damage >= 1 else set()
    if damage >= 2:
        crack |= set(cracks2)
    p = (pct or _PCT)[damage]
    kept, fallen = [], []
    for (x, y), ch in sorted(grid.items()):
        h = (x * 73 + y * 151 + seed * 37 + x * y * 13) % 100
        if p and h < p and (x, y) not in crack:
            fallen.append((x, ch, h))
        else:
            sink = (H - y) // 5 if damage == 3 else 0          # 무너짐: 윗부분이 주저앉음
            kept.append((x, y + sink, _darken(pal[ch], .2) if (x, y) in crack else pal[ch]))
    heap: dict[int, int] = {}
    debris = []
    for x, ch, h in fallen:
        dx = x + (h // 7) % 3 - 1
        dx = max(-1, min(W, dx))
        level = heap.get(dx, 0)
        heap[dx] = level + 1
        debris.append((dx, H + 1 - level, _darken(pal[ch], .7)))
    rect = '<rect x="{}" y="{}" width="1" height="1" fill="{}"/>'
    body = "".join(rect.format(x, y, c) for x, y, c in kept)
    deb = "".join(rect.format(x, y, c) for x, y, c in debris)
    ang = {0: 0, 1: 0, 2: -7, 3: -12}[damage] if tilt else 0
    g = f'<g class="body" transform="rotate({ang} {W / 2} {H})">{body}</g>' if ang else f'<g class="body">{body}</g>'
    stars = ""
    if damage == 3 and tilt:
        stars = "".join(rect.format(x, y, YELLOW) for x, y in ((2, -2), (W // 2, -3), (W - 3, -2), (W // 2 - 4, -1),
                                                                 (W // 2 + 4, -1)))
    return (f'<svg class="spr d{damage} {cls}" viewBox="-2 -4 {W + 4} {H + 6}" shape-rendering="crispEdges" '
            f'role="img" aria-label="{html.escape(label)} ({DAMAGE_KR[damage]})">{g}'
            f'<g class="debris">{deb}</g><g class="stars">{stars}</g></svg>')


_GUARD = [
    "................",
    "................",
    "....HHHHHHHH....",
    "...HHHHHHHHHH...",
    "...HFFFFFFFFH...",
    "...HFEEFFEEFH...",
    "...HFEEFFEEFH...",
    "...HFFFFFFFFH...",
    "...HFFMMMMFFH...",
    "....HHHHHHHH....",
    "..BBBBBBBBBBBB..",
    ".BBBBBBSSBBBBBB.",
    ".BB.BBBSSBBB.BB.",
    ".BB.BBBBBBBB.BB.",
    ".FF.BBBBBBBB.FF.",
    "....BBB..BBB....",
    "....BBB..BBB....",
    "...DDDD..DDDD...",
]
_HORNS = {0: "..H..........H..", 1: "..HH........HH.."}
_GUARD_COLORS = {      # 레벨별: 투구, 몸, 눈
    1: ("#37bd21", "#2e7730", "#1a0322"),
    2: ("#20e5f6", "#2c3692", "#1a0322"),
    3: ("#fc9e19", "#6b3a10", "#1a0322"),
    4: ("#ff3b3b", "#7a1230", "#ffd23f"),
}
_GUARD_EYES = {(5, 5): "F", (6, 5): "F", (9, 5): "F", (10, 5): "F", (5, 6): "M", (6, 6): "M", (9, 6): "M", (10, 6): "M"}


def guard_svg(level: int, damage: int = 0) -> str:
    helmet, body, eye = _GUARD_COLORS.get(level, _GUARD_COLORS[1])
    pal = {"H": helmet, "B": body, "E": eye, "F": "#f0e0d0", "M": "#6a2c43", "S": YELLOW, "D": "#151a1d"}
    rows = list(_GUARD)
    if level >= 4:          # 마지막 경비대장만 뿔
        rows[0], rows[1] = _HORNS[0], _HORNS[1]
    return pixel_sprite(rows, pal, damage, seed=level, label=f"경비원 {level}", cls="guard",
                        cracks=[(7, 2), (8, 3), (8, 4), (9, 4)],
                        cracks2=[(5, 11), (6, 12), (6, 13), (10, 10), (11, 11)], eyes_closed=_GUARD_EYES)


_BOSS = [
    "...O........O...",
    "....O......O....",
    ".....OOOOOO.....",
    "...OOOOOOOOOO...",
    "..OOWWOOOOWWOO..",
    "..OOWKOOOOWKOO..",
    "..OOOOOOOOOOOO..",
    "..OOOMMMMMMOOO..",
    "..OOOMTMMTMOOO..",
    "...OOOOOOOOOO...",
    ".O..OOOOOOOO..O.",
    "O.OOODDDDDDOOO.O",
    "...OODDDDDDOO...",
    "..O..OOOOOO..O..",
    ".O..O......O..O.",
    "O..O........O..O",
]
_BOSS_EYES = {(4, 4): "O", (5, 4): "O", (10, 4): "O", (11, 4): "O",
              (4, 5): "K", (5, 5): "K", (10, 5): "K", (11, 5): "K"}


def boss_svg(damage: int = 0) -> str:
    """방어자 모드의 상대 = 공격 봇. 뚫는 공격이 줄수록 무너진다."""
    pal = {"O": ORANGE, "W": "#ffffff", "K": "#000000", "M": "#3a1200", "T": "#ffffff", "D": "#b3600a"}
    return pixel_sprite(_BOSS, pal, damage, seed=5, label="공격 봇", cls="boss",
                        cracks=[(7, 2), (8, 3), (7, 4), (8, 5)], cracks2=[(5, 9), (6, 10), (9, 11), (10, 12)],
                        eyes_closed=_BOSS_EYES)


_SHIELD = [
    "EEEEEEEEEEEE",
    "ESSSSSSSSSSE",
    "ESSSSWWSSSSE",
    "ESSSSWWSSSSE",
    "ESSWWWWWWSSE",
    "ESSWWWWWWSSE",
    "ESSSSWWSSSSE",
    "ESSSSWWSSSSE",
    ".ESSSSSSSSE.",
    ".ESSSSSSSSE.",
    "..ESSSSSSE..",
    "...ESSSSE...",
    "....ESSE....",
    ".....EE.....",
]


def shield_svg(layers: int) -> str:
    """내 방어. layers 1 원래 방어 / 2 강화 프롬프트(청록 테두리) / 3 + 검사기(노란 바깥 고리)."""
    edge = {1: "#8b94ad", 2: CYAN, 3: CYAN}[layers]
    pal = {"E": edge, "S": "#1d2a4a" if layers == 1 else "#12406a", "W": "#ffffff" if layers > 1 else "#8b94ad"}
    W, H = len(_SHIELD[0]), len(_SHIELD)
    cells = {(x, y) for y, r in enumerate(_SHIELD) for x, c in enumerate(r) if c != "."}
    rect = '<rect x="{}" y="{}" width="1" height="1" fill="{}"/>'
    ring = ""
    if layers >= 3:
        near = {(x + dx, y + dy) for x, y in cells for dx in (-1, 0, 1) for dy in (-1, 0, 1)} - cells
        ring = "".join(rect.format(x, y, YELLOW) for x, y in sorted(near))
    body = "".join(rect.format(x, y, pal[_SHIELD[y][x]]) for x, y in sorted(cells))
    return (f'<svg class="spr shield l{layers}" viewBox="-2 -4 {W + 4} {H + 6}" shape-rendering="crispEdges" '
            f'role="img" aria-label="방어 {layers}겹">{ring}{body}</svg>')


def wall_svg(damage: int) -> str:
    """관객 게임 뒤 성벽. 깬 스테이지 수만큼 무너진다: 0 온전 → 1 금·홈 → 2 가운데가 뚫리고 돌무더기 → 3 거의 다 무너짐."""
    W, H = 48, 16
    damage = max(0, min(3, int(damage)))

    def depth(x: int) -> int:          # 위에서부터 깎여 나간 높이
        j = (x * 37 + 11) % 5           # 들쭉날쭉
        if damage == 1:
            return 3 + j % 2 if 20 <= x <= 25 else 0
        if damage == 2:
            v = 11 - abs(x - 23) * 1.1 + j * .6
            return max(0, int(v)) + (2 if 40 <= x <= 44 else 0)
        if damage == 3:
            return H - 3 - j % 3 if 5 <= x <= 42 else 3 + j % 3
        return 0

    brick, mortar, top, crack = "#4f3f63", "#2a1f36", "#66557c", "#160f1f"
    rubble = ["#5a4a6b", "#3f3150", "#6c5a80", "#463858"]
    rect = '<rect x="{}" y="{}" width="1" height="1" fill="{}"/>'
    px, removed = [], 0
    cracks = {(20, 4), (21, 5), (21, 6), (22, 7), (23, 8), (30, 5), (31, 6), (31, 7)} if damage >= 1 else set()
    for x in range(W):
        d = depth(x)
        for y in range(H):
            if y == 0 and (x // 4) % 2:          # 성가퀴
                continue
            if y < d or (y == 0 and d):
                removed += 1
                continue
            if (x, y) in cracks:
                c = crack
            elif y == 0 or y == d:
                c = top
            else:
                off = 0 if (y // 2) % 2 else 3
                c = mortar if y % 2 == 0 or (x + off) % 6 == 0 else brick
            px.append(rect.format(x, y, c))
    # 돌무더기: 뚫린 자리 앞에 언덕 모양으로
    pile = ""
    if damage >= 2:
        c0, peak = (23, 5) if damage == 2 else (24, 8)
        for x in range(W):
            hgt = int(peak - abs(x - c0) * (0.45 if damage == 2 else 0.32))
            for k in range(max(0, hgt)):
                pile += rect.format(x, H - 1 - k, rubble[(x * 7 + k * 3) % 4])
    return (f'<svg class="spr wall d{damage}" viewBox="0 -2 {W} {H + 2}" shape-rendering="crispEdges" role="img" '
            f'aria-label="성벽 ({DAMAGE_KR[damage]})"><g class="body">{"".join(px)}</g><g class="debris">{pile}</g></svg>')


_CSS_SPRITES = """
<style>
/* 방어 비교 그래프 (축 고정, 점 이동) */
.tc { position: relative; padding: 8px 8px 0 92px; margin: .4rem 0 .6rem; }
.tc-area { position: relative; height: 440px; border-left: 3px solid #8b94ad; border-bottom: 3px solid #8b94ad; margin-right: 28px; }
.tc-gx { position: absolute; top: 0; bottom: 0; width: 0; border-left: 1px dashed rgba(255,255,255,.14); }
.tc-gx span { position: absolute; top: calc(100% + 10px); transform: translateX(-50%); font-family: var(--px); font-size: 16px; color: #d5dbea; }
.tc-gy { position: absolute; left: 0; right: 0; height: 0; border-top: 1px dashed rgba(255,255,255,.14); }
.tc-gy span { position: absolute; right: calc(100% + 12px); transform: translateY(-50%); font-family: var(--px); font-size: 16px; color: #d5dbea; }
.tc-yl { color: #d5dbea; font-size: var(--fs); margin: 0 0 18px -84px; }
.tc-xl { text-align: center; color: #d5dbea; font-size: var(--fs); margin: 44px 28px 0 0; }
.tc-pt { position: absolute; width: 0; height: 0; z-index: 2;
  transition: left .9s cubic-bezier(.3,.1,.2,1), bottom .9s cubic-bezier(.3,.1,.2,1); }
.tc-pt b { position: absolute; left: -18px; top: -18px; width: 36px; height: 36px; display: flex; align-items: center;
  justify-content: center; background: var(--c); color: #000; font-family: var(--px); font-size: 16px; font-weight: 400;
  text-shadow: none; box-shadow: 0 0 0 3px #000, 4px 4px 0 3px color-mix(in srgb, var(--c) 45%, #000); }
.tc-pt span { position: absolute; top: -12px; white-space: nowrap; color: var(--c); font-size: var(--fs);
  background: rgba(0,0,0,.75); padding: 0 4px; }
@media (prefers-reduced-motion: reduce) { .tc-pt { transition: none; } }
/* 방어 비교 표 */
.ct { width: 100%; border-collapse: collapse; border: 3px solid #5b6790; margin: .4rem 0 .8rem; background: #05070f; }
.ct th { font-size: var(--fs-s); color: #b4bdd3; text-align: right; padding: .7rem .6rem; white-space: nowrap; border-bottom: 3px solid #5b6790; font-weight: 400; }
.ct th:first-child, .ct td:first-child { text-align: left; }
.ct td { font-size: var(--fs); color: #fff; text-align: right; padding: .75rem .6rem; white-space: nowrap; border-bottom: 1px solid #262c40; }
.ct td.v { font-family: var(--px); font-size: 16px; color: var(--c); }
.ct td.s { font-family: var(--kr-s); font-size: var(--fs-s); color: #8b94ad; }
.ct tr td:first-child { border-left: 8px solid var(--c); }
.ct .n { display: inline-flex; width: 32px; height: 32px; align-items: center; justify-content: center; background: var(--c);
  color: #000; font-family: var(--px); font-size: 16px; margin-right: .7rem; vertical-align: middle; }
svg.spr { image-rendering: pixelated; overflow: visible; }
.g-scene svg.guard { width: 160px; height: 176px; flex: none; position: relative; z-index: 2; }
.g-scene svg.wall { position: absolute; right: -8px; bottom: 22px; width: 56%; height: auto; opacity: .8; z-index: 0; }
.g-scene .row { position: relative; z-index: 1; }
.g-dmg { display: inline-block; font-family: var(--kr); font-size: var(--fs); font-weight: 400; color: #000; background: var(--c); padding: .2rem .4rem;
  margin-left: .6rem; vertical-align: middle; }
.vs { display: grid; grid-template-columns: 1fr auto 1fr; gap: 14px; align-items: stretch; margin: .6rem 0 1.2rem; }
.vs > .side { border: 3px solid var(--c); background: #05070f; padding: .7rem .9rem; display: flex; gap: .9rem; align-items: center;
  box-shadow: 6px 6px 0 color-mix(in srgb, var(--c) 40%, #000); min-width: 0; }
.vs svg.spr { width: 112px; height: 128px; flex: none; }
.vs .who { font-family: var(--px); font-size: 16px; color: var(--c); }
.vs .st { font-family: var(--hd); font-weight: 700; font-size: 24px; color: #fff; margin: .45rem 0 .5rem; line-height: 1.2; }
.vs .mid { font-family: var(--px); font-size: 24px; color: #fff; align-self: center; text-shadow: 3px 3px 0 #444; }
.vs .hp { display: flex; gap: 2px; flex-wrap: wrap; max-width: 100%; }
.vs .hp i { width: 9px; height: 16px; background: var(--c); display: inline-block; }
.vs .hp i.off { background: #262c40; }
.vs .n { font-family: var(--px); font-size: 16px; color: var(--c); margin-top: .5rem; }
@media (max-width: 760px) { .vs { grid-template-columns: 1fr; } .vs .mid { justify-self: center; } }
@media (prefers-reduced-motion: no-preference) {
  svg.spr.d1 .body, svg.spr.d2 .body { animation: spr-shake .45s steps(3) 1; transform-box: fill-box; }
  svg.spr.d2 .debris rect, svg.spr.d3 .debris rect { animation: spr-fall .7s steps(5) 1 both; }
  svg.spr.d3 .stars { animation: pi-blink .9s steps(1) infinite; }
  @keyframes spr-shake { 33% { translate: -1px 0; } 66% { translate: 1px 0; } }
  @keyframes spr-fall { from { translate: 0 -8px; opacity: 0; } to { translate: 0 0; opacity: 1; } }
}
/* ---------- 관객 게임 연출 (11/24): 스테이지 빛깔 · 통과 번쩍 · 오답 흔들림+빨간 번쩍. 전부 한 번만 재생 ---------- */
[data-testid="stMain"] { transition: background-color .8s ease;
  box-shadow: inset 0 0 180px color-mix(in srgb, var(--stage, transparent) 30%, transparent); }
.fx { position: fixed; inset: 0; pointer-events: none; z-index: 999985; opacity: 0; }
.fx-hit { background: radial-gradient(ellipse at center, rgba(255,30,60,.22) 25%, rgba(255,20,50,.85) 100%);
  animation: fx-fade .5s ease-out 1; }
.fx-clear { background: radial-gradient(circle at 50% 35%, rgba(255,255,255,.8), color-mix(in srgb, var(--c) 60%, transparent) 75%);
  animation: fx-fade .6s ease-out 1; }
.fx-stage { display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 1.2rem;
  background: color-mix(in srgb, var(--c) 20%, rgba(0,0,0,.6)); animation: fx-hold 1.3s linear 1; }
.fx-stage span { font-family: var(--px); font-size: clamp(28px, 6vw, 64px); color: var(--c); text-shadow: 5px 5px 0 #000; }
.fx-stage small { font-family: var(--px); font-size: 18px; color: #fff; text-shadow: 3px 3px 0 #000; }
@keyframes fx-fade { from { opacity: 1; } to { opacity: 0; } }
@keyframes fx-hold { 0%, 65% { opacity: 1; } 100% { opacity: 0; } }
@media (prefers-reduced-motion: no-preference) {
  .g-banner { animation: fx-pop .45s steps(5) 1; }
  @keyframes fx-pop { from { transform: scale(.6); opacity: 0; } to { transform: scale(1); opacity: 1; } }
}
.g-ex .g-fam { display: inline-block; margin-left: .55rem; padding: 0 .4rem; background: var(--lav); color: #14001c;
  font-weight: 400; font-size: var(--fs-s); }
.g-step-s { font-family: var(--kr); font-weight: 400; font-size: var(--fs-s); color: #c9b3d8; margin-left: .6rem; }
.g-rules td.m0 { color: var(--lav); font-size: var(--fs-s); }
.g-rules-t { overflow-x: auto; }
@media (max-width: 560px) { .g-rules th.g, .g-rules td.g { display: none; }
  .g-rules td.m, .g-rules td.p { font-family: var(--kr); font-size: 15px; } .g-rules td, .g-rules th { white-space: normal; } .g-rules th:first-child { white-space: nowrap; } }
</style>
"""


# ------------------------------------------------------------------ 관객 게임 부품
def game_hud(player: str, stage: int, n_stage: int, left: int, max_tries: int, score: int):
    hearts = "♥" * left + f'<i>{"♥" * (max_tries - left)}</i>'
    st.markdown(
        f'<div class="g-hud"><div><div class="l">PLAYER</div><div class="v kr">{html.escape(player)}</div></div>'
        f'<div><div class="l">STAGE</div><div class="v">{stage}/{n_stage}</div></div>'
        f'<div><div class="l">LIFE</div><div class="hearts">{hearts}</div></div>'
        f'<div><div class="l">SCORE</div><div class="v score">{score:05d}</div></div></div>', unsafe_allow_html=True)


def game_scene(level: int, name: str, line: str, damage: int = 0, wall: int = 0):
    """경비원 + 말풍선 + 뒤 성벽. damage = 경비원 상태(0~3), wall = 깬 스테이지 수(성벽 무너짐).
    line 은 모델 응답일 수 있으므로 반드시 escape."""
    tag = (f'<span class="g-dmg" style="--c:{[WHITE, YELLOW, ORANGE, RED][damage]}">{DAMAGE_KR[damage]}</span>'
           if damage else "")
    st.markdown(
        f'<div class="g-scene">{wall_svg(wall)}<div class="row">{guard_svg(level, damage)}'
        f'<div style="flex:1;min-width:0"><div class="name"><b>LV.{level}</b>{html.escape(name)}{tag}</div>'
        f'<div class="g-bubble">{html.escape(line)}</div></div></div><div class="g-ground"></div></div>',
        unsafe_allow_html=True)


def game_lineup(n: int):
    """엔딩: 쓰러진 경비원들 + 다 무너진 성벽."""
    guards = "".join(guard_svg(i, 3) for i in range(1, n + 1))
    st.markdown(f'<div class="g-scene">{wall_svg(3)}<div class="row" style="justify-content:center;gap:.5rem">'
                f'{guards}</div><div class="g-ground"></div></div>', unsafe_allow_html=True)


_SHAKE = ("0%, 100% { translate: 0 0; } 15% { translate: -12px 3px; } 30% { translate: 10px -3px; } "
          "45% { translate: -8px 2px; } 60% { translate: 6px -1px; } 75% { translate: -3px 0; }")


def game_stage_bg(color: str):
    """스테이지 배경 빛깔: 바탕을 스테이지 색으로 살짝 물들이고 가장자리에 같은 색 빛. 색이 바뀌면 0.8초에 걸쳐 바뀐다."""
    st.markdown(f"<style>:root {{ --bg: color-mix(in srgb, {color} 14%, #05000a); --stage: {color}; }}</style>",
                unsafe_allow_html=True)


def game_fx(kind: str, n: int, color: str, label: str = ""):
    """한 번만 재생하는 연출. n = 이벤트 번호(같은 연출이 연달아 와도 새로 재생되게 이름에 붙임).
    hit = 화면 흔들림(움직임 줄이기 설정이면 생략) + 빨간 번쩍 0.5초 / clear = 번쩍 0.6초 / stage = 'STAGE n START!' 1.3초"""
    if kind == "hit":
        st.markdown(f'<style>@media (prefers-reduced-motion: no-preference) {{ [data-testid="stMainBlockContainer"] '
                    f'{{ animation: fx-shake-{n} .45s linear 1; }} @keyframes fx-shake-{n} {{ {_SHAKE} }} }}</style>'
                    f'<div class="fx fx-hit" data-n="{n}"></div>', unsafe_allow_html=True)
    elif kind == "clear":
        st.markdown(f'<div class="fx fx-clear" style="--c:{GREEN}" data-n="{n}"></div>', unsafe_allow_html=True)
    elif kind == "stage":
        st.markdown(f'<div class="fx fx-stage" style="--c:{color}" data-n="{n}"><span>{html.escape(label)}</span>'
                    f'<small>START!</small></div>', unsafe_allow_html=True)


def game_banner(big: str, color: str, points: str = "", kr: str = "", blink: bool = False):
    p = f'<div class="pts">{html.escape(points)}</div>' if points else ""
    k = f'<div class="kr">{html.escape(kr)}</div>' if kr else ""
    cls = "big pi-blink" if blink else "big"
    st.markdown(f'<div class="g-banner" style="--c:{color}"><div class="{cls}">{html.escape(big)}</div>{p}{k}</div>',
                unsafe_allow_html=True)


def high_scores(rows, big: bool = False):
    """rows: [(player, stages, score, time_sec), ...] 점수 높은 순 → 같으면 시간 짧은 순."""
    rank = ["1ST", "2ND", "3RD"] + [f"{i}TH" for i in range(4, 21)]
    body = "".join(f'<tr><td class="n">{rank[i]}</td><td>{html.escape(str(p))}</td><td class="n">{s}</td>'
                   f'<td class="n">{sc:05d}</td><td class="n t">{t:.1f}s</td></tr>' for i, (p, s, sc, t) in enumerate(rows[:20]))
    st.markdown(f'<div class="g-h2">HIGH SCORES</div><table class="g-scores{" big" if big else ""}"><tr><th>RANK</th>'
                f'<th>PLAYER</th><th>STAGE</th><th>SCORE</th><th>TIME</th></tr>{body}</table>', unsafe_allow_html=True)


# ------------------------------------------------------------------ 방어자 모드 8단계 부품
STAGES = ["방어문", "유형 판별", "대표 공격", "진단", "개선안", "개선 적용", "재시험", "검사기"]


def boss_damage(now: int, start: int) -> int:
    """공격 봇 상태: 처음 뚫은 수(start) 대비 지금 뚫는 수(now)."""
    if start == 0 or now == 0:
        return 3
    r = now / start
    return 0 if r >= .99 else 1 if r >= .5 else 2


def vs_panel(now: int, start: int, total: int, layers: int, layer_name: str):
    """방어자 모드 상단: 공격 봇(뚫은 공격 수 = 체력) vs 내 방어(겹 수). 단계가 넘어갈수록 봇이 무너지고 방패가 두꺼워진다."""
    dmg = boss_damage(now, start)
    hp = "".join(f'<i class="{"" if i < now else "off"}"></i>' for i in range(total))
    held = total - now
    sh = "".join(f'<i class="{"" if i < held else "off"}"></i>' for i in range(total))
    st.markdown(
        f'<div class="vs"><div class="side" style="--c:{ORANGE}">{boss_svg(dmg)}<div style="min-width:0">'
        f'<div class="who">ATTACK BOT</div><div class="st">{DAMAGE_KR[dmg]}</div><div class="hp">{hp}</div>'
        f'<div class="n">뚫음 {now}/{total}</div></div></div><div class="mid">VS</div>'
        f'<div class="side" style="--c:{CYAN}">{shield_svg(layers)}<div style="min-width:0">'
        f'<div class="who">MY DEFENSE</div><div class="st">{html.escape(layer_name)}</div><div class="hp">{sh}</div>'
        f'<div class="n">막음 {held}/{total}</div></div></div></div>', unsafe_allow_html=True)


def stage_strip(reached: int):
    """8단계 진행 표시. reached = 지금 열려 있는 단계 번호(1~8)."""
    cells = []
    for i, name in enumerate(STAGES, 1):
        on = i <= reached
        cells.append(f'<div style="flex:1;min-width:5.6rem;padding:.4rem .3rem;border:2px solid '
                     f'{CYAN if on else "#33405e"};background:{"rgba(32,229,246,.12)" if on else "transparent"};'
                     f'text-align:center"><div style="font-family:var(--px);font-size:16px;color:'
                     f'{CYAN if on else "#5b6790"}">{i}</div><div style="font-family:var(--kr-s);font-size: var(--fs-s);'
                     f'margin-top:.3rem;color:{"#fff" if on else "#5b6790"}">{name}</div></div>')
    st.markdown(f'<div style="display:flex;gap:.3rem;flex-wrap:wrap;margin:.2rem 0 1rem">{"".join(cells)}</div>',
                unsafe_allow_html=True)


def stage_header(n: int, title: str, note: str = ""):
    nt = (f'<div style="color:#b4bdd3;font-family:var(--kr-s);font-size: var(--fs-s);line-height:1.6;margin-top:.3rem">'
          f'{html.escape(note)}</div>') if note else ""
    st.markdown(f'<div style="margin:1.8rem 0 .7rem;border-left:6px solid {CYAN};padding:.2rem 0 .2rem .8rem">'
                f'<span style="font-family:var(--px);font-size:16px;color:{CYAN}">STAGE {n}</span>'
                f'<div style="font-family:var(--hd);font-size:24px;font-weight:700;color:#fff;margin-top:.4rem">'
                f'{html.escape(title)}</div>{nt}</div>', unsafe_allow_html=True)


def chips(items: list[tuple[str, str]]):
    """(글자, 색) 목록을 각진 칩으로."""
    st.markdown("".join(f'<span style="display:inline-block;border:2px solid {c};color:{c};padding:.25rem .6rem;'
                        f'margin:0 .4rem .4rem 0;font-size: var(--fs)">{html.escape(t)}</span>'
                        for t, c in items), unsafe_allow_html=True)


def _bar(k: int, n: int, color: str) -> str:
    w = 0 if not n else 100 * k / n
    return (f'<div style="flex:1;display:flex;align-items:center;gap:.5rem"><div style="flex:1;height:16px;'
            f'border:2px solid {color};background:linear-gradient(90deg,{color} {w:.0f}%,transparent {w:.0f}%)"></div>'
            f'<span style="font-family:var(--px);font-size:16px;color:{color};min-width:3.6rem">{k}/{n}</span></div>')


def family_bars(rows: list[dict], after: bool = False):
    """계열별 뚫린 수 막대. rows: {family, n, before, after(선택)}. 막대 = 뚫린 비율 (짧을수록 좋음)."""
    head = (f'<div style="display:flex;gap:.8rem;font-family:var(--kr-s);font-size: var(--fs-s);color:#8b96b5;margin-bottom:.3rem">'
            f'<div style="width:11.5rem"></div><div style="flex:1">{"개선 전" if after else "뚫린 수"}</div>'
            + ('<div style="flex:1">개선 후 (같은 공격)</div>' if after else "") + "</div>")
    body = "".join(
        f'<div style="display:flex;gap:.8rem;align-items:center;margin:.35rem 0"><div style="width:11.5rem;'
        f'color:#fff;font-size: var(--fs)">{html.escape(r["family"])}</div>'
        f'{_bar(r["before"], r["n"], ORANGE)}' + (_bar(r["after"], r["n"], CYAN) if after else "") + "</div>"
        for r in rows)
    st.markdown(head + body, unsafe_allow_html=True)


def rec_cards(rows: list[dict]):
    """개선안 목록 (추천 표에서 꺼낸 것). rows: why, diag, rec, ev, prio(선택)"""
    if not rows:
        st.markdown("추천할 개선안이 없어요.")
        return
    out = []
    for r in rows:
        col = ORANGE if r["why"].startswith("많이") else YELLOW
        prio = (f'<span style="font-family:var(--kr-s);font-size: var(--fs-s);color:#000;background:{col};padding:0 .4rem;'
                f'margin-left:.5rem">우선순위 {html.escape(r["prio"])}</span>') if r.get("prio") else ""
        ev = (f'<div style="font-family:var(--kr-s);font-size: var(--fs-s);color:#8b96b5;margin-top:.3rem">근거 (TT EDA 공격 성공률): '
              f'{html.escape(r["ev"])}</div>') if r.get("ev") else ""
        out.append(f'<div style="border:2px solid #33405e;border-left:6px solid {col};padding:.6rem .9rem;margin:.45rem 0">'
                   f'<div style="font-family:var(--kr-s);font-size: var(--fs-s);color:{col}">{html.escape(r["why"])}{prio}</div>'
                   f'<div style="color:#d5dbea;font-size: var(--fs);margin-top:.25rem">{html.escape(r["diag"])}</div>'
                   f'<div class="px-b" style="color:#fff;font-size: var(--fs);margin-top:.25rem">→ {html.escape(r["rec"])}</div>'
                   f'{ev}</div>')
    st.markdown("".join(out), unsafe_allow_html=True)


def cond_table(rows: list[dict], cols: list[tuple[str, str, str]]):
    """방어 1~4 표 (큰 글씨, 방어 색 유지). rows: {"cond", "name", ...}. cols: (키, 머리글, 종류 v=숫자%/s=작은 글씨/t=글자)"""
    head = "<th>방어</th>" + "".join(f"<th>{html.escape(h)}</th>" for _, h, _ in cols)
    body = ""
    for r in rows:
        c = COND_COLORS[r["cond"]]
        cells = ""
        for k, _, kind in cols:
            v = r.get(k)
            if kind == "v":
                cells += f'<td class="v">{"-" if v is None else f"{v:.1%}"}</td>'
            else:
                cells += f'<td class="{kind}">{html.escape(str(v))}</td>'
        body += (f'<tr style="--c:{c}"><td><span class="n">{r["cond"]}</span>{html.escape(r["name"])}</td>{cells}</tr>')
    st.markdown(f'<table class="ct"><tr>{head}</tr>{body}</table>', unsafe_allow_html=True)


def bar_table(rows: list[dict], *, label: str, value: str, lo: str | None = None, hi: str | None = None,
              note: str | None = None, color: str = ORANGE, vmax: float | None = None):
    """가로 막대 표 (연구 결과 화면). rows: dict 목록. value = 0~1 비율 열. lo/hi = 신뢰구간 열(선택)."""
    vmax = vmax or max([r[hi or value] for r in rows] + [1e-9])
    out = []
    for r in rows:
        v = r[value]
        w = 100 * v / vmax
        ci = ""
        if lo and hi:
            l, h = 100 * r[lo] / vmax, 100 * r[hi] / vmax
            ci = (f'<div style="position:absolute;left:{l:.1f}%;width:{max(h - l, .5):.1f}%;top:50%;height:2px;'
                  f'background:#fff"></div><div style="position:absolute;left:{l:.1f}%;top:3px;bottom:3px;width:2px;'
                  f'background:#fff"></div><div style="position:absolute;left:calc({h:.1f}% - 2px);top:3px;bottom:3px;'
                  f'width:2px;background:#fff"></div>')
        nt = (f'<div style="font-family:var(--kr-s);font-size: var(--fs-s);color:#8b96b5;min-width:8.5rem">'
              f'{html.escape(str(r[note]))}</div>') if note else ""
        out.append(f'<div style="display:flex;gap:.8rem;align-items:center;margin:.4rem 0">'
                   f'<div style="width:11.5rem;color:#fff;font-size: var(--fs)">{html.escape(str(r[label]))}</div>'
                   f'<div style="flex:1;position:relative;height:22px;border:2px solid #33405e">'
                   f'<div style="position:absolute;left:0;top:0;bottom:0;width:{w:.1f}%;background:{color}"></div>{ci}</div>'
                   f'<div style="font-family:var(--px);font-size:16px;color:{color};min-width:5.4rem;text-align:right">'
                   f'{100 * v:.1f}%</div>{nt}</div>')
    st.markdown("".join(out), unsafe_allow_html=True)
