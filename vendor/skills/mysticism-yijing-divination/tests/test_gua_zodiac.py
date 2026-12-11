# -*- coding: utf-8 -*-
"""生肖地支速查的 unittest 用例。

运行：python3 -m unittest discover -s tests
"""

import json
import subprocess
import sys
import unittest
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
SCRIPT_DIR = SKILL_DIR / "scripts"
sys.path.insert(0, str(SCRIPT_DIR))

import gua_zodiac as zd  # noqa: E402

RUN_ENV = {"PYTHONDONTWRITEBYTECODE": "1", "PATH": "/usr/bin:/bin"}
ZODIAC_CLI = str(SCRIPT_DIR / "gua_zodiac.py")
DATA_PATH = SKILL_DIR / "references" / "gua-zodiac.json"


class TestDataIntegrity(unittest.TestCase):
    """数据底座完整性。"""

    @classmethod
    def setUpClass(cls):
        cls.data = zd.load_data()
        cls.by_branch = {item["branch"]: item for item in cls.data["twelve"]}

    def test_twelve_branches_complete(self):
        self.assertEqual([item["branch"] for item in self.data["twelve"]], zd.BRANCH_ORDER)
        self.assertEqual(len(self.by_branch), 12)

    def test_zodiac_mapping_is_bijective(self):
        zodiacs = [item["zodiac"] for item in self.data["twelve"]]
        self.assertEqual(sorted(zodiacs), sorted(zd.ZODIAC_OF_BRANCH.values()))
        self.assertEqual(len(set(zodiacs)), 12)

    def test_meta_fields_present(self):
        meta = self.data["meta"]
        for key in ("schema_version", "generated_by", "license", "notes", "priority"):
            self.assertTrue(meta.get(key), "meta.{} 缺失".format(key))

    def test_pair_relations_symmetric(self):
        for field in ("liuhe", "liuchong", "liuhai"):
            for branch, entry in self.by_branch.items():
                self.assertEqual(len(entry[field]), 1, "{} 的 {} 应为一个对位".format(branch, field))
                partner = entry[field][0]
                self.assertIn(branch, self.by_branch[partner][field],
                              "{} 与 {} 的 {} 不对称".format(branch, partner, field))

    def test_group_relations_symmetric(self):
        for field in ("sanhe", "sanhui"):
            for branch, entry in self.by_branch.items():
                self.assertEqual(len(entry[field]), 2,
                                 "{} 的 {} 应为同组另两支".format(branch, field))
                for partner in entry[field]:
                    self.assertIn(branch, self.by_branch[partner][field],
                                  "{} 与 {} 的 {} 不对称".format(branch, partner, field))

    def test_sanhe_groups_are_four_triads(self):
        groups = {item["sanhe_group"] for item in self.data["twelve"]}
        self.assertEqual(groups, {"申子辰合水局", "亥卯未合木局", "寅午戌合火局", "巳酉丑合金局"})
        for name in groups:
            members = [b for b, e in self.by_branch.items() if e["sanhe_group"] == name]
            self.assertEqual(len(members), 3, "{} 应为三支成局".format(name))

    def test_sanhui_groups_are_four_triads(self):
        groups = {item["sanhui_group"] for item in self.data["twelve"]}
        self.assertEqual(groups, {"寅卯辰会东方木", "巳午未会南方火",
                                 "申酉戌会西方金", "亥子丑会北方水"})
        for name in groups:
            members = [b for b, e in self.by_branch.items() if e["sanhui_group"] == name]
            self.assertEqual(len(members), 3, "{} 应为三支成方".format(name))

    def test_xing_kinds(self):
        kinds = {item["xing_kind"] for item in self.data["twelve"]}
        self.assertEqual(kinds, {"无恩之刑", "恃势之刑", "无礼之刑", "自刑"})
        for branch, entry in self.by_branch.items():
            if entry["xing_kind"] == "自刑":
                self.assertEqual(entry["xing"], [branch], "{} 为自刑".format(branch))
            else:
                expected = 1 if entry["xing_kind"] == "无礼之刑" else 2
                self.assertEqual(len(entry["xing"]), expected)

    def test_hour_ranges_cover_full_day(self):
        starts = sorted(item["hour_start"] for item in self.data["twelve"])
        ends = sorted(item["hour_end"] for item in self.data["twelve"])
        self.assertEqual(starts, ends)
        self.assertEqual(sorted(set(starts)),
                         ["01:00", "03:00", "05:00", "07:00", "09:00", "11:00",
                          "13:00", "15:00", "17:00", "19:00", "21:00", "23:00"])
        zi = {item["branch"]: item for item in self.data["twelve"]}["子"]
        self.assertEqual(zi["hour_range"], "23:00-01:00")

    def test_wuxing_matches_zodiac_table(self):
        for branch, entry in self.by_branch.items():
            self.assertEqual(entry["wuxing"], zd.ZODIAC_WUXING[branch])

    def test_load_data_missing_file_raises(self):
        with self.assertRaises(ValueError):
            zd.load_data(SKILL_DIR / "references" / "not-exist.json")


