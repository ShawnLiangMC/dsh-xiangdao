# -*- coding: utf-8 -*-
"""meihua-yishu-divination 子技能 unittest 测试。

运行：PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests
"""

import json
import subprocess
import sys
import unittest
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL_DIR / "scripts"))

import meihua_meihua as mh  # noqa: E402

CLI = SKILL_DIR / "scripts" / "meihua_meihua.py"
ENV = {"PYTHONDONTWRITEBYTECODE": "1", "PATH": "/usr/bin:/bin"}
FIXED = dict(solar_year=2026, solar_month=10, solar_day=13, hour=15)


def build_fixed_calendar(**kwargs):
    """以固定公历时间组装历法，避免测试随运行时刻漂移。"""
    return mh.build_calendar(**dict(FIXED, **kwargs))


class TestBaguaData(unittest.TestCase):
    """八卦与 64 卦索引。"""

    def test_eight_trigrams(self):
        self.assertEqual(len(mh.TRIGRAM_BITS), 8)
        self.assertEqual(set(mh.GUA_NAME.values()),
                         {"乾", "兑", "离", "震", "巽", "坎", "艮", "坤"})
        # 先天数 1-8 与卦名一一对应
        self.assertEqual(sorted(mh.GUA_NAME), list(range(1, 9)))

    def test_trigram_bits_consistent(self):
        for num, name in mh.GUA_NAME.items():
            self.assertEqual(mh.NAME_TO_NUM[name], num)
            self.assertEqual(len(mh.TRIGRAM_BITS[num]), 3)

    def test_hexagram_table_64(self):
        self.assertEqual(len(mh.HEXAGRAM_TABLE), 64)

    def test_hexagram_seq_1_to_64(self):
        seqs = sorted(item[0] for item in mh.HEXAGRAM_TABLE.values())
        self.assertEqual(seqs, list(range(1, 65)))


class TestLunarCalendar(unittest.TestCase):
    """农历换算。"""

    def test_lunar_info_length(self):
        self.assertEqual(len(mh.LUNAR_INFO), 201)

    def test_epoch_is_first_day_of_first_month(self):
        lunar = mh.solar_to_lunar(1900, 1, 31)
        self.assertEqual((lunar["month"], lunar["day"], lunar["is_leap"]), (1, 1, False))

    def test_table_last_date(self):
        self.assertEqual(mh.lunar_last_solar_date(), (2101, 1, 28))

    def test_spring_festivals(self):
        cases = [(1949, 1, 29), (1984, 2, 2), (2000, 2, 5), (2020, 1, 25),
                 (2023, 1, 22), (2024, 2, 10), (2025, 1, 29), (2026, 2, 17)]
        for year, month, day in cases:
            with self.subTest(solar="{}-{}-{}".format(year, month, day)):
                lunar = mh.solar_to_lunar(year, month, day)
                self.assertEqual(lunar["month"], 1)
                self.assertEqual(lunar["day"], 1)
                self.assertFalse(lunar["is_leap"])

    def test_leap_months(self):
        cases = [(2017, 6, (2017, 7, 23)), (2020, 4, (2020, 5, 23)),
                 (2023, 2, (2023, 3, 22)), (2025, 6, (2025, 7, 25))]
        for year, month, expected in cases:
            with self.subTest(year=year):
                self.assertEqual(mh.leap_month_of(year), month)
                self.assertEqual(mh.lunar_to_solar(year, month, 1, True), expected)

    def test_roundtrip_sampled(self):
        samples = [(1900, 1, 31), (1949, 10, 1), (2000, 1, 1), (2024, 2, 10),
                   (2026, 10, 13), (2050, 6, 15), (2101, 1, 28)]
        samples.extend([(year, 6, 15) for year in range(1900, 2102, 11)])
        for year, month, day in samples:
            with self.subTest(solar="{}-{}-{}".format(year, month, day)):
                lunar = mh.solar_to_lunar(year, month, day)
                back = mh.lunar_to_solar(
                    lunar["year"], lunar["month"], lunar["day"], lunar["is_leap"])
                self.assertEqual(back, (year, month, day))

    def test_out_of_range_raises(self):
        with self.assertRaises(ValueError):
            mh.solar_to_lunar(1900, 1, 30)
        with self.assertRaises(ValueError):
            mh.solar_to_lunar(2101, 1, 29)

    def test_leap_month_sequence_covers_year(self):
        for year in (1900, 2020, 2023, 2024, 2100):
            with self.subTest(year=year):
                total = sum(days for _, _, days in mh.lunar_month_sequence(year))
                self.assertEqual(total, mh.lunar_year_days(year))
                self.assertIn(total, (354, 355, 383, 384, 385))


