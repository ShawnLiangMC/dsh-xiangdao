#!/usr/bin/env python3
"""P2 发布级能力测试。作者：小浣熊肖恩。"""
from __future__ import annotations
import importlib.util, pathlib, sys, unittest, csv, io
ROOT=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts')); sys.path.insert(0,str(ROOT/'adapters'))
def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path); mod=importlib.util.module_from_spec(spec); spec.loader.exec_module(mod); return mod
CORE=load('core_p2',ROOT/'scripts/almanac_core.py'); EXP=load('exporters',ROOT/'scripts/exporters.py'); REG=load('plugin_registry',ROOT/'scripts/plugin_registry.py')
class P2Tests(unittest.TestCase):
    def result(self): return CORE.process_request({'intent':'date_selection','date_range':{'start':'2026-10-01','end':'2026-10-03'},'matters':['搬家'],'soft_preferences':[{'type':'weekend','weight':20}]})
    def test_csv_and_ics(self):
        result=self.result(); rows=list(csv.DictReader(io.StringIO(EXP.export_csv(result)))); self.assertEqual(len(rows),3)
        ics=EXP.export_ics(result); self.assertIn('BEGIN:VCALENDAR',ics); self.assertEqual(ics.count('BEGIN:VEVENT'),3)
    def test_html_escapes(self):
        result=self.result(); result['decision']['ranking'][0]['recommendation']='<script>alert(1)</script>'
        page=EXP.export_html(result); self.assertNotIn('<script>',page); self.assertIn('&lt;script&gt;',page); self.assertNotIn('http://',page); self.assertNotIn('https://',page)
    def test_plugins_are_offline_and_degrade(self):
        health=REG.health_report(); self.assertEqual(len(health),3)
        ext=[x for x in health if x['adapter_id']=='external-api'][0]; self.assertEqual(ext['status'],'disabled'); self.assertFalse(ext['network_request_made'])
        caps=REG.capabilities_report(); self.assertTrue(any(x['adapter_id']=='local-festival' for x in caps))
    def test_legacy_and_four_layers(self):
        result=CORE.process_request({'intent':'huangli-daily','date':'2026-10-06','mode':'professional'})
        self.assertTrue(result['audit']['legacy_mapped']); self.assertEqual(set(result['layers']),{'summary','evidence','constraints','guidance'})
        self.assertIn(result['layers']['evidence']['lunar']['status'],{'available','unavailable'})
    def test_region_contract_is_not_coverage_claim(self):
        text=(ROOT/'knowledge/extension-pack-spec.md').read_text(encoding='utf-8'); self.assertIn('不代表已覆盖任何地区',text); self.assertIn('approved',text)
if __name__=='__main__': unittest.main()
