#!/usr/bin/env python3
"""正式版历法与权威基准测试。作者：小浣熊肖恩。"""
from __future__ import annotations
import datetime as dt, importlib.util, json, pathlib, sys, unittest
ROOT=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'scripts'))
def load(name,path):
 s=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
ENG=load('calendar_engines',ROOT/'scripts/calendar_engines.py');CORE=load('professional_core',ROOT/'scripts/almanac_core.py')
BASE=json.loads((ROOT/'knowledge/authoritative-baseline.json').read_text(encoding='utf-8'))
class ProfessionalCalendarTests(unittest.TestCase):
 def test_node_engine_runs(self):
  out=ENG.node_calendar(dt.date(2026,2,17));self.assertEqual(out['status'],'available');self.assertEqual(out['lunar']['monthCn'],'正');self.assertEqual(out['lunar']['dayCn'],'初一');self.assertEqual(out['ganzhi']['year'],'丙午')
 def test_authoritative_date_cases(self):
  for case in BASE['date_cases']:
   out=ENG.node_calendar(dt.date.fromisoformat(case['date']));self.assertEqual(out['status'],'available',case)
   exp=case['expected'];self.assertEqual(out['lunar']['monthCn'],exp['lunarMonth'],case);self.assertEqual(out['lunar']['dayCn'],exp['lunarDay'],case)
   if 'ganzhiYear' in exp:self.assertEqual(out['ganzhi']['year'],exp['ganzhiYear'],case)
 def test_2026_solar_term_dates(self):
  # 引擎返回当前/下一个节气日期；逐个基准日检查当日或下一日定位，不宣称秒级认证。
  for name,stamp in BASE['solar_terms_2026']:
   day=dt.date.fromisoformat(stamp[:10]);out=ENG.node_calendar(day);self.assertEqual(out['status'],'available')
   jq=out['solar_terms'];self.assertTrue(jq.get('current')==name or (jq.get('nextName')==name and jq.get('nextDate')==day.isoformat()),(name,stamp,jq))
 def test_core_exposes_available_fields(self):
  out=CORE.process_request({'intent':'daily_query','date':'2026-02-17','mode':'professional'});ev=out['layers']['evidence'];self.assertEqual(ev['lunar']['status'],'available');self.assertEqual(ev['ganzhi']['status'],'available');self.assertEqual(ev['solar_terms']['status'],'available');self.assertEqual(ev['engine_validation']['status'],'single_engine')
 def test_optional_second_engine_is_honest(self):
  out=ENG.compare_engines(dt.date(2026,2,17));self.assertIn(out['secondary']['status'],{'available','unavailable','error'});self.assertNotEqual(out['secondary']['status'],'available')
 def test_day_boundary_policy(self):
  cases=BASE['day_boundary_cases'];self.assertEqual(cases[1]['market_folk_date'],'2026-02-16');self.assertEqual(cases[1]['bazi_date'],'2026-02-17')
if __name__=='__main__':unittest.main()
