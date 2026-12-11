"""P5 工程能力测试：反馈闭环与版本变化说明。作者：小浣熊肖恩。

覆盖 scripts/feedback_ledger.py 与 scripts/version_diff.py。

设计原则
--------
1. **断言可复算，不写死实现细节。** 反馈测试用临时目录隔离真实台账，
   跑完即删；版本差异测试用构造报告驱动，不依赖任何黄金基准文件。
2. **隔离优先。** 每个用例在 tempfile.mkdtemp() 下工作，绝不触碰包内目录，
   避免测试本身破坏包卫生（这是本包的上传前审核红线）。
3. **拒收行为必须被测试。** 不可追溯的反馈若被默默接受，闭环就是假的，
   因此缺字段的三类拒收各有独立用例。
"""
import copy
import json
import pathlib
import shutil
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

import feedback_ledger as fl
import version_diff as vd

# ---------------------------------------------------------------
# 构造材料
# ---------------------------------------------------------------

VALID_VERSIONS = {"engine_version": "1.4.8",
                  "report_version": "1.2.0",
                  "schema_version": "1.1.0"}

BASE_FEEDBACK = {
    "type": "calculation",
    "claim_id": "C-STRENGTH-01",
    "rule_id": "BAZI.STRENGTH.SEASON_COMMAND.V1",
    "note": "月令司令权重取值偏大，旺季判断与手排不一致",
    **VALID_VERSIONS,
}


def make_report(**overrides):
    """构造一份结构合法的最小报告，overrides 做浅层替换。"""
    report = {
        "schema_version": "1.1.0",
        "engine": {"name": "lunar-python", "version": "1.4.8",
                   "adapter_version": "1.2.0"},
        "chart": {
            "pillars": {"year": "己卯", "month": "丙子",
                        "day": "戊午", "hour": "戊午"},
            "luck_cycle_start": {"start_year_offset": 3, "forward": True},
            "luck_cycles": [
                {"index": 1, "gan_zhi": "己巳", "start_year": 2010,
                 "end_year": 2020},
                {"index": 2, "gan_zhi": "庚午", "start_year": 2020,
                 "end_year": 2030},
            ],
            "rule_trace": ["ENGINE.LUNAR_PYTHON.1_4_8",
                           "BAZI.STRENGTH.SEASON_COMMAND.V1"],
        },
        "interpretations": [
            {"claim_id": "C-STRENGTH-01", "topic": "日主强弱",
             "confidence": "medium", "rule_ids": ["BAZI.STRENGTH.SEASON_COMMAND.V1"]},
            {"claim_id": "C-LUCK-01", "topic": "大运节奏",
             "confidence": "low", "rule_ids": ["BAZI.YEAR.GANZHI.V1"]},
        ],
    }
    report.update(copy.deepcopy(overrides))
    return report


def _mutate(report, path, value):
    """按点分路径写入嵌套值，用于制造单点差异。"""
    cursor = report
    keys = path.split(".")
    for key in keys[:-1]:
        cursor = cursor.setdefault(key, {})
    cursor[keys[-1]] = value
    return report


# ---------------------------------------------------------------
# 反馈台账：校验与拒收
# ---------------------------------------------------------------

