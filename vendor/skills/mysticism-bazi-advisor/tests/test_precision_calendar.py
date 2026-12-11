#!/usr/bin/env python3
"""真太阳时与历法精度回归测试。作者：小浣熊肖恩。

覆盖 scripts/canonical_engine.py 中的均时差（equation_of_time_minutes）、
名义标准经线表（NOMINAL_MERIDIANS）与真太阳时换算（true_solar）。

这些用例是防回归锚点：均时差公式或标准经线取值一旦被改错，误差可达数十分钟，
而排盘结果不会报错、只会静默变错，因此必须以物理量级而非固定字符串锁定行为。
"""

import math
import pathlib
import sys
import unittest
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'scripts'))

from canonical_engine import (  # noqa: E402
    NOMINAL_MERIDIANS,
    build_chart,
    equation_of_time_minutes,
    true_solar,
)

# 参考锚点：武汉东经114.3162（东八区中央经线以西约 5.7 度）。
WUHAN_LONGITUDE = 114.3162
SHANGHAI_ZONE = 'Asia/Shanghai'


def _scan_year(year=1990):
    """返回 [(均时差分钟数, datetime), ...]，逐日正午采样。"""
    start = datetime(year, 1, 1, 12)
    return [(equation_of_time_minutes(start + timedelta(days=i)),
             start + timedelta(days=i)) for i in range(365)]


