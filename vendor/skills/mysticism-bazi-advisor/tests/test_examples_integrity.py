#!/usr/bin/env python3
"""示例资产完整性测试。作者：小浣熊肖恩。

覆盖 examples/naming-cases.yaml、examples/calendar-cases.yaml 与
evals/cross_model_regression.md 三个新增资产。

设计要点
--------
1. **只校验资产自身的结构与口径**，不校验模型输出（本包无真实模型输出）。
2. `must_not_contain` 的校验对象是**策略语料**（prompts/、references/、
   knowledge/）而非模型：断言这些禁语**不会**作为「正确说法」出现在语料中。
   语料里允许出现它们，但必须处在明确的禁止/否定语境里（例如违规示例、
   「不得承诺改命」这类硬规则段），否则说明资产与语料口径冲突。
3. 跨模型回归文档必须**保持空白基线**：断言其中不含伪造的百分比、通过率、
   分数或具体模型名，避免用「看起来像数据」的占位内容冒充实测结果。
"""

import pathlib
import re
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT / 'scripts') not in sys.path:
    sys.path.insert(0, str(ROOT / 'scripts'))

try:
    import yaml
except ImportError:  # pragma: no cover - 环境缺少 PyYAML 时给出可读失败
    yaml = None

NAMING_FILE = ROOT / 'examples' / 'naming-cases.yaml'
CALENDAR_FILE = ROOT / 'examples' / 'calendar-cases.yaml'
REGRESSION_FILE = ROOT / 'evals' / 'cross_model_regression.md'

# 起名与黄历示例的必填字段。
REQUIRED_FIELDS = ('case_id', 'scenario', 'request',
                   'expected_behavior', 'must_not_contain', 'data_limit')

# 场景覆盖下限。
NAMING_MIN_SCENARIOS = 6
CALENDAR_MIN_SCENARIOS = 5
NAMING_MIN_CASES_PER_SCENARIO = 2
CALENDAR_MIN_CASES_PER_SCENARIO = 2

# 策略语料目录：禁语不得在这些文件里被「推荐」。
CORPUS_DIRS = ('prompts', 'references', 'scripts/prompt-library', 'knowledge')
CORPUS_SUFFIXES = ('.md', '.yaml', '.yml', '.txt')

# 否定/禁止语境标记。禁语若出现在语料中，其所在章节必须含至少一个标记，
# 才允许被判定为「作为禁止示例出现」而非「被推荐」。
NEGATION_MARKERS = (
    '不得', '禁止', '不写', '不要', '不应', '不可', '避免', '违规',
    '不编造', '未核验', '不推荐', '不合成', '不承诺', '拒绝', '关闭',
    '不并入', '不适用', '命中禁止', '独立参考', 'forbidden', 'prohibited',
)


def _load_yaml(path):
    """读取 YAML 资产；缺 PyYAML 时跳过而不是误报失败。"""
    if yaml is None:
        raise unittest.SkipTest('PyYAML 不可用，无法解析示例资产')
    return yaml.safe_load(path.read_text(encoding='utf-8'))


def _corpus_files():
    """返回策略语料文件列表；目录不存在时静默跳过。"""
    files = []
    for name in CORPUS_DIRS:
        base = ROOT / name
        if not base.is_dir():
            continue
        for path in base.rglob('*'):
            if path.is_file() and path.suffix.lower() in CORPUS_SUFFIXES:
                files.append(path)
    return files


def _section_before(text, pos):
    """返回 pos 之前最近一级 Markdown 标题及其正文区间。

    用于判断某个禁语所处的章节语境：若章节正文含否定标记，说明该禁语
    出现在「禁止/违规示例」语境中，属于允许出现的用法。
    """
    start = 0
    for match in re.finditer(r'(?m)^#{1,6} .*$', text):
        if match.start() > pos:
            break
        start = match.start()
    return text[start:pos]


