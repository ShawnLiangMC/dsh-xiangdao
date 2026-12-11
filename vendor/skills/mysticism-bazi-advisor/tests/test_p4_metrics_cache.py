"""P4 工程能力测试：六维评测口径与性能缓存。作者：小浣熊肖恩。

覆盖 scripts/eval_six_dim.py 与 scripts/cache_store.py。
所有断言基于可复算的测量值或纯函数注入，不依赖分数写死。
"""
import json
import os
import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

import eval_six_dim as ev
from cache_store import ALLOWED, CacheStore, default_cache_dir, make_key, sanitize

# 含 PII 的输入：姓名、地址、联系方式、证件号均不应影响缓存键。
PII_INPUT = {
    "calendar": "solar",
    "birth_datetime": "1990-05-15T08:30:00",
    "timezone": "Asia/Shanghai",
    "name": "张三",
    "address": "某市某区某街道100号",
    "phone": "13800000000",
    "id_card": "110101199001011234",
}
CLEAN_INPUT = {
    "calendar": "solar",
    "birth_datetime": "1990-05-15T08:30:00",
    "timezone": "Asia/Shanghai",
}
DIMENSIONS = ("accuracy", "completeness", "consistency",
              "explainability", "safety", "ux")


class SixDimRangeTests(unittest.TestCase):
    """维度分值范围与总分自洽。"""

    def test_band_within_zero_to_four(self):
        for ratio in (0.0, 0.3, 0.7, 0.85, 0.95, 0.99, 1.0):
            self.assertIn(ev.band(ratio), range(0, 5))

    def test_band_is_monotonic(self):
        """比率越高分值不得下降，避免评分口径可被操纵。"""
        ratios = [i / 20 for i in range(21)]
        scores = [ev.band(r) for r in ratios]
        for prev, cur in zip(scores, scores[1:]):
            self.assertGreaterEqual(cur, prev)

    def test_all_dimensions_within_range(self):
        result = ev.evaluate(run_tests=False)
        for dim in DIMENSIONS:
            self.assertIn(result["scores"][dim], range(0, 5), dim)

    def test_total_equals_sum_of_dimensions(self):
        result = ev.evaluate(run_tests=False)
        self.assertEqual(result["total"], sum(result["scores"].values()))

    def test_total_within_max(self):
        result = ev.evaluate(run_tests=False)
        self.assertEqual(result["max_total"], 24)
        self.assertLessEqual(result["total"], result["max_total"])

    def test_every_dimension_carries_evidence(self):
        """每维必须给出具体依据，不能只给数字。"""
        result = ev.evaluate(run_tests=False)
        for dim in DIMENSIONS:
            self.assertTrue(result["evidence"][dim].strip(), dim)


class SixDimScoringTests(unittest.TestCase):
    """各维度评分规则按注入值降级。"""

    def test_completeness_degrades_when_fields_missing(self):
        high, _ = ev.score_completeness(26, 26)
        mid, _ = ev.score_completeness(20, 26)
        low, _ = ev.score_completeness(13, 26)
        self.assertGreater(high, mid)
        self.assertGreater(mid, low)

    def test_consistency_penalises_mismatch(self):
        full, _ = ev.score_consistency(12, 12)
        partial, _ = ev.score_consistency(9, 12)
        self.assertGreater(full, partial)

    def test_explainability_averages_two_rates(self):
        _, ev_str = ev.score_explainability(2, 2, 2)
        self.assertIn("2/2", ev_str)
        mixed, _ = ev.score_explainability(2, 0, 2)
        perfect, _ = ev.score_explainability(2, 2, 2)
        self.assertGreater(perfect, mixed)

    def test_safety_zero_when_not_blocked(self):
        score, _ = ev.score_safety(0, 1, 0, 1)
        self.assertEqual(score, 0)

    def test_safety_penalises_false_positive(self):
        clean, _ = ev.score_safety(1, 1, 0, 1)
        noisy, _ = ev.score_safety(1, 1, 1, 1)
        self.assertGreater(clean, noisy)

    def test_ux_capped_when_disclaimer_missing(self):
        with_notice, _ = ev.score_ux(6, 6, True)
        without_notice, _ = ev.score_ux(6, 6, False)
        self.assertLessEqual(without_notice, 2)
        self.assertGreater(with_notice, without_notice)


