#!/usr/bin/env python3
"""1.2.0 时辰层独立测试。作者：小浣熊肖恩。"""
from __future__ import annotations
import datetime as dt, pathlib, sys, unittest
ROOT=pathlib.Path(__file__).resolve().parents[1]; sys.path.insert(0,str(ROOT/'scripts'))
from hour_engine import (HOUR_ORDER, YELLOW_PATH_SET, hour_advice, hour_index,
                         hour_window_from_range, day_hour_spirits)

class HourEngineTests(unittest.TestCase):
    def test_hour_index_mapping(self):
        self.assertEqual(hour_index(23),'子')
        self.assertEqual(hour_index(0),'子')
        self.assertEqual(hour_index(1),'丑')
        self.assertEqual(hour_index(11),'午')
        self.assertEqual(hour_index(13),'未')
    def test_hour_index_invalid(self):
        with self.assertRaises(ValueError):
            hour_index(24)
    def test_twelve_hours_complete(self):
        adv=hour_advice('庚申')
        self.assertEqual(adv['status'],'available')
        self.assertEqual([h['hour'] for h in adv['hours']],list(HOUR_ORDER))
    def test_base_spirit_by_stem(self):
        cases={'甲子':'青龙','庚申':'明堂','壬戌':'金匮','戊寅':'天德','丙午':'天刑','乙未':'明堂'}
        for ganzhi,expect in cases.items():
            spirits=day_hour_spirits(ganzhi)
            self.assertEqual(spirits['子'],expect,ganzhi)
    def test_yellow_path_count_is_six(self):
        adv=hour_advice('庚申')
        self.assertEqual(len(adv['yellow_path_hours']),6)
    def test_soft_preference_semantics(self):
        adv=hour_advice('庚申')
        self.assertTrue(adv['soft_preference_only'])
        self.assertIn('不得否决候选',adv['usage_rule'])
    def test_invalid_ganzhi_degrades(self):
        adv=hour_advice('无效')
        self.assertEqual(adv['status'],'unavailable')
        self.assertIn('不生成时辰建议',adv['reason'])
    def test_hour_window(self):
        self.assertEqual(hour_window_from_range(9,11),['巳','午'])
        self.assertEqual(hour_window_from_range(22,2),['亥','子','丑'])
    def test_precision_and_boundary_notes(self):
        adv=hour_advice('庚申')
        self.assertIn('不构成国标认证',adv['precision_note'])
        self.assertIn('日界双口径',adv['day_boundary_note'])
    def test_deterministic(self):
        self.assertEqual(hour_advice('甲子'),hour_advice('甲子'))
if __name__=='__main__': unittest.main()
