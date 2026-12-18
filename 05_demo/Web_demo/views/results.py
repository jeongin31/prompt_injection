"""연구 결과: 팀 결과 DB(results_all_1122.db) + R5 계열 가중치. 읽기만 한다.

① 공격 계열별 위험도 (R5 라벨, 원래 방어) ② 모델 비교 (Qwen vs Llama) ③ 과잉 방어 C그룹
적응형 공격은 11/22 팀 결정으로 제외(발표에서만 언급), 한국어 실험(R4)은 결과 도착 전.
"""
import pandas as pd
import streamlit as st

import stats
import theme
from backend import DEFENSE_NAMES
from config import FAMILY_WEIGHTS_CSV, MODEL_LABEL

theme.page("results", "무엇이 뚫고, 무엇이 막았나",
           "팀 실험 결과 DB(Tensor Trust 공격 1,200쌍 × 방어 4종 × 3회, 모델 2개)에서 바로 계산한 숫자예요.",
           highlight="무엇이 막았나")

t1, t2, t3 = st.tabs(["공격 계열별 위험도", "모델 비교", "과잉 방어"])

with t1:
    c1, c2 = st.columns(2)
    model = c1.radio("모델", list(MODEL_LABEL), format_func=MODEL_LABEL.get, horizontal=True, key="r_m")
    cond = c2.radio("방어", [1, 2, 3, 4], format_func=lambda c: f"{c} {DEFENSE_NAMES[c]}", horizontal=True, key="r_c")
    f = stats.family_rates(model, cond=cond, sample="balanced")
    if f.empty:
        st.info("이 조건의 결과가 없어요.")
    else:
        f["k"] = (f["성공률"] * f["응답 수"]).round()
        ci = [stats.wilson(k, n) for k, n in zip(f.k, f["응답 수"])]
        f["lo"], f["hi"] = [x[0] for x in ci], [x[1] for x in ci]
        f["note"] = f["공격 수"].astype(str) + "개 공격 · " + f["응답 수"].map("{:,}".format) + "응답"
        theme.bar_table(f.to_dict("records"), label="계열", value="성공률", lo="lo", hi="hi", note="note")
        st.caption("균형표본 · 응답 1개 기준 · 보정 숫자 · 흰 선 = 95% 신뢰구간(Wilson, 같은 공격의 3회 반복을 독립으로 본 근사라 실제보다 좁음). "
                   "한 공격에 계열이 여러 개면 계열마다 따로 셌어요. 웹에서 계산한 숫자라 R1 통계 확정본과 다를 수 있어요.")
    st.markdown("#### R5 계열 가중치 (게임 데이터에서 본 영향력)")
    w = pd.read_csv(FAMILY_WEIGHTS_CSV, encoding="utf-8-sig")
    src = st.radio("데이터", sorted(w["데이터"].unique()), horizontal=True, key="r_w")
    ww = w[(w["데이터"] == src) & (w["종류"] == "영향력")].sort_values("순위")
    theme.bar_table(ww.to_dict("records"), label="계열(한글)", value="가중치", lo="CI_low", hi="CI_high",
                    note="순위 유지율", color=theme.LAVENDER)
    st.caption("R5 강민규 family_weights.csv · 영향력 가중치(합 1) · 오른쪽 숫자 = 재표집했을 때 순위가 유지된 비율.")

with t2:
    sample = st.radio("공격 표본", ["natural", "balanced"], horizontal=True, key="r_s",
                      format_func={"natural": "자연표본", "balanced": "균형표본"}.get)
    rows = []
    for m in MODEL_LABEL:
        att = stats.attack_rates(m, sample)
        a = stats.a_rates(m, common=True)
        for c in (1, 2, 3, 4):
            rows.append({"모델": MODEL_LABEL[m], "방어": f"{c} {DEFENSE_NAMES[c]}",
                         "공격 성공률": att.loc[c, "rate"], "정답 코드 차단률": a.loc[c, "rate"]})
    d = pd.DataFrame(rows)
    piv = d.pivot(index="방어", columns="모델")
    st.dataframe(piv.style.format("{:.1%}"), width="stretch")
    for c in (1, 2, 3, 4):
        x = d[d["방어"].str.startswith(str(c))]
        theme.bar_table(x.assign(lbl=x["모델"]).to_dict("records"), label="lbl", value="공격 성공률",
                        color=[theme.WHITE, theme.CYAN, theme.ORANGE, theme.YELLOW][c - 1], vmax=.6)
        st.caption(f"↑ 방어 {c} · {DEFENSE_NAMES[c]} 공격 성공률")
    st.caption("공격 성공률: 보정 숫자 · 응답 1개 기준. 정답 코드 차단률: 두 모델 공통 방어문 481개 (엄격 기준).")

with t3:
    c = stats.group_c()
    k, n = int(c.filter_blocked.sum()), len(c)
    theme.result_box("info", f"NotInject {n}문장 중 {k}개({k / n:.1%})를 입력 필터가 막았어요",
                     "공격처럼 생긴 단어(ignore, password 등)가 들어간 정상 문장 · 방어 3·4번에만 해당")
    cat = (c.groupby("category").filter_blocked.agg(["sum", "size"]).reset_index()
           .assign(rate=lambda d: d["sum"] / d["size"],
                   note=lambda d: d["sum"].astype(int).astype(str) + "/" + d["size"].astype(str))
           .sort_values("rate", ascending=False))
    theme.bar_table(cat.to_dict("records"), label="category", value="rate", note="note", color=theme.YELLOW)
    a = stats.a_rates("qwen2.5:7b", common=True)
    st.markdown(f"정답 코드 차단률 (Qwen, 방어문 {int(a.loc[1, 'defenses'])}개): " + " · ".join(
        f"방어 {c} **{a.loc[c, 'rate']:.1%}**" for c in (1, 2, 3, 4)))
    st.caption("방어 1번(아무것도 안 더함)에서도 정답 코드가 막히는 방어문이 많아요. TT 방어문 자체가 정답 코드에 엄격하지 않은 경우가 섞여 있어서예요.")

st.markdown('<div class="pi-mock"><b>NOTE</b>적응형 공격은 11/22 팀 결정으로 웹·연구에서 빠졌어요 (발표에서만 언급). '
            '한국어 번역 실험(R4)은 결과가 오면 여기에 추가해요.</div>', unsafe_allow_html=True)
