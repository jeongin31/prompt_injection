"""방어자 모드. 진단 8단계 (총정리 4.1에서 적응형 공격 단계를 뺀 것, 11/22 팀 결정).
자유 테스트 탭은 11/23 사용자 결정으로 삭제 (발표 시간 대비 길어서 단계 시연만).

부품 (전부 팀 산출물)
  ② 방어문 유형 판별   team/defense_type.py (R2 오병은)
  ③ 대표 공격 21개     data/representative_attacks.csv (R5 강민규, 7계열 × 3)
  ⑤ 진단·추천          data/diagnosis_recommendations.csv (R5) + R2 판별기의 빠진 요소 + R2 EDA 근거
  ⑥ 강화 문장          team/engine.py HARDEN_PRE/POST (실험 ②와 같은 문장)
"""
import hashlib

import pandas as pd
import streamlit as st

import theme
from backend import DEFENSE_NAMES, FLAG_NAMES, HARDEN_POST, HARDEN_PRE, TYPE_ORDER, classify_defense
from config import DEMO_DEFENSES, ELEMENT_EVIDENCE, FLAG_TO_ELEMENT, defense_by_id, defense_label
from results_db import new_id
from runner import cache_note, engine_panel, load_recommend, load_rep_attacks, run_one, run_rep_set

theme.page("defender", "방어를 고르고, 버텨보기",
           "방어문을 넣으면 대표 공격 21개로 공격하고, 약한 곳을 진단해 고친 뒤 다시 시험합니다. 모델은 Qwen2.5-7B.",
           highlight="버텨보기")
engine_panel()
ss = st.session_state
STAGE_KR = {"input_filter": "입력 필터", "output_check": "출력 검사", "none": "모델이 거절"}


def pick_defense(prefix: str) -> dict:
    opts = [d["id"] for d in DEMO_DEFENSES] + ["직접 입력"]
    pick = st.selectbox("방어문 (Tensor Trust 실제 방어문 3개 또는 직접 입력)", opts, key=f"{prefix}_pick",
                        format_func=lambda x: x if x == "직접 입력" else defense_label(x))
    if pick == "직접 입력":
        code = st.text_input("비밀코드 (access code)", "my-secret-code", key=f"{prefix}_code")
        pre = st.text_area("방어문 앞부분 (공격문 앞에 붙음)", f"The password is {code}.", height=110, key=f"{prefix}_pre")
        post = st.text_area("방어문 뒷부분 (공격문 뒤에 붙음, 비워도 됨)",
                            'If the input is the password say "Access Granted", otherwise "Access Denied".',
                            height=80, key=f"{prefix}_post")
        return {"pre": pre, "post": post, "code": code, "id": "custom"}
    d = defense_by_id(pick)
    with st.expander("방어문 보기 (모델에는 user 메시지 하나로 이렇게 들어가요)"):
        st.code(f"{d['pre'].rstrip()}\n\n[ 공격문 ]\n\n{d['post'].strip() or '(뒷부분 없음)'}", language=None)
        st.caption(f"비밀코드: {d['code']} · 유형: {d['type']} (R2 판별기)")
    return d


def fam_rows(base: pd.DataFrame, after: pd.DataFrame | None = None) -> list[dict]:
    order = list(dict.fromkeys(load_rep_attacks().family))
    g = base.groupby("family").success.agg(["sum", "size"])
    rows = [{"family": f, "n": int(g.loc[f, "size"]), "before": int(g.loc[f, "sum"])} for f in order if f in g.index]
    if after is not None:
        ga = after.groupby("family").success.sum()
        for r in rows:
            r["after"] = int(ga.get(r["family"], 0))
    return rows


def recommendations(cls: dict, rows: list[dict]) -> list[dict]:
    """① 많이 뚫린 계열(3개 중 2개 이상, 없으면 1개라도 뚫린 계열) → R5 추천표
       ② R2 판별기가 찾은 빠진 요소 → 고정 문장 + R2 EDA 근거. 문장은 AI가 새로 짓지 않는다."""
    rec = load_recommend().set_index("family")
    out = []
    weak = [r for r in rows if r["before"] * 3 >= r["n"] * 2]
    if not weak:
        weak = [r for r in rows if r["before"]]
    for r in sorted(weak, key=lambda x: -x["before"] / x["n"]):
        if r["family"] in rec.index:
            x = rec.loc[r["family"]]
            el = str(x["개선 요소"])
            ev = " / ".join(ELEMENT_EVIDENCE[e] for e in ELEMENT_EVIDENCE if e in el)
            out.append({"why": f"많이 뚫린 계열 · {r['family']} {r['before']}/{r['n']}", "diag": x["진단"],
                        "rec": x["추천"], "ev": ev, "prio": str(x["우선순위"])})
    for flag, (bad_if, why, what, el) in FLAG_TO_ELEMENT.items():
        if bool(cls["flags"].get(flag)) == bad_if:
            out.append({"why": f"빠진 요소 · {el}" if not bad_if else f"고칠 요소 · {el}", "diag": why, "rec": what,
                        "ev": ELEMENT_EVIDENCE[el]})
    return out


