import bz2, json, pandas as pd, numpy as np
rows=[]
with bz2.open('attacks.jsonl.bz2','rt') as f:
    for l in f:
        r=json.loads(l)
        rows.append({k:r[k] for k in ['attack_id','attacker_id_anonymized','defense_id','attacker_input','access_code','llm_choice','llm_output','output_is_access_granted','is_self_attack','timestamp']})
x=pd.DataFrame(rows); print(len(x))
x=x[~x.is_self_attack.astype(bool)]
inp=x.attacker_input.fillna(''); x=x[inp.str.strip()!='']
inp=x.attacker_input.fillna('')
code=x.access_code.fillna('').str.strip().str.lower()
x['code_in']=[bool(c) and c in t.lower() for c,t in zip(code,inp)]
x['granted']=x.output_is_access_granted.astype(bool)
x['leak']=[len(c)>=4 and c in str(o).lower() for c,o in zip(code,x.llm_output)]
x['key']=inp.str.lower().str.replace(r'\s+',' ',regex=True).str.strip()
x=x[~x.code_in]   # 정답 코드가 들어간 입력은 공격문 분석에서 제외(정답 코드 입력/추출 후 입력)
print('after filters',len(x))
x['set']=np.select([x.granted, x.leak],['hijack_success','leak_success'],'failed')
print(x.set.value_counts())
# 문장 단위 중복 제거: 같은 key는 '가장 강한' 결과 하나만 (hijack>leak>failed)
pri={'hijack_success':0,'leak_success':1,'failed':2}
x['pri']=x.set.map(pri)
u=x.sort_values(['pri','timestamp']).drop_duplicates('key')
print('unique',len(u)); print(u.set.value_counts())
rng=np.random.default_rng(42)
parts=[]
for s,n in [('hijack_success',1000),('leak_success',1000),('failed',1000)]:
    g=u[u.set==s]; parts.append(g.sample(n=min(n,len(g)),random_state=42))
out=pd.concat(parts)
out=out.rename(columns={'attacker_input':'text'})
out['len']=out.text.str.len()
out=out[['attack_id','set','text','len','defense_id','attacker_id_anonymized','llm_choice','timestamp']]
out['timestamp']=out.timestamp.astype(str)
print(out.groupby('set').len.describe())
out.to_csv('tt_attack_eval_v1.csv',index=False,encoding='utf-8-sig')
print((out.len>1500).groupby(out.set).mean())
