#!/usr/bin/env python3
"""黄金基准验证。作者：小浣熊肖恩。"""
import json,pathlib,sys
from datetime import datetime
ROOT=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'vendor'));sys.path.insert(0,str(ROOT/'scripts'))
from canonical_engine import build_chart
from bazi_rules import STEMS,BRANCHES
from solar_terms import term_time

def independent_day_gz(y,m,d):
 # 独立 JDN 公式；基准 2000-01-01 戊午日
 a=(14-m)//12;yy=y+4800-a;mm=m+12*a-3
 jdn=d+(153*mm+2)//5+365*yy+yy//4-yy//100+yy//400-32045
 diff=jdn-2451545;return STEMS[(4+diff)%10]+BRANCHES[(6+diff)%12]

def term_datetime(year,name):
 return term_time(year,name).replace(tzinfo=None)

def run(path=None):
 data=json.loads((pathlib.Path(path) if path else ROOT/'tests/golden_cases.json').read_text(encoding='utf-8'));rows=[]
 for c in data['solar_terms']:
  actual=term_datetime(2026,c['name']);expected=datetime.fromisoformat(c['expected']).replace(tzinfo=None);diff=abs((actual-expected).total_seconds())/60
  rows.append({'id':'TERM-'+c['name'],'ok':diff<=c['tolerance_minutes'],'expected':expected.isoformat(),'actual':actual.isoformat(),'diff_minutes':round(diff,3)})
 for c in data['charts']:
  chart=build_chart(c['input']);match=all(chart['pillars'].get(k)==v for k,v in c['expected'].items());rows.append({'id':c['id'],'ok':match,'expected':c['expected'],'actual':chart['pillars']})
  dt=datetime.fromisoformat(c['input']['birth_datetime']);ind=independent_day_gz(dt.year,dt.month,dt.day);rows.append({'id':c['id']+'-DAY-CROSS','ok':ind==chart['pillars']['day'],'expected':ind,'actual':chart['pillars']['day']})
 return {'ok':all(x['ok'] for x in rows),'passed':sum(x['ok'] for x in rows),'total':len(rows),'rows':rows}
if __name__=='__main__':
 r=run(sys.argv[1] if len(sys.argv)>1 else None);print(json.dumps(r,ensure_ascii=False,indent=2));raise SystemExit(0 if r['ok'] else 1)
