#!/usr/bin/env python3
"""候选盘能力回归测试。作者：小浣熊肖恩。

覆盖 scripts/candidate_charts.py 的候选时辰枚举与稳定/变化字段分离，
以及 scripts/derive_facts.py 在时柱未知时的降级行为。

产品红线：出生时辰不精确时，系统只能展示差异，**不得**给出唯一时柱结论。
这些用例即为该红线的自动化守卫。
"""

import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'scripts'))

from bazi_rules import BRANCHES  # noqa: E402
from candidate_charts import HOURS, LABELS, generate  # noqa: E402
from derive_facts import derive  # noqa: E402

PILLAR_FIELDS = ('year', 'month', 'day', 'hour')
SHICHEN_LABELS = ('子时', '丑时', '寅时', '卯时', '辰时', '巳时',
                  '午时', '未时', '申时', '酉时', '戌时', '亥时')


class CandidateBase(unittest.TestCase):
    """共享的输入夹具与工具方法。"""

    def payload(self, **overrides):
        """构造一份完整输入；overrides 用于逐用例变形。"""
        data = {
            'calendar': 'solar',
            'birth_datetime': '1990-06-15T14:30:00',
            'time_precision': 'minute',
            'timezone': 'Asia/Shanghai',
            'birth_place': {'longitude': 114.3162},
            'gender_for_luck_cycle': 'male',
            'day_boundary_sect': 'late_zi',
            'solar_time_policy': 'do_not_apply',
        }
        data.update(overrides)
        return data

    def unknown_hour_candidates(self):
        """时辰完全未知时的 12 候选盘结果。"""
        return generate(self.payload(time_precision='unknown'))

    def assert_no_unique_hour_claim(self, result):
        """断言候选结果没有把时柱收敛成唯一结论。"""
        self.assertIn('hour', result['variable_fields'],
                      '时柱必须标记为变化字段，不得视为已确定')
        hour_values = result['variable_fields']['hour']
        self.assertGreater(len(hour_values), 1,
                           '变化字段的时柱应给出多个候选值')
        self.assertNotIn('hour', result['stable_fields'],
                         '时柱不得出现在稳定字段中')
        self.assertIn('不据此宣称', result['note'],
                      '结果必须携带禁止反推唯一时辰的说明')


