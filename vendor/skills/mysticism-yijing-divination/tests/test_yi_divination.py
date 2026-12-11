# -*- coding: utf-8 -*-
"""yi 子技能 unittest 测试。

运行：
  PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests
  PYTHONDONTWRITEBYTECODE=1 python3 tests/test_divination.py

覆盖：数据垫层、卦序映射、三种起卦的 JSON 结构、变爻取辞、CLI 兼容性。
"""

import json
import subprocess
import sys
import unittest
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
SCRIPT_DIR = SKILL_DIR / "scripts"
sys.path.insert(0, str(SCRIPT_DIR))

import yi_divination as dv  # noqa: E402
import yi_hexagram_data as hd  # noqa: E402

RUN_ENV = {"PYTHONDONTWRITEBYTECODE": "1", "PATH": "/usr/bin:/bin"}
ENGINE = str(SCRIPT_DIR / "yi_divination.py")

# 64 卦数据底座候选路径（相对 __file__ 解析，不含绝对路径）
# 与引擎 hexagram_data.py 的取数优先级一致：优先本技能 references/ 下的副本，
# 回退专家包内兄弟技能 gua 的主数据底座。两者皆不存在时相关用例跳过。
DATA_BASE_CANDIDATES = (
    SKILL_DIR / "references" / "hexagrams-full.json",
    SKILL_DIR.parent / "gua" / "references" / "hexagrams-full.json",
)

# v1 实测键集合（兼容性基线）
V1_TOP_KEYS = {
    "coin": {"method", "method_zh", "lines", "changing_yao", "hexagram",
             "changed_hexagram", "interpretation"},
    "number": {"method", "method_zh", "numbers", "changing_yao", "hexagram",
               "interpretation"},
    "time": {"method", "method_zh", "time", "changing_yao", "hexagram",
             "interpretation"},
}
V1_HEXAGRAM_KEYS = {"number", "name", "short_name", "upper", "lower"}
V1_TRIGRAM_KEYS = {"number", "name", "symbol"}
V1_LINE_KEYS = {"yao", "value", "symbol", "changing"}


def run_cli(*args):
    """执行 divination.py CLI。"""
    return subprocess.run(
        [sys.executable, ENGINE, *args],
        capture_output=True, text=True, env=RUN_ENV,
    )


def resolve_gua_base():
    """返回第一个存在的 64 卦数据底座路径，全部候选缺失时返回 None。"""
    for candidate in DATA_BASE_CANDIDATES:
        if candidate.is_file():
            return candidate
    return None


def load_gua_base():
    """读取 64 卦数据底座，返回 seq 映射；不可用时返回空映射。"""
    data_base = resolve_gua_base()
    if data_base is None:
        return {}
    with open(data_base, "r", encoding="utf-8") as handle:
        return {int(item["seq"]): item for item in json.load(handle)["hexagrams"]}


