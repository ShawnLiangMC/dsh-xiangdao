#!/usr/bin/env python3
"""黄历择吉专业技能 P0 测试。作者：小浣熊肖恩。"""
from __future__ import annotations

import importlib.util
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("almanac_core", ROOT / "scripts" / "almanac_core.py")
CORE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(CORE)


class P0Tests(unittest.TestCase):
    def test_normal_daily_request(self):
        result = CORE.process_request({"intent": "daily_query", "date": "2026-10-06", "timezone": "Asia/Shanghai"})
        self.assertEqual(result["status"], "ok")
        evidence = result["layers"]["evidence"]
        self.assertEqual(evidence["weekday"]["iso"], 2)
        self.assertEqual(evidence["iso_week"]["week"], 41)
        self.assertEqual(evidence["timezone"], "Asia/Shanghai")
        for key in ("lunar", "ganzhi", "solar_terms"):
            self.assertIn(evidence[key]["status"], {"available", "unavailable"})
        self.assertEqual(set(result["layers"]), {"summary", "evidence", "constraints", "guidance"})

    def test_missing_date_range(self):
        result = CORE.process_request({"intent": "date_selection"})
        self.assertEqual(result["status"], "error")
        self.assertEqual(result["error"]["code"], "MISSING_DATE_RANGE")

    def test_hard_constraint_eliminates_candidate(self):
        result = CORE.process_request({
            "intent": "date_selection",
            "date_range": {"start": "2026-10-06", "end": "2026-10-06"},
            "hard_constraints": [{"type": "exclude_dates", "values": ["2026-10-06"]}],
        })
        self.assertEqual(result["status"], "no_candidate")
        self.assertEqual(result["layers"]["summary"]["candidate_count"], 0)
        self.assertEqual(result["layers"]["constraints"]["rejected_count"], 1)

    def test_pending_review_profile_disabled(self):
        result = CORE.process_request({
            "intent": "huangli-daily", "date": "2026-10-06", "mode": "professional",
            "profile": {"status": "pending_review", "birth_date": "2000-01-01"},
        })
        self.assertEqual(result["status"], "ok")
        self.assertTrue(result["audit"]["legacy_mapped"])
        self.assertFalse(result["audit"]["legacy_zip_invoked"])
        self.assertEqual(result["audit"]["profile_gate"], {"status": "pending_review", "enabled": False})
        self.assertNotIn("birth_date", str(result))

    def test_six_legacy_aliases(self):
        self.assertEqual(len(CORE.LEGACY_ALIASES), 6)
        for alias, canonical in CORE.LEGACY_ALIASES.items():
            request = {"intent": alias, "mode": "professional"}
            if canonical == "daily_query":
                request["date"] = "2026-10-06"
            else:
                request["date_range"] = {"start": "2026-10-06", "end": "2026-10-06"}
            result = CORE.process_request(request)
            self.assertEqual(result["intent"], canonical)
            self.assertFalse(result["audit"]["legacy_zip_invoked"])

    def test_relative_path_and_sensitive_scan(self):
        validator_spec = importlib.util.spec_from_file_location("validate_package", ROOT / "scripts" / "validate_package.py")
        validator = importlib.util.module_from_spec(validator_spec)
        assert validator_spec and validator_spec.loader
        validator_spec.loader.exec_module(validator)
        self.assertEqual(validator.validate(), [])


if __name__ == "__main__":
    unittest.main()