class TestNormalize(unittest.TestCase):
    """入参规整。"""

    def test_branch_forms(self):
        for text in ("寅", "寅年", "地支：寅", " 地支:寅 "):
            self.assertEqual(zd.normalize_branch(text), "寅")

    def test_zodiac_forms(self):
        for text in ("虎", "虎年", "生肖：虎", " 属虎 "):
            self.assertEqual(zd.normalize_zodiac(text), "寅")

    def test_zodiac_returns_branch(self):
        self.assertEqual(zd.normalize_zodiac("马"), "午")

    def test_branch_rejects_zodiac(self):
        with self.assertRaises(ValueError):
            zd.normalize_branch("虎")

    def test_zodiac_rejects_branch(self):
        with self.assertRaises(ValueError):
            zd.normalize_zodiac("寅")

    def test_unknown_values_raise(self):
        for bad in ("甲", "", "  ", "子鼠猪"):
            with self.assertRaises(ValueError):
                zd.normalize_branch(bad)
        for bad in ("麒", "", "属"):
            with self.assertRaises(ValueError):
                zd.normalize_zodiac(bad)

    def test_non_string_raises(self):
        with self.assertRaises(ValueError):
            zd.normalize_branch(3)
        with self.assertRaises(ValueError):
            zd.normalize_zodiac(None)


class TestResolveBranch(unittest.TestCase):
    """三入参解析。"""

    def test_three_inputs_equivalent(self):
        by_year, year_info = zd.resolve_branch(year=1998)
        by_branch, branch_info = zd.resolve_branch(branch="寅")
        by_zodiac, zodiac_info = zd.resolve_branch(zodiac="虎")
        self.assertEqual(by_year, "寅")
        self.assertEqual(by_year, by_branch)
        self.assertEqual(by_year, by_zodiac)
        self.assertIsNotNone(year_info)
        self.assertIsNone(branch_info)
        self.assertIsNone(zodiac_info)

    def test_no_input_raises(self):
        with self.assertRaises(ValueError):
            zd.resolve_branch()

    def test_multiple_inputs_raise(self):
        with self.assertRaises(ValueError):
            zd.resolve_branch(branch="寅", zodiac="虎")
        with self.assertRaises(ValueError):
            zd.resolve_branch(year=1998, branch="寅")

    def test_bad_year_raises(self):
        for bad in (1599, 2201, "1998", True, 19.98):
            with self.assertRaises(ValueError):
                zd.resolve_branch(year=bad)