class TestGanzhi(unittest.TestCase):
    """干支与旬空。"""

    def test_day_ganzhi_anchors(self):
        anchors = [((1900, 1, 31), "甲辰"), ((2000, 1, 1), "戊午"),
                   ((2026, 10, 13), "庚申"), ((2100, 12, 31), "丁未"),
                   ((1970, 1, 1), "辛巳"), ((1949, 10, 1), "甲子")]
        for (year, month, day), expected in anchors:
            with self.subTest(solar="{}-{}-{}".format(year, month, day)):
                index = mh.day_ganzhi_index(mh.jdn_from_date(year, month, day))
                self.assertEqual(mh.ganzhi_name(index), expected)

    def test_day_ganzhi_60_day_cycle(self):
        base = mh.jdn_from_date(2026, 1, 1)
        indexes = [mh.day_ganzhi_index(base + i) for i in range(60)]
        for i in range(59):
            self.assertEqual(indexes[i + 1], (indexes[i] + 1) % 60)
        self.assertEqual(mh.day_ganzhi_index(base + 60), indexes[0])

    def test_xun_names_and_void(self):
        cases = [("甲子", "甲子旬", ["戌", "亥"]), ("甲戌", "甲戌旬", ["申", "酉"]),
                 ("甲申", "甲申旬", ["午", "未"]), ("甲午", "甲午旬", ["辰", "巳"]),
                 ("甲辰", "甲辰旬", ["寅", "卯"]), ("甲寅", "甲寅旬", ["子", "丑"])]
        for ganzhi, xun, void in cases:
            with self.subTest(ganzhi=ganzhi):
                index = mh.ganzhi_index(ganzhi)
                self.assertEqual(mh.xun_name(index), xun)
                self.assertEqual(mh.xunkong_branches(index), void)

    def test_six_xun_cover_twelve_branches(self):
        void = set()
        for index in range(60):
            void |= set(mh.xunkong_branches(index))
        self.assertEqual(sorted(void), sorted(mh.BRANCHES))

    def test_hour_branch_num(self):
        # 子 23:00-00:59、丑 01:00-02:59、寅 03:00-04:59、卯 05:00-06:59
        # 辰 07:00-08:59、巳 09:00-10:59、午 11:00-12:59、未 13:00-14:59
        # 申 15:00-16:59、酉 17:00-18:59、戌 19:00-20:59、亥 21:00-22:59
        cases = [(23, 1), (0, 1), (1, 2), (2, 2), (3, 3), (4, 3), (5, 4), (6, 4),
                 (7, 5), (8, 5), (9, 6), (10, 6), (11, 7), (12, 7), (13, 8),
                 (14, 8), (15, 9), (16, 9), (17, 10), (18, 10), (19, 11),
                 (20, 11), (21, 12), (22, 12)]
        for hour, expected in cases:
            with self.subTest(hour=hour):
                self.assertEqual(mh.hour_branch_num(hour), expected)

    def test_hour_branch_num_out_of_range(self):
        for hour in (-1, 24, 99):
            with self.subTest(hour=hour):
                with self.assertRaises(ValueError):
                    mh.hour_branch_num(hour)

    def test_year_ganzhi_lichun_boundary(self):
        before = mh.year_ganzhi_index(2026, 1, 20)
        after = mh.year_ganzhi_index(2026, 2, 4)
        self.assertEqual(mh.ganzhi_name(before), "乙巳")
        self.assertEqual(mh.ganzhi_name(after), "丙午")

    def test_ganzhi_name_roundtrip(self):
        for index in range(60):
            self.assertEqual(mh.ganzhi_index(mh.ganzhi_name(index)), index)


