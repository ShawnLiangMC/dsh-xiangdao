#!/usr/bin/env python3
"""1.2.0 富字段层与时辰层测试。作者：小浣熊肖恩。"""
from __future__ import annotations
import datetime as dt, importlib.util, json, pathlib, sys, unittest
ROOT=pathlib.Path(__file__).resolve().parents[1]; sys.path.insert(0,str(ROOT/'scripts'))
def load(name,path):
    s=importlib.util.spec_from_file_location(name,path); m=importlib.util.module_from_spec(s); s.loader.exec_module(m); return m
ENG=load('calendar_engines',ROOT/'scripts/calendar_engines.py')
CORE=load('core_120',ROOT/'scripts/almanac_core.py')
BASE=json.loads((ROOT/'knowledge/authoritative-baseline.json').read_text(encoding='utf-8'))

class RichFieldTests(unittest.TestCase):
    def test_rich_field_baseline_consistency(self):
        for case in BASE['rich_field_cases']:
            out=ENG.node_calendar(dt.date.fromisoformat(case['date']))
            self.assertEqual(out['status'],'available',case)
            rich=out['rich_fields']
            self.assertEqual(len(rich['yi']['items']),case['yiCount'],case)
            self.assertEqual(len(rich['ji']['items']),case['jiCount'],case)
            self.assertEqual(rich['chongSha']['shengXiao'],case['chong'],case)
            self.assertEqual(rich['chongSha']['sha'],case['sha'],case)
            self.assertEqual(rich['tianShenType']['value'],case['tianShenType'],case)
            self.assertEqual(rich['zhiXing']['value'],case['zhiXing'],case)
            self.assertEqual(rich['xiu']['name'],case['xiu'],case)
            self.assertEqual(rich['xiu']['luck'],case['xiuLuck'],case)
            self.assertEqual(len(rich['jiShen']['items']),case['jiShenCount'],case)
            self.assertEqual(len(rich['xiongSha']['items']),case['xiongShaCount'],case)
            self.assertEqual(len(rich['fotoZhai']['items']),case['fotoZhaiCount'],case)
            self.assertEqual(len(rich['taoFestivals']['items']),case['taoFestivalCount'],case)
    def test_ji_disclaimer_present(self):
        out=ENG.node_calendar(dt.date(2026,10,13))
        self.assertIn('disclaimer',out['rich_fields']['ji'])
        self.assertIn('不是禁令',out['rich_fields']['ji']['disclaimer'])
    def test_empty_list_is_available_empty(self):
        out=ENG.node_calendar(dt.date(2026,9,23))
        self.assertEqual(out['rich_fields']['fotoZhai']['status'],'available_empty')
        self.assertEqual(out['rich_fields']['fotoZhai']['items'],[])
    def test_caliber_tagged(self):
        out=ENG.node_calendar(dt.date(2026,10,13))
        self.assertEqual(out['rich_fields']['chongSha']['caliber'],ENG.RICH_FIELD_CALIBER)
        self.assertIn('tradition_label',out['rich_fields']['tianShenType'])
    def test_standard_shows_rich_fields(self):
        out=CORE.process_request({'intent':'daily_query','date':'2026-10-13','mode':'standard'})
        ev=out['layers']['evidence']
        self.assertEqual(ev['rich_fields']['fields']['yi']['status'],'available')
        self.assertIn('caliber_note',ev['rich_fields'])
    def test_quick_hides_rich_fields(self):
        out=CORE.process_request({'intent':'daily_query','date':'2026-10-13','mode':'quick'})
        ev=out['layers']['evidence']
        self.assertEqual(ev['rich_fields']['status'],'skipped')
        self.assertEqual(ev['hour_advice']['status'],'skipped')
    def test_profile_gate_blocks_rich_fields(self):
        out=CORE.process_request({'intent':'daily_query','date':'2026-10-13','mode':'professional','profile':{'status':'pending_review'}})
        ev=out['layers']['evidence']
        self.assertEqual(ev['lunar']['status'],'available')
        self.assertEqual(ev['rich_fields']['fields']['yi']['status'],'gated')
    def test_hour_layer_soft_only(self):
        out=CORE.process_request({'intent':'daily_query','date':'2026-10-13','mode':'standard'})
        ha=out['layers']['evidence']['hour_advice']
        self.assertEqual(ha['status'],'available')
        self.assertTrue(ha['soft_preference_only'])
        self.assertEqual(len(ha['hours']),12)
        self.assertIn('day_boundary_note',ha)
    def test_hour_engine_baseline(self):
        for case in BASE['hour_engine_cases']:
            out=ENG.node_calendar(dt.date.fromisoformat(case['date']))
            gz=out['ganzhi']['day']
            self.assertEqual(gz,case['ganzhiDay'],case)
            from hour_engine import hour_advice
            adv=hour_advice(gz)
            self.assertEqual(adv['yellow_path_hours'],case['yellowPathHours'],case)
    def test_hour_engine_deterministic(self):
        from hour_engine import hour_advice
        a=hour_advice('庚申'); b=hour_advice('庚申')
        self.assertEqual(a,b)
    def test_four_layers_unchanged(self):
        out=CORE.process_request({'intent':'daily_query','date':'2026-10-13','mode':'professional'})
        self.assertEqual(set(out['layers']),{'summary','evidence','constraints','guidance'})
if __name__=='__main__': unittest.main()
