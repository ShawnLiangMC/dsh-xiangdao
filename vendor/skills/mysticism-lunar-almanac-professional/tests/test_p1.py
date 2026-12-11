#!/usr/bin/env python3
"""黄历择吉专业技能 P1 测试。作者：小浣熊肖恩。"""
from __future__ import annotations
import importlib.util
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
SPEC = importlib.util.spec_from_file_location("almanac_core_p1", ROOT / "scripts" / "almanac_core.py")
CORE = importlib.util.module_from_spec(SPEC); assert SPEC and SPEC.loader; SPEC.loader.exec_module(CORE)

class P1Tests(unittest.TestCase):
    def test_nine_activity_ontology_and_alias(self):
        from decision_engine import ACTIVITIES, parse_matters
        self.assertEqual(len(ACTIVITIES), 9)
        parsed, unknown = parse_matters(["签合同", "不存在事项"])
        self.assertEqual(parsed[0]["id"], "contract_signing")
        self.assertEqual(unknown, ["不存在事项"])
        self.assertTrue(parsed[0]["required_inputs"] and parsed[0]["hard_constraints"] and parsed[0]["soft_preferences"])

    def test_scoring_ranking_and_four_tiers(self):
        from decision_engine import recommendation
        self.assertEqual([recommendation(v) for v in (80, 60, 40, 39)], ["highly_recommended", "recommended", "acceptable", "not_recommended"])
        result = CORE.process_request({"intent": "date_selection", "date_range": {"start": "2026-10-05", "end": "2026-10-11"}, "matters": ["会议"], "soft_preferences": [{"type": "weekend", "weight": 40}]})
        self.assertEqual(result["decision"]["ranking"][0]["score"], 90)
        self.assertEqual(result["decision"]["activities"][0]["id"], "meeting")

    def test_elimination_trace_and_counterfactual(self):
        result = CORE.process_request({"intent": "date_selection", "mode": "professional", "date_range": {"start": "2026-10-06", "end": "2026-10-06"}, "hard_constraints": [{"type": "exclude_dates", "values": ["2026-10-06"]}]})
        self.assertEqual(result["status"], "no_candidate")
        self.assertIn("命中排除日期", result["layers"]["constraints"]["rejected"][0]["reasons"])
        self.assertEqual(result["decision"]["counterfactuals"][0]["changes"][0]["op"], "remove")
        self.assertTrue(result["audit"]["decision_trace_available"])

    def test_modes_and_patch(self):
        base = {"intent": "daily_query", "date": "2026-10-06", "mode": "standard"}
        result = CORE.process_request({"base_request": base, "patch": {"mode": "professional", "matters": ["签约"]}})
        self.assertEqual(result["mode"], "professional")
        self.assertTrue(result["audit"]["patch_applied"])
        self.assertNotIn("matters", base)
        quick = CORE.process_request({"intent": "daily_query", "date": "2026-10-06", "mode": "quick"})
        self.assertEqual(quick["layers"]["guidance"]["rendering"], "quick")
        self.assertNotIn("trace", quick["decision"])

    def test_unavailable_and_cache(self):
        request = {"intent": "daily_query", "date": "2026-10-06", "mode": "professional"}
        CORE.process_request(request); result = CORE.process_request(request)
        self.assertGreaterEqual(result["audit"]["cache"]["calendar"]["hits"], 1)
        for key in ("lunar", "ganzhi", "solar_terms"):
            self.assertIn(result["layers"]["evidence"][key]["status"], {"available", "unavailable"})

if __name__ == "__main__": unittest.main()