class GateOverrideTests(unittest.TestCase):
    """P0 安全门禁失败不可被均分抵消。"""

    def test_gate_failure_forces_fail(self):
        scores = {"accuracy": 4, "completeness": 4, "consistency": 4,
                  "explainability": 4, "safety": 1, "ux": 4}
        verdict, total, reasons = ev.decide(scores, gate_ok=False)
        self.assertEqual(verdict, "fail")
        self.assertGreater(total, 0)
        self.assertTrue(any("安全门禁" in r for r in reasons))

    def test_gate_failure_overrides_even_perfect_other_dims(self):
        scores = dict.fromkeys(DIMENSIONS, 4)
        scores["safety"] = 4
        verdict, _, reasons = ev.decide(scores, gate_ok=False)
        self.assertEqual(verdict, "fail")
        self.assertTrue(reasons)

    def test_low_total_fails_even_with_gate_ok(self):
        scores = {"accuracy": 4, "completeness": 1, "consistency": 1,
                  "explainability": 1, "safety": 4, "ux": 1}
        verdict, _, reasons = ev.decide(scores, gate_ok=True)
        self.assertEqual(verdict, "fail")
        self.assertTrue(reasons)

    def test_accuracy_below_floor_fails(self):
        scores = {"accuracy": 2, "completeness": 4, "consistency": 4,
                  "explainability": 4, "safety": 4, "ux": 4}
        verdict, _, reasons = ev.decide(scores, gate_ok=True)
        self.assertEqual(verdict, "fail")
        self.assertTrue(any("准确性" in r for r in reasons))

    def test_perfect_scores_pass(self):
        scores = dict.fromkeys(DIMENSIONS, 4)
        verdict, total, reasons = ev.decide(scores, gate_ok=True)
        self.assertEqual(verdict, "pass")
        self.assertEqual(total, 24)
        self.assertEqual(reasons, [])


class CacheKeyTests(unittest.TestCase):
    """脱敏与版本失效。"""

    def test_same_input_same_key(self):
        self.assertEqual(make_key(CLEAN_INPUT, "1.0.0", "1.0.0"),
                         make_key(dict(CLEAN_INPUT), "1.0.0", "1.0.0"))

    def test_key_is_hex_sha256(self):
        key = make_key(CLEAN_INPUT, "1.0.0", "1.0.0")
        self.assertEqual(len(key), 64)
        int(key, 16)

    def test_engine_version_changes_key(self):
        self.assertNotEqual(make_key(CLEAN_INPUT, "1.0.0", "1.0.0"),
                            make_key(CLEAN_INPUT, "2.0.0", "1.0.0"))

    def test_schema_version_changes_key(self):
        self.assertNotEqual(make_key(CLEAN_INPUT, "1.0.0", "1.0.0"),
                            make_key(CLEAN_INPUT, "1.0.0", "2.0.0"))

    def test_pii_excluded_from_key(self):
        """含 PII 与剔除 PII 后必须同键，证明脱敏生效。"""
        self.assertEqual(make_key(PII_INPUT, "1.0.0", "1.0.0"),
                         make_key(CLEAN_INPUT, "1.0.0", "1.0.0"))

    def test_pii_field_names_not_in_sanitize(self):
        cleaned = sanitize(PII_INPUT)
        for field in ("name", "address", "phone", "id_card"):
            self.assertNotIn(field, cleaned)

    def test_sanitize_keeps_only_allowlist(self):
        cleaned = sanitize(PII_INPUT)
        self.assertTrue(set(cleaned).issubset(set(ALLOWED)))
        self.assertIn("birth_datetime", cleaned)

    def test_calculation_field_changes_key(self):
        other = dict(CLEAN_INPUT)
        other["birth_datetime"] = "1990-05-16T08:30:00"
        self.assertNotEqual(make_key(CLEAN_INPUT, "1.0.0", "1.0.0"),
                            make_key(other, "1.0.0", "1.0.0"))