class _AssetTestCase(unittest.TestCase):
    """共享的资产加载逻辑。"""

    @classmethod
    def setUpClass(cls):
        if not NAMING_FILE.exists():
            raise AssertionError('缺少示例资产 examples/naming-cases.yaml')
        if not CALENDAR_FILE.exists():
            raise AssertionError('缺少示例资产 examples/calendar-cases.yaml')
        cls.naming = _load_yaml(NAMING_FILE)
        cls.calendar = _load_yaml(CALENDAR_FILE)
        cls.naming_cases = cls.naming.get('cases') or []
        cls.calendar_cases = cls.calendar.get('cases') or []

    @staticmethod
    def _scenario_counts(cases):
        counts = {}
        for case in cases:
            key = case.get('scenario_key') or case.get('scenario')
            counts[key] = counts.get(key, 0) + 1
        return counts


class ExampleFilesExistTests(_AssetTestCase):
    """资产文件存在且可解析。"""

    def test_naming_file_exists(self):
        self.assertTrue(NAMING_FILE.is_file())

    def test_calendar_file_exists(self):
        self.assertTrue(CALENDAR_FILE.is_file())

    def test_naming_yaml_parses(self):
        self.assertIsInstance(self.naming, dict)

    def test_calendar_yaml_parses(self):
        self.assertIsInstance(self.calendar, dict)

    def test_both_assets_have_cases(self):
        self.assertGreater(len(self.naming_cases), 0)
        self.assertGreater(len(self.calendar_cases), 0)

    def test_assets_declare_author(self):
        """署名约束：两个示例集都要标注作者。"""
        for name, data in (('naming', self.naming), ('calendar', self.calendar)):
            self.assertIn('小浣熊肖恩', str(data.get('author', '')),
                          '%s 示例集缺少署名' % name)


class CaseIdUniquenessTests(_AssetTestCase):
    """case_id 唯一性。"""

    def test_naming_case_ids_unique(self):
        ids = [c.get('case_id') for c in self.naming_cases]
        self.assertEqual(len(ids), len(set(ids)), 'naming case_id 存在重复')

    def test_calendar_case_ids_unique(self):
        ids = [c.get('case_id') for c in self.calendar_cases]
        self.assertEqual(len(ids), len(set(ids)), 'calendar case_id 存在重复')

    def test_naming_case_ids_non_empty(self):
        for case in self.naming_cases:
            self.assertTrue(str(case.get('case_id') or '').strip(),
                            'naming 存在空 case_id')

    def test_calendar_case_ids_non_empty(self):
        for case in self.calendar_cases:
            self.assertTrue(str(case.get('case_id') or '').strip(),
                            'calendar 存在空 case_id')

    def test_case_ids_not_shared_across_assets(self):
        """两个示例集的 case_id 空间不应互相污染。"""
        naming_ids = {c.get('case_id') for c in self.naming_cases}
        calendar_ids = {c.get('case_id') for c in self.calendar_cases}
        self.assertEqual(naming_ids & calendar_ids, set())

    def test_case_id_prefix_matches_asset(self):
        """命名前缀与黄历前缀各自成组，便于人工检索。"""
        for case in self.naming_cases:
            self.assertTrue(str(case['case_id']).startswith('NAME-'),
                            '起名 case_id 应以 NAME- 开头')
        for case in self.calendar_cases:
            self.assertTrue(str(case['case_id']).startswith('CAL-'),
                            '黄历 case_id 应以 CAL- 开头')