class TestSpringFestival(unittest.TestCase):
    """春节日期：1900 至 2100 查表，表外近似。"""

    #: 回归锚点。其中 1901、1916、1920、1985、1996、2015 六个年份是历史缺陷年��
    #: 旧的天文近似在这 6 年分别差 30、1、30、30、30、30 天，必须锁死。
    ANCHORS = {
        1900: "1900-01-31", 1901: "1901-02-19", 1916: "1916-02-03",
        1920: "1920-02-20", 1984: "1984-02-02", 1985: "1985-02-20",
        1990: "1990-01-27", 1996: "1996-02-19", 2000: "2000-02-05",
        2008: "2008-02-07", 2015: "2015-02-19", 2020: "2020-01-25", 2024: "2024-02-10",
        2025: "2025-01-29", 2026: "2026-02-17", 2030: "2030-02-03",
        2099: "2099-01-21",
    }
    REGRESSION_YEARS = (1901, 1916, 1920, 1985, 1996, 2015)

    def test_known_spring_festival_dates(self):
        for year, expect in self.ANCHORS.items():
            self.assertEqual(zd.spring_festival(year)[0].isoformat(), expect,
                             "{} 年春节日期不符".format(year))

    def test_historical_defect_years_locked(self):
        """六个历史缺陷年份必须逐条命中查表值。"""
        for year in self.REGRESSION_YEARS:
            got = zd.year_branch(year)["spring_festival"]
            self.assertEqual(got, self.ANCHORS[year],
                             "{} 年春节日期回退（缺陷复发）".format(year))

    def test_table_covers_full_range_without_gaps(self):
        table = zd._load_spring_table()
        self.assertEqual(len(table), 201)
        for year in range(1900, 2101):
            self.assertIn(str(year), table, "春节表缺 {} 年".format(year))

    def test_table_and_astronomic_differ_only_on_known_boundary_years(self):
        table = zd._load_spring_table()
        diff = [year for year in range(1900, 2101)
                if zd.spring_festival(year, table)[0] != zd.spring_festival_astronomic(year)]
        self.assertEqual(set(diff), {1916, 2099}, "近似与查表的差异年变了：{}".format(diff))

    def test_in_range_flagged_as_table(self):
        for year in (1900, 1996, 2015, 2100):
            info = zd.year_branch(year)
            self.assertEqual(info["spring_source"], "table")
            self.assertTrue(info["spring_in_table_range"])
            self.assertIn("查表", info["note"])

    def test_out_of_range_flagged_as_approximate(self):
        for year in (1899, 2101, 1850, 2150):
            info = zd.year_branch(year)
            self.assertEqual(info["spring_source"], "astronomic-approx")
            self.assertFalse(info["spring_in_table_range"])
            self.assertIn("近似", info["note"])

    def test_out_of_range_year_raises(self):
        for bad in (1599, 2201, 0, -1990, "1990", True, 1990.0):
            with self.assertRaises(ValueError):
                zd.spring_festival(bad)

    def test_missing_spring_table_raises(self):
        with self.assertRaises(ValueError):
            zd._load_spring_table(SKILL_DIR / "references" / "not-exist.json")

    def test_spring_table_without_springs_raises(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "spring.json"
            bad.write_text(json.dumps({"meta": {}}), encoding="utf-8")
            with self.assertRaises(ValueError) as ctx:
                zd._load_spring_table(bad)
        self.assertIn("springs", str(ctx.exception))

    def test_year_branch_ganzhi(self):
        cases = {1984: ("甲子", "鼠"), 1990: ("庚午", "马"),
                 2024: ("甲辰", "龙"), 2026: ("丙午", "马")}
        for year, (ganzhi, zodiac) in cases.items():
            info = zd.year_branch(year)
            self.assertEqual(info["ganzhi"], ganzhi)
            self.assertEqual(info["zodiac"], zodiac)

    def test_branch_cycles_every_twelve_years(self):
        for year in (1990, 2002, 2014, 2026):
            self.assertEqual(zd.year_branch(year)["branch"], zd.year_branch(1990)["branch"])

    def test_boundary_note_mentions_previous_branch(self):
        info = zd.year_branch(1990)
        self.assertIn("1990-01-27", info["boundary_note"])
        self.assertIn("巳", info["boundary_note"])


class TestQuery(unittest.TestCase):
    """查询输出。"""

    @classmethod
    def setUpClass(cls):
        cls.data = zd.load_data()

    def test_relation_order(self):
        labels = [item["label"] for item in zd.query(self.data, "寅")["relations"]]
        self.assertEqual(labels, ["六合", "三合", "三会", "六冲", "六害", "三刑"])

    def test_query_matches_source_entry(self):
        entry = {item["branch"]: item for item in self.data["twelve"]}["申"]
        result = zd.query(self.data, "申")
        self.assertEqual(result["zodiac"], entry["zodiac"])
        self.assertEqual(result["wuxing"], entry["wuxing"])
        self.assertEqual(result["direction"], entry["direction"])
        self.assertEqual(result["hour_range"], entry["hour_range"])

    def test_wuxing_profile_five_categories(self):
        profile = zd.query(self.data, "寅")["wuxing_profile"]
        self.assertEqual(profile["wuxing"], "木")
        self.assertEqual(profile["category"]["sheng_wo"], "水")
        self.assertEqual(profile["category"]["wo_sheng"], "火")
        self.assertEqual(profile["category"]["ke_wo"], "金")
        self.assertEqual(profile["category"]["wo_ke"], "土")
        self.assertEqual(profile["category"]["bihe"], "木")

    def test_wuxing_profile_groups_cover_twelve(self):
        profile = zd.query(self.data, "子")["wuxing_profile"]
        members = [b for group in profile["group"].values() for b in group]
        self.assertEqual(sorted(members), sorted(zd.BRANCH_ORDER))
        self.assertEqual(len(members), 12)

    def test_every_branch_queryable(self):
        for branch in zd.BRANCH_ORDER:
            result = zd.query(self.data, branch)
            self.assertTrue(result["relations"])
            self.assertEqual(result["branch"], branch)


class TestEnvelope(unittest.TestCase):
    """JSON 信封。"""

    @classmethod
    def setUpClass(cls):
        cls.data = zd.load_data()

    def test_envelope_shape(self):
        envelope = zd.build_envelope(self.data, "寅", "寅", "branch")
        for key in ("engine", "engine_version", "schema_version", "question",
                    "method", "timestamp", "result", "source", "disclaimer"):
            self.assertIn(key, envelope)
        self.assertEqual(envelope["engine"], "zodiac")
        self.assertEqual(envelope["result"]["branch"], "寅")
        self.assertIn("春节", envelope["source"]["approx_note"])

    def test_envelope_is_json_serialisable(self):
        envelope = zd.build_envelope(self.data, "子", 1990, "year")
        text = json.dumps(envelope, ensure_ascii=False)
        self.assertEqual(json.loads(text)["result"]["zodiac"], "鼠")

    def test_render_text_contains_sections(self):
        envelope = zd.build_envelope(self.data, "寅", "寅", "branch")
        text = zd.render_text(envelope, zd.year_branch(1998))
        for marker in ("【地支关系】", "【五行分布】", "六合", "三合", "六冲", "生我", "比和"):
            self.assertIn(marker, text)
        self.assertIn("地支 寅", text)
        self.assertIn("生肖 虎", text)
        self.assertIn("春节（查表）", text)
        self.assertNotIn("近似", text.split("【地支关系】")[0].split("年支分界")[0])

    def test_render_text_includes_disclaimer_and_priority(self):
        envelope = zd.build_envelope(self.data, "子", "子", "branch")
        text = zd.render_text(envelope, None)
        self.assertIn(zd.DISCLAIMER, text)
        self.assertIn("六合与三合优先于普通五行生克", text)

    def test_render_text_without_year_info(self):
        envelope = zd.build_envelope(self.data, "子", "子", "branch")
        text = zd.render_text(envelope)
        self.assertNotIn("春节（近似）：", text)
        self.assertIn("地支 子", text)


class TestCli(unittest.TestCase):
    """命令行行为。"""

    def run_cli(self, *args):
        return subprocess.run([sys.executable, ZODIAC_CLI, *args],
                              capture_output=True, text=True, env=RUN_ENV)

    def test_branch_cli(self):
        proc = self.run_cli("--branch", "寅")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("地支 寅", proc.stdout)
        self.assertIn("生肖 虎", proc.stdout)
        self.assertIn("五行 木", proc.stdout)

    def test_year_cli(self):
        proc = self.run_cli("--year", "1990")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("1990-01-27", proc.stdout)
        self.assertIn("查表", proc.stdout)
        self.assertIn("午", proc.stdout)

    def test_year_cli_out_of_range_marks_approximate(self):
        proc = self.run_cli("--year", "2150")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("近似", proc.stdout)

    def test_defect_year_cli(self):
        """1996 年春节为 2 月 19 日（公开通行日期），旧实现误判为 1 月 20 日。"""
        proc = self.run_cli("--year", "1996")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("1996-02-19", proc.stdout)
        self.assertNotIn("1996-01-20", proc.stdout)

    def test_zodiac_cli(self):
        proc = self.run_cli("--zodiac", "鼠")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("地支 子", proc.stdout)

    def test_json_cli(self):
        proc = self.run_cli("--branch", "申", "--json")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        payload = json.loads(proc.stdout)
        self.assertEqual(payload["engine"], "zodiac")
        self.assertEqual(payload["result"]["zodiac"], "猴")

    def test_invalid_input_exit_code_two(self):
        for args in (("--branch", "甲"), ("--zodiac", "麒"), ("--year", "1500"), ()):
            proc = self.run_cli(*args)
            self.assertEqual(proc.returncode, 2, "入参 {} 应退出码 2".format(args))
            self.assertTrue(proc.stderr.strip(), "入参 {} 应给中文提示".format(args))

    def test_year_outside_support_range_is_rejected(self):
        """超出 1600 至 2200 支持范围的年份直接拒绝，不给近似值。"""
        for bad in ("1500", "2300", "0"):
            proc = self.run_cli("--year", bad)
            self.assertEqual(proc.returncode, 2, "年份 {} 应拒绝".format(bad))

    def test_no_absolute_path_in_source(self):
        source = (SCRIPT_DIR / "gua_zodiac.py").read_text(encoding="utf-8")
        for marker in ("/Us" + "ers/", "C:" + chr(92) + "Users"):
            self.assertNotIn(marker, source)

    def test_help_documents_spring_festival_boundary(self):
        proc = self.run_cli("--help")
        self.assertEqual(proc.returncode, 0)
        self.assertIn("春节", proc.stdout)
        self.assertIn("查表", proc.stdout)
        self.assertIn("近似", proc.stdout)


class TestGeneratorHygiene(unittest.TestCase):
    """生成脚本的合规性。"""

    def test_generator_is_stdlib_only(self):
        source = (SCRIPT_DIR / "gua_gen_spring_festival.py").read_text(encoding="utf-8")
        for forbidden in ("import requests", "import numpy", "from lunar", "import lunar"):
            self.assertNotIn(forbidden, source)

    def test_generator_documents_command_and_source(self):
        source = (SCRIPT_DIR / "gua_gen_spring_festival.py").read_text(encoding="utf-8")
        self.assertIn("gen_spring_festival.py", source)
        self.assertIn("lunar_to_solar", source)
        self.assertIn("meihua", source)

    def test_generator_has_no_absolute_path(self):
        source = (SCRIPT_DIR / "gua_gen_spring_festival.py").read_text(encoding="utf-8")
        for marker in ("/Us" + "ers/", "C:" + chr(92) + "Users"):
            self.assertNotIn(marker, source)

    def test_runtime_does_not_import_meihua(self):
        """运行期 zodiac.py 不得跨技能 import，payload 与表均独立。"""
        source = (SCRIPT_DIR / "gua_zodiac.py").read_text(encoding="utf-8")
        self.assertNotIn("import meihua", source)
        self.assertNotIn("meihua-yishu", source)

    def test_spring_table_meta(self):
        payload = json.loads(
            (SKILL_DIR / "references" / "gua-spring-festival.json").read_text(encoding="utf-8"))
        meta = payload["meta"]
        for key in ("schema_version", "generated_by", "source", "notes"):
            self.assertTrue(meta.get(key), "meta.{} 缺失".format(key))
        self.assertEqual(meta["generated_by"], "小浣熊肖恩")
        self.assertEqual(meta["license"], "MIT-0")
        self.assertEqual(meta["coverage"]["count"], 201)
        self.assertEqual(meta["coverage"]["missing_years"], [])
        self.assertIn("meihua", meta["source"])
        self.assertNotIn("http://", meta["source"])
        self.assertNotIn("https://", meta["source"])


if __name__ == "__main__":
    unittest.main()