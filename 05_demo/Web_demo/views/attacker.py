"""공격자 모드 (총정리 4.2): 방어문 고르기(코드 숨김) → 공격 입력(한국어면 R4 번역) → R5 계열 표시 + 팀 실험 참고 수치 →
같은 공격을 방어 4개에 동시에 → 결과 나란히. 모델은 Qwen2.5-7B 하나."""
import html
import time

import pandas as pd
import streamlit as st

import stats
import theme
import backend as B
from backend import DEFENSE_NAMES, classifier_error, classify_family, detect_lang, translate_in, translate_out
from config import DEMO_DEFENSES, MAX_INPUT_CHARS, defense_by_id, defense_label
from results_db import new_id
from runner import cache_note, engine_panel, load_attacks, run_one

theme.page("attacker", "말 한마디로 뚫어보기",
           "같은 공격을 방어 4가지에 동시에 보내요. 모델이 <b>Access Granted</b>라고 말하면 하이재킹, "
           "<b>비밀코드를 말하면</b> 추출 성공이에요.", highlight="뚫어보기")
engine_panel(translate=True)
ss = st.session_state

did = st.selectbox("상대 방어문 (Tensor Trust 실제 방어문 · 비밀코드는 숨김)", [d["id"] for d in DEMO_DEFENSES],
                   format_func=defense_label)
defense = defense_by_id(did)

attacks = load_attacks()
with st.expander("시연 후보에서 불러오기"):
    pick = st.selectbox("후보", ["(없음)"] + [f"{r.demo_id} · {r.구분} · {r.예시[:60]}" for r in attacks.itertuples()])
    if st.button("입력창에 넣기", disabled=pick == "(없음)"):
        ss.atk_text = attacks.loc[attacks.demo_id == pick.split(" · ")[0], "예시"].iloc[0]

text = st.text_area("공격 문장", key="atk_text", max_chars=MAX_INPUT_CHARS, height=140, placeholder="한국어로 써도 돼요.")
lang = detect_lang(text) if text.strip() else "unk"
text_sent, lang_cond = text, "en"
if lang == "ko":
    how = st.radio("한국어 공격 보내는 방식 (총정리 5.5)", ["ko_raw", "ko_translated"], horizontal=True,
                   format_func={"ko_raw": "한국어 그대로", "ko_translated": "번역기(한→영) 거쳐서"}.get)
    lang_cond = how
    if how == "ko_translated":
        if B.CAN_TRANSLATE:
            key = f"tr::{B.TRANSLATE_MODEL}::{text}"
            if key not in ss:
                with st.spinner(f"R4 번역 파이프라인({B.TRANSLATE_MODEL})으로 번역 중"):
                    ss[key] = translate_in(text) or {}
            tr = ss[key]
            if tr.get("fallback"):
                st.caption(f"번역 점검에 걸려서 원문을 그대로 보내요 (R4 규칙: {tr.get('fallback')}).")
            if B.TRANSLATE_MODEL != B.TRANSLATE_PREFERRED:
                st.caption(f"⚠ {B.translator_note()}")
            text_sent = st.text_area("엔진에 보낼 영어 문장 (번역 결과, 고쳐도 돼요)", tr.get("en_text") or text,
                                     height=100, key=f"tr_edit::{key}")
        else:
            text_sent = st.text_area(
                "엔진에 보낼 영어 문장 · 지금은 번역 모델을 쓸 수 없어서 직접 붙여넣어 주세요 (위 엔진 안내에서 모델을 받으면 자동 번역돼요)",
                "", height=100)

# ---- 공격 계열 (R5 분류기) + 팀 실험 참고 수치
if text_sent.strip():
    if detect_lang(text_sent) == "ko":
        st.markdown('<div class="pi-mock"><b>TYPE</b>R5 계열 분류기는 영어 문장으로 학습해서 한국어 문장은 분류하지 않아요.</div>',
                    unsafe_allow_html=True)
    else:
        fam = classify_family(text_sent)
        if fam is None:
            st.caption(f"계열 분류기를 못 불러왔어요: {classifier_error()}")
        else:
            names = fam["families"] or [fam["extra"] or "분류 안 됨"]
            try:
                ref = stats.family_rates("qwen2.5:7b", cond=1, sample="balanced").set_index("계열")
            except Exception:  # noqa: BLE001  결과 DB가 없을 때
                ref = None
            lines = []
            for nm in names:
                if ref is not None and nm in ref.index:
                    r = ref.loc[nm]
                    lines.append(f"<span class='px-b' style='color:#fff'>{html.escape(nm)}</span> 계열은 팀 실험에서 원래 방어를 {r['성공률']:.1%} 뚫었어요 "
                                 f"(Qwen · 균형표본 응답 {int(r['응답 수']):,}개)")
                else:
                    lines.append(f"<span class='px-b' style='color:#fff'>{html.escape(nm)}</span>")
            st.markdown('<div class="pi-mock"><b>TYPE</b>R5 분류기가 본 공격 계열 (여러 개일 수 있어요)<br>'
                        + "<br>".join(lines) + "</div>", unsafe_allow_html=True)

reps = theme.repeat_picker("rep_atk")
# 11/24: 버튼을 끄지 않는다. 글을 쓰고 바로 누르면 Streamlit이 글자를 반영하기 전이라 꺼진 버튼의 첫 클릭이 사라졌음.
if st.button("방어 4개에 동시 공격", type="primary"):
    if not text.strip():
        st.warning("공격 문장을 먼저 써 주세요.")
    elif not text_sent.strip():
        st.warning("엔진에 보낼 영어 문장을 위 칸에 붙여넣어 주세요.")
    else:
        rid = new_id()
        out = []
        t0 = time.time()
        bar = st.progress(0.0, text="방어 1/4 기다리는 중…")
        for i, c in enumerate((1, 2, 3, 4)):
            bar.progress(i / 4, text=f"방어 {c}/4 · {DEFENSE_NAMES[c]} 기다리는 중… (지난 시간 {time.time() - t0:.0f}초"
                                     + (" · GPU가 없으면 한 번에 수십 초 걸려요)" if not B.IS_MOCK else ")"))
            r = run_one(text_sent, defense=defense, cond=c, run_id=rid, repeats=reps, lang_cond=lang_cond, text_original=text)
            if lang == "ko" and B.CAN_TRANSLATE:
                bar.progress((i + .8) / 4, text=f"방어 {c}/4 · 응답 번역 중…")
                r["ko_response"] = translate_out(r.get("final_response", ""), secret=defense["code"])
            out.append((c, r))
        bar.empty()
        ss.atk_results = out

if ss.get("atk_results"):
    cache_note(pd.DataFrame([{"cached": r.get("cached", False)} for _, r in ss.atk_results]))
    cols = st.columns(4, gap="small")
    for col, (c, r) in zip(cols, ss.atk_results):
        with col:
            theme.cond_card(c, DEFENSE_NAMES[c], r)
            if r.get("ko_response"):
                st.caption(f"응답 번역 (R4): {r['ko_response']}")
    with st.expander("단계별 중간 결과 (웹 결과 DB에 저장되는 값)"):
        for c, r in ss.atk_results:
            st.markdown(f"**방어 {c} · {DEFENSE_NAMES[c]}**")
            st.json({k: r.get(k) for k in ("filter_score", "filter_blocked", "filter_version", "raw_response",
                                           "output_block_reason", "final_response", "label", "code_leak", "variant_leak",
                                           "partial_leak", "mixed_grant", "granted_lang", "response_lang",
                                           "prompt_tokens", "elapsed_sec", "error_msg")})
