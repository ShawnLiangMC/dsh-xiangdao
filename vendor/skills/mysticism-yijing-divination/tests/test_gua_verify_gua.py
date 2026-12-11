# -*- coding: utf-8 -*-
"""verify_gua 反推动爻核验的 unittest 用例。

运行：python3 -m pytest tests/ 或 python3 -m unittest discover -s tests
"""

import itertools
import sys
import unittest
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL_DIR / "scripts"))

import gua_qi_gua as qg  # noqa: E402
import gua_verify_gua as vg  # noqa: E402


class TestParseYaoString(unittest.TestCase):
    def test_binary_string(self):
        self.assertEqual(vg.parse_yao_string("101000"), (1, 0, 1, 0, 0, 0))

    def test_gua_name(self):
        self.assertEqual(vg.parse_yao_string("泰"), (1, 1, 1, 0, 0, 0))

    def test_full_name(self):
        self.assertEqual(vg.parse_yao_string("地天泰"), (1, 1, 1, 0, 0, 0))

    def test_upper_lower_forms(self):
        self.assertEqual(vg.parse_yao_string("坤上乾下"), (1, 1, 1, 0, 0, 0))
        self.assertEqual(vg.parse_yao_string("坤上乾"), (1, 1, 1, 0, 0, 0))

    def test_index_lookup(self):
        tai = qg.LIUSHISI_GUA[("坤", "乾")]
        self.assertEqual(vg.parse_yao_string(tai["index"]), (1, 1, 1, 0, 0, 0))

    def test_invalid_input_raises(self):
        with self.assertRaises(ValueError):
            vg.parse_yao_string("ABCDEF")


class TestHuAndFlip(unittest.TestCase):
    def test_hu_gua_matches_engine(self):
        base = vg.parse_yao_string("坤上乾下")
        self.assertEqual(vg.get_hu_yao(base), tuple(int(b) for b in qg.get_hu_gua(base)["binary"]))

    def test_flip_toggles_only_given_positions(self):
        flipped = vg.flip_yao((1, 1, 1, 0, 0, 0), [2, 5])
        self.assertEqual(flipped, (1, 0, 1, 0, 1, 0))

    def test_flip_empty_is_identity(self):
        base = (1, 0, 1, 0, 1, 0)
        self.assertEqual(vg.flip_yao(base, []), base)


class TestVerify(unittest.TestCase):
    """核验主流程：唯一解、多解、矛盾、确认四种情形。"""

    def test_unique_moving_positions(self):
        report = vg.verify("111000", bian_yao="101010")
        self.assertTrue(report["consistent"])
        self.assertTrue(report["unique"])
        self.assertEqual(report["moving_candidates"], [[2, 5]])

    def test_confirmed_claim(self):
        report = vg.verify("111000", bian_yao="101010", moving=[5, 2])
        self.assertTrue(report["moving_confirmed"])
        self.assertEqual(report["moving_claimed"], [2, 5])

    def test_wrong_claim_detected(self):
        report = vg.verify("111000", bian_yao="101010", moving=[1, 3])
        self.assertFalse(report["moving_confirmed"])
        self.assertEqual(report["moving_candidates"], [[2, 5]])

    def test_hu_conflict_sets_inconsistent(self):
        report = vg.verify("111000", hu_yao="000111", bian_yao="101010")
        self.assertFalse(report["hu"]["match"])
        self.assertFalse(report["consistent"])

    def test_hu_match_keeps_consistent(self):
        report = vg.verify("111000", hu_yao="110100", bian_yao="101010")
        self.assertTrue(report["hu"]["match"])
        self.assertTrue(report["consistent"])

    def test_static_gua(self):
        report = vg.verify("111000", bian_yao="111000")
        self.assertEqual(report["moving_candidates"], [[]])
        self.assertTrue(report["unique"])
        self.assertIn("静卦", report["verdict"])

    def test_all_six_changing(self):
        report = vg.verify("111111", bian_yao="000000", moving=[1, 2, 3, 4, 5, 6])
        self.assertEqual(report["moving_candidates"], [[1, 2, 3, 4, 5, 6]])
        self.assertTrue(report["moving_confirmed"])

    def test_without_bian_all_combos(self):
        report = vg.verify("111000")
        self.assertEqual(len(report["moving_candidates"]), 64)
        self.assertFalse(report["unique"])

    def test_odd_length_raises(self):
        with self.assertRaises(ValueError):
            vg.verify("11100")

    def test_out_of_range_position_raises(self):
        with self.assertRaises(ValueError):
            vg.verify("111000", bian_yao="101010", moving=[7])

    def test_report_has_required_keys(self):
        report = vg.verify("111000", bian_yao="101010")
        for key in ("engine", "base", "hu", "bian", "moving_candidates",
                    "consistent", "verdict", "notes", "disclaimer"):
            self.assertIn(key, report)

    def test_exhaustive_roundtrip(self):
        """对本卦全 64 种动爻组合，核验都能反推回包含原组合的候选集。"""
        base = (1, 0, 1, 1, 0, 0)
        for size in range(7):
            for combo in itertools.combinations(range(1, 7), size):
                positions = list(combo)
                derived = vg.flip_yao(base, positions)
                report = vg.verify(base, bian_yao=derived)
                self.assertIn(positions, report["moving_candidates"])