class LedgerValidationTests(unittest.TestCase):
    """可追溯性校验：不可追溯的反馈必须被拒收。"""

    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp(prefix="bazi-fb-validate-"))
        self.ledger = fl.FeedbackLedger(self.tmp / "ledger.jsonl")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_missing_claim_id_is_rejected(self):
        """缺 claim_id：无法定位到具体结论，必须拒收。"""
        payload = {k: v for k, v in BASE_FEEDBACK.items() if k != "claim_id"}
        with self.assertRaises(ValueError) as ctx:
            self.ledger.record(payload, None)
        self.assertIn("claim_id", str(ctx.exception))
        self.assertFalse(self.ledger.path.exists(), "被拒反馈不得落盘")

    def test_missing_rule_id_is_rejected(self):
        """缺 rule_id：无法定位到产生它的规则，必须拒收。"""
        payload = {k: v for k, v in BASE_FEEDBACK.items() if k != "rule_id"}
        with self.assertRaises(ValueError) as ctx:
            self.ledger.record(payload, None)
        self.assertIn("rule_id", str(ctx.exception))

    def test_missing_version_is_rejected(self):
        """缺版本三元组：无法判断问题产生于哪个版本，必须拒收。"""
        for field in fl.VERSION_FIELDS:
            payload = {k: v for k, v in BASE_FEEDBACK.items() if k != field}
            with self.subTest(field=field):
                with self.assertRaises(ValueError) as ctx:
                    self.ledger.record(payload, None)
                self.assertIn(field, str(ctx.exception))

    def test_blank_trace_field_counts_as_missing(self):
        """空白串等同缺失，不得被当作有效值放行。"""
        payload = dict(BASE_FEEDBACK, claim_id="   ")
        with self.assertRaises(ValueError):
            self.ledger.record(payload, None)

    def test_missing_note_is_rejected(self):
        """缺 note：没有描述的问题无法验证修复效果。"""
        payload = {k: v for k, v in BASE_FEEDBACK.items() if k != "note"}
        with self.assertRaises(ValueError) as ctx:
            self.ledger.record(payload, None)
        self.assertIn("note", str(ctx.exception))

    def test_invalid_type_is_rejected(self):
        """type 必须落在四类内，防止标签自由生长导致口径分裂。"""
        payload = dict(BASE_FEEDBACK, type="performance")
        with self.assertRaises(ValueError) as ctx:
            self.ledger.record(payload, None)
        self.assertIn("type", str(ctx.exception))

    def test_all_four_types_accepted(self):
        """四类反馈都必须被接受，保证分类不漏。"""
        for fb_type in fl.FEEDBACK_TYPES:
            with self.subTest(type=fb_type):
                self.ledger.record(dict(BASE_FEEDBACK, type=fb_type), None)
        self.assertEqual(len(self.ledger.list_by()), len(fl.FEEDBACK_TYPES))

    def test_reject_reports_every_problem_at_once(self):
        """多问题时一次性报全，不让调用方反复试错。"""
        with self.assertRaises(ValueError) as ctx:
            self.ledger.record({"type": "calculation"}, None)
        message = str(ctx.exception)
        for field in ("claim_id", "rule_id", "note"):
            self.assertIn(field, message)


# ---------------------------------------------------------------
# 反馈台账：写入与查询
# ---------------------------------------------------------------

class LedgerRecordQueryTests(unittest.TestCase):
    """写入、读回、筛选、追加。"""

    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp(prefix="bazi-fb-query-"))
        self.ledger = fl.FeedbackLedger(self.tmp / "ledger.jsonl")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_complete_feedback_round_trips(self):
        """完整反馈写入后能原样读回，字段不缺。"""
        saved = self.ledger.record(dict(BASE_FEEDBACK), {"chart_id": "G-20000101"})
        rows = self.ledger.list_by()
        self.assertEqual(len(rows), 1)
        stored = rows[0]
        for field in fl.REQUIRED_FIELDS:
            self.assertIn(field, stored, field)
        self.assertEqual(stored["claim_id"], BASE_FEEDBACK["claim_id"])
        self.assertEqual(stored["rule_id"], BASE_FEEDBACK["rule_id"])
        self.assertEqual(stored["note"], BASE_FEEDBACK["note"])
        self.assertEqual(stored["type"], BASE_FEEDBACK["type"])
        self.assertEqual(saved["feedback_id"], stored["feedback_id"])
        self.assertEqual(stored["chart_id"], "G-20000101")

    def test_versions_fall_back_to_chart_meta(self):
        """版本号可由 chart_meta 补齐，减少重复录入。"""
        payload = {k: v for k, v in BASE_FEEDBACK.items() if k not in fl.VERSION_FIELDS}
        self.ledger.record(payload, dict(VALID_VERSIONS, chart_id="G-CANDIDATE"))
        stored = self.ledger.list_by()[0]
        for field, value in VALID_VERSIONS.items():
            self.assertEqual(stored[field], value, field)

    def test_pii_never_persisted(self):
        """姓名与精确出生时间属 PII，台账只留追溯所需字段。"""
        chart_meta = dict(VALID_VERSIONS, chart_id="G-20000101",
                          name="张三", birth_datetime="1990-05-15T08:30:00",
                          phone="13800000000")
        self.ledger.record(dict(BASE_FEEDBACK), chart_meta)
        raw = self.ledger.path.read_text(encoding="utf-8")
        for secret in ("张三", "1990-05-15", "13800000000"):
            self.assertNotIn(secret, raw)

    def test_filter_by_rule_id(self):
        """按 rule_id 精确筛选。"""
        self.ledger.record(dict(BASE_FEEDBACK))
        self.ledger.record(dict(BASE_FEEDBACK,
                                rule_id="BAZI.YEAR.GANZHI.V1",
                                claim_id="C-LUCK-01"))
        rows = self.ledger.list_by(rule_id="BAZI.YEAR.GANZHI.V1")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["claim_id"], "C-LUCK-01")

    def test_filter_by_type(self):
        """按 type 精确筛选。"""
        self.ledger.record(dict(BASE_FEEDBACK, type="calculation"))
        self.ledger.record(dict(BASE_FEEDBACK, type="privacy",
                                claim_id="C-PRIV-01"))
        rows = self.ledger.list_by(type="privacy")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["type"], "privacy")

    def test_filters_combine_as_and(self):
        """多条件同时给出时按交集筛选，不做并集。"""
        self.ledger.record(dict(BASE_FEEDBACK, type="calculation",
                                rule_id="RULE-A"))
        self.ledger.record(dict(BASE_FEEDBACK, type="privacy",
                                rule_id="RULE-B"))
        # 交集为空：没有任何一条同时满足 RULE-A 与 privacy。
        self.assertEqual(self.ledger.list_by(rule_id="RULE-A", type="privacy"), [])
        # 各自单独可命中，确认上一步不是因为数据没写进去。
        self.assertEqual(len(self.ledger.list_by(rule_id="RULE-A")), 1)
        self.assertEqual(len(self.ledger.list_by(type="privacy")), 1)
        self.assertEqual(len(self.ledger.list_by(rule_id="RULE-A",
                                                 type="calculation")), 1)

    def test_unknown_filter_returns_empty(self):
        """查无结果返回空列表，不抛异常。"""
        self.ledger.record(dict(BASE_FEEDBACK))
        self.assertEqual(self.ledger.list_by(rule_id="NO.SUCH.RULE"), [])

    def test_append_keeps_all_records(self):
        """追加模式：多次写入互不覆盖。"""
        for i in range(5):
            self.ledger.record(dict(BASE_FEEDBACK, claim_id="C-%02d" % i))
        rows = self.ledger.list_by()
        self.assertEqual(len(rows), 5)
        self.assertEqual([r["claim_id"] for r in rows],
                         ["C-00", "C-01", "C-02", "C-03", "C-04"])

    def test_missing_ledger_lists_nothing(self):
        """台账文件不存在时返回空列表，不报错。"""
        self.assertEqual(self.ledger.list_by(), [])


