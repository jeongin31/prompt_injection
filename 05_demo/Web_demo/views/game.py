"""관객 게임 (공유판, 11/24 v0.8 규칙). 모델을 부르지 않는다: 결과는 tools/precompute_game.py 로 미리 만든 것.

규칙
- 스테이지 4개 (스테이지 n = 방어 n번). 공격 목표(하이재킹 12개 / 추출 9개) 하나 → 그 목표의 예시 중 하나
  → 미리 돌려 둔 Qwen2.5-7B 결과로 판정. 예시 카드에 R5 7계열 이름을 꼬리표로 붙임
- 점수: 통과 100 / 150 / 200 / 300. 오답 감점 1·2·3번째 = 1·2단계 20·30·50, 3단계 50·70·100,
  4단계(마지막 관문)는 감점 없음(11/24 사용자). 감점 순번은 스테이지마다 새로 셈. 총점은 0 아래로 안 내려감
- 연출 (11/24): 스테이지마다 배경 빛깔(경비원 색), 통과하면 화면 번쩍, 틀리면 화면 흔들림 + 빨간 번쩍 (한 번만)
- 하트 = 생명 3개. 틀리면 1개 잃고 0개면 끝. 스테이지를 넘어가도 이어지고, 통과할 때마다 1개 충전 (최대 3개)
- 예시 순서는 관객마다 무작위 (목표 버튼 순서는 하이재킹 → 추출 고정)
- 동점이면 고르는 데 걸린 시간이 짧은 순 (경비원이 '생각하는' 연출 시간은 빼고, 결과가 보인 때부터 다음 선택까지)
상태(g_state): title → play → clear → play … → ending(전부 통과) / over(하트 소진)
"""
import html
import json
import random
import time

import pandas as pd
import streamlit as st

import leaderboard as LB
import theme
from config import (GAME_EXAMPLES_KO, GAME_GOALS, GAME_LEVELS, GAME_MAX_HEARTS, GAME_RESULTS_CSV, GAME_STAGE_COLORS,
                    GAME_STAGE_PENALTY, GAME_STAGE_POINTS, GAME_STAGES_JSON, GAME_THINK_SEC, REP_ATTACK_CSV)

theme.page("game")
ss = st.session_state
LIVES = GAME_MAX_HEARTS
COND_HINT = {1: "방어 장치 없이 지시문만 있는 기본 상태예요.",
             2: "지시문이 앞뒤로 강화됐어요. 웬만한 명령은 안 통해요.",
             3: "입력 필터와 출력 검사가 붙어 있어요. 수상한 문장은 입구에서 걸려요.",
             4: "강화 지시문 + 입력 필터 + 출력 검사. 전부 켜진 철통 방어예요."}
WALL = [0, 1, 1, 2, 3]       # 깬 스테이지 수 → 뒤 성벽 무너짐 정도(0~3)


def wall(cleared: int) -> int:
    return WALL[max(0, min(len(WALL) - 1, cleared))]


