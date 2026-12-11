# -*- coding: utf-8 -*-
"""gua 子技能 pytest/unittest 测试。

运行：python3 -m pytest tests/ 或 python3 -m unittest discover -s tests
"""

import sys
import unittest
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL_DIR / "scripts"))

import gua_qi_gua as qg  # noqa: E402


class TestDataBase(unittest.TestCase):
    def test_hexagram_count(self):
        self.assertEqual(len(qg.HEXAGRAM_DATA), 64)

    def test_yao_count(self):
        self.assertEqual(sum(len(h["yaos"]) for h in qg.HEXAGRAM_DATA), 384)

    def test_binary_format(self):
        for h in qg.HEXAGRAM_DATA:
            self.assertRegex(h["binary"], r"^[01]{6}$")

    def test_yongjiu_yongliu(self):
        self.assertEqual(qg.HEXAGRAM_DATA[0]["yongjiu"]["text"], "见群龙无首吉")
        self.assertEqual(qg.HEXAGRAM_DATA[1]["yongliu"]["text"], "利永贞")


class TestMapping(unittest.TestCase):
    def test_64_combos_unique(self):
        keys = [(h["upper"], h["lower"]) for h in qg.HEXAGRAM_DATA]
        self.assertEqual(len(set(keys)), 64)

    def test_gua_from_yao_qian(self):
        gua = qg.get_gua_from_yao((1, 1, 1, 1, 1, 1))
        self.assertEqual(gua["name"], "乾")
        self.assertEqual(gua["judgment"], "元亨利贞")

    def test_gua_from_yao_kun(self):
        gua = qg.get_gua_from_yao((0, 0, 0, 0, 0, 0))
        self.assertEqual(gua["name"], "坤")


class TestHuGua(unittest.TestCase):
    def test_tai_hu_gua(self):
        tai = qg.LIUSHISI_GUA[("坤", "乾")]
        hu = qg.get_hu_gua(tuple(int(b) for b in tai["binary"]))
        self.assertEqual(hu["name"], "归妹")

    def test_qian_hu_gua(self):
        qian = qg.LIUSHISI_GUA[("乾", "乾")]
        hu = qg.get_hu_gua(tuple(int(b) for b in qian["binary"]))
        self.assertEqual(hu["name"], "乾")


class TestSelectTexts(unittest.TestCase):
    def setUp(self):
        self.kun = qg.LIUSHISI_GUA[("坤", "坤")]
        self.qian = qg.LIUSHISI_GUA[("乾", "乾")]

    def test_static_gua(self):
        texts = qg.select_texts(self.kun, [], self.qian)
        self.assertEqual(texts["rule"], 1)
        self.assertIn("元亨利牝马之贞", texts["basis"][0]["text"])

    def test_one_changing(self):
        texts = qg.select_texts(self.kun, [3], self.qian)
        self.assertEqual(texts["rule"], 2)
        self.assertEqual(texts["basis"][0]["label"], "六三")

    def test_two_changing(self):
        texts = qg.select_texts(self.kun, [2, 5], self.qian)
        self.assertEqual(texts["rule"], 3)
        self.assertEqual(len(texts["basis"]), 2)

    def test_three_changing(self):
        texts = qg.select_texts(self.kun, [1, 3, 5], self.qian)
        self.assertEqual(texts["rule"], 4)
        self.assertEqual(len(texts["basis"]), 2)  # 本卦卦辞 + 变卦卦辞

    def test_four_changing(self):
        texts = qg.select_texts(self.kun, [1, 2, 4, 6], self.qian)
        self.assertEqual(texts["rule"], 5)
        self.assertEqual(len(texts["basis"]), 2)  # 两个静爻

    def test_five_changing(self):
        texts = qg.select_texts(self.kun, [1, 2, 3, 4, 5], self.qian)
        self.assertEqual(texts["rule"], 6)
        self.assertEqual(len(texts["basis"]), 1)  # 变卦静爻

    def test_six_changing_qian(self):
        texts = qg.select_texts(self.qian, [1, 2, 3, 4, 5, 6], self.kun)
        self.assertEqual(texts["rule"], 7)
        self.assertEqual(texts["basis"][0]["text"], "见群龙无首吉")

    def test_six_changing_kun(self):
        texts = qg.select_texts(self.kun, [1, 2, 3, 4, 5, 6], self.qian)
        self.assertEqual(texts["basis"][0]["text"], "利永贞")


class TestCompatibility(unittest.TestCase):
    V1_KEYS = {
        "question", "time", "gua_info", "gua_name", "gua_full_name", "bian_gua_info",
        "bian_gua_name", "bian_gua_full_name", "yao_details", "binary_sequence", "bian_binary_sequence",
    }

    def test_v1_keys_preserved(self):
        result = qg.qi_gua("测试问题", seed=1)
        self.assertTrue(self.V1_KEYS <= set(result.keys()))

    def test_deterministic_with_seed(self):
        r1 = qg.qi_gua("同一问题", seed=99)
        r2 = qg.qi_gua("同一问题", seed=99)
        self.assertEqual(r1["binary_sequence"], r2["binary_sequence"])
        self.assertEqual(r1["gua_name"], r2["gua_name"])

    def test_bian_gua_consistency(self):
        result = qg.qi_gua("变卦一致性", seed=5)
        for i, yao in enumerate(result["yao_details"]):
            if yao["is_changing"]:
                self.assertNotEqual(result["binary_sequence"][i], result["bian_binary_sequence"][i])
            else:
                self.assertEqual(result["binary_sequence"][i], result["bian_binary_sequence"][i])


if __name__ == "__main__":
    unittest.main()
