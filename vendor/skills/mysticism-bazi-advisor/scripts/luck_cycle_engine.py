#!/usr/bin/env python3
"""大运与流年事实计算。作者：小浣熊肖恩。"""
import argparse,json,pathlib,sys
from bazi_rules import STEMS,BRANCHES,ten_god,xun_void,LIUHE,CHONG,HAI,PO

def year_ganzhi(year):
 return STEMS[(year-4)%10]+BRANCHES[(year-4)%12]

def branch_hits(zhi,pillars):
 out=[]
 for pos,gz in pillars.items():
  if not gz:continue
  target=gz[1]
  for typ,table in [('合',LIUHE),('冲',CHONG),('害',HAI),('破',PO)]:
   if table.get(zhi)==target:out.append({'type':typ,'position':pos,'pair':zhi+target})
 return out

def analyze(chart,start_year,end_year):
 if end_year<start_year or end_year-start_year>120:raise ValueError('年份范围无效或过大')
 pillars=chart['pillars'];dm=pillars['day'][0];dayun=chart.get('luck_cycles',[]);rows=[]
 for y in range(start_year,end_year+1):
  gz=year_ganzhi(y);active=next((d for d in dayun if d.get('start_year')<=y<=d.get('end_year')),None)
  rows.append({'year':y,'gan_zhi':gz,'stem_ten_god':ten_god(dm,gz[0]),'xun_void':xun_void(gz),'branch_hits':branch_hits(gz[1],pillars),'active_luck_cycle':active.get('gan_zhi') if active else None})
 return {'analysis_as_of':start_year,'range':[start_year,end_year],'luck_cycle_start':chart.get('luck_cycle_start',{}),'luck_cycles':dayun,'annual_facts':rows,'rule_trace':['BAZI.YEAR.GANZHI.V1','BAZI.TEN_GOD.MAPPING_PRINCIPLE.V1','BAZI.VOID.XUNKONG_CALCULATION.V1','BAZI.REL.BRANCH_RELATIONS.V1'],'note':'仅输出传统历法与关系标签，不将主题写成现实事件。'}

def main():
 p=argparse.ArgumentParser();p.add_argument('chart');p.add_argument('--from-year',type=int,required=True);p.add_argument('--to-year',type=int,required=True);p.add_argument('--out');a=p.parse_args();chart=json.load(open(a.chart,encoding='utf-8'));out=analyze(chart,a.from_year,a.to_year);text=json.dumps(out,ensure_ascii=False,indent=2)
 if a.out:pathlib.Path(a.out).write_text(text+'\n',encoding='utf-8')
 else:print(text)
if __name__=='__main__':main()