class TestGuaStructure(unittest.TestCase):
    """五卦结构。"""

    def test_hu_gua_tai(self):
        lines = mh.lines_from_trigrams(8, 1)
        self.assertEqual(mh.gua_from_lines(mh.hu_gua(lines))["name"], "归妹")

    def test_hu_gua_qian_kun(self):
        self.assertEqual(
            mh.gua_from_lines(mh.hu_gua(mh.lines_from_trigrams(1, 1)))["name"], "乾")
        self.assertEqual(
            mh.gua_from_lines(mh.hu_gua(mh.lines_from_trigrams(8, 8)))["name"], "坤")

    def test_bian_gua_flips_only_moving(self):
        lines = mh.lines_from_trigrams(1, 5)
        for moving in range(1, 7):
            with self.subTest(moving=moving):
                bian = mh.bian_gua(lines, moving)
                for index in range(6):
                    if index == moving - 1:
                        self.assertNotEqual(bian[index], lines[index])
                    else:
                        self.assertEqual(bian[index], lines[index])

    def test_cuo_gua_inverts_all(self):
        for upper in range(1, 9):
            for lower in range(1, 9):
                lines = mh.lines_from_trigrams(upper, lower)
                cuo = mh.cuo_gua(lines)
                for index in range(6):
                    self.assertEqual(cuo[index], 1 - lines[index])

    def test_zong_gua_reverses(self):
        for upper in range(1, 9):
            for lower in range(1, 9):
                lines = mh.lines_from_trigrams(upper, lower)
                zong = mh.zong_gua(lines)
                for index in range(6):
                    self.assertEqual(zong[index], lines[5 - index])

    def test_cuo_zong_pair(self):
        tai = mh.lines_from_trigrams(8, 1)
        self.assertEqual(mh.gua_from_lines(mh.cuo_gua(tai))["name"], "否")
        pi = mh.lines_from_trigrams(1, 8)
        self.assertEqual(mh.gua_from_lines(mh.zong_gua(pi))["name"], "泰")

    def test_known_gua(self):
        cases = [((1, 1), "乾", 1, "111111"), ((8, 8), "坤", 2, "000000"),
                 ((8, 1), "泰", 11, "111000"), ((1, 8), "否", 12, "000111"),
                 ((6, 6), "坎", 29, "010010"), ((3, 3), "离", 30, "101101")]
        for (upper, lower), name, seq, binary in cases:
            with self.subTest(name=name):
                info = mh.gua_from_lines(mh.lines_from_trigrams(upper, lower))
                self.assertEqual(info["name"], name)
                self.assertEqual(info["seq"], seq)
                self.assertEqual(info["binary"], binary)


class TestTiYongLaw(unittest.TestCase):
    """体用铁律：384 组。"""

    def test_384_groups_law_holds(self):
        checked = 0
        for upper in range(1, 9):
            for lower in range(1, 9):
                lines = mh.lines_from_trigrams(upper, lower)
                ben = mh.gua_from_lines(lines)
                for moving in range(1, 7):
                    checked += 1
                    result = mh.ti_yong(lines, moving)
                    bian = mh.gua_from_lines(mh.bian_gua(lines, moving))
                    # 有动爻者为用
                    self.assertEqual(result["yong_name"],
                                     mh.trigram_of_position(lines, moving))
                    # 无动爻者为体
                    still = ben["upper"] if moving <= 3 else ben["lower"]
                    self.assertEqual(result["ti_name"], still)
                    # 变卦体卦不变
                    bian_still = bian["upper"] if moving <= 3 else bian["lower"]
                    self.assertEqual(result["bian_ti_name"], bian_still)
                    self.assertEqual(result["bian_ti_name"], result["ti_name"])
                    # 变卦用卦必变
                    self.assertNotEqual(result["bian_yong_name"], result["yong_name"])
        self.assertEqual(checked, 384)

    def test_reasoning_chain_mentions_moving_position(self):
        lines = mh.lines_from_trigrams(1, 5)
        result = mh.ti_yong(lines, 3)
        self.assertIn("第 3 爻", result["reasoning"])
        self.assertIn("有动爻者为用", result["reasoning"])
        self.assertIn("巽为用", result["reasoning"])
        self.assertIn("乾为体", result["reasoning"])

    def test_invalid_moving_position(self):
        lines = mh.lines_from_trigrams(1, 1)
        for moving in (0, 7, -1):
            with self.subTest(moving=moving):
                with self.assertRaises(ValueError):
                    mh.ti_yong(lines, moving)