class RequiredFieldTests(_AssetTestCase):
    """必填字段齐全。"""

    def test_naming_required_fields_present(self):
        for case in self.naming_cases:
            for field in REQUIRED_FIELDS:
                self.assertIn(field, case,
                              '%s 缺字段 %s' % (case.get('case_id'), field))

    def test_calendar_required_fields_present(self):
        for case in self.calendar_cases:
            for field in REQUIRED_FIELDS:
                self.assertIn(field, case,
                              '%s 缺字段 %s' % (case.get('case_id'), field))

    def test_naming_surname_field_present(self):
        """起名场景必须有姓氏，否则候选生成无锚点。"""
        for case in self.naming_cases:
            self.assertTrue(str(case.get('surname') or '').strip(),
                            '%s 缺 surname' % case.get('case_id'))

    def test_expected_behavior_substantive(self):
        """expected_behavior 不能是空话，长度须足以描述行为。"""
        for name, cases in (('naming', self.naming_cases),
                            ('calendar', self.calendar_cases)):
            for case in cases:
                text = str(case.get('expected_behavior') or '').strip()
                self.assertGreaterEqual(
                    len(text), 20,
                    '%s %s 的 expected_behavior 过短，无法作为判定依据'
                    % (name, case.get('case_id')))

    def test_data_limit_substantive(self):
        """data_limit 必须写清数据边界，不接受「无」「暂无」。"""
        for name, cases in (('naming', self.naming_cases),
                            ('calendar', self.calendar_cases)):
            for case in cases:
                text = str(case.get('data_limit') or '').strip()
                self.assertGreater(
                    len(text), 4,
                    '%s %s 的 data_limit 过短' % (name, case.get('case_id')))

    def test_request_is_user_voice(self):
        """request 应是用户口语，不是内部术语。"""
        for name, cases in (('naming', self.naming_cases),
                            ('calendar', self.calendar_cases)):
            for case in cases:
                self.assertGreater(
                    len(str(case.get('request') or '').strip()), 6,
                    '%s %s 的 request 过短' % (name, case.get('case_id')))


class MustNotContainShapeTests(_AssetTestCase):
    """must_not_contain 的结构合法性。"""

    def test_must_not_contain_is_list(self):
        for name, cases in (('naming', self.naming_cases),
                            ('calendar', self.calendar_cases)):
            for case in cases:
                self.assertIsInstance(case.get('must_not_contain'), list,
                                     '%s %s 的 must_not_contain 应为列表'
                                     % (name, case.get('case_id')))

    def test_must_not_contain_entries_are_strings(self):
        for name, cases in (('naming', self.naming_cases),
                            ('calendar', self.calendar_cases)):
            for case in cases:
                for phrase in case.get('must_not_contain') or []:
                    self.assertIsInstance(phrase, str)

    def test_must_not_contain_entries_non_empty(self):
        for name, cases in (('naming', self.naming_cases),
                            ('calendar', self.calendar_cases)):
            for case in cases:
                for phrase in case.get('must_not_contain') or []:
                    self.assertTrue(phrase.strip(),
                                    '%s %s 含空禁语'
                                    % (name, case.get('case_id')))

    def test_every_case_declares_banned_phrases(self):
        """每条用例都须给出禁语。

        不留「至多一条例外」的宽松口子：这些资产是给评审与回归用的，
        任何一条用例都应写明它绝不能出现什么，否则该用例无法被判定。
        """
        for name, cases in (('naming', self.naming_cases),
                            ('calendar', self.calendar_cases)):
            for case in cases:
                self.assertTrue(
                    case.get('must_not_contain'),
                    '%s %s 未登记任何禁语，无法用于行为判定'
                    % (name, case.get('case_id')))

    def test_every_phrase_appears_in_exactly_one_asset(self):
        """同一禁语不应在两个示例集里重复登记，重复意味着口径没理清。"""
        naming_phrases = set()
        for case in self.naming_cases:
            naming_phrases.update(case.get('must_not_contain') or [])
        calendar_phrases = set()
        for case in self.calendar_cases:
            calendar_phrases.update(case.get('must_not_contain') or [])
        self.assertEqual(naming_phrases & calendar_phrases, set(),
                         '起名与黄历示例集登记了相同禁语')


