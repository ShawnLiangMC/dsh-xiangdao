#!/usr/bin/env python3
"""完整基础派生事实。作者：小浣熊肖恩。"""
import argparse,json
from itertools import combinations
from bazi_rules import STEMS,BRANCHES,ELEMENT,POLARITY,HIDDEN,ten_god,xun_void,LIUHE,CHONG,HAI,PO,SANHE,SANHUI,XING_TRIPLES,ZIXING

def _pillar_gz(chart,key):
 value=chart.get('pillars',{}).get(key)
 if isinstance(value,str): return value
 if isinstance(value,dict): return value.get('gan_zhi') or value.get('value')
 return None

def _relation_rows(pillars):
 rows=[];items=[(k,gz[1]) for k,gz in pillars.items() if gz]
 for (ka,a),(kb,b) in combinations(items,2):
  for typ,table in [('六合',LIUHE),('六冲',CHONG),('六害',HAI),('相破',PO)]:
   if table.get(a)==b:rows.append({'type':typ,'branches':a+b,'positions':[ka,kb]})
 vals=[z for _,z in items]
 for a,b,c,element in SANHE:
  present=[x for x in (a,b,c) if x in vals]
  if len(present)==3:rows.append({'type':'三合','branches':a+b+c,'element':element})
  elif len(present)==2:rows.append({'type':'半合' if b in present else '拱合','branches':''.join(present),'element':element})
 for a,b,c,element in SANHUI:
  if all(x in vals for x in (a,b,c)):rows.append({'type':'三会','branches':a+b+c,'element':element})
 for a,b,c,label in XING_TRIPLES:
  present=[x for x in (a,b,c) if x in vals]
  if len(present)>=2:rows.append({'type':'相刑','branches':''.join(present),'label':label})
 if '子' in vals and '卯' in vals:rows.append({'type':'相刑','branches':'子卯','label':'无礼之刑'})
 for z in ZIXING:
  if vals.count(z)>=2:rows.append({'type':'自刑','branches':z*vals.count(z)})
 return rows

def derive(chart,with_strength=True):
 pillars={k:_pillar_gz(chart,k) for k in ('year','month','day','hour')}
 day=pillars['day']
 if not day or len(day)!=2 or day[0] not in STEMS:raise ValueError('日柱天干不可用')
 dm=day[0];details={};trace=['BAZI.STEM.FIVE_ELEMENT_YINYANG.V1','BAZI.TEN_GOD.MAPPING_PRINCIPLE.V1','BAZI.HIDDEN.STEM_MEMBERSHIP.V1','BAZI.VOID.XUNKONG_CALCULATION.V1','BAZI.REL.BRANCH_RELATIONS.V1']
 for key,gz in pillars.items():
  if not gz:details[key]={'gan_zhi':None,'status':'unknown'};continue
  if len(gz)!=2 or gz[0] not in STEMS or gz[1] not in BRANCHES:raise ValueError(f'{key}柱格式错误')
  hidden=[{'stem':g,'element':ELEMENT[g],'ten_god':ten_god(dm,g),'level':['main','middle','residual'][i]} for i,g in enumerate(HIDDEN[gz[1]])]
  details[key]={'gan_zhi':gz,'stem':gz[0],'branch':gz[1],'stem_element':ELEMENT[gz[0]],'branch_element':ELEMENT[gz[1]],'stem_ten_god':ten_god(dm,gz[0]),'hidden_stems':hidden,'xun_void':xun_void(gz)}
 out={'day_master':{'stem':dm,'element':ELEMENT[dm],'polarity':POLARITY[dm]},'pillars':details,'stem_ten_gods':{k:v.get('stem_ten_god') for k,v in details.items() if v.get('gan_zhi')},'branch_relations':_relation_rows(pillars),'rule_trace':trace}
 if with_strength:
  from strength_analysis import assess_strength
  out['strength_assessment']=assess_strength(out)
  out['rule_trace']=trace+out['strength_assessment']['rule_trace']
 return out

def main():
 p=argparse.ArgumentParser();p.add_argument('chart');p.add_argument('--out');p.add_argument('--no-strength',action='store_true',help='跳过旺衰推理链')
 a=p.parse_args();chart=json.load(open(a.chart,encoding='utf-8'));out=derive(chart,with_strength=not a.no_strength);text=json.dumps(out,ensure_ascii=False,indent=2)
 if a.out:open(a.out,'w',encoding='utf-8').write(text+'\n')
 else:print(text)
if __name__=='__main__':main()