class TestWuxing(unittest.TestCase):
    """五行生克与旺衰。"""

    def test_generate_cycle(self):
        for element in "金木水火土":
            current = element
            for _ in range(5):
                current = mh.WUXING_GENERATE[current]
            self.assertEqual(current, element)

    def test_overcome_cycle(self):
        for element in "金木水火土":
            current = element
            for _ in range(5):
                current = mh.WUXING_OVERCOME[current]
            self.assertEqual(current, element)

    def test_five_relations(self):
        relations = {mh.wuxing_relation(a, b) for a in "金木水火土" for b in "金木水火土"}
        self.assertEqual(relations,
                         {"用生体", "体克用", "体生用", "用克体", "体用比和"})

    def test_relation_direction(self):
        self.assertEqual(mh.wuxing_relation("水", "金"), "用生体")
        self.assertEqual(mh.wuxing_relation("金", "水"), "体生用")
        self.assertEqual(mh.wuxing_relation("木", "金"), "用克体")
        self.assertEqual(mh.wuxing_relation("金", "木"), "体克用")
        self.assertEqual(mh.wuxing_relation("木", "巽" if False else "木"), "体用比和")

    def test_wangshuai_complete_per_branch(self):
        for branch in mh.BRANCHES:
            states = sorted(mh.wangshuai_state(item, branch) for item in "金木水火土")
            self.assertEqual(states, sorted(["旺", "相", "休", "囚", "死"]))

    def test_wangshuai_known(self):
        self.assertEqual(mh.wangshuai_state("金", "酉"), "旺")
        self.assertEqual(mh.wangshuai_state("火", "午"), "旺")
        self.assertEqual(mh.wangshuai_state("水", "子"), "旺")
        self.assertEqual(mh.wangshuai_state("木", "寅"), "旺")
        self.assertEqual(mh.wangshuai_state("土", "辰"), "旺")

    def test_void_check(self):
        self.assertTrue(mh.is_void("坎", ["子", "丑"]))
        self.assertTrue(mh.is_void("艮", ["子", "丑"]))
        self.assertFalse(mh.is_void("乾", ["子", "丑"]))
        self.assertTrue(mh.is_void("巽", ["辰", "巳"]))
        self.assertFalse(mh.is_void("坎", ["辰", "巳"]))


class TestCasting(unittest.TestCase):
    """四法起卦。"""

    def test_cast_by_time(self):
        result = mh.cast_by_time(7, 9, 4, 9)
        self.assertEqual((result["upper"], result["lower"], result["moving"]), (4, 5, 5))
        self.assertEqual(len(result["detail"]), 3)

    def test_cast_by_numbers_three(self):
        result = mh.cast_by_numbers([17, 8, 5])
        self.assertEqual((result["upper"], result["lower"], result["moving"]), (1, 8, 5))

    def test_cast_by_numbers_two(self):
        result = mh.cast_by_numbers([17, 8])
        self.assertEqual((result["upper"], result["lower"], result["moving"]), (1, 8, 1))

    def test_cast_by_numbers_invalid(self):
        with self.assertRaises(ValueError):
            mh.cast_by_numbers([1])
        with self.assertRaises(ValueError):
            mh.cast_by_numbers([1, 2, 3, 4])
        with self.assertRaises(ValueError):
            mh.cast_by_numbers([0, 5])

    def test_cast_by_text(self):
        result = mh.cast_by_text("今日出行吉否", 9)
        self.assertEqual((result["upper"], result["lower"], result["moving"]), (6, 7, 3))
        self.assertIn("简化法", result["note"])

    def test_cast_by_text_empty(self):
        with self.assertRaises(ValueError):
            mh.cast_by_text("   ", 9)

    def test_cast_by_hex(self):
        result = mh.cast_by_hex(1, 5, 3)
        self.assertEqual((result["upper"], result["lower"], result["moving"]), (1, 5, 3))
        with self.assertRaises(ValueError):
            mh.cast_by_hex(9, 1, 3)

    def test_mod_helpers(self):
        self.assertEqual(mh.mod_eight(0), 8)
        self.assertEqual(mh.mod_eight(8), 8)
        self.assertEqual(mh.mod_eight(9), 1)
        self.assertEqual(mh.mod_six(0), 6)
        self.assertEqual(mh.mod_six(6), 6)
        self.assertEqual(mh.mod_six(7), 1)