class TwelveShichenEnumerationTests(CandidateBase):
    """12 时辰枚举完整性。"""

    def test_hours_and_labels_lengths(self):
        """时辰起点与标签各12 项，严格一一对应。"""
        self.assertEqual(len(HOURS), 12)
        self.assertEqual(len(LABELS), 12)

    def test_hours_are_even_and_cover_full_day(self):
        """12 时辰起点必须是 0~22 的偶数，完整覆盖一昼夜。"""
        self.assertEqual(HOURS, [0, 2, 4, 6, 8, 10, 12, 14, 16, 18, 20, 22])

    def test_labels_match_traditional_order(self):
        """标签顺序为子时起、亥时止的传统次序。"""
        self.assertEqual(tuple(LABELS), SHICHEN_LABELS)

    def test_hour_starts_align_with_branch(self):
        """每个时辰起点应落在其对应地支（子=0 丑=2 寅=4 ...）。"""
        for label, hour in zip(LABELS, HOURS):
            with self.subTest(label=label):
                branch = BRANCHES[hour // 2]
                self.assertEqual(label, branch + '时')

    def test_unknown_precision_yields_twelve_candidates(self):
        """时辰未知时必须枚举出 12 个候选盘。"""
        result = self.unknown_hour_candidates()
        self.assertEqual(result['candidate_count'], 12)
        self.assertEqual(len(result['candidates']), 12)

    def test_candidate_ids_and_hours_align(self):
        """候选 ID 与民用小时必须严格按 LABELS/HOURS 顺序对齐。"""
        result = self.unknown_hour_candidates()
        self.assertEqual([c['candidate_id'] for c in result['candidates']],
                         list(LABELS))
        self.assertEqual([c['civil_hour'] for c in result['candidates']],
                         list(HOURS))

    def test_candidates_cover_all_twelve_branches(self):
        """12 个候选时柱应恰好覆盖十二地支各一次，不重不漏。"""
        result = self.unknown_hour_candidates()
        branches = [c['chart']['pillars']['hour'][1]
                    for c in result['candidates']]
        self.assertEqual(sorted(branches), sorted(BRANCHES))
        self.assertEqual(len(set(branches)), 12)

    def test_candidates_all_succeed_under_valid_input(self):
        """合法输入下每个候选都必须成功排盘，不得混入 error 条目。"""
        result = self.unknown_hour_candidates()
        for candidate in result['candidates']:
            with self.subTest(candidate=candidate['candidate_id']):
                self.assertIn('chart', candidate)
                self.assertNotIn('error', candidate)

    def test_candidate_charts_are_independent_objects(self):
        """各候选盘必须是彼此独立的字典，不得共享引用。"""
        result = self.unknown_hour_candidates()
        charts = [c['chart'] for c in result['candidates']]
        self.assertEqual(len({id(c) for c in charts}), 12)

    def test_hour_is_normalized_to_shichen_start(self):
        """候选盘小时应被归一到时辰起点（分秒归零）。"""
        result = generate(self.payload(time_precision='shichen',
                                       time_range='0-23'))
        self.assertEqual(result['candidate_count'], 12)
        for candidate in result['candidates']:
            with self.subTest(civil_hour=candidate['civil_hour']):
                normalized = candidate['chart']['normalized_datetime']
                self.assertTrue(normalized.endswith('T%02d:00:00+09:00'
                                                    % candidate['civil_hour']),
                                normalized)


class StableVersusVariableFieldTests(CandidateBase):
    """稳定项与变化项的分离逻辑。"""

    def test_stable_fields_hold_single_value_lists(self):
        """稳定字段的值列表长度必须为 1。"""
        result = self.unknown_hour_candidates()
        self.assertTrue(result['stable_fields'])
        for field, values in result['stable_fields'].items():
            with self.subTest(field=field):
                self.assertEqual(len(values), 1)

    def test_variable_fields_hold_multiple_values(self):
        """变化字段的值列表长度必须大于 1。"""
        result = self.unknown_hour_candidates()
        self.assertTrue(result['variable_fields'])
        for field, values in result['variable_fields'].items():
            with self.subTest(field=field):
                self.assertGreater(len(values), 1)
                self.assertEqual(values, sorted(values), '变化项应有序')

    def test_fields_partition_exactly_once(self):
        """四柱必须被稳定项与变化项恰好各覆盖一次，不重不漏。"""
        result = self.unknown_hour_candidates()
        stable = set(result['stable_fields'])
        variable = set(result['variable_fields'])
        self.assertEqual(stable | variable, set(PILLAR_FIELDS))
        self.assertEqual(stable & variable, set())
        self.assertEqual(len(stable) + len(variable), 4)

    def test_hour_unknown_keeps_year_month_day_stable(self):
        """同一公历日内，时辰未知不影响年月日三柱。"""
        result = self.unknown_hour_candidates()
        self.assertEqual(sorted(result['stable_fields']),
                         ['day', 'month', 'year'])
        for field in ('year', 'month', 'day'):
            with self.subTest(field=field):
                value = result['stable_fields'][field][0]
                actual = {c['chart']['pillars'][field]
                          for c in result['candidates']}
                self.assertEqual(actual, {value})

    def test_hour_variable_lists_match_candidate_charts(self):
        """变化字段的取值必须与各候选盘实际时柱严格一致。"""
        result = self.unknown_hour_candidates()
        actual = sorted(c['chart']['pillars']['hour']
                        for c in result['candidates'])
        self.assertEqual(result['variable_fields']['hour'], actual)

    def test_narrow_range_within_one_shichen_is_fully_stable(self):
        """候选区间落在同一时辰内时，四柱都应是稳定项。"""
        result = generate(self.payload(time_precision='shichen',
                                       time_range='22-23'))
        self.assertEqual(result['candidate_count'], 1)
        self.assertEqual(sorted(result['stable_fields']), sorted(PILLAR_FIELDS))
        self.assertEqual(result['variable_fields'], {})

    def test_range_spanning_two_shichen_varies_hour_only(self):
        """跨两个时辰的区间应只有时柱变化。"""
        result = generate(self.payload(time_precision='shichen',
                                       time_range='8-10'))
        self.assertEqual(result['candidate_count'], 2)
        self.assertEqual(result['variable_fields'].keys(), {'hour'})
        self.assertEqual(sorted(result['stable_fields']),
                         ['day', 'month', 'year'])

    def test_range_start_and_end_are_inclusive(self):
        """区间端点为闭区间：8-10 命中 8 与 10 两个时辰起点。"""
        result = generate(self.payload(time_precision='shichen',
                                       time_range='10-12'))
        self.assertEqual([c['candidate_id'] for c in result['candidates']],
                         ['10:00', '12:00'])

    def test_true_solar_shift_can_destabilize_day_pillar(self):
        """启用真太阳时后，修正可能把子时推回前一日，日柱随之变为变化项。

        1990-06-15 23:20 真太阳时回拨约 23 分钟落入 22:56（亥时），
        晚子时派别下日柱由辛亥 变为庚戌。
        """
        data = self.payload(time_precision='unknown',
                            birth_datetime='1990-06-15T23:20:00',
                            solar_time_policy='apply')
        result = generate(data)
        self.assertEqual(result['candidate_count'], 12)
        self.assertIn('day', result['variable_fields'])
        self.assertEqual(len(result['variable_fields']['day']), 2)

    def test_early_zi_boundary_keeps_day_stable(self):
        """早子时派别下，同日 12 候选的日柱应保持一致。"""
        result = generate(self.payload(time_precision='unknown',
                                       day_boundary_sect='early_zi'))
        self.assertEqual(sorted(result['stable_fields']),
                         ['day', 'month', 'year'])
        self.assertIn('hour', result['variable_fields'])

    def test_result_declares_no_unique_hour_inference(self):
        """结果必须显式声明不得反推唯一时辰。"""
        result = self.unknown_hour_candidates()
        self.assertIn('候选盘', result['note'])
        self.assertIn('差异', result['note'])

    def test_result_exposes_expected_contract_keys(self):
        """输出契约字段齐备，供下游渲染与校验消费。"""
        result = self.unknown_hour_candidates()
        self.assertEqual(sorted(result),
                         ['candidate_count', 'candidates', 'note',
                          'stable_fields', 'variable_fields'])


class UnknownHourDegradationTests(CandidateBase):
    """时柱未知时的降级行为：不得返回唯一时柱结论。"""

    def test_derive_marks_hour_unknown(self):
        """时柱为 None 时，派生事实须标记 status=unknown。"""
        result = derive({'pillars': {'year': '甲子', 'month': '丙寅',
                                     'day': '乙卯', 'hour': None}})
        self.assertIsNone(result['pillars']['hour']['gan_zhi'])
        self.assertEqual(result['pillars']['hour']['status'], 'unknown')

    def test_derive_omits_hour_from_ten_gods(self):
        """时柱未知时不得凭空推断时柱十神。"""
        result = derive({'pillars': {'year': '甲子', 'month': '丙寅',
                                     'day': '乙卯', 'hour': None}})
        self.assertNotIn('hour', result['stem_ten_gods'])
        self.assertEqual(sorted(result['stem_ten_gods']),
                         ['day', 'month', 'year'])

    def test_derive_keeps_known_pillars_intact(self):
        """时柱未知不得影响年月日三柱的正常派生。"""
        result = derive({'pillars': {'year': '甲子', 'month': '丙寅',
                                     'day': '乙卯', 'hour': None}})
        for field in ('year', 'month', 'day'):
            with self.subTest(pillar=field):
                self.assertEqual(len(result['pillars'][field]['gan_zhi']), 2)
                self.assertIn('stem_ten_god', result['pillars'][field])
                self.assertTrue(result['pillars'][field]['hidden_stems'])

    def test_derive_day_master_still_resolvable(self):
        """时柱未知时日主仍可确定。"""
        result = derive({'pillars': {'year': '甲子', 'month': '丙寅',
                                     'day': '乙卯', 'hour': None}})
        self.assertEqual(result['day_master']['stem'], '乙')
        self.assertEqual(result['day_master']['polarity'], '阴')

    def test_relations_exclude_unknown_hour(self):
        """地支关系计算必须排除未知的时柱，不得臆造参与方。"""
        result = derive({'pillars': {'year': '甲子', 'month': '丙寅',
                                     'day': '乙卯', 'hour': None}})
        for row in result['branch_relations']:
            with self.subTest(relation=row):
                self.assertNotIn('hour', row.get('positions', []))

    def test_derive_requires_valid_day_pillar(self):
        """日柱不可用时必须报错，不得降级为猜测。"""
        for broken in (None, '', 'X', '甲'):
            with self.subTest(day=broken):
                with self.assertRaises(ValueError):
                    derive({'pillars': {'year': '甲子', 'month': '丙寅',
                                        'day': broken, 'hour': None}})

    def test_candidate_result_never_asserts_single_hour(self):
        """时辰未知全流程：候选结果不得收敛出唯一时柱。"""
        result = self.unknown_hour_candidates()
        self.assert_no_unique_hour_claim(result)
        self.assertEqual(result['candidate_count'], 12)

    def test_candidate_charts_keep_independent_hours(self):
        """12 个候选盘必须各自保留独立时柱，不得被统一覆盖。"""
        result = self.unknown_hour_candidates()
        hours = [c['chart']['pillars']['hour'] for c in result['candidates']]
        self.assertEqual(len(set(hours)), 12)

    def test_candidate_hour_details_present_but_scoped(self):
        """每个候选盘内部时柱信息完整，差异只在候选之间体现。"""
        result = self.unknown_hour_candidates()
        for candidate in result['candidates']:
            with self.subTest(candidate=candidate['candidate_id']):
                detail = candidate['chart']['pillar_details']['hour']
                self.assertEqual(len(detail['gan_zhi']), 2)
                self.assertTrue(detail['hidden_stems'])
                self.assertIn(detail['branch'], BRANCHES)


class CandidateInputValidationTests(CandidateBase):
    """候选盘输入校验与失败路径。"""

    def test_non_unknown_mode_requires_time_range(self):
        """非 unknown 模式缺 time_range 必须报错并给出可执行提示。"""
        with self.assertRaises(ValueError) as ctx:
            generate(self.payload(time_precision='shichen'))
        self.assertIn('time_range', str(ctx.exception))

    def test_blank_time_range_is_rejected(self):
        """空 time_range 等同缺失，必须报错而非静默产出 0 候选。"""
        with self.assertRaises(ValueError):
            generate(self.payload(time_precision='shichen', time_range=''))

    def test_malformed_time_range_raises(self):
        """非法 time_range 必须抛错。"""
        for bad in ('a-b', '-1-5', '8'):
            with self.subTest(time_range=bad):
                with self.assertRaises(ValueError):
                    generate(self.payload(time_precision='shichen',
                                          time_range=bad))

    def test_empty_range_yields_zero_candidates(self):
        """区间内无时辰起点（如 1-1）时返回 0 候选，四柱皆不稳定。"""
        result = generate(self.payload(time_precision='shichen',
                                       time_range='1-1'))
        self.assertEqual(result['candidate_count'], 0)
        self.assertEqual(result['stable_fields'], {})
        self.assertEqual(sorted(result['variable_fields']),
                         sorted(PILLAR_FIELDS))

    def test_inverted_range_yields_zero_candidates(self):
        """倒序区间（22-2）不得被静默纠正，返回 0 候选。"""
        result = generate(self.payload(time_precision='shichen',
                                       time_range='22-2'))
        self.assertEqual(result['candidate_count'], 0)

    def test_bad_timezone_is_recorded_per_candidate(self):
        """时区非法时逐候选记录 error，且不得产出任何命盘。"""
        result = generate(self.payload(time_precision='unknown',
                                       timezone='Not/AZone'))
        self.assertEqual(result['candidate_count'], 0)
        self.assertEqual(len(result['candidates']), 12)
        for candidate in result['candidates']:
            with self.subTest(candidate=candidate['candidate_id']):
                self.assertNotIn('chart', candidate)
                self.assertIn('error', candidate)
        self.assertEqual(result['stable_fields'], {})

    def test_zero_candidates_still_carries_disclaimer(self):
        """即使 0 候选，防误用说明仍必须存在。"""
        result = generate(self.payload(time_precision='unknown',
                                       timezone='Not/AZone'))
        self.assertIn('不据此宣称', result['note'])


if __name__ == '__main__':
    unittest.main()