#!/usr/bin/env python3
"""1.2.0 P2 扩展能力测试：分享卡、双列对照、月份分布、Profile 对照。作者：小浣熊肖恩。"""
from __future__ import annotations
import csv, importlib.util, io, pathlib, sys, unittest
ROOT=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts')); sys.path.insert(0,str(ROOT/'adapters'))
def load(name,path):
    s=importlib.util.spec_from_file_location(name,path); m=importlib.util.module_from_spec(s); s.loader.exec_module(m); return m
CORE=load('core_p2_120',ROOT/'scripts/almanac_core.py')
EXP=load('exporters_120',ROOT/'scripts/exporters.py')

REQ={'intent':'date_selection','date_range':{'start':'2026-10-01','end':'2026-10-07'},
     'matters':['搬家'],'soft_preferences':[{'type':'weekend','weight':20}],'mode':'standard'}

class P2ExtensionTests(unittest.TestCase):
    def result(self, **over):
        r=dict(REQ); r.update(over); return CORE.process_request(r)
    def test_comparison_separates_reality_and_folk(self):
        cmp_=self.result()['decision']['comparison']
        self.assertIn('separation_rule',cmp_)
        for row in cmp_['rows']:
            self.assertIn('reality_reasons',row); self.assertIn('folk_reasons',row)
    def test_comparison_csv_parses(self):
        text=EXP.export_comparison_csv(self.result())
        rows=list(csv.DictReader(io.StringIO(text)))
        self.assertGreater(len(rows),0)
        self.assertIn('reality_reasons',rows[0])
    def test_month_distribution_three_states(self):
        md=self.result(hard_constraints=[{'type':'exclude_dates','values':['2026-10-05']}])['decision']['month_distribution']
        self.assertEqual(md['states']['rejected'],1)
        self.assertEqual(md['states']['candidate'],6)
        self.assertIn('三态',md['encoding_rule'])
    def test_share_card_escapes_and_offline(self):
        r=self.result()
        r['decision']['comparison']['rows'][0]['reality_reasons']=['<script>alert(1)</script>']
        page=EXP.export_share_card(r)
        self.assertNotIn('<script>alert',page)
        self.assertIn('&lt;script&gt;',page)
        self.assertNotIn('http://',page)
        self.assertNotIn('https://',page)
    def test_share_card_has_boundary(self):
        page=EXP.export_share_card(self.result())
        self.assertIn('不构成结果保证',page)
        self.assertIn('民俗',page)
    def test_ics_prodid_neutral(self):
        self.assertIn('PRODID:-//mysticism-lunar-almanac//CN',EXP.export_ics(self.result()))
    def test_profile_comparison_present(self):
        pc=self.result()['decision']['profile_comparison']
        self.assertEqual(pc['profiles'],['market-folk-v2','xiejibianfang-v2'])
        xj=pc['rows'][0]['xiejibianfang_v2']
        self.assertEqual(xj['status'],'evidence_gap')
        self.assertFalse(xj['can_score']); self.assertFalse(xj['can_veto'])
    def test_profile_comparison_absent_in_quick(self):
        self.assertNotIn('profile_comparison',self.result(mode='quick')['decision'])
    def test_subtype_resolution(self):
        r=self.result(matters=['婚礼'],subtype='结婚登记')
        self.assertEqual(r['decision']['subtype_resolution']['status'],'resolved')
        self.assertEqual(r['decision']['activities'][0]['id'],'wedding_registration')
    def test_subtype_unresolved_declared(self):
        r=self.result(matters=['婚礼'],subtype='不存在的子类型')
        self.assertEqual(r['decision']['subtype_resolution']['status'],'unresolved')
    def test_wedding_split_required(self):
        from decision_engine import ACTIVITY_SPECS
        wedding=next(s for s in ACTIVITY_SPECS if s[0]=='wedding')
        ids={s[0] for s in wedding[5]}
        self.assertEqual(ids,{'wedding_registration','wedding_ceremony'})
    def test_zodiac_soft_not_veto(self):
        r=self.result(matters=['婚礼'],subtype='结婚登记',avoid_zodiac='虎')
        self.assertEqual(r['status'],'ok')
    def test_glossary_has_three_columns(self):
        text=(ROOT/'knowledge/glossary.yaml').read_text(encoding='utf-8')
        self.assertGreaterEqual(text.count('  - id:'),30)
        for token in ('original_meaning:','modern_reading:','misconception:'):
            self.assertEqual(text.count(token),text.count('  - id:'),token)
if __name__=='__main__': unittest.main()