class TestPaipan(unittest.TestCase):
    """排盘组装与 JSON 信封。"""

    def build(self):
        calendar = build_fixed_calendar()
        cast = mh.cast_by_hex(1, 5, 3)
        return mh.paipan(
            upper=cast["upper"], lower=cast["lower"], moving=cast["moving"],
            cast_detail=cast["detail"], method="given-hexagram",
            question="测试问题", calendar=calendar, timestamp="2026-10-13 15:00:00")

    def test_five_gua_present(self):
        result = self.build()
        for key in ("ben_gua", "hu_gua", "bian_gua", "cuo_gua", "zong_gua"):
            self.assertIn("name", result[key])

    def test_result_keys_complete(self):
        result = self.build()
        required = {"question", "timestamp", "method", "calendar", "cast",
                    "ben_gua", "moving_line", "hu_gua", "bian_gua", "cuo_gua",
                    "zong_gua", "ti_yong", "relation", "wangshuai", "xunkong",
                    "yingqi"}
        self.assertTrue(required <= set(result.keys()))

    def test_yingqi_numbers(self):
        result = self.build()
        self.assertEqual(result["yingqi"]["moving_line"], 3)
        self.assertEqual(result["yingqi"]["ti_num"], 1)
        self.assertEqual(result["yingqi"]["yong_num"], 5)
        self.assertEqual(result["yingqi"]["bian_yong_num"], 6)

    def test_envelope_fields(self):
        envelope = mh.build_envelope(self.build())
        self.assertEqual(envelope["engine"], "meihua")
        self.assertEqual(envelope["engine_version"], "2.0.0")
        self.assertEqual(envelope["schema_version"], "1.0")
        self.assertIn("disclaimer", envelope)
        self.assertIn("不构成医疗、法律、投资、婚姻等专业建议", envelope["disclaimer"])
        json.dumps(envelope, ensure_ascii=False)

    def test_render_text_contains_sections(self):
        text = mh.render_text(self.build())
        for section in ("【本卦】", "【互卦】", "【变卦】", "【错卦】", "【综卦】",
                        "【体用定位】", "【体用生克】", "【旺衰】", "【旬空】",
                        "【应期参考数】"):
            self.assertIn(section, text)

    def test_day_boundary_modes_differ(self):
        late = build_fixed_calendar(hour=23, day_boundary="late")
        midnight = build_fixed_calendar(hour=23, day_boundary="midnight")
        self.assertNotEqual(late["day_ganzhi"], midnight["day_ganzhi"])

    def test_manual_overrides(self):
        calendar = build_fixed_calendar(month_branch_override="酉", day_ganzhi_override="甲午")
        self.assertEqual(calendar["month_branch"], "酉")
        self.assertEqual(calendar["month_branch_source"], "manual")
        self.assertEqual(calendar["day_ganzhi"], "甲午")
        self.assertEqual(calendar["day_ganzhi_source"], "manual")

    def test_invalid_overrides(self):
        with self.assertRaises(ValueError):
            build_fixed_calendar(month_branch_override="甲")
        with self.assertRaises(ValueError):
            build_fixed_calendar(day_ganzhi_override="甲")
        with self.assertRaises(ValueError):
            build_fixed_calendar(day_boundary="noon")


class TestCli(unittest.TestCase):
    """命令行入口。"""

    def run_cli(self, argv):
        return subprocess.run(
            [sys.executable, str(CLI)] + argv,
            capture_output=True, text=True, env=ENV)

    def test_time_subcommand(self):
        proc = self.run_cli(["time", "--solar", "2026-10-13", "--hour", "15",
                             "--question", "测试"])
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("【体用定位】", proc.stdout)

    def test_time_lunar_subcommand(self):
        proc = self.run_cli(["time", "--lunar", "2026-8-7", "--hour", "15",
                             "--year-branch", "7"])
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("八月初七", proc.stdout)

    def test_num_subcommand(self):
        proc = self.run_cli(["num", "17", "8", "5"])
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("天地否", proc.stdout)

    def test_text_subcommand(self):
        proc = self.run_cli(["text", "今日出行吉否"])
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("口径说明", proc.stdout)

    def test_hex_subcommand(self):
        proc = self.run_cli(["hex", "--upper", "1", "--lower", "5", "--moving", "3"])
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("天风姤", proc.stdout)

    def test_json_envelope(self):
        proc = self.run_cli(["hex", "--upper", "1", "--lower", "5", "--moving", "3",
                             "--solar", "2026-10-13", "--hour", "15", "--json"])
        self.assertEqual(proc.returncode, 0, proc.stderr)
        envelope = json.loads(proc.stdout)
        self.assertEqual(envelope["engine"], "meihua")
        self.assertEqual(envelope["schema_version"], "1.0")
        self.assertEqual(envelope["method"], "given-hexagram")
        self.assertIn("result", envelope)
        self.assertIn("disclaimer", envelope)

    def test_invalid_argument_returns_one(self):
        proc = self.run_cli(["hex", "--upper", "9", "--lower", "1", "--moving", "3"])
        self.assertEqual(proc.returncode, 1)
        self.assertIn("参数错误", proc.stderr)

    def test_no_subcommand_prints_help(self):
        proc = self.run_cli([])
        self.assertEqual(proc.returncode, 1)
        self.assertIn("usage", proc.stdout.lower())

    def test_reproducible(self):
        argv = ["hex", "--upper", "1", "--lower", "5", "--moving", "3",
                "--solar", "2026-10-13", "--hour", "15", "--json"]
        first = json.loads(self.run_cli(argv).stdout)["result"]
        second = json.loads(self.run_cli(argv).stdout)["result"]
        self.assertEqual(first["ben_gua"]["name"], second["ben_gua"]["name"])
        self.assertEqual(first["ti_yong"], second["ti_yong"])


if __name__ == "__main__":
    unittest.main()