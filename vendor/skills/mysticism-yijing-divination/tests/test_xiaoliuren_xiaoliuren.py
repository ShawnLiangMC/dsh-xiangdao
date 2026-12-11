# -*- coding: utf-8 -*-
"""xiaoliuren 子技能 unittest 测试。

运行：
  PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests
  PYTHONDONTWRITEBYTECODE=1 python3 tests/test_xiaoliuren.py

覆盖：三宫算法、六亲、五行、活六神、体用关系、CLI。
"""

import json
import subprocess
import sys
import unittest
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
SCRIPT_DIR = SKILL_DIR / "scripts"
sys.path.insert(0, str(SCRIPT_DIR))

import xiaoliuren_xiaoliuren as xl  # noqa: E402

RUN_ENV = {"PYTHONDONTWRITEBYTECODE": "1", "PATH": "/usr/bin:/bin"}
ENGINE = str(SCRIPT_DIR / "xiaoliuren_xiaoliuren.py")


def run_cli(*args):
    """执行引擎 CLI，返回 CompletedProcess。"""
    return subprocess.run(
        [sys.executable, ENGINE, *args],
        capture_output=True, text=True, env=RUN_ENV,
    )


class TestThreeGong(unittest.TestCase):
    """三宫推算算法（含 v1 七组验证用例）"""

    def test_v1_case_1(self):
        c = xl.cast_by_numbers(3, 5, 7)
        self.assertEqual((c["tiangong"], c["digong"], c["rengong"]),
                         ("速喜", "大安", "大安"))
        self.assertEqual(c["inputs"], [3, 5, 7])
        self.assertEqual(c["method"], "num")

    def test_v1_case_2_zero_as_ten(self):
        c = xl.cast_by_numbers(0, 0, 0)
        self.assertEqual(c["inputs"], [10, 10, 10])
        self.assertEqual((c["tiangong"], c["digong"], c["rengong"]),
                         ("赤口", "大安", "赤口"))

    def test_v1_case_3(self):
        c = xl.cast_by_numbers(1, 1, 1)
        self.assertEqual((c["tiangong"], c["digong"], c["rengong"]),
                         ("大安", "大安", "大安"))

    def test_v1_case_4(self):
        c = xl.cast_by_numbers(6, 6, 6)
        self.assertEqual((c["tiangong"], c["digong"], c["rengong"]),
                         ("空亡", "小吉", "赤口"))

    def test_v1_case_7_time_cast(self):
        c = xl.cast_by_time(1, 5, "卯")
        self.assertEqual((c["tiangong"], c["digong"], c["rengong"]),
                         ("大安", "小吉", "留连"))
        self.assertEqual(c["inputs"], [1, 5, 4])

    def test_preprocess(self):
        self.assertEqual(xl.preprocess(0), 10)
        self.assertEqual(xl.preprocess(7), 7)

    def test_gong_value_to_name_wraps_modulo(self):
        self.assertEqual(xl.gong_value_to_name(6), "空亡")
        self.assertEqual(xl.gong_value_to_name(7), "大安")

    def test_gong_direct_no_calculation(self):
        c = xl.cast_by_gong("大安", "留连", "速喜")
        self.assertEqual((c["tiangong"], c["digong"], c["rengong"]),
                         ("大安", "留连", "速喜"))
        self.assertEqual(c["method"], "gong")
        self.assertEqual(c["values"], {"天宫": None, "地宫": None, "人宫": None})

    def test_gong_direct_rejects_unknown(self):
        with self.assertRaises(ValueError):
            xl.cast_by_gong("大安", "未知宫", "速喜")

    def test_three_gong_values_in_range(self):
        for n1 in range(0, 13):
            for n2 in (1, 6, 11):
                for n3 in (2, 7, 12):
                    tian, di, ren = xl.three_gong(n1, n2, n3)
                    for value in (tian, di, ren):
                        self.assertIn(value, range(6))