class TestDataShim(unittest.TestCase):
    """数据兼容垫层"""

    def test_data_base_loaded(self):
        self.assertTrue(hd.DATA_SOURCE_AVAILABLE)
        self.assertEqual(len(hd.HEXAGRAMS), 64)

    def test_keys_are_1_to_64(self):
        self.assertEqual(set(hd.HEXAGRAMS), set(range(1, 65)))

    def test_every_hexagram_has_name_fields(self):
        for seq, item in hd.HEXAGRAMS.items():
            self.assertTrue(item["name"], seq)
            self.assertTrue(item["full_name"], seq)
            self.assertTrue(item["upper"], seq)
            self.assertTrue(item["lower"], seq)

    def test_every_hexagram_has_six_yao(self):
        for seq, item in hd.HEXAGRAMS.items():
            self.assertEqual(len(item["yaoci"]), 6, seq)

    def test_qian_text(self):
        item = hd.HEXAGRAMS[1]
        self.assertEqual(item["name"], "乾")
        self.assertEqual(item["full_name"], "乾为天")
        self.assertEqual(item["guaci"], "元亨利贞")
        self.assertIn("自强不息", item["xiang"])
        self.assertIn("用九", item["yong"])
        self.assertIn("群龙无首", item["yong"])

    def test_kun_text(self):
        item = hd.HEXAGRAMS[2]
        self.assertEqual(item["name"], "坤")
        self.assertIn("牝马", item["guaci"])
        self.assertIn("用六", item["yong"])

    def test_yao_text_prefix_format(self):
        self.assertTrue(hd.HEXAGRAMS[1]["yaoci"][0].startswith("初九："))
        self.assertTrue(hd.HEXAGRAMS[1]["yaoci"][5].startswith("上九："))

    def test_yao_text_body_not_altered(self):
        self.assertIn("潜龙勿用", hd.HEXAGRAMS[1]["yaoci"][0])
        self.assertIn("履霜坚冰至", hd.HEXAGRAMS[2]["yaoci"][0])

    def test_missing_fields_absent(self):
        # v1 的 meaning 为现代义释，主底座不提供，垫层不得写入
        self.assertTrue(all("meaning" not in item for item in hd.HEXAGRAMS.values()))

    def test_bagua_complete(self):
        self.assertEqual(set(hd.BAGUA),
                         {"乾", "坤", "震", "巽", "坎", "离", "艮", "兑"})
        for name, value in hd.BAGUA.items():
            self.assertEqual(len(value["lines"]), 3, name)
            self.assertIn(value["wuxing"], {"金", "木", "水", "火", "土"}, name)

    def test_bagua_symbols(self):
        self.assertEqual(hd.BAGUA["乾"]["symbol"], "☰")
        self.assertEqual(hd.BAGUA["坤"]["symbol"], "☷")


class TestHexagramMap(unittest.TestCase):
    """卦序映射"""

    def test_map_covers_64(self):
        self.assertEqual(len(dv.HEXAGRAM_MAP), 64)
        self.assertEqual(sorted(n for n, _ in dv.HEXAGRAM_MAP.values()),
                         list(range(1, 65)))

    def test_map_unique_trigram_pairs(self):
        pairs = list(dv.HEXAGRAM_MAP.keys())
        self.assertEqual(len(set(pairs)), 64)

    def test_map_names_match_gua_base(self):
        base = load_gua_base()
        if not base:
            self.skipTest("64 卦数据底座不可达（独立安装形态）")
        diff = []
        for (upper, lower), (number, full_name) in dv.HEXAGRAM_MAP.items():
            item = base.get(number)
            if item is None or item["full_name"] != full_name:
                diff.append(full_name)
        self.assertEqual(diff, [])

    def test_trigram_table(self):
        self.assertEqual(set(dv.TRIGRAMS), set(range(1, 9)))
        self.assertEqual(dv.TRIGRAMS[1]["name"], "乾")
        self.assertEqual(dv.TRIGRAMS[8]["name"], "坤")
        self.assertEqual(dv.BITS_TO_TRIGRAM[(1, 1, 1)], 1)
        self.assertEqual(dv.BITS_TO_TRIGRAM[(0, 0, 0)], 8)


class TestBuildHexagram(unittest.TestCase):
    """build_hexagram 结构与 v1 一致"""

    def test_qian(self):
        gua = dv.build_hexagram(1, 1)
        self.assertEqual(set(gua.keys()), V1_HEXAGRAM_KEYS)
        self.assertEqual(gua["number"], 1)
        self.assertEqual(gua["name"], "乾为天")
        self.assertEqual(gua["short_name"], "乾")
        self.assertEqual(gua["upper"]["name"], "乾")
        self.assertEqual(gua["lower"]["name"], "乾")

    def test_trigram_sub_keys(self):
        gua = dv.build_hexagram(8, 1)
        self.assertEqual(set(gua["upper"].keys()), V1_TRIGRAM_KEYS)
        self.assertEqual(set(gua["lower"].keys()), V1_TRIGRAM_KEYS)

    def test_kun_wei_di(self):
        gua = dv.build_hexagram(8, 8)
        self.assertEqual(gua["number"], 2)
        self.assertEqual(gua["name"], "坤为地")