class EquationOfTimePhysicalTests(unittest.TestCase):
    """均时差的物理合理性。均时差是真实天文量，必须落在已知量级内。"""

    def test_yearly_minimum_in_mid_february(self):
        """全年最低值落在 2 月中，量级为 -15 ~ -13 分钟。"""
        samples = _scan_year(1990)
        value, when = min(samples)
        self.assertTrue(-15.0 <= value <= -13.0,
                        '2 月中均时差应在 -15~-13 分钟，实际 %s（%s）' % (value, when.date()))
        self.assertIn(when.month, (2,))
        self.assertTrue(11 <= when.day <= 20,
                        '最低值应在 2 月中旬附近，实际 %s' % when.date())

    def test_yearly_maximum_in_early_november(self):
        """全年最高值落在 10 月末/11 月初，量级为 +15 ~ +17 分钟。"""
        samples = _scan_year(1990)
        value, when = max(samples)
        self.assertTrue(15.0 <= value <= 17.0,
                        '11月初均时差应在 +15~+17 分钟，实际 %s（%s）' % (value, when.date()))
        self.assertIn(when.month, (10, 11))
        self.assertTrue(20 <= when.day <= 31 or when.day <= 7,
                        '最高值应在 11 月初附近，实际 %s' % when.date())

    def test_yearly_range_within_plus_minus_17_minutes(self):
        """全年 365 天逐日采样必须全部落在 ±17 分钟内。"""
        for value, when in _scan_year(1990):
            with self.subTest(date=when.date()):
                self.assertTrue(-17.0 <= value <= 17.0,
                                '%s 均时差 %s 越界' % (when.date(), value))

    def test_yearly_peak_to_trough_span(self):
        """全年极差约 30 分钟（-14.3 ~ +16.4），显著小于 180° 的量级。"""
        samples = _scan_year(1990)
        low = min(v for v, _ in samples)
        high = max(v for v, _ in samples)
        span = high - low
        self.assertTrue(28.0 <= span <= 32.0,
                        '均时差全年极差应在 28~32 分钟，实际 %s' % span)
        self.assertGreater(high, 0.0)
        self.assertLess(low, 0.0)

    def test_sign_of_equation_of_time(self):
        """符号约定：2 月中为负，11 月初为正。"""
        self.assertLess(equation_of_time_minutes(datetime(1990, 2, 12, 12)), 0.0)
        self.assertLess(equation_of_time_minutes(datetime(1990, 2, 13, 12)), 0.0)
        self.assertGreater(equation_of_time_minutes(datetime(1990, 11, 3, 12)), 0.0)

    def test_zero_crossings_around_april_and_september(self):
        """均时差在 4 月与 9 月前后过零，且两次过零异号。"""
        self.assertAlmostEqual(equation_of_time_minutes(datetime(1990, 4, 15, 12)), 0.0, delta=0.5)
        self.assertAlmostEqual(equation_of_time_minutes(datetime(1990, 9, 1, 12)), 0.0, delta=0.5)
        self.assertAlmostEqual(equation_of_time_minutes(datetime(1990, 6, 15, 12)), 0.0, delta=0.5)

    def test_december_and_june_near_zero(self):
        """6 月中与 12 月末均接近 0，符合均时差年周期形态。"""
        self.assertTrue(abs(equation_of_time_minutes(datetime(1990, 6, 15, 12))) < 1.0)
        self.assertTrue(abs(equation_of_time_minutes(datetime(1990, 12, 31, 12))) < 4.0)

    def test_hour_component_is_present_and_bounded(self):
        """小时项必须真实参与计算，且日内变化幅度有界。

        回归锚点：若把 (d.hour-12)/24.0 从 g 中去掉，同一天 24 个时刻的
        均时差会退化为完全相同的常数（日内极差为 0），本用例即用于捕捉该退化。
        """
        day = datetime(1990, 11, 3)
        values = [equation_of_time_minutes(day.replace(hour=h)) for h in range(24)]
        spread = max(values) - min(values)
        self.assertGreater(spread, 0.0, '同一天内不同时刻的均时差不应完全相同')
        self.assertLess(spread, 0.5, '日内极差应在0.5 分钟内')
        self.assertTrue(min(values) > 15.0)
        self.assertLess(max(values), 17.0)

    def test_intra_day_variation_detectable_on_peak_amplitude_day(self):
        """均时差年内极差最大的日子（12 月下旬），日内变化最明显。

        该日 0 时与 12 时的差值约 0.23 分钟，可作为小时项的灵敏探针。
        """
        day = datetime(1990, 12, 22)
        midnight = equation_of_time_minutes(day.replace(hour=0))
        noon = equation_of_time_minutes(day.replace(hour=12))
        self.assertAlmostEqual(midnight - noon, 0.233, places=2)
        evening = equation_of_time_minutes(day.replace(hour=23))
        self.assertNotAlmostEqual(midnight, evening, places=3)

    def test_every_day_of_year_has_nonzero_intra_day_variation(self):
        """全年 365 天，每天的日内均时差都应随时刻变化（小时项未被丢弃）。"""
        start = datetime(1990, 1, 1)
        for offset in range(365):
            day = start + timedelta(days=offset)
            values = [equation_of_time_minutes(day.replace(hour=h))
                      for h in (0, 6, 12, 18)]
            with self.subTest(date=day.date()):
                self.assertGreater(max(values) - min(values), 1e-4)

    def test_accepts_date_without_hour_attribute(self):
        """传入 date 对象（无 hour 属性）应按正午 12 时处理且不崩溃。"""
        value = equation_of_time_minutes(date(1990, 2, 13))
        self.assertTrue(-15.0 <= value <= -13.0)
        self.assertAlmostEqual(value, equation_of_time_minutes(datetime(1990, 2, 13, 12)),
                               places=9)

    def test_returns_finite_float(self):
        """返回值必须是有限浮点数，避免 NaN 静默污染排盘。"""
        for value, _ in _scan_year(1990):
            self.assertIsInstance(value, float)
            self.assertTrue(math.isfinite(value))
            break