class TestWuxingTable(unittest.TestCase):
    """五行表与道传校正"""

    def test_correction_liulian_is_earth(self):
        self.assertEqual(xl.GONG_WUXING["留连"], "土")

    def test_correction_xiaojui_is_water(self):
        self.assertEqual(xl.GONG_WUXING["小吉"], "水")

    def test_six_gong_wuxing_complete(self):
        self.assertEqual(set(xl.GONG_WUXING), set(xl.LIUGONG_ORDER))
        for gong, wuxing in xl.GONG_WUXING.items():
            self.assertIn(wuxing, {"金", "木", "水", "火", "土"}, gong)

    def test_hour_wuxing_anchors(self):
        self.assertEqual(xl.ZHI_WUXING["子"], "水")
        self.assertEqual(xl.ZHI_WUXING["午"], "火")
        self.assertEqual(xl.ZHI_WUXING["卯"], "木")
        self.assertEqual(xl.ZHI_WUXING["辰"], "土")

    def test_hour_wuxing_covers_twelve(self):
        self.assertEqual(set(xl.ZHI_WUXING), set(xl.ZHI_ORDER))
        self.assertEqual(len(xl.ZHI_ORDER), 12)

    def test_sheng_ke_cycles(self):
        self.assertEqual(xl.SHENG["木"], "火")
        self.assertEqual(xl.SHENG["火"], "土")
        self.assertEqual(xl.SHENG["土"], "金")
        self.assertEqual(xl.SHENG["金"], "水")
        self.assertEqual(xl.SHENG["水"], "木")
        self.assertEqual(xl.KE["木"], "土")
        self.assertEqual(xl.KE["金"], "木")


class TestLiuqin(unittest.TestCase):
    """六亲推导（以人宫五行为我）"""

    def test_wood_as_self(self):
        self.assertEqual(xl.liuqin("木", "木"), "兄弟")
        self.assertEqual(xl.liuqin("木", "水"), "父母")
        self.assertEqual(xl.liuqin("木", "火"), "子孙")
        self.assertEqual(xl.liuqin("木", "土"), "妻财")
        self.assertEqual(xl.liuqin("木", "金"), "官鬼")

    def test_earth_as_self_matches_v1_case_7(self):
        self.assertEqual(xl.liuqin("土", "木"), "官鬼")
        self.assertEqual(xl.liuqin("土", "水"), "妻财")

    def test_earth_as_self_full(self):
        self.assertEqual(xl.liuqin("土", "土"), "兄弟")
        self.assertEqual(xl.liuqin("土", "火"), "父母")
        self.assertEqual(xl.liuqin("土", "金"), "子孙")

    def test_all_five_relations_per_wuxing(self):
        for wo in ("金", "木", "水", "火", "土"):
            got = {xl.liuqin(wo, other) for other in ("金", "木", "水", "火", "土")}
            self.assertEqual(got, {"兄弟", "父母", "子孙", "妻财", "官鬼"}, wo)


class TestLiveGods(unittest.TestCase):
    """活六神（按时辰起宫）"""

    def test_v1_case_5_noon(self):
        self.assertEqual(
            xl.live_gods("午"),
            {"大安": "青龙", "留连": "朱雀", "速喜": "勾陈",
             "赤口": "白虎", "小吉": "玄武", "空亡": "腾蛇"},
        )

    def test_v1_case_6_mao(self):
        self.assertEqual(
            xl.live_gods("卯"),
            {"大安": "白虎", "留连": "玄武", "速喜": "腾蛇",
             "赤口": "青龙", "小吉": "朱雀", "空亡": "勾陈"},
        )

    def test_order_constant(self):
        self.assertEqual(
            xl.LIVE_GOD_ORDER,
            ["青龙", "朱雀", "勾陈", "白虎", "玄武", "腾蛇"],
        )

    def test_start_covers_twelve_hours(self):
        self.assertEqual(set(xl.LIVE_GOD_START), set(xl.ZHI_ORDER))

    def test_start_pairs_follow_verse(self):
        self.assertEqual(xl.LIVE_GOD_START["子"], "大安")
        self.assertEqual(xl.LIVE_GOD_START["丑"], "留连")
        self.assertEqual(xl.LIVE_GOD_START["寅"], "速喜")
        self.assertEqual(xl.LIVE_GOD_START["卯"], "赤口")
        self.assertEqual(xl.LIVE_GOD_START["辰"], "小吉")
        self.assertEqual(xl.LIVE_GOD_START["巳"], "空亡")

    def test_every_hour_is_permutation(self):
        for zhi in xl.ZHI_ORDER:
            self.assertEqual(
                sorted(xl.live_gods(zhi).values()),
                sorted(xl.LIVE_GOD_ORDER),
                zhi,
            )

    def test_result_keys_are_six_gongs(self):
        for zhi in xl.ZHI_ORDER:
            self.assertEqual(set(xl.live_gods(zhi)), set(xl.LIUGONG_ORDER), zhi)