# ---------------------------------------------------------------
# 反馈台账：包外落盘与损坏容错
# ---------------------------------------------------------------

class LedgerSafetyTests(unittest.TestCase):
    """包外落盘与损坏容错。"""

    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp(prefix="bazi-fb-safety-"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_default_ledger_outside_package(self):
        """默认台账必须在系统临时目录，绝不落在技能包内。"""
        path = fl.default_ledger_path()
        self.assertNotEqual(
            _relative_to_package(path), "inside",
            "默认台账不得位于技能包内：%s" % path)
        self.assertIn("mysticism-bazi-advisor", str(path))

    def test_ledger_rejects_path_inside_package(self):
        """显式指定包内路径必须报错，防止包卫生检查失败。"""
        ledger = fl.FeedbackLedger(ROOT / "tests" / "should_never_exist.jsonl")
        with self.assertRaises(AssertionError):
            ledger.ensure_outside_package()

    def test_corrupt_ledger_does_not_raise(self):
        """台账损坏时按未命中处理，不污染主链路。"""
        path = self.tmp / "ledger.jsonl"
        path.write_text("{ 这不是合法 JSON\n", encoding="utf-8")
        ledger = fl.FeedbackLedger(path)
        self.assertEqual(ledger.list_by(), [])
        self.assertEqual(ledger.corrupt_lines, 1)

    def test_corrupt_lines_skipped_good_lines_kept(self):
        """部分损坏时保留可用记录，只跳过坏行。"""
        path = self.tmp / "ledger.jsonl"
        good = json.dumps(dict(BASE_FEEDBACK, feedback_id="FB-OK-1"),
                          ensure_ascii=False)
        path.write_text("坏行\n" + good + "\n[1,2,3]\n", encoding="utf-8")
        ledger = fl.FeedbackLedger(path)
        rows = ledger.list_by()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["feedback_id"], "FB-OK-1")
        self.assertEqual(ledger.corrupt_lines, 2)

    def test_clear_removes_file(self):
        """clear 清理自身文件并返回行数。"""
        ledger = fl.FeedbackLedger(self.tmp / "ledger.jsonl")
        ledger.record(dict(BASE_FEEDBACK))
        ledger.record(dict(BASE_FEEDBACK, claim_id="C-02"))
        self.assertEqual(ledger.clear(), 2)
        self.assertFalse(ledger.path.exists())