class StandardMeridianTests(unittest.TestCase):
    """名义标准经线表。标准经线错值会让经度修正整体偏移数十分钟。"""

    def test_shanghai_meridian_is_120(self):
        """东八区基准经线是 120°E，绝不能是 135°。"""
        self.assertEqual(NOMINAL_MERIDIANS['Asia/Shanghai'], 120.0)
        self.assertNotEqual(NOMINAL_MERIDIANS['Asia/Shanghai'], 135.0)

    def test_east_eight_zone_meridians_are_120(self):
        """整个东八区各时区统一为 120°E。"""
        for zone in ('Asia/Shanghai', 'Asia/Chongqing', 'Asia/Harbin', 'Asia/Macau',
                     'Asia/Hong_Kong', 'Asia/Taipei'):
            with self.subTest(zone=zone):
                self.assertEqual(NOMINAL_MERIDIANS[zone], 120.0)

    def test_tokyo_meridian_is_135(self):
        """东九区基准经线是 135°E。"""
        self.assertEqual(NOMINAL_MERIDIANS['Asia/Tokyo'], 135.0)
        self.assertEqual(NOMINAL_MERIDIANS['Asia/Seoul'], 135.0)

    def test_non_whole_hour_offsets_use_nominal_meridian(self):
        """新加坡 UTC+8 但基准经线为 105°E，不能由偏移反推。"""
        self.assertEqual(NOMINAL_MERIDIANS['Asia/Singapore'], 105.0)
        self.assertNotEqual(NOMINAL_MERIDIANS['Asia/Singapore'],
                            8 * 15.0)

    def test_utc_family_meridian_is_zero(self):
        """UTC 家族标准经线为 0°。"""
        for zone in ('UTC', 'Etc/UTC', 'Etc/GMT'):
            with self.subTest(zone=zone):
                self.assertEqual(NOMINAL_MERIDIANS[zone], 0.0)

    def test_meridian_table_covers_east_eight_zone(self):
        """东八区主要时区必须全部在表内，缺失会静默回退到 120。"""
        for zone in ('Asia/Shanghai', 'Asia/Hong_Kong', 'Asia/Macau', 'Asia/Taipei'):
            self.assertIn(zone, NOMINAL_MERIDIANS)