class TestInterpret(unittest.TestCase):
    """interpret_hexagram 取辞纪律"""

    def test_summary_always_present(self):
        for seq in (1, 2, 3, 30, 64):
            self.assertTrue(dv.interpret_hexagram(seq)["summary"], seq)

    def test_guaci_xiang_present(self):
        result = dv.interpret_hexagram(1)
        self.assertEqual(result["guaci"], "元亨利贞")
        self.assertIn("自强不息", result["xiang"])

    def test_changing_yao_absent_without_changing(self):
        self.assertNotIn("changing_yao_text", dv.interpret_hexagram(1))

    def test_changing_yao_absent_when_out_of_range(self):
        for bad in ([0], [7], [-1], [9]):
            self.assertNotIn("changing_yao_text", dv.interpret_hexagram(1, bad))

    def test_changing_yao_text_matches_position(self):
        result = dv.interpret_hexagram(1, [1])
        entry = result["changing_yao_text"][0]
        self.assertEqual(entry["yao"], 1)
        self.assertIn("潜龙勿用", entry["text"])

    def test_multiple_changing_yao(self):
        result = dv.interpret_hexagram(1, [1, 5])
        self.assertEqual([e["yao"] for e in result["changing_yao_text"]], [1, 5])

    def test_unknown_hexagram_falls_back(self):
        result = dv.interpret_hexagram(999)
        self.assertTrue(result["summary"])


class TestNumberDivination(unittest.TestCase):
    """数字起卦（确定性）"""

    def test_keys_match_v1(self):
        result = dv.number_divination(3, 7)
        self.assertEqual(set(result.keys()), V1_TOP_KEYS["number"])

    def test_deterministic(self):
        self.assertEqual(dv.number_divination(3, 7), dv.number_divination(3, 7))

    def test_algorithm(self):
        result = dv.number_divination(3, 7)
        self.assertEqual(result["hexagram"]["upper"]["number"], 3)
        self.assertEqual(result["hexagram"]["lower"]["number"], 7)
        self.assertEqual(result["changing_yao"], [4])

    def test_zero_maps_to_eight(self):
        result = dv.number_divination(0, 0)
        self.assertEqual(result["hexagram"]["upper"]["number"], 8)
        self.assertEqual(result["hexagram"]["lower"]["number"], 8)
        self.assertEqual(result["changing_yao"], [6])

    def test_hexagram_name(self):
        self.assertEqual(dv.number_divination(3, 7)["hexagram"]["name"], "火山旅")


class TestTimeDivination(unittest.TestCase):
    """时间起卦（可注入 now，便于测试）"""

    def test_keys_match_v1(self):
        from datetime import datetime
        result = dv.time_divination(datetime(2026, 10, 13, 10, 30))
        self.assertEqual(set(result.keys()), V1_TOP_KEYS["time"])

    def test_time_string_present(self):
        from datetime import datetime
        result = dv.time_divination(datetime(2026, 10, 13, 10, 30))
        self.assertEqual(result["time"], "2026-10-13 10:30:00")

    def test_algorithm(self):
        from datetime import datetime
        result = dv.time_divination(datetime(2026, 10, 13, 10, 30))
        self.assertEqual(result["hexagram"]["upper"]["number"],
                         (2026 + 10 + 13) % 8 or 8)
        self.assertEqual(result["hexagram"]["lower"]["number"],
                         (2026 + 10 + 13 + 10) % 8 or 8)
        self.assertEqual(result["changing_yao"],
                         [(2026 + 10 + 13 + 10 + 30) % 6 or 6])