class TestNormalizeMoving(unittest.TestCase):
    """moving 入参规整：三种形式等价，非法值抛 ValueError。"""

    def test_none_returns_none(self):
        self.assertIsNone(vg.normalize_moving(None))

    def test_scalar_int(self):
        self.assertEqual(vg.normalize_moving(3), [3])

    def test_string_single(self):
        self.assertEqual(vg.normalize_moving("2"), [2])

    def test_string_comma_separated(self):
        self.assertEqual(vg.normalize_moving("2,5,6"), [2, 5, 6])

    def test_string_chinese_comma_and_spaces(self):
        self.assertEqual(vg.normalize_moving("2，5"), [2, 5])
        self.assertEqual(vg.normalize_moving(" 2 , 5 "), [2, 5])

    def test_sequence_list_and_tuple(self):
        self.assertEqual(vg.normalize_moving([2, 5]), [2, 5])
        self.assertEqual(vg.normalize_moving((2, 5)), [2, 5])

    def test_deduped_and_sorted(self):
        self.assertEqual(vg.normalize_moving([5, 2, 5, 2]), [2, 5])
        self.assertEqual(vg.normalize_moving("5,2,5,2"), [2, 5])

    def test_empty_forms_return_none(self):
        self.assertIsNone(vg.normalize_moving(""))
        self.assertIsNone(vg.normalize_moving([]))
        self.assertIsNone(vg.normalize_moving(","))

    def test_zero_raises(self):
        with self.assertRaises(ValueError):
            vg.normalize_moving(0)

    def test_seven_raises(self):
        with self.assertRaises(ValueError):
            vg.normalize_moving(7)

    def test_negative_raises(self):
        with self.assertRaises(ValueError):
            vg.normalize_moving(-1)

    def test_non_numeric_string_raises(self):
        with self.assertRaises(ValueError):
            vg.normalize_moving("abc")

    def test_mixed_non_numeric_item_raises(self):
        with self.assertRaises(ValueError):
            vg.normalize_moving([1, "x"])

    def test_bool_raises(self):
        with self.assertRaises(ValueError):
            vg.normalize_moving(True)

    def test_float_raises(self):
        with self.assertRaises(ValueError):
            vg.normalize_moving(2.5)

    def test_error_message_is_readable_chinese(self):
        with self.assertRaises(ValueError) as ctx:
            vg.normalize_moving(7)
        self.assertIn("动爻位", str(ctx.exception))


class TestMovingFormsEquivalence(unittest.TestCase):
    """verify() 对三种 moving 形式必须给出完全一致的结论。"""

    FORMS = (2, "2", [2], (2,))

    def test_all_forms_same_claim(self):
        claims = [vg.verify("111000", bian_yao="101010", moving=m)["moving_claimed"] for m in self.FORMS]
        for claim in claims:
            self.assertEqual(claim, [2])

    def test_all_forms_same_verdict(self):
        verdicts = {vg.verify("111000", bian_yao="101010", moving=m)["verdict"] for m in self.FORMS}
        self.assertEqual(len(verdicts), 1)

    def test_scalar_confirms_correct_claim(self):
        """原始缺陷复现用例：moving=3 传标量不得抛裸 TypeError。"""
        report = vg.verify((1, 1, 1, 1, 1, 1), moving=3)
        self.assertEqual(report["moving_claimed"], [3])

    def test_scalar_string_sequence_agree_on_confirmation(self):
        base, bian = "111111", "101111"
        results = [vg.verify(base, bian_yao=bian, moving=m)["moving_confirmed"] for m in self.FORMS]
        self.assertEqual(results, [True, True, True, True])

    def test_scalar_wrong_claim_detected(self):
        report = vg.verify("111000", bian_yao="101010", moving=1)
        self.assertFalse(report["moving_confirmed"])


class TestFlipYaoForms(unittest.TestCase):
    """flip_yao 与 verify 共用同一套 moving 规整逻辑。"""

    BASE = (1, 1, 1, 0, 0, 0)

    def test_three_forms_same_result(self):
        expected = (1, 0, 1, 0, 0, 0)
        self.assertEqual(vg.flip_yao(self.BASE, 2), expected)
        self.assertEqual(vg.flip_yao(self.BASE, "2"), expected)
        self.assertEqual(vg.flip_yao(self.BASE, [2]), expected)

    def test_multi_form_same_result(self):
        expected = (1, 0, 1, 0, 1, 0)
        self.assertEqual(vg.flip_yao(self.BASE, "2,5"), expected)
        self.assertEqual(vg.flip_yao(self.BASE, [5, 2]), expected)

    def test_none_and_empty_are_identity(self):
        self.assertEqual(vg.flip_yao(self.BASE, None), self.BASE)
        self.assertEqual(vg.flip_yao(self.BASE, []), self.BASE)

    def test_out_of_range_raises(self):
        with self.assertRaises(ValueError):
            vg.flip_yao(self.BASE, 9)


if __name__ == "__main__":
    unittest.main()