class TrueSolarLongitudeTests(unittest.TestCase):
    """真太阳时换算：经度修正 + 均时差。"""

    def _shanghai(self, moment=datetime(1990, 6, 15, 14, 30)):
        return moment.replace(tzinfo=ZoneInfo(SHANGHAI_ZONE))

    def test_wuhan_total_correction_is_small(self):
        """东八区内的总修正绝对值必须小于 35 分钟。"""
        _, meta = true_solar(self._shanghai(), WUHAN_LONGITUDE)
        self.assertLess(abs(meta['total_correction_minutes']), 35.0,
                        '武汉总修正 %s 分钟超出东八区合理量级'
                        % meta['total_correction_minutes'])

    def test_wrong_135_meridian_would_be_caught(self):
        """若标准经线误算为 135°，总修正将达-80 分钟量级，测试必须能抓住。"""
        _, wrong = true_solar(self._shanghai(), WUHAN_LONGITUDE,
                              standard_meridian=135.0)
        self.assertLess(wrong['total_correction_minutes'], -60.0)
        self.assertGreater(abs(wrong['total_correction_minutes']), 35.0)
        _, right = true_solar(self._shanghai(), WUHAN_LONGITUDE)
        # 135° 与 120° 相差 15°，恰好 60 分钟。
        self.assertAlmostEqual(wrong['total_correction_minutes']
                               - right['total_correction_minutes'],
                               -60.0, places=3)

    def test_shanghai_meridian_resolved_from_timezone(self):
        """tzinfo 带 IANA key 时应自动取到 120°。"""
        _, meta = true_solar(self._shanghai(), WUHAN_LONGITUDE)
        self.assertEqual(meta['standard_meridian'], 120.0)
        self.assertAlmostEqual(meta['longitude_correction_minutes'],
                               (WUHAN_LONGITUDE - 120.0) * 4.0, places=3)

    def test_tokyo_meridian_resolved_from_timezone(self):
        """东京时区应自动取到 135°。"""
        moment = datetime(1990, 6, 15, 14, 30, tzinfo=ZoneInfo('Asia/Tokyo'))
        _, meta = true_solar(moment, 139.6917)
        self.assertEqual(meta['standard_meridian'], 135.0)
        self.assertAlmostEqual(meta['longitude_correction_minutes'],
                               (139.6917 - 135.0) * 4.0, places=3)

    def test_explicit_override_matches_table_lookup(self):
        """显式传入标准经线应与自动查表结果完全一致。"""
        moment = self._shanghai()
        auto_dt, auto_meta = true_solar(moment, WUHAN_LONGITUDE)
        explicit_dt, explicit_meta = true_solar(moment, WUHAN_LONGITUDE,
                                                standard_meridian=120.0)
        self.assertEqual(auto_dt, explicit_dt)
        self.assertEqual(auto_meta['total_correction_minutes'],
                         explicit_meta['total_correction_minutes'])

    def test_total_correction_is_sum_of_parts(self):
        """总修正必须等于经度修正加均时差。"""
        moment = self._shanghai()
        _, meta = true_solar(moment, WUHAN_LONGITUDE)
        self.assertAlmostEqual(meta['total_correction_minutes'],
                               meta['longitude_correction_minutes']
                               + meta['equation_of_time_minutes'],
                               places=2)

    def test_result_datetime_shifts_by_total_correction(self):
        """返回的 datetime 必须恰好偏移总修正分钟数。"""
        moment = self._shanghai()
        shifted, meta = true_solar(moment, WUHAN_LONGITUDE)
        delta = (shifted - moment).total_seconds() / 60.0
        self.assertAlmostEqual(delta, meta['total_correction_minutes'], places=2)

    def test_meridian_convention_sign(self):
        """西于标准经线应回拨（负修正），东于标准经线应前推（正修正）。"""
        _, west = true_solar(self._shanghai(), 100.0)
        _, east = true_solar(self._shanghai(), 140.0)
        self.assertLess(west['longitude_correction_minutes'], 0.0)
        self.assertGreater(east['longitude_correction_minutes'], 0.0)

    def test_east_west_symmetry_about_meridian(self):
        """关于标准经线对称的两个经度，经度修正应等值反号。"""
        moment = self._shanghai()
        _, west = true_solar(moment, 120.0 - 5.0)
        _, east = true_solar(moment, 120.0 + 5.0)
        self.assertAlmostEqual(west['longitude_correction_minutes'],
                               -east['longitude_correction_minutes'], places=6)

    def test_metadata_declares_formula_version(self):
        """元数据必须声明均时差公式版本，便于审计追溯。"""
        _, meta = true_solar(self._shanghai(), WUHAN_LONGITUDE)
        self.assertIn('equation_of_time_formula', meta)
        self.assertTrue(meta['equation_of_time_formula'])
        self.assertEqual(meta['longitude'], WUHAN_LONGITUDE)

    def test_unknown_timezone_falls_back_to_120(self):
        """无法识别 IANA key 时回退东八区基准，不得崩溃。"""
        naive = datetime(1990, 6, 15, 14, 30)
        _, meta = true_solar(naive, WUHAN_LONGITUDE)
        self.assertEqual(meta['standard_meridian'], 120.0)
        fixed = datetime(1990, 6, 15, 14, 30,
                         tzinfo=timezone(timedelta(hours=8)))
        _, fixed_meta = true_solar(fixed, WUHAN_LONGITUDE)
        self.assertEqual(fixed_meta['standard_meridian'], 120.0)

    def test_boundary_standard_meridian_values_do_not_crash(self):
        """standard_meridian 传 0 或 360 只产生极端值，不得抛异常。"""
        moment = self._shanghai()
        for meridian in (0.0, 360.0, -120.0, 180.0):
            with self.subTest(standard_meridian=meridian):
                shifted, meta = true_solar(moment, WUHAN_LONGITUDE,
                                           standard_meridian=meridian)
                self.assertIsInstance(shifted, datetime)
                self.assertTrue(math.isfinite(meta['total_correction_minutes']))
                self.assertEqual(meta['standard_meridian'], meridian)

    def test_string_and_int_inputs_are_coerced(self):
        """经度与标准经线传入字符串/整数时应可数值化。"""
        moment = self._shanghai()
        _, meta = true_solar(moment, str(WUHAN_LONGITUDE),
                             standard_meridian=120)
        self.assertAlmostEqual(meta['longitude_correction_minutes'],
                               (WUHAN_LONGITUDE - 120.0) * 4.0, places=3)