class TestCoinDivination(unittest.TestCase):
    """铜钱起卦（模拟随机）"""

    def test_keys_match_v1(self):
        result = dv.coin_divination()
        self.assertEqual(set(result.keys()), V1_TOP_KEYS["coin"])

    def test_line_keys_match_v1(self):
        for item in dv.coin_divination()["lines"]:
            self.assertEqual(set(item.keys()), V1_LINE_KEYS)

    def test_six_lines_positioned(self):
        result = dv.coin_divination()
        self.assertEqual([x["yao"] for x in result["lines"]], [1, 2, 3, 4, 5, 6])

    def test_values_in_range(self):
        for item in dv.coin_divination()["lines"]:
            self.assertIn(item["value"], (6, 7, 8, 9))

    def test_changing_consistency(self):
        for _ in range(20):
            result = dv.coin_divination()
            changing = [x["yao"] for x in result["lines"] if x["changing"]]
            self.assertEqual(result["changing_yao"], changing)
            for item in result["lines"]:
                self.assertEqual(item["changing"], item["value"] in (6, 9))

    def test_changed_hexagram_present_only_when_changing(self):
        for _ in range(20):
            result = dv.coin_divination()
            if result["changing_yao"]:
                self.assertIsNotNone(result["changed_hexagram"])
                self.assertEqual(set(result["changed_hexagram"].keys()),
                                 V1_HEXAGRAM_KEYS)
            else:
                self.assertIsNone(result["changed_hexagram"])

    def test_line_helpers(self):
        self.assertEqual(dv.line_to_yin_yang(7), 1)
        self.assertEqual(dv.line_to_yin_yang(9), 1)
        self.assertEqual(dv.line_to_yin_yang(6), 0)
        self.assertEqual(dv.line_to_yin_yang(8), 0)
        self.assertEqual(dv.changed_line(6), 7)
        self.assertEqual(dv.changed_line(9), 8)
        self.assertEqual(dv.changed_line(7), 7)
        self.assertEqual(dv.changed_line(8), 8)

    def test_analyze_lines(self):
        upper, lower = dv.analyze_lines([7, 7, 7, 7, 7, 7])
        self.assertEqual((upper, lower), (1, 1))


class TestCliCompatibility(unittest.TestCase):
    """CLI 与 v1 行为一致"""

    def test_coin_stdout_json(self):
        proc = run_cli("coin")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(set(json.loads(proc.stdout).keys()), V1_TOP_KEYS["coin"])

    def test_number_stdout_json(self):
        proc = run_cli("number", "3", "7")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        payload = json.loads(proc.stdout)
        self.assertEqual(set(payload.keys()), V1_TOP_KEYS["number"])
        self.assertEqual(payload["hexagram"]["name"], "火山旅")

    def test_time_stdout_json(self):
        proc = run_cli("time")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        payload = json.loads(proc.stdout)
        self.assertEqual(set(payload.keys()), V1_TOP_KEYS["time"])
        self.assertTrue(payload["time"])

    def test_no_args_prints_usage_and_exits_1(self):
        proc = run_cli()
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(proc.stdout, "")
        for line in ("Usage:",
                     "  python divination.py coin",
                     "  python divination.py number <num1> <num2>",
                     "  python divination.py time"):
            self.assertIn(line, proc.stderr)

    def test_number_missing_arg_exits_1(self):
        proc = run_cli("number", "3")
        self.assertEqual(proc.returncode, 1)
        self.assertIn("Usage:", proc.stderr)

    def test_number_non_integer_exits_1(self):
        proc = run_cli("number", "a", "b")
        self.assertEqual(proc.returncode, 1)
        self.assertIn("数字起卦参数必须是整数", proc.stderr)

    def test_unknown_command_exits_1(self):
        proc = run_cli("unknown")
        self.assertEqual(proc.returncode, 1)
        self.assertIn("Usage:", proc.stderr)

    def test_output_is_indent2_ascii_false(self):
        proc = run_cli("number", "3", "7")
        self.assertIn("\n  \"method\"", proc.stdout)
        self.assertNotIn("\\u", proc.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=2)
