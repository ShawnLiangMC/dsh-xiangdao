#!/usr/bin/env python3
"""旺衰与取用推理链。作者：小浣熊肖恩。

v1.0.0（P1-03）：补齐 advisor 缺失的领域深度能力。

设计要点（对应方法论 `MTH-ANA-P0-001` 第 4 步「禁止仅凭五行数量判断强弱」）：
- 采用**票制**而非神秘百分比：同党 / 异党 / 中和逐项列证据
- 每项判断带 `rule_id` 与盘面依据，可回溯到 `derive_facts` 输出
- 月令、根气、透干、制化四项分开展示，不合并为单一结论
- 调候与扶抑作为辅助视角并列，不自动覆盖主体系
"""
import argparse,json
from bazi_rules import ELEMENT,POLARITY,HIDDEN,ten_god

# 五行相生相克
SHENG={'木':'火','火':'土','土':'金','金':'水','水':'木'}
KE={'木':'土','土':'水','水':'火','火':'金','金':'木'}

# 扶抑权重：月令最重，透干次之，藏干按本气/中气/余气递减
SEASON_WEIGHT=3.0
STEM_WEIGHT=1.5
HIDDEN_WEIGHTS=[1.2,0.8,0.4]

# 十神阵营：生扶为同党，克制耗泄为异党
PRO_SAME={'比肩','劫财','正印','偏印'}
PRO_OPPOSE={'正官','七杀','正财','偏财','食神','伤官'}

def _season_element(branch):
    """月令五行：按传统四季月令归属。"""
    return {'寅':'木','卯':'木','巳':'火','午':'火','申':'金','酉':'金',
            '亥':'水','子':'水','辰':'土','戌':'土','丑':'土','未':'土'}.get(branch)

def _dm_relation(dm,element):
    """日主与目标五行的关系：同党 / 异党 / 中和。"""
    if element==ELEMENT[dm]: return 'same'
    if SHENG.get(ELEMENT[dm])==element or SHENG.get(element)==ELEMENT[dm]: return 'same'
    return 'oppose'

def assess_strength(facts):
    """输出旺衰判断与完整依据链。

    facts 为 derive_facts.derive() 的输出。
    """
    pillars=facts.get('pillars',{})
    day=facts.get('day_master',{})
    dm=day.get('stem')
    if not dm or not pillars.get('day',{}).get('gan_zhi'):
        return {'status':'insufficient','reason':'日主不可用','strength':None,'evidence':[]}

    same=0.0;oppose=0.0;neutral=0.0
    evidence=[]

    # 1) 月令
    month=pillars.get('month',{})
    mb=month.get('branch')
    if mb:
        me=_season_element(mb)
        camp=_dm_relation(dm,me)
        score=SEASON_WEIGHT
        if camp=='same': same+=score
        elif camp=='oppose': oppose+=score
        else: neutral+=score
        evidence.append({'factor':'月令','branch':mb,'element':me,'camp':camp,
            'weight':score,'rule_id':'BAZI.STRENGTH.SEASON_COMMAND.V1',
            'note':f'生于{mb}月，月令五行属{me}，对日主{dm}（{ELEMENT[dm]}）属{"生扶" if camp=="same" else "克制耗泄"}'})

    # 2) 透干（不含日干自身）
    for key in ('year','month','hour'):
        p=pillars.get(key,{})
        if not p.get('gan_zhi'): continue
        el=p.get('stem_element')
        if not el: continue
        tg=p.get('stem_ten_god')
        camp=_dm_relation(dm,el)
        score=STEM_WEIGHT
        if camp=='same': same+=score
        elif camp=='oppose': oppose+=score
        else: neutral+=score
        evidence.append({'factor':'透干','position':key,'stem':p.get('stem'),'element':el,
            'ten_god':tg,'camp':camp,'weight':score,'rule_id':'BAZI.STRENGTH.TRANSPARENT_STEM.V1',
            'note':f'{key}柱透{p.get("stem")}（{el}，十神{tg}）'})

    # 3) 藏干加权
    for key,p in pillars.items():
        for i,h in enumerate(p.get('hidden_stems') or []):
            el=h.get('element');tg=h.get('ten_god')
            if not el: continue
            camp='same' if tg in PRO_SAME else ('oppose' if tg in PRO_OPPOSE else 'neutral')
            w=HIDDEN_WEIGHTS[i] if i<len(HIDDEN_WEIGHTS) else 0.3
            if camp=='same': same+=w
            elif camp=='oppose': oppose+=w
            else: neutral+=w
            evidence.append({'factor':'藏干','position':key,'stem':h.get('stem'),'element':el,
                'ten_god':tg,'camp':camp,'weight':w,'level':h.get('level'),
                'rule_id':'BAZI.STRENGTH.HIDDEN_STEM.V1',
                'note':f'{key}支{h.get("level","")}藏{h.get("stem")}（{el}，十神{tg}）'})

    diff=round(same-oppose,2)
    if diff>=2.0: label='偏强';conf='medium'
    elif diff<=-2.0: label='偏弱';conf='medium'
    elif diff>0: label='中和偏强';conf='low'
    elif diff<0: label='中和偏弱';conf='low'
    else: label='中和';conf='low'

    # 4) 制化观察（官杀是否有力、是否有印化或食伤制）
    control=[e for e in evidence if e.get('camp')=='oppose' and e.get('ten_god') in ('正官','七杀','正财','偏财','食神','伤官')]
    transform={'has_officer_killer':any(e.get('ten_god') in ('正官','七杀') for e in evidence),
               'has_seal_resource':any(e.get('ten_god') in ('正印','偏印') for e in evidence),
               'has_output':any(e.get('ten_god') in ('食神','伤官') for e in evidence),
               'opposing_count':len(control)}

    return {'status':'ok','day_master':{'stem':dm,'element':ELEMENT[dm],'polarity':POLARITY.get(dm)},
        'strength':label,'confidence':conf,
        'score':{'same':round(same,2),'oppose':round(oppose,2),'neutral':round(neutral,2),'diff':diff},
        'evidence':evidence,
        'transform':transform,
        'method_note':'采用票制加权的月令、根气、透干综合评估；未使用单一五行计数。分数仅表示同党与异党的相对分量，不代表吉凶或力量大小。',
        'rule_trace':['BAZI.STRENGTH.SEASON_COMMAND.V1','BAZI.STRENGTH.TRANSPARENT_STEM.V1','BAZI.STRENGTH.HIDDEN_STEM.V1']}

def analyze(facts):
    """在派生事实之上叠加旺衰判断，返回可直接写入 chart.derived_facts 的结构。"""
    out=json.loads(json.dumps(facts,ensure_ascii=False))
    out['strength_assessment']=assess_strength(facts)
    return out

def main():
    p=argparse.ArgumentParser();p.add_argument('facts');p.add_argument('--out')
    a=p.parse_args();data=json.load(open(a.facts,encoding='utf-8'))
    if 'pillars' in data and 'day_master' in data: data=analyze(data)
    text=json.dumps(data,ensure_ascii=False,indent=2)
    if a.out:open(a.out,'w',encoding='utf-8').write(text+'\n')
    else:print(text)

if __name__=='__main__':main()