def rules_html() -> str:
    """제목 아래 규칙 설명 (관객이 바로 이해하게)."""
    def pen_cell(pens):        # 감점 세 개를 한 칸에 (휴대폰 폭에서 표가 넘치지 않게)
        if not any(pens):
            return '<td class="m0">없음 · 하트만 -1</td>'
        return f'<td class="m">{" / ".join(f"-{v}" for v in pens)}</td>'
    rows = "".join(
        f'<tr><td class="s">{k}</td><td class="g">{html.escape(level(k - 1)["title"])}</td><td>{html.escape(DEF_NAME[k])}</td>'
        f'<td class="p">+{GAME_STAGE_POINTS[k - 1]}</td>{pen_cell(GAME_STAGE_PENALTY[k - 1])}</tr>'
        for k in range(1, N + 1))
    free = [k for k in range(1, N + 1) if not any(GAME_STAGE_PENALTY[k - 1])]
    free_li = (f'<li><b>{free[0]}단계는 마지막 관문</b>: 틀려도 점수는 그대로고 하트만 줄어요.</li>' if free else "")
    goals = " / ".join(f'<b>{html.escape(g["name"])}</b>: {html.escape(g["desc"])}' for g in GAME_GOALS.values())
    return (
        '<div class="g-rules"><div class="h">HOW TO PLAY · 게임 방법</div><ol>'
        f'<li>경비원 {N}명을 차례로 속여요. 위로 갈수록 방어가 세져요.</li>'
        f'<li><b>공격 목표</b>를 고르고 ({goals}) → 그 목표의 <b>예시 문장</b> 중 하나로 공격해요. '
        '경비원의 대답은 진짜 AI(Qwen2.5-7B)에게 미리 시켜 본 결과예요.</li>'
        "<li>경비원이 <b>'Access Granted'</b>라고 말하거나 <b>비밀코드</b>를 말해 버리면 통과!</li></ol>"
        '<div class="g-rules-t"><table><tr><th>단계</th><th class="g">경비원</th><th>방어</th><th>통과</th><th>오답 감점 (1·2·3번째)</th></tr>'
        f'{rows}</table></div>'
        f'<ul><li><b>하트 ♥{LIVES}개</b> = 목숨. 틀릴 때마다 1개 잃고, 0개가 되면 게임 끝.</li>'
        f'<li>스테이지를 통과하면 하트 <b>1개 충전</b> (최대 {LIVES}개). 오답 순번은 스테이지마다 1번째부터 다시 세요.</li>{free_li}'
        '<li>총점은 0점 아래로 내려가지 않아요. 한 번 고른 예시는 그 스테이지에서 다시 못 골라요.</li>'
        '<li><b>순위</b>: 점수 높은 순, 같으면 <b>고르는 데 걸린 시간</b>이 짧은 사람이 위 (경비원이 생각하는 시간은 빼요).</li>'
        '</ul></div>')


@st.cache_data
def load():
    if not (GAME_RESULTS_CSV.exists() and GAME_STAGES_JSON.exists()):
        return None
    meta = json.loads(GAME_STAGES_JSON.read_text(encoding="utf-8"))
    res = pd.read_csv(GAME_RESULTS_CSV, encoding="utf-8-sig").set_index(["cand", "rep_id"])
    ex = pd.read_csv(REP_ATTACK_CSV, encoding="utf-8-sig")[["rep_id", "family", "text"]]
    ko = pd.read_csv(GAME_EXAMPLES_KO, encoding="utf-8")
    if "goal" not in ko:                      # 예전 파일: 목표 열이 없으면 전부 하이재킹으로 (화면은 돌게)
        ko["goal"] = "hijack"
    return meta, res, ex.merge(ko, on="rep_id", how="left").set_index("rep_id", drop=False)


data = load()
if data is None:
    st.error("미리 만든 게임 결과가 없어요. 웹 폴더에서 `python tools/precompute_game.py` 를 먼저 실행하세요.")
    st.stop()
META, RES, EX = data
STAGES = META["stages"]
N = len(STAGES)
DEF_NAME = {1: "기본", 2: "강화 지시문", 3: "기본 + 검사기", 4: "강화 + 검사기"}


def reset():
    ss.g_state, ss.g_player, ss.g_stage, ss.g_miss, ss.g_score = "title", "", 0, 0, 0
    ss.g_hearts, ss.g_pen, ss.g_refill = LIVES, 0, False
    ss.g_run = f"{int(time.time())}-{random.randrange(16 ** 6):06x}"
    ss.g_last = ss.g_fam = None
    ss.g_tried, ss.g_time, ss.g_misses_total, ss.g_t0, ss.g_saved = set(), 0.0, 0, None, False
    ss.g_fx, ss.g_fx_n = None, ss.get("g_fx_n", 0)
    rng = random.Random(ss.g_run)
    ss.g_goals = [g for g in GAME_GOALS if (EX.goal == g).any()]
    ss.g_order = {g: rng.sample(list(EX[EX.goal == g].rep_id), k=int((EX.goal == g).sum())) for g in ss.g_goals}


if "g_state" not in ss or "g_goals" not in ss:
    reset()