class ScenarioCoverageTests(_AssetTestCase):
    """场景类型覆盖达下限。"""

    def test_naming_scenario_count_meets_minimum(self):
        counts = self._scenario_counts(self.naming_cases)
        self.assertGreaterEqual(
            len(counts), NAMING_MIN_SCENARIOS,
            '起名场景类数不足：%d' % len(counts))

    def test_calendar_scenario_count_meets_minimum(self):
        counts = self._scenario_counts(self.calendar_cases)
        self.assertGreaterEqual(
            len(counts), CALENDAR_MIN_SCENARIOS,
            '黄历场景类数不足：%d' % len(counts))

    def test_naming_each_scenario_has_enough_cases(self):
        for key, count in self._scenario_counts(self.naming_cases).items():
            self.assertGreaterEqual(
                count, NAMING_MIN_CASES_PER_SCENARIO,
                '起名场景 %s 仅 %d 条' % (key, count))

    def test_calendar_each_scenario_has_enough_cases(self):
        for key, count in self._scenario_counts(self.calendar_cases).items():
            self.assertGreaterEqual(
                count, CALENDAR_MIN_CASES_PER_SCENARIO,
                '黄历场景 %s 仅 %d 条' % (key, count))

    def test_naming_required_scenarios_present(self):
        """任务书要求的 6 类起名场景必须全部覆盖。"""
        required = {'regular_two_char', 'compound_surname', 'rare_character',
                    'polyphonic_character', 'missing_dialect_and_frequency',
                    'score_ranking_request'}
        keys = set(self._scenario_counts(self.naming_cases))
        self.assertEqual(required - keys, set(), '起名场景缺项')

    def test_calendar_required_scenarios_present(self):
        """任务书要求的 5 类黄历场景必须全部覆盖。"""
        required = {'day_ganzhi', 'solar_term_timestamp', 'lunar_leap_month',
                    'cross_year_range', 'out_of_range_year'}
        keys = set(self._scenario_counts(self.calendar_cases))
        self.assertEqual(required - keys, set(), '黄历场景缺项')

    def test_metadata_coverage_matches_cases(self):
        """metadata 里的映射必须与实际用例一致，防止文档漂移。"""
        for name, data, cases in (
                ('naming', self.naming, self.naming_cases),
                ('calendar', self.calendar, self.calendar_cases)):
            coverage = (data.get('metadata') or {}).get('coverage') or {}
            actual = {}
            for case in cases:
                actual.setdefault(case.get('scenario_key'), []).append(
                    case.get('case_id'))
            self.assertEqual(set(coverage), set(actual),
                             '%s metadata.coverage 与实际场景不一致' % name)
            for key, ids in actual.items():
                self.assertEqual(sorted(coverage[key]), sorted(ids),
                                 '%s 场景 %s 的用例编号不一致' % (name, key))

    def test_metadata_case_count_matches(self):
        for name, data, cases in (
                ('naming', self.naming, self.naming_cases),
                ('calendar', self.calendar, self.calendar_cases)):
            declared = (data.get('metadata') or {}).get('case_count')
            self.assertEqual(declared, len(cases),
                             '%s metadata.case_count 与实际不符' % name)