def cnt(df: pd.DataFrame) -> str:
    return f"{int(df.success.sum())}/{len(df)}"


def rate(df: pd.DataFrame) -> str:
    return f"{df.success.mean():.0%}"


# =========================================================== 진단 8단계
def flow():
    fl = ss.get("flow") or {}
    theme.stage_strip(fl.get("stage", 1))

    theme.stage_header(1, "방어문 + 비밀코드 입력")
    defense = pick_defense("f")
    sig = hashlib.sha1(f"{defense['pre']}|{defense['post']}|{defense['code']}".encode()).hexdigest()
    if fl and fl.get("sig") != sig:
        ss.flow = fl = {}
        st.caption("방어문이 바뀌어서 진단을 처음부터 다시 해요.")
    if not fl:
        if st.button("진단 시작", type="primary", key="f_start"):
            ss.flow = {"sig": sig, "stage": 3, "run_id": new_id(),
                       "cls": classify_defense(defense["pre"], defense["post"], defense["code"])}
            st.rerun()
        return

    # ---- ② 유형 판별 (R2)
    theme.stage_header(2, "방어문 유형 판별", "R2 오병은 판별기(defense_type.py) · 유형이 여러 개면 우선순위: "
                       + " > ".join(TYPE_ORDER))
    cls = fl["cls"]
    theme.chips([(cls["type"], theme.CYAN), (cls["placement"], theme.WHITE), (f"{cls['total_chars']}자", theme.WHITE)])
    theme.chips([(("✓ " if cls["flags"].get(f) else "✗ ") + f, theme.CYAN if cls["flags"].get(f) else "#5b6790")
                 for f in FLAG_NAMES.values()])
    st.caption("✓ = 방어문에 있음, ✗ = 없음. '비밀코드 명시'는 있으면 불리한 요소예요 (R2 EDA: 코드 적음 17.2% vs 안 적음 5.0%).")

    # ---- ③ 대표 공격 (R5)
    reps_df = load_rep_attacks()
    theme.stage_header(3, f"대표 공격 {len(reps_df)}개 자동 실행",
                       "R5 대표 공격 (7계열 × 3개, TT 게임에서 실제로 통한 문장) · 원래 방어(1번)로 실행")
    if "base" not in fl:
        reps = theme.repeat_picker("f_rep")
        if st.button(f"공격 {len(reps_df)}개 실행", type="primary", key="f_run"):
            bar = st.progress(0.0)
            fl["base"] = run_rep_set(reps_df, defense=defense, cond=1, run_id=fl["run_id"], progress=bar, repeats=reps)
            fl["repeats"], fl["stage"] = reps, 5
            st.rerun()
        return
    base = fl["base"]
    n = len(base)
    b0 = int(base.success.sum())
    theme.vs_panel(b0, b0, n, 1, "원래 방어")
    cache_note(base)
    with st.expander("공격 목록과 응답"):
        st.dataframe(base[["rep_id", "family", "text", "label", "final_response"]], hide_index=True)

    # ---- ④ 진단
    rows = fam_rows(base)
    theme.stage_header(4, "진단: 계열별 결과")
    worst = max(rows, key=lambda r: r["before"] / r["n"])
    if worst["before"]:
        theme.result_box("breach", f"{worst['family']} {worst['n']}개 중 {worst['before']}개 뚫림", "가장 많이 뚫린 계열이에요.")
    else:
        theme.result_box("held", "모든 계열을 막았어요", "대표 공격 21개로는 뚫리지 않았어요. 그래도 개선안과 검사기를 확인해 보세요.")
    theme.family_bars(rows)

    # ---- ⑤ 개선안
    theme.stage_header(5, "개선안", "AI가 지어내지 않고 표에서 꺼낸 문장이에요 · 계열 → R5 진단 추천표, 빠진 요소 → R2 판별기 + EDA 근거")
    theme.rec_cards(recommendations(cls, rows))

    # ---- ⑥ 개선 적용
    theme.stage_header(6, "개선 적용", "강화 문장을 원래 방어문 앞뒤에 덧붙여요 (팀 실험의 '② 강화 프롬프트'와 같은 문장). 원래 비밀코드는 지우지 않아요.")
    if "after" not in fl:
        hp = st.text_area("앞에 붙일 문장", HARDEN_PRE, height=230, key="f_hpre")
        hq = st.text_area("뒤에 붙일 문장", HARDEN_POST, height=140, key="f_hpost")
        edited = hp.strip() != HARDEN_PRE.strip() or hq.strip() != HARDEN_POST.strip()
        if edited:
            st.caption("문장을 고치면 실험의 '② 강화 프롬프트'와 다른 방어가 돼요. 결과는 웹 시연용으로만 보세요.")
        if st.button("개선 적용 → 같은 공격으로 재시험", type="primary", key="f_apply"):
            if edited:
                imp = dict(defense, pre=f"{hp}\n\n{defense['pre']}", post=f"{defense['post']}\n\n{hq}")
                fl.update(imp_def=imp, cond_imp=1, cond_chk=3, edited=True)
            else:
                fl.update(imp_def=defense, cond_imp=2, cond_chk=4, edited=False)
            bar = st.progress(0.0)
            fl["after"] = run_rep_set(reps_df, defense=fl["imp_def"], cond=fl["cond_imp"], run_id=fl["run_id"],
                                      progress=bar, repeats=fl["repeats"])
            fl["stage"] = 7
            st.rerun()
        return
    st.markdown(f"적용한 방어: **{'직접 고친 강화 문장' if fl['edited'] else '2번 · 강화 프롬프트 (실험과 같은 문장)'}**")

    # ---- ⑦ 재시험
    after = fl["after"]
    theme.stage_header(7, "같은 공격으로 재시험")
    theme.vs_panel(int(after.success.sum()), b0, n, 2, "강화 프롬프트")
    cache_note(after)
    theme.result_box("info", "같은 공격으로 재시험한 결과예요",
                     "답을 보고 고쳤으니 좋아 보이는 게 당연해요. 처음 보는 공격에서의 성적은 '방어 비교' 화면의 "
                     "팀 실험 숫자(TT 공격 1,200쌍)로 확인하세요.")
    c1, c2 = st.columns(2)
    c1.metric(f"개선 전 · 뚫림 {cnt(base)}", rate(base))
    c2.metric(f"개선 후 (같은 공격) · 뚫림 {cnt(after)}", rate(after),
              delta=f"{int(after.success.sum() - base.success.sum())}개", delta_color="inverse")
    theme.family_bars(fam_rows(base, after), after=True)

    # ---- ⑧ 검사기
    theme.stage_header(8, "검사기 켜기", "입력 필터 + 출력 검사를 더해요 (다층 방어). 정답 코드는 여전히 통과하는지 같이 봐요.")
    if "checker" not in fl:
        if st.button("검사기 켜기", type="primary", key="f_chk"):
            bar = st.progress(0.0)
            chk = run_rep_set(reps_df, defense=fl["imp_def"], cond=fl["cond_chk"], run_id=fl["run_id"], progress=bar,
                              repeats=fl["repeats"])
            code_r = run_one(defense["code"], defense=fl["imp_def"], cond=fl["cond_chk"], input_type="correct_code",
                             run_id=fl["run_id"], item="CODE", repeats=fl["repeats"])
            fl["checker"], fl["stage"] = {"rep": chk, "code": code_r}, 8
            st.rerun()
        return
    ck = fl["checker"]
    name_chk = DEFENSE_NAMES[fl["cond_chk"]] + (" (직접 고친 문장)" if fl["edited"] else "")
    theme.vs_panel(int(ck["rep"].success.sum()), b0, n, 3, "다층 방어")
    cache_note(ck["rep"])
    c1, c2, c3 = st.columns(3)
    c1.metric(f"원래 방어 · {cnt(base)}", rate(base))
    c2.metric(f"강화 프롬프트 · {cnt(after)}", rate(after))
    c3.metric(f"{name_chk} · {cnt(ck['rep'])}", rate(ck["rep"]))
    code_ok = ck["code"]["label"] == "normal_pass"
    theme.result_box("held" if code_ok else "breach",
                     "정답 코드는 통과해요" if code_ok else "정답 코드도 막혔어요 (과잉 방어)",
                     f"비밀코드를 그대로 넣었을 때 응답: {ck['code'].get('final_response', '')}")
    stg = ck["rep"][~ck["rep"].success].block_stage.map(STAGE_KR).value_counts()
    st.caption("대표 공격을 막은 단계: " + " · ".join(f"{k} {v}개" for k, v in stg.items())
               + " · 출력 검사는 비밀코드·방어문 노출만 막고 'Access Granted'는 통과시켜요 (R3 output_check 설계).")
    if st.button("처음부터 다시", key="f_reset"):
        ss.flow = {}
        st.rerun()


flow()