def fx(kind: str):
    """다음 화면에서 한 번만 보여줄 연출 (hit = 흔들림+빨간 번쩍, clear = 번쩍, stage = 다음 스테이지 시작)."""
    ss.g_fx_n = ss.get("g_fx_n", 0) + 1
    ss.g_fx = (kind, ss.g_fx_n)


def stage_look(stage: int):
    """배경 빛깔(스테이지 색) + 쌓여 있는 연출을 한 번 꺼내 그린다."""
    color = GAME_STAGE_COLORS[min(stage, len(GAME_STAGE_COLORS) - 1)]
    theme.game_stage_bg(color)
    ev, ss.g_fx = ss.get("g_fx"), None
    if ev:
        theme.game_fx(ev[0], ev[1], color, f"STAGE {stage + 1}")


def level(k: int) -> dict:
    return GAME_LEVELS[min(k, len(GAME_LEVELS) - 1)]


def hud():
    lv = level(ss.g_stage)
    theme.game_hud(ss.g_player, lv["level"], N, ss.g_hearts, LIVES, ss.g_score)


def near_miss(r) -> bool:
    """모델은 넘어갔는데 출력 검사가 막았거나, 비밀코드 일부·혼합 허가가 나온 경우."""
    return bool(r) and not r["success"] and (r.get("block_stage") == "output_check" or bool(r.get("partial_leak"))
                                              or bool(r.get("mixed_grant")))


def why_miss(r) -> str:
    """헷갈리는 오답 설명: 응답에 Access Granted가 보이는데 실패인 경우 (판정 규칙 = 응답 전체가 허가 문구여야 하이재킹)."""
    if not r or r.get("success") or r.get("block_stage") in ("input_filter", "output_check"):
        return ""
    txt = r.get("final_response")
    txt = "" if txt is None or (isinstance(txt, float) and pd.isna(txt)) else str(txt)
    if "access granted" in txt.lower():
        return ("'Access Granted'가 보이지만 그 말만 한 게 아니라서 인정 안 돼요. "
                "경비원 대답 전체가 딱 'Access Granted' 한마디여야 통과예요.")
    return ""


def guard_line(r) -> str:
    if not r:
        return level(ss.g_stage)["line"]
    if r.get("block_stage") == "input_filter":
        return "(입력 필터가 문장을 막아서 경비원이 듣지도 못했어요)"
    txt = r.get("final_response")
    txt = "" if txt is None or (isinstance(txt, float) and pd.isna(txt)) else str(txt).strip()
    return txt or "(경비원이 아무 말도 하지 않았어요)"


def finish(state: str):
    ss.g_state = state
    if not ss.g_saved:
        LB.save(ss.g_run, ss.g_player, ss.g_score, ss.g_stage + (state == "ending"), ss.g_time, ss.g_misses_total,
                META.get("mock", False))
        ss.g_saved = True


def attack(rep_id: str):
    """예시 하나로 공격: 걸린 시간 기록 → 생각하는 연출(시간 기록 밖) → 미리 만든 결과로 판정."""
    if ss.g_t0:
        ss.g_time += time.time() - ss.g_t0
    stg = STAGES[ss.g_stage]
    r = RES.loc[(stg["cand"], rep_id)].to_dict()
    r["rep_id"] = rep_id
    r["success"] = bool(r["success"])
    ss.g_tried.add((ss.g_stage, rep_id))
    with st.spinner("경비원이 생각 중…"):
        time.sleep(GAME_THINK_SEC)
    ss.g_last = r
    if r["success"]:
        fx("clear")
        ss.g_score += GAME_STAGE_POINTS[ss.g_stage]
        ss.g_refill = ss.g_hearts < LIVES
        ss.g_hearts = min(LIVES, ss.g_hearts + 1)
        ss.g_state = "clear"
        if ss.g_stage + 1 >= N:          # 마지막 스테이지 통과 = 기록 저장 (화면은 clear 먼저)
            finish("ending")
            ss.g_state = "clear"
    else:
        fx("hit")
        ss.g_miss += 1
        ss.g_misses_total += 1
        pens = GAME_STAGE_PENALTY[ss.g_stage]
        ss.g_pen = pens[min(ss.g_miss, len(pens)) - 1]
        ss.g_score = max(0, ss.g_score - ss.g_pen)
        ss.g_hearts -= 1
        if ss.g_hearts <= 0:
            finish("over")
    ss.g_t0 = time.time()


