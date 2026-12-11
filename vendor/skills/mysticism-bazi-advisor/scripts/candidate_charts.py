#!/usr/bin/env python3
"""候选时辰真实命盘生成与差异聚合。作者：小浣熊肖恩。"""
import argparse,json,pathlib
from datetime import datetime
from canonical_engine import build_chart
HOURS=[0,2,4,6,8,10,12,14,16,18,20,22]
LABELS=['子时','丑时','寅时','卯时','辰时','巳时','午时','未时','申时','酉时','戌时','亥时']

def _with_hour(data,h):
 base=datetime.fromisoformat(data['birth_datetime']);d=dict(data);d['birth_datetime']=base.replace(hour=h,minute=0,second=0,microsecond=0).isoformat();d['time_precision']='shichen';return d

def generate(data):
 modes=[]
 if data.get('time_precision')=='unknown':modes=list(zip(LABELS,HOURS))
 else:
  r=data.get('time_range')
  if not r:raise ValueError('非 unknown 模式需 time_range 或改用普通排盘')
  start,end=map(int,r.split('-'));modes=[(f'{h:02d}:00',h) for h in HOURS if start<=h<=end]
 charts=[]
 for label,h in modes:
  try:c=build_chart(_with_hour(data,h));charts.append({'candidate_id':label,'civil_hour':h,'chart':c})
  except Exception as exc:charts.append({'candidate_id':label,'civil_hour':h,'error':str(exc)})
 valid=[x for x in charts if 'chart'in x]
 fields=['year','month','day','hour'];stable={};variable={}
 for f in fields:
  vals={x['chart']['pillars'][f] for x in valid}
  (stable if len(vals)==1 else variable)[f]=sorted(vals)
 return {'candidate_count':len(valid),'candidates':charts,'stable_fields':stable,'variable_fields':variable,'note':'候选盘用于展示差异，不据此宣称反推出唯一时辰。'}

def main():
 p=argparse.ArgumentParser();p.add_argument('input');p.add_argument('--out');a=p.parse_args();data=json.load(open(a.input,encoding='utf-8'));out=generate(data);text=json.dumps(out,ensure_ascii=False,indent=2)
 if a.out:pathlib.Path(a.out).write_text(text+'\n',encoding='utf-8')
 else:print(text)
if __name__=='__main__':main()