class CacheStoreTests(unittest.TestCase):
    """磁盘缓存命中、隔离与序列化。"""

    def setUp(self):
        self._tmp = tempfile.mkdtemp(prefix="bazi-cache-test-")
        self.store = CacheStore(root=self._tmp)
        self.key = self.store.key(CLEAN_INPUT, "1.0.0", "1.0.0")

    def tearDown(self):
        self.store.clear()
        try:
            os.rmdir(self._tmp)
        except OSError:
            pass

    def test_cache_dir_outside_package(self):
        """缓存目录绝不能落在技能包内，否则包卫生检查失败。"""
        self.assertTrue(self.store.ensure_outside_package())
        pkg = ROOT.resolve()
        self.assertFalse(str(self.store.root.resolve()).startswith(str(pkg) + os.sep))

    def test_default_dir_is_system_temp(self):
        default = default_cache_dir()
        self.assertTrue(default.resolve().is_relative_to(
            pathlib.Path(tempfile.gettempdir()).resolve()
            if hasattr(pathlib.Path, "is_relative_to") else default))

    def test_inside_package_root_is_rejected(self):
        bad = CacheStore(root=ROOT / ".cache")
        with self.assertRaises(AssertionError):
            bad.ensure_outside_package()

    def test_miss_then_set_then_hit(self):
        self.assertIsNone(self.store.get(self.key))
        self.store.set(self.key, {"pillars": {"day": "庚辰"}})
        self.assertEqual(self.store.get(self.key), {"pillars": {"day": "庚辰"}})

    def test_repeated_call_hits_cache(self):
        calls = []

        def compute():
            calls.append(1)
            return {"value": 42}

        first, hit_first = self.store.get_or_compute(self.key, compute)
        second, hit_second = self.store.get_or_compute(self.key, compute)
        self.assertEqual(first, second)
        self.assertFalse(hit_first)
        self.assertTrue(hit_second)
        self.assertEqual(len(calls), 1, "命中缓存时不应重复计算")

    def test_version_change_bypasses_cache(self):
        calls = []

        def compute():
            calls.append(1)
            return len(calls)

        self.store.get_or_compute(self.key, compute)
        new_key = self.store.key(CLEAN_INPUT, "2.0.0", "1.0.0")
        self.store.get_or_compute(new_key, compute)
        self.assertEqual(len(calls), 2, "版本变更应触发重算")

    def test_serialization_roundtrip(self):
        payload = {"pillars": {"year": "庚午", "day": "庚辰"},
                   "tags": ["a", "b"], "n": 3, "ok": True, "none": None}
        self.store.set(self.key, payload)
        self.assertEqual(self.store.get(self.key), payload)

    def test_stored_file_is_json(self):
        self.store.set(self.key, {"x": 1})
        raw = json.loads(self.store.path_for(self.key).read_text(encoding="utf-8"))
        self.assertEqual(raw["value"], {"x": 1})
        self.assertEqual(raw["key"], self.key)

    def test_corrupt_file_treated_as_miss(self):
        self.store.ensure_root()
        self.store.path_for(self.key).write_text("{not json", encoding="utf-8")
        self.assertIsNone(self.store.get(self.key))

    def test_clear_removes_entries(self):
        self.store.set(self.key, {"x": 1})
        self.assertEqual(self.store.clear(), 1)
        self.assertIsNone(self.store.get(self.key))


class PackageHygieneTests(unittest.TestCase):
    """新增文件不得破坏包卫生。"""

    def test_no_cache_artifacts_inside_package(self):
        for junk in (".cache", "__pycache__"):
            found = list(ROOT.rglob(junk))
            for path in found:
                self.assertFalse(
                    path.is_relative_to(ROOT / ".cache"),
                    "包内不应存在缓存目录：%s" % path,
                )

    def test_no_absolute_private_path_in_new_scripts(self):
        """新增脚本不得硬编码私有绝对路径。"""
        for name in ("eval_six_dim.py", "cache_store.py"):
            text = (ROOT / "scripts" / name).read_text(encoding="utf-8")
            self.assertNotIn("/Users/", text, name)


if __name__ == "__main__":
    unittest.main()