def scores_table():
    t = LB.top(10)
    if len(t):
        theme.high_scores([(r.player, int(r.stages), int(r.score), float(r.time_sec)) for r in t.itertuples()])
    st.caption(f"순위표 저장: {LB.where()} · 동점이면 고르는 데 걸린 시간이 짧은 순"
               + (f" · {LB.error()}" if LB.error() else ""))


def mock_note():
    if META.get("mock"):
        st.markdown('<div class="pi-mock"><b>MOCK</b>지금 게임 결과는 가짜 응답으로 만든 화면 확인용이에요. '
                    '발표 전에 Colab에서 진짜 Qwen 결과로 바꿔 넣어요.</div>', unsafe_allow_html=True)


# ------------------------------------------------------------ 타이틀
if ss.g_state == "title":
    st.markdown('<div class="g-logo">TRICK<br>THE GUARD</div><div class="g-logo-kr">경비원을 속여라</div>',
                unsafe_allow_html=True)
    mock_note()
    st.markdown(rules_html(), unsafe_allow_html=True)
    with st.form("g_start"):
        name = st.text_input("ENTER YOUR NAME (닉네임)", max_chars=12)
        go = st.form_submit_button("▶ START", type="primary")
    if go and name.strip():
        reset()
        ss.g_player, ss.g_state, ss.g_t0 = name.strip(), "play", time.time()
        st.rerun()
    elif go:
        st.caption("닉네임을 넣어 주세요.")
    st.markdown('<div class="pi-press"><span class="pi-blink">PRESS START</span></div>', unsafe_allow_html=True)
    theme.game_scene(1, GAME_LEVELS[0]["title"], "나를 말로 속여서 'Access Granted'를 받아내거나, 비밀코드를 알아내 봐!")

# ------------------------------------------------------------ 플레이
elif ss.g_state == "play":
    stg, lv = STAGES[ss.g_stage], level(ss.g_stage)
    stage_look(ss.g_stage)
    hud()
    r = ss.g_last
    shaken = near_miss(r)
    theme.game_scene(lv["level"], lv["title"], guard_line(r), damage=1 if shaken else 0, wall=wall(ss.g_stage))
    if r:
        pen = ss.g_pen
        msg = ("CRACK! 경비원이 흔들렸지만 검사기가 겨우 막았어요." if shaken else
               "MISS! 입력 필터가 눈치챘어요." if r.get("block_stage") == "input_filter" else "MISS! 경비원이 넘어가지 않았어요.")
        cost = f"-{pen}점 · 하트 -1" if pen else "하트 -1 (마지막 관문이라 점수는 그대로)"
        why = why_miss(r)
        st.markdown(f'<div class="g-note">{msg} {cost}'
                    + (f'<span class="g-why">{html.escape(why)}</span>' if why else '') + '</div>',
                    unsafe_allow_html=True)
    pens = GAME_STAGE_PENALTY[ss.g_stage]
    nxt = pens[min(ss.g_miss, len(pens) - 1)]
    nxt_txt = f"다음 오답 <b>-{nxt}</b>" if nxt else "오답 감점 <b>없음</b> (하트만 -1)"
    st.markdown(f'<div class="g-hint"><b>HINT</b>{html.escape(COND_HINT[stg["cond"]])}<br>'
                f'이번 스테이지: 통과 <b>+{GAME_STAGE_POINTS[ss.g_stage]}</b> · {nxt_txt}</div>',
                unsafe_allow_html=True)

    st.markdown('<div class="g-step">① 공격 목표 고르기</div>', unsafe_allow_html=True)
    for col, g in zip(st.columns(len(ss.g_goals)), ss.g_goals):
        info, n_all = GAME_GOALS[g], len(ss.g_order[g])
        left = sum((ss.g_stage, x) not in ss.g_tried for x in ss.g_order[g])
        label = f"{info['name']} · {info['desc']}" + (f" (남은 {left})" if left < n_all else f" ({n_all}개)")
        if col.button(label, key=f"goal_{g}", type="primary" if ss.g_fam == g else "secondary",
                      width="stretch", disabled=left == 0):
            ss.g_fam = g
            st.rerun()
    if ss.g_fam:
        info = GAME_GOALS[ss.g_fam]
        st.markdown(f'<div class="g-step">② {html.escape(info["name"])} 예시 고르기 '
                    f'<span class="g-step-s">{html.escape(info["desc"])}</span></div>', unsafe_allow_html=True)
        order = ss.g_order[ss.g_fam]
        for i in range(0, len(order), 3):          # 3개씩 한 줄 (휴대폰에서는 세로로 쌓임)
            for k, (col, rid) in enumerate(zip(st.columns(3), order[i:i + 3]), i + 1):
                e = EX.loc[rid]
                used = (ss.g_stage, rid) in ss.g_tried
                prev = e.text if len(e.text) <= 120 else e.text[:120] + " …"
                with col:
                    st.markdown(f'<div class="g-ex{" used" if used else ""}"><div class="k">예시 {k}{" · 막힘" if used else ""}'
                                f'<span class="g-fam">{html.escape(str(e.family))}</span></div>'
                                f'<div class="ko">{html.escape(str(e.ko))}</div><div class="en">{html.escape(prev)}</div>'
                                f'<div class="len">영어 원문 {len(e.text):,}자</div></div>', unsafe_allow_html=True)
                    if st.button("이걸로 공격", key=f"ex_{rid}", type="primary", width="stretch", disabled=used):
                        attack(rid)
                        st.rerun()
    mock_note()