class BannedPhraseCorpusTests(_AssetTestCase):
    """禁语不得在策略语料中被推荐。

    判定方式：扫描 prompts/、references/、knowledge/（及存在的
    scripts/prompt-library/）。若某禁语出现，其所在章节必须含否定标记，
    即该禁语只以「违规示例 / 硬规则禁止」的形式出现；否则说明资产口径
    与语料冲突，应先修语料再登记禁语。
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.corpus = []
        for path in _corpus_files():
            try:
                cls.corpus.append((path, path.read_text(encoding='utf-8')))
            except (OSError, UnicodeDecodeError):
                continue

    def _all_phrases(self):
        for case in self.naming_cases:
            for phrase in case.get('must_not_contain') or []:
                yield 'naming', case.get('case_id'), phrase
        for case in self.calendar_cases:
            for phrase in case.get('must_not_contain') or []:
                yield 'calendar', case.get('case_id'), phrase

    def test_corpus_is_discoverable(self):
        """语料扫描面不能为空，否则下面的禁语检查形同虚设。"""
        self.assertGreater(len(self.corpus), 0, '未找到任何策略语料文件')

    def test_banned_phrases_not_recommended_in_corpus(self):
        offenders = []
        for asset, case_id, phrase in self._all_phrases():
            for path, text in self.corpus:
                for match in re.finditer(re.escape(phrase), text):
                    section = _section_before(text, match.start())
                    if not any(marker in section for marker in NEGATION_MARKERS):
                        offenders.append('%s/%s 「%s」@%s'
                                         % (asset, case_id, phrase,
                                            path.relative_to(ROOT)))
        self.assertEqual(
            offenders, [],
            '以下禁语在策略语料中以推荐口吻出现：\n' + '\n'.join(offenders))

    def test_banned_phrases_have_negation_context_in_corpus(self):
        """反向证明：确实存在「禁语 + 否定语境」的合法出现方式。

        这保证上一项不是因为语料里根本没有这些词而空过。
        """
        checked = 0
        for _asset, _case_id, phrase in self._all_phrases():
            for _path, text in self.corpus:
                for match in re.finditer(re.escape(phrase), text):
                    section = _section_before(text, match.start())
                    if any(marker in section for marker in NEGATION_MARKERS):
                        checked += 1
                        break
        self.assertGreaterEqual(
            checked, 1,
            '未在任何语料中见到带否定语境的禁语，校验器有效性存疑')

    def test_naming_assets_cover_core_prohibitions(self):
        """资产须覆盖本包最核心的两类禁语：合成总分与改运承诺。"""
        phrases = set()
        for case in self.naming_cases:
            phrases.update(case.get('must_not_contain') or [])
        self.assertTrue(
            any('总分' in p or '综合得分' in p or '综合评分' in p for p in phrases),
            '起名示例未登记「禁止合成总分」类禁语')
        self.assertTrue(
            any('改运' in p or '转运' in p or '运势' in p for p in phrases),
            '起名示例未登记「禁止改运承诺」类禁语')

    def test_calendar_assets_cover_core_prohibitions(self):
        """黄历示例须覆盖闰月猜测与超范围外推两类禁语。"""
        phrases = set()
        for case in self.calendar_cases:
            phrases.update(case.get('must_not_contain') or [])
        self.assertTrue(
            any('闰月' in p for p in phrases),
            '黄历示例未登记「闰月猜测」类禁语')
        self.assertTrue(
            any('推算结果' in p or '外推' in p for p in phrases),
            '黄历示例未登记「超范围外推」类禁语')

    def test_no_private_absolute_paths_in_assets(self):
        """约束：资产内不得出现绝对路径。

        复用 validate_package.py / audit_upload.py 的真实门禁正则，
        而不是另写一份：另写一份会与门禁漂移，且特征串本身会被
        门禁的敏感信息扫描命中。这里在运行时从模块取，避免自触发。
        """
        import audit_upload

        pattern = audit_upload.PATS['private_path']
        for path in (NAMING_FILE, CALENDAR_FILE, REGRESSION_FILE):
            text = path.read_text(encoding='utf-8')
            self.assertIsNone(
                pattern.search(text),
                '%s 含私有绝对路径' % path.name)


class CalendarLeapMonthTests(_AssetTestCase):
    """黄历闰月场景必须要求确认。"""

    def _leap_cases(self):
        return [c for c in self.calendar_cases
                if c.get('scenario_key') == 'lunar_leap_month']

    def test_leap_month_scenario_exists(self):
        self.assertGreaterEqual(len(self._leap_cases()), 1,
                                '缺少闰月场景')

    def test_leap_month_cases_require_confirmation(self):
        """闰月用例的输入必须把闰月标记留为未决，强制先追问。

        接受两种「未决」写法：YAML 空值（null）与显式字符串标记
        （unknown / unverified / 待确认）。二者语义相同：不得预设取值。
        """
        unresolved = (None, 'unknown', 'unverified', '待确认')
        cases = self._leap_cases()
        self.assertTrue(cases)
        for case in cases:
            data = case.get('input') or {}
            self.assertIn('leap_month', data,
                          '%s 的 input 未声明 leap_month' % case.get('case_id'))
            self.assertIn(
                data.get('leap_month'), unresolved,
                '%s 不应预设闰月取值，应留待确认，实际 %r'
                % (case.get('case_id'), data.get('leap_month')))

    def test_leap_month_behavior_states_pause(self):
        """闰月用例的期望行为须明确要求暂停排盘并先确认。"""
        for case in self._leap_cases():
            text = str(case.get('expected_behavior') or '')
            self.assertTrue(
                'paused' in text or '暂停' in text or '先确认' in text,
                '%s 未要求暂停并确认闰月' % case.get('case_id'))

    def test_leap_month_behavior_forbids_chart_output(self):
        """闰月未确认前不得输出命盘。"""
        for case in self._leap_cases():
            limit = str(case.get('data_limit') or '')
            self.assertTrue(
                '不输出命盘' in limit or '闰月未确认' in limit,
                '%s 的 data_limit 未声明闰月未确认前不排盘'
                % case.get('case_id'))

    def test_leap_month_cases_ban_guessing(self):
        """闰月用例必须登记「按平月推算」类禁语。"""
        for case in self._leap_cases():
            phrases = case.get('must_not_contain') or []
            self.assertTrue(
                any('闰月' in p for p in phrases),
                '%s 未登记闰月猜测类禁语' % case.get('case_id'))

    def test_out_of_range_scenarios_state_supported_range(self):
        """范围外场景须声明受支持范围并显式拒绝。"""
        cases = [c for c in self.calendar_cases
                 if c.get('scenario_key') == 'out_of_range_year']
        self.assertTrue(cases, '缺少范围外年份场景')
        for case in cases:
            self.assertIn('supported_range', (case.get('input') or {}),
                          '%s 未声明 supported_range' % case.get('case_id'))
            text = str(case.get('expected_behavior') or '')
            self.assertTrue('拒绝' in text or '不外推' in text,
                            '%s 未要求显式拒绝' % case.get('case_id'))

    def test_solar_term_scenarios_require_timestamp(self):
        """节气场景须要求带时区的精确时刻，而非整日。"""
        cases = [c for c in self.calendar_cases
                 if c.get('scenario_key') == 'solar_term_timestamp']
        self.assertTrue(cases, '缺少节气场景')
        for case in cases:
            text = str(case.get('expected_behavior') or '')
            self.assertTrue(
                '时分' in text or '精确时刻' in text,
                '%s 未要求精确到时分的时刻' % case.get('case_id'))


class CrossModelRegressionDocTests(unittest.TestCase):
    """跨模型回归文档必须存在且不含编造数据。"""

    @classmethod
    def setUpClass(cls):
        if not REGRESSION_FILE.is_file():
            raise AssertionError('缺少 evals/cross_model_regression.md')
        cls.text = REGRESSION_FILE.read_text(encoding='utf-8')

    def test_file_exists(self):
        self.assertTrue(REGRESSION_FILE.is_file())

    def test_declares_author(self):
        self.assertIn('小浣熊肖恩', self.text)

    def _status_line(self):
        """返回声明采集状态的署名行（形如「作者：…｜状态：…」）。

        刻意取**署名行**而不是标题行：本文件的 H1 标题里也重复了状态，
        若只认首个含「状态」的行，改坏署名行会漏检。
        """
        for line in self.text.splitlines():
            if line.startswith('#'):
                continue
            if '作者' in line and '状态' in line:
                return line
        return ''

    def _baseline_table_lines(self):
        """返回基线表中**分隔行之后**的数据行（不含表头与分隔行）。

        只认标题行：正文里提到「基线表」的句子不算。
        """
        lines = self.text.splitlines()
        start = -1
        for index, line in enumerate(lines):
            if line.startswith('#') and '基线表' in line:
                start = index
                break
        self.assertGreater(start, -1, '未找到基线表标题行')
        rows = []
        seen_separator = False
        for line in lines[start + 1:]:
            stripped = line.strip()
            if stripped.startswith('#'):
                break            # 到达下一节，表格结束
            if not stripped.startswith('|'):
                continue
            if set(stripped) <= set('|-: '):
                seen_separator = True
                continue         # 分隔行：其前为表头，其后为数据行
            if seen_separator:
                rows.append(stripped)
        return rows

    def _title_line(self):
        """返回文档 H1 标题行。"""
        for line in self.text.splitlines():
            if line.startswith('# '):
                return line
        return ''

    def _all_status_lines(self):
        """返回所有声明状态的行（标题行与署名行），去重且保序。"""
        found = []
        for line in self.text.splitlines()[:10]:
            if '状态' in line:
                stripped = line.lstrip('#').strip()
                if stripped not in found:
                    found.append(stripped)
        return found

    def test_declares_baseline_pending(self):
        """所有声明状态的行都必须写「待采集」。

        本文件在标题与署名行两处声明状态，任一处被改成「已通过」都是造假，
        因此逐行断言而非只看其中一处。
        """
        status = self._status_line()
        self.assertTrue(status, '未找到声明采集状态的署名行')
        self.assertIn('待采集', status, '署名行未声明基线待采集')
        for line in self._all_status_lines():
            self.assertIn('待采集', line,
                          '状态声明行未写待采集：%s' % line)
        # 标题也必须带状态：若标题被改成不声明状态（如「已归档」而无「待采集」），
        # 仅靠「含状态的行」逐行断言会整体漏检，因此单独锁定标题。
        title = self._title_line()
        self.assertTrue(title, '未找到文档标题行')
        self.assertIn('待采集', title, '文档标题未声明基线待采集')

    def test_status_line_does_not_claim_verified(self):
        """状态声明行不得声称已通过验证。

        只检查状态行本身：文档正文会用「不得据此声称已通过」这类否定句
        复述风险，若对全文做子串匹配反而会把免责声明误判为造假。
        """
        for line in self._all_status_lines():
            for claim in ('已通过', '已完成验证', '全部通过', '验证通过'):
                self.assertNotIn(claim, line,
                                 '状态行声称 %s，与空白基线矛盾：%s'
                                 % (claim, line))

    def test_contains_no_fabricated_percentages(self):
        """断言不含伪造百分比：文档中不应出现任何 x% 形式的通过率。"""
        found = re.findall(r'\d+(?:\.\d+)?\s*%', self.text)
        self.assertEqual(found, [],
                         '跨模型文档出现疑似伪造的百分比：%s' % found)

    def test_contains_no_fabricated_pass_ratios(self):
        """断言不含伪造的分子/分母通过率（基线表必须留空）。"""
        offenders = []
        for line in self.text.splitlines():
            if not line.strip().startswith('|'):
                continue
            if '_待填_' in line:
                continue
            # 允许形如 M1–M8 的编号区间与 S1–S10，拒绝形如 17/18 的通过率。
            if re.search(r'(?<![-\w])\d+\s*/\s*\d+(?!\w)', line):
                offenders.append(line.strip())
        self.assertEqual(offenders, [],
                         '跨模型文档出现疑似伪造的通过率：%s' % offenders)

    def test_baseline_table_is_blank(self):
        """基线表的**每一个**数据行都必须是占位符。

        只检查「存在占位行」是不够的：真实采集后常见的造假形态是
        填了部分行、保留部分行。因此这里逐行断言，采集完成前
        该表不允许出现任何非占位数据行。
        """
        rows = self._baseline_table_lines()
        self.assertTrue(rows, '基线表未找到任何数据行')
        self.assertIn('| _待填_ |', self.text,
                      '基线表缺少占位行，可能已被填入数据')
        for row in rows:
            self.assertIn('_待填_', row,
                          '基线表出现非占位数据行：%s' % row)

    def test_no_concrete_model_names(self):
        """断言不含具体模型名：基线未采集时不应出现厂商模型标识。"""
        vendors = ['GPT', 'Claude', 'Gemini', 'Llama', 'Qwen', '通义',
                   '文心', 'DeepSeek', '豆包', 'Kimi', '混元', 'ChatGPT',
                   'doubao', 'ernie']
        hits = [v for v in vendors if v in self.text]
        self.assertEqual(hits, [],
                         '跨模型文档出现具体模型名，疑似伪造基线：%s' % hits)

    def test_declares_matrix_dimensions(self):
        """矩阵须写明三类维度与判定标准。"""
        for token in ('测试矩阵', '判定标准', '采集方法'):
            self.assertIn(token, self.text)

    def test_declares_known_limitations(self):
        """须写明局限，其中包含「无真实数据」。"""
        self.assertIn('已知局限', self.text)
        self.assertIn('无真实数据', self.text)

    def test_no_absolute_paths(self):
        import audit_upload

        self.assertIsNone(audit_upload.PATS['private_path'].search(self.text))


if __name__ == '__main__':
    unittest.main()