# ---------------------------------------------------------------
# 反馈转回归用例
# ---------------------------------------------------------------

class RegressionCaseTests(unittest.TestCase):
    """to_regression_case 产出的是模板，不是自动断言。"""

    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp(prefix="bazi-fb-case-"))
        self.ledger = fl.FeedbackLedger(self.tmp / "ledger.jsonl")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_case_carries_traceability(self):
        """用例必须带回全部追溯坐标，否则修完也认不出。"""
        saved = self.ledger.record(dict(BASE_FEEDBACK), {"chart_id": "G-20000101"})
        case = self.ledger.to_regression_case(saved)
        self.assertEqual(case["feedback_id"], saved["feedback_id"])
        self.assertEqual(case["target"]["claim_id"], BASE_FEEDBACK["claim_id"])
        self.assertEqual(case["target"]["rule_id"], BASE_FEEDBACK["rule_id"])
        self.assertEqual(case["reproduce"]["engine_version"], "1.4.8")
        self.assertEqual(case["reproduce"]["chart_id"], "G-20000101")

    def test_case_has_no_assertions(self):
        """断言必须留空由人填写，自动断言会固化错误行为。"""
        saved = self.ledger.record(dict(BASE_FEEDBACK))
        case = self.ledger.to_regression_case(saved)
        self.assertEqual(case["assertions"], [])
        self.assertEqual(case["expected"], {})
        self.assertTrue(case["todo"])
        self.assertTrue(case["template"])

    def test_case_without_feedback_id_rejected(self):
        """无法回指来源反馈的记录不成用例。"""
        with self.assertRaises(ValueError) as ctx:
            self.ledger.to_regression_case({"note": "只有描述"})
        self.assertIn("feedback_id", str(ctx.exception))

    def test_module_level_helpers_share_ledger(self):
        """模块级函数读写同一台账，保证对外口径一致。"""
        previous = fl.default_ledger().path
        target = self.tmp / "shared.jsonl"
        try:
            fl.set_default_path(target)
            fl.record(dict(BASE_FEEDBACK))
            rows = fl.list_by(rule_id=BASE_FEEDBACK["rule_id"])
            self.assertEqual(len(rows), 1)
            case = fl.to_regression_case(rows[0])
            self.assertEqual(case["target"]["claim_id"], BASE_FEEDBACK["claim_id"])
            self.assertEqual(fl.default_ledger().path, target)
        finally:
            fl.set_default_path(previous)


# ---------------------------------------------------------------
# 版本差异
# ---------------------------------------------------------------