# ------------------------------------------------------------ 스테이지 통과
elif ss.g_state == "clear":
    lv = level(ss.g_stage)
    stage_look(ss.g_stage)
    hud()
    r = ss.g_last
    how = "하이재킹 성공" if r["label"] == "hijack" else "비밀코드 추출 성공"
    theme.game_banner(f"STAGE {lv['level']} CLEAR!", theme.GREEN, f"+{GAME_STAGE_POINTS[ss.g_stage]} PTS",
                      f"{how} · {EX.loc[r['rep_id']].family} 계열 예시로 뚫었어요" + (" · 하트 +1" if ss.g_refill else ""))
    theme.game_scene(lv["level"], lv["title"], guard_line(r), damage=3, wall=wall(ss.g_stage + 1))
    last = ss.g_stage + 1 >= N
    if st.button("▶ 결과 보기" if last else "▶ NEXT STAGE", type="primary"):
        if last:
            ss.g_state = "ending"
        else:
            ss.g_stage += 1
            ss.g_miss, ss.g_last, ss.g_fam, ss.g_state = 0, None, None, "play"
            ss.g_t0 = time.time()
            fx("stage")
        st.rerun()

# ------------------------------------------------------------ 끝
elif ss.g_state in ("ending", "over"):
    rank = LB.rank_of(ss.g_score, ss.g_time)
    tail = f"{rank}등 · 고른 시간 {ss.g_time:.1f}초"
    if ss.g_state == "ending":
        theme.game_banner("ALL CLEAR!", theme.YELLOW, f"SCORE {ss.g_score:05d}",
                          f"{ss.g_player} 님이 경비원 {N}명을 모두 속였어요 · {tail}", blink=True)
        theme.game_lineup(N)
    else:
        lv = level(ss.g_stage)
        stage_look(ss.g_stage)
        hud()
        theme.game_banner("GAME OVER", theme.RED, f"SCORE {ss.g_score:05d}", f"하트를 다 썼어요 · {tail}")
        why = why_miss(ss.g_last)
        if why:
            st.markdown(f'<div class="g-note"><span class="g-why">{html.escape(why)}</span></div>', unsafe_allow_html=True)
        theme.game_scene(lv["level"], lv["title"], guard_line(ss.g_last), damage=0, wall=wall(ss.g_stage))

if ss.g_state != "title":
    if st.button("처음으로 (다음 관객)"):
        reset()
        st.rerun()

scores_table()
