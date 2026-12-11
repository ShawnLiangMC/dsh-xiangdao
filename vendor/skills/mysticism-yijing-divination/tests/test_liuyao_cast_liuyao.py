# -*- coding: utf-8 -*-
"""liuyao-yijing 子技能单元测试。

运行：python3 -m unittest discover -s tests
"""

import datetime
import sys
import unittest
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL_DIR / "scripts"))

import liuyao_cast_liuyao as cl  # noqa: E402


class TestPalaceTable(unittest.TestCase):
    def test_64_hexagrams(self):
        total = sum(len(v) for v in cl.PALACE_TABLE.values())
        self.assertEqual(total, 64)

    def test_unique_combinations(self):
        combos = [(up, low) for rows in cl.PALACE_TABLE.values() for _, up, low, _ in rows]
        self.assertEqual(len(set(combos)), 64)

    def test_pure_hexagram_is_ben(self):
        info = cl.lookup_palace("乾", "乾")
        self.assertEqual(info["palace"], "乾")
        self.assertEqual(info["shi"], 6)

    def test_guihun_shi_position(self):
        info = cl.lookup_palace("离", "乾")  # 火天大有，归魂
        self.assertEqual(info["shi"], 3)


class TestNajia(unittest.TestCase):
    def test_qian(self):
        r = cl.setup(cl.lines_from_ben("111111"))
        self.assertEqual([y["ganzhi"] for y in r["yaos"]],
                         ["甲子", "甲寅", "甲辰", "壬午", "壬申", "壬戌"])

    def test_kun(self):
        r = cl.setup(cl.lines_from_ben("000000"))
        self.assertEqual([y["ganzhi"] for y in r["yaos"]],
                         ["乙未", "乙巳", "乙卯", "癸丑", "癸亥", "癸酉"])


class TestLiuqin(unittest.TestCase):
    def test_shis_always_brothers(self):
        for wx, ywx in [("金", "金"), ("木", "木"), ("水", "水")]:
            self.assertEqual(cl.liuqin(wx, ywx), "兄弟")

    def test_relations(self):
        self.assertEqual(cl.liuqin("金", "土"), "父母")   # 土生金
        self.assertEqual(cl.liuqin("金", "水"), "子孙")   # 金生水
        self.assertEqual(cl.liuqin("金", "木"), "妻财")   # 金克木
        self.assertEqual(cl.liuqin("金", "火"), "官鬼")   # 火克金


class TestGanshiAndXunkong(unittest.TestCase):
    def test_day_ganzhi_anchors(self):
        self.assertEqual(cl.day_ganzhi(datetime.date(1900, 1, 1)), "甲戌")
        self.assertEqual(cl.day_ganzhi(datetime.date(2000, 1, 1)), "戊午")
        self.assertEqual(cl.day_ganzhi(datetime.date(2026, 10, 13)), "庚申")

    def test_xunkong_six_xun(self):
        self.assertEqual(cl.xunkong("甲子"), "戌亥")
        self.assertEqual(cl.xunkong("甲戌"), "申酉")
        self.assertEqual(cl.xunkong("甲申"), "午未")
        self.assertEqual(cl.xunkong("甲午"), "辰巳")
        self.assertEqual(cl.xunkong("甲辰"), "寅卯")
        self.assertEqual(cl.xunkong("甲寅"), "子丑")

    def test_ganzhi_index(self):
        self.assertEqual(cl.ganzhi_index("甲子"), 0)
        self.assertEqual(cl.ganzhi_index("庚申"), 56)
        self.assertEqual(cl.ganzhi_index("癸亥"), 59)


class TestLiushen(unittest.TestCase):
    def test_qinglong_start(self):
        self.assertEqual(cl.gods("甲")[0], "青龙")

    def test_baihu_start(self):
        self.assertEqual(cl.gods("庚")[0], "白虎")

    def test_sequence_length(self):
        self.assertEqual(len(cl.gods("丙")), 6)


class TestBianGua(unittest.TestCase):
    def test_one_moving_line(self):
        r = cl.setup(cl.lines_from_ben("111111", "5"))
        self.assertEqual(r["bian_hexagram"], "火天大有")

    def test_no_moving_line(self):
        r = cl.setup(cl.lines_from_ben("111111"))
        self.assertIsNone(r["bian_hexagram"])

    def test_bian_liuqin_uses_ben_palace(self):
        r = cl.setup(cl.lines_from_ben("111111", "5"), day=datetime.date(2026, 10, 13))
        self.assertEqual(r["yaos"][4]["bian"]["liuqin"], "父母")

    def test_moving_positions(self):
        r = cl.setup(cl.lines_from_ben("101000", "2,5,6"))
        self.assertEqual(r["moving_positions"], [2, 5, 6])


class TestShiYing(unittest.TestCase):
    def test_shi_ying_offset_three(self):
        for ben in ["111111", "101000", "000111", "010101"]:
            r = cl.setup(cl.lines_from_ben(ben))
            shi, ying = r["shi"]["position"], r["ying"]["position"]
            self.assertEqual(abs(shi - ying), 3, f"{ben}: 世{shi} 应{ying}")


if __name__ == "__main__":
    unittest.main()