class TestPaipan(unittest.TestCase):
    """完整排盘与体用关系"""

    def setUp(self):
        self.cast = xl.cast_by_numbers(3, 5, 7)
        self.result = xl.paipan(self.cast, hour_zhi="午")

    def test_three_palaces_in_order(self):
        self.assertEqual([p["role"] for p in self.result["palaces"]],
                         ["天宫", "地宫", "人宫"])
        self.assertEqual([p["gong"] for p in self.result["palaces"]],
                         ["速喜", "大安", "大安"])

    def test_ren_palace_is_self(self):
        ren = self.result["palaces"][2]
        self.assertEqual(ren["shishen"], "我")
        self.assertEqual(ren["wuxing"], self.result["wo_wuxing"])

    def test_dead_god_per_gong(self):
        for p in self.result["palaces"]:
            self.assertEqual(p["dead_god"], xl.DEAD_GOD[p["gong"]])

    def test_live_god_matches_function(self):
        live = xl.live_gods("午")
        for p in self.result["palaces"]:
            self.assertEqual(p["live_god"], live[p["gong"]])

    def test_hour_fields(self):
        self.assertEqual(self.result["hour_zhi"], "午")
        self.assertEqual(self.result["hour_range"], "11:00-13:00")
        self.assertEqual(self.result["hour_wuxing"], "火")
        self.assertEqual(self.result["live_god_start"], "大安")

    def test_ti_yong_five_forms(self):
        for zhi in xl.ZHI_ORDER:
            r = xl.paipan(self.cast, hour_zhi=zhi)
            self.assertIn(
                r["ti_yong"],
                ("比和", "用生体", "体生用", "体克用", "用克体"),
                zhi,
            )

    def test_ti_yong_bihe_when_same_wuxing(self):
        # 人宫大安属木，取寅时（木）应得比和
        r = xl.paipan(self.cast, hour_zhi="寅")
        self.assertEqual(r["ti_yong"], "比和")

    def test_deterministic_same_input(self):
        again = xl.paipan(xl.cast_by_numbers(3, 5, 7), hour_zhi="午")
        self.assertEqual(self.result, again)

    def test_correction_note_present(self):
        self.assertIn("留连属土", self.result["correction_note"])
        self.assertIn("小吉属水", self.result["correction_note"])

    def test_render_text_contains_rows(self):
        text = xl.render_text(self.result)
        for token in ("【排盘结果】", "宫位", "五行", "六亲", "死神", "活神",
                      "体用关系", "速喜", "大安"):
            self.assertIn(token, text)

    def test_envelope_fields(self):
        env = xl.build_envelope(self.result, "找钥匙")
        self.assertEqual(env["engine"], "xiaoliuren")
        self.assertEqual(env["engine_version"], "2.0.0")
        self.assertEqual(env["schema_version"], "1.0")
        self.assertEqual(env["question"], "找钥匙")
        self.assertEqual(env["method"], "num")
        self.assertIn("timestamp", env)
        self.assertIn("disclaimer", env)
        self.assertIs(env["result"], self.result)


class TestCurrentHourZhi(unittest.TestCase):
    """时辰推导"""

    def test_returns_valid_zhi(self):
        self.assertIn(xl.current_hour_zhi(), xl.ZHI_ORDER)

    def test_hour_range_covers_all(self):
        for zhi in xl.ZHI_ORDER:
            self.assertRegex(xl.HOUR_RANGE[zhi], r"^\d{2}:\d{2}-\d{2}:\d{2}$")


class TestCli(unittest.TestCase):
    """命令行冒烟"""

    def test_num_text_output(self):
        proc = run_cli("num", "3", "5", "7", "--live-hour", "午")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("排盘结果", proc.stdout)

    def test_time_text_output(self):
        proc = run_cli("time", "--lunar-month", "1", "--lunar-day", "5",
                       "--hour-zhi", "卯")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("排盘结果", proc.stdout)

    def test_gong_text_output(self):
        proc = run_cli("gong", "--tiangong", "大安", "--digong", "留连",
                       "--rengong", "速喜")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("排盘结果", proc.stdout)

    def test_json_envelope(self):
        proc = run_cli("num", "3", "5", "7", "--live-hour", "子", "--json",
                       "--question", "找钥匙")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        env = json.loads(proc.stdout)
        self.assertEqual(env["engine"], "xiaoliuren")
        self.assertEqual(env["question"], "找钥匙")
        result = env["result"]
        self.assertEqual(result["hour_zhi"], "子")
        self.assertEqual(len(result["palaces"]), 3)
        self.assertIn("ti_yong", result)
        self.assertIn("live_gods", result)

    def test_invalid_hour_zhi_rejected(self):
        proc = run_cli("time", "--lunar-month", "1", "--lunar-day", "5",
                       "--hour-zhi", "无")
        self.assertNotEqual(proc.returncode, 0)

    def test_invalid_gong_name_rejected(self):
        proc = run_cli("gong", "--tiangong", "无效", "--digong", "留连",
                       "--rengong", "速喜")
        self.assertNotEqual(proc.returncode, 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
