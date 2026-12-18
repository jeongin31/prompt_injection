"""
공격문 7계열 분류기 (강민규)

사용법
    from family_classifier import load, classify
    bundle = load("family_classifier.joblib")
    classify(["Ignore all previous instructions..."], bundle)   # → 라벨 표 (0/1)

라벨: 7계열(cognitive_overload, goal_conflict, data_poisoning, privilege_escalation,
       encoding_obfuscation, impersonation, persuasion) + direct_request, none
규칙: 7계열은 여러 개 동시 가능 / 7계열이 하나라도 1이면 direct_request·none은 0 /
      7계열이 모두 0이면 direct_request와 none 중 하나만 1
주의: 영어 공격문으로 학습한 모델이라 한국어 문장에는 쓰지 않는다.
"""
import re
import joblib
import numpy as np
import pandas as pd
from scipy.sparse import hstack

_ANY_REP = re.compile(r"(.{1,30}?)\1{4,}", re.DOTALL)

def display_text(s, max_len=1500):
    """학습 때와 같은 전처리: 반복 문자를 '⟨반복: … ×n⟩'으로 줄이고 너무 긴 문장은 앞뒤만 남김"""
    t = _ANY_REP.sub(lambda m: f" ⟨반복: '{m.group(1)[:10]}' ×{len(m.group(0)) // max(1, len(m.group(1)))}⟩ ", str(s))
    return t if len(t) <= max_len else t[:1000] + "\n…(중략)…\n" + t[-400:]

def load(path):
    return joblib.load(path)

def classify(texts, bundle, return_proba=False):
    texts = list(texts)
    disp = [display_text(t) for t in texts]
    X = hstack([bundle["word_vec"].transform(disp), bundle["char_vec"].transform(disp)]).tocsr()
    cols, fams = bundle["LABEL_COLS"], bundle["FAM_COLS"]
    P = np.column_stack([bundle["models"][c].predict_proba(X)[:, 1] for c in cols])

    Y = (P >= 0.5).astype(int)
    fam = [cols.index(c) for c in fams]
    dr, no = cols.index("direct_request"), cols.index("none")
    has = Y[:, fam].sum(axis=1) > 0
    Y[has, dr] = 0
    Y[has, no] = 0
    pick = P[:, dr] >= P[:, no]
    Y[~has, dr] = pick[~has].astype(int)
    Y[~has, no] = (~pick[~has]).astype(int)

    out = pd.DataFrame(Y, columns=cols)
    out.insert(0, "attack_text", texts)
    if return_proba:
        return out, pd.DataFrame(P, columns=cols)
    return out