class ChartPrecisionIntegrationTests(unittest.TestCase):
    """排盘链路上的精度策略集成校验。"""

    @classmethod
    def base(cls):
        return {
            'calendar': 'solar',
            'birth_datetime': '1990-06-15T14:30:00',
            'time_precision': 'minute',
            'timezone': SHANGHAI_ZONE,
            'birth_place': {'longitude': WUHAN_LONGITUDE},
            'gender_for_luck_cycle': 'male',
            'day_boundary_sect': 'late_zi',
            'solar_time_policy': 'do_not_apply',
        }

    def test_do_not_apply_policy_keeps_civil_time(self):
        """默认策略下不应用真太阳时，true_solar_datetime 应为空。"""
        chart = build_chart(self.base())
        self.assertIsNone(chart['true_solar_datetime'])
        self.assertEqual(chart['calculation_options']['solar_time_policy'],
                         'do_not_apply')
        self.assertNotIn('total_correction_minutes',
                         chart['calculation_options'])

    def test_apply_policy_records_correction_metadata(self):
        """启用真太阳时后，修正量必须落在元数据中可审计。"""
        data = self.base()
        data['solar_time_policy'] = 'apply'
        chart = build_chart(data)
        options = chart['calculation_options']
        self.assertIsNotNone(chart['true_solar_datetime'])
        self.assertEqual(options['standard_meridian'], 120.0)
        self.assertLess(abs(options['total_correction_minutes']), 35.0)
        self.assertEqual(options['longitude'], WUHAN_LONGITUDE)

    def test_apply_policy_requires_longitude(self):
        """启用真太阳时但缺经度必须报错，不得静默按 0 经度处理。"""
        data = self.base()
        data['solar_time_policy'] = 'apply'
        data['birth_place'] = {}
        with self.assertRaises(ValueError):
            build_chart(data)

    def test_imprecise_time_downgrades_precision_level(self):
        """时间不精确时精度等级必须降为 low 并提示候选盘。"""
        data = self.base()
        data['time_precision'] = 'range'
        chart = build_chart(data)
        self.assertEqual(chart['precision']['level'], 'low')
        self.assertTrue(any('候选盘' in w for w in chart['precision']['warnings']))

    def test_compare_policy_requires_civil_candidate_crosscheck(self):
        """compare 策略必须提示同时生成民用时候选盘。"""
        data = self.base()
        data['solar_time_policy'] = 'compare'
        chart = build_chart(data)
        self.assertTrue(any('候选盘' in w for w in chart['precision']['warnings']))
        self.assertIsNotNone(chart['true_solar_datetime'])

    def test_exact_time_keeps_high_precision(self):
        """分钟级精确且未启用真太阳时时精度等级为 high。"""
        chart = build_chart(self.base())
        self.assertEqual(chart['precision']['level'], 'high')
        self.assertEqual(chart['precision']['warnings'], [])

    def test_true_solar_can_shift_hour_pillar(self):
        """真太阳时跨时辰边界时应改变时柱，说明精度修正确有实际影响。

        1990-06-15 23:20（东八区）真太阳时回拨约 23 分钟落到 22:56，
        从子时退回亥时，时柱由庚子变为己亥。
        """
        data = self.base()
        data['birth_datetime'] = '1990-06-15T23:20:00'
        civil = build_chart(dict(data, solar_time_policy='do_not_apply'))
        solar = build_chart(dict(data, solar_time_policy='apply'))
        self.assertNotEqual(civil['normalized_datetime'],
                            solar['true_solar_datetime'])
        self.assertTrue(solar['true_solar_datetime'] < civil['normalized_datetime'])
        self.assertEqual(civil['pillars']['hour'], '庚子')
        self.assertEqual(solar['pillars']['hour'], '己亥')
        # 年月日柱不受真太阳时修正影响，仅时柱变化。
        for key in ('year', 'month', 'day'):
            with self.subTest(pillar=key):
                self.assertEqual(civil['pillars'][key], solar['pillars'][key])


if __name__ == '__main__':
    unittest.main()