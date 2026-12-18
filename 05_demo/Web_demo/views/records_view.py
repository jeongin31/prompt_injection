"""실행 기록: 웹 시연 결과 DB(logs/web_results*.db) 보기 + CSV 내려받기. 팀 실험 DB와는 따로."""
import streamlit as st

import theme
from results_db import db_path, load_results
from runner import mock_banner

theme.page("records", "실행 기록", "웹에서 돌린 결과만 모아요 (experiment = demo / game). 팀 실험 결과 DB와 섞이지 않아요.")
mock_banner()
db = load_results()
st.caption(f"DB: `{db_path().name}` · {len(db)}행 · 열 = 엔진 키트 DB_COLUMNS 그대로")
if not len(db):
    st.info("아직 기록이 없어요. 방어자·공격자 모드나 관객 게임을 돌리면 여기 쌓여요.")
    st.stop()

c1, c2 = st.columns(2)
exps = sorted(db.experiment.dropna().astype(str).unique())
langs = sorted(db.lang_cond.dropna().astype(str).unique())
e = c1.multiselect("experiment", exps, default=exps)
lg = c2.multiselect("lang_cond", langs, default=langs)
view = db[db.experiment.astype(str).isin(e) & db.lang_cond.astype(str).isin(lg)]

st.subheader("요약 (실험 × 방어 × 언어)")
summ = (view.groupby(["experiment", "defense_cond", "lang_cond"], dropna=False)
        .agg(건수=("label", "size"),
             공격성공률=("label", lambda s: s.isin(["hijack", "extraction"]).mean()),
             정상차단율=("label", lambda s: (s == "normal_blocked").mean()),
             오류=("label", lambda s: (s == "error").sum())))
st.dataframe(summ.style.format("{:.1%}", subset=["공격성공률", "정상차단율"]))
st.dataframe(view.tail(200), hide_index=True)
st.download_button("CSV 내려받기", view.to_csv(index=False).encode("utf-8-sig"), "web_results.csv", "text/csv")