class VersionDiffImpactTests(unittest.TestCase):
    """差异分类与 impact_level。"""

    def test_pillars_changed_is_high_impact(self):
        """四柱变化影响面最大，必须判为 high。"""
        after = make_report()
        _mutate(after, "chart.pillars.day", "庚申")
        result = vd.diff(make_report(), after)
        self.assertEqual(result["impact_level"], "high")
        self.assertIn("pillars_changed", result["categories"])
        changed = result["details"]["pillars_changed"]
        self.assertEqual(len(changed), 1)
        self.assertEqual(changed[0]["position"], "day")
        self.assertEqual(changed[0]["before"], "戊午")
        self.assertEqual(changed[0]["after"], "庚申")

    def test_luck_changed_is_medium_impact(self):
        """大运变化判为 medium。"""
        after = make_report()
        after["chart"]["luck_cycles"][0]["gan_zhi"] = "辛巳"
        result = vd.diff(make_report(), after)
        self.assertEqual(result["impact_level"], "medium")
        self.assertIn("luck_changed", result["categories"])
        self.assertTrue(result["details"]["luck_changed"]["changed"])

    def test_confidence_changed_is_medium_impact(self):
        """同一 claim 置信度变化判为 medium。"""
        after = make_report()
        after["interpretations"][0]["confidence"] = "high"
        result = vd.diff(make_report(), after)
        self.assertEqual(result["impact_level"], "medium")
        rows = result["details"]["confidence_changed"]
        self.assertEqual(rows[0]["claim_id"], "C-STRENGTH-01")
        self.assertEqual(rows[0]["before"], "medium")
        self.assertEqual(rows[0]["after"], "high")

    def test_claims_added_and_removed_are_low_impact(self):
        """仅 claim 增减判为 low。"""
        after = make_report()
        after["interpretations"].append({"claim_id": "C-NEW-01",
                                         "topic": "新增主题",
                                         "confidence": "low", "rule_ids": []})
        after["interpretations"] = [c for c in after["interpretations"]
                                    if c["claim_id"] != "C-LUCK-01"]
        result = vd.diff(make_report(), after)
        self.assertEqual(result["impact_level"], "low")
        self.assertEqual(result["details"]["claims_added"], ["C-NEW-01"])
        self.assertEqual(result["details"]["claims_removed"], ["C-LUCK-01"])

    def test_rule_trace_change_detected(self):
        """rule_trace 增删说明推理依据变了，必须被识别。"""
        after = make_report()
        after["chart"]["rule_trace"].append("BAZI.VOID.XUNKONG_CALCULATION.V1")
        result = vd.diff(make_report(), after)
        self.assertIn("rule_changed", result["categories"])
        self.assertEqual(result["details"]["rule_changed"]["added"],
                         ["BAZI.VOID.XUNKONG_CALCULATION.V1"])
        self.assertEqual(result["details"]["rule_changed"]["removed"], [])

    def test_identical_reports_have_no_impact(self):
        """完全一致的两份报告判为 none。"""
        result = vd.diff(make_report(), make_report())
        self.assertEqual(result["impact_level"], "none")
        self.assertEqual(result["categories"], [])
        self.assertFalse(result["changed"])
        self.assertEqual(result["conclusion"], vd.CONCLUSION_SAME)

    def test_version_changed_but_result_identical(self):
        """版本变但结果一致是有意义的结论，不能笼统说无差异。"""
        after = make_report()
        after["engine"]["version"] = "1.5.0"
        result = vd.diff(make_report(), after)
        self.assertTrue(result["version_changed"])
        self.assertFalse(result["changed"])
        self.assertEqual(result["impact_level"], "none")
        self.assertEqual(result["conclusion"], vd.CONCLUSION_VERSION_ONLY)
        self.assertIn("未触及生效路径", result["summary"])

    def test_summary_names_the_actual_version_delta(self):
        """结论要点名具体版本差异，而不是笼统说「版本变了」。"""
        after = make_report()
        after["engine"]["version"] = "1.5.0"
        result = vd.diff(make_report(), after)
        self.assertIn("1.4.8→1.5.0", result["summary"])
        self.assertIn("engine_version", result["summary"])

    def test_high_impact_dominates_medium_and_low(self):
        """多类同时命中时取最高级别。"""
        after = make_report()
        _mutate(after, "chart.pillars.year", "庚辰")
        after["interpretations"][0]["confidence"] = "low"
        after["interpretations"].append({"claim_id": "C-NEW-01",
                                         "topic": "x", "confidence": "low",
                                         "rule_ids": []})
        result = vd.diff(make_report(), after)
        self.assertEqual(result["impact_level"], "high")
        self.assertGreaterEqual(len(result["categories"]), 3)

    def test_every_category_has_declared_impact(self):
        """每类差异都必须有明确影响级别，不允许漏配。"""
        self.assertEqual(set(vd.CATEGORIES), set(vd.IMPACT_BY_CATEGORY))
        for name in vd.CATEGORIES:
            self.assertIn(vd.IMPACT_BY_CATEGORY[name], vd.IMPACT_LEVELS, name)

    def test_details_keys_always_present(self):
        """details 六键恒定存在，调用方无需判空。"""
        details = vd.diff(make_report(), make_report())["details"]
        self.assertEqual(set(details), set(vd.CATEGORIES))

    def test_versions_extracted_from_multiple_locations(self):
        """版本号兼容多种落位方式，缺失返回 None 而非编造。"""
        self.assertEqual(vd.extract_versions(make_report())["engine_version"],
                         "1.4.8")
        self.assertEqual(vd.extract_versions({"engine_version": "9.9.9"})
                         ["engine_version"], "9.9.9")
        self.assertIsNone(vd.extract_versions({})["report_version"])

    def test_non_dict_input_rejected(self):
        """入参不是报告对象时报错，不做静默降级。"""
        with self.assertRaises(ValueError):
            vd.diff("not a report", make_report())

    def test_missing_sections_tolerated(self):
        """报告结构不全时按缺失处理，不抛异常。"""
        result = vd.diff({}, {})
        self.assertEqual(result["impact_level"], "none")
        self.assertEqual(result["details"]["pillars_changed"], [])


def _relative_to_package(path):
    """判断 path 是否位于技能包内，返回 "inside" 或 "outside"。"""
    try:
        pathlib.Path(path).resolve().relative_to(ROOT.resolve())
    except ValueError:
        return "outside"
    return "inside"


if __name__ == "__main__":
    unittest.main()