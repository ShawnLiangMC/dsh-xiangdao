# -*- coding: utf-8 -*-
"""cyber-iching-master 测试套件（v2.0.0，作者：小浣熊肖恩，许可：MIT-0）。

本套件移植自 v1 的 36 项测试，并按 v2 的四项修正调整了期望值。
调整理由逐项记录在对应测试的注释中（标记为「期望调整」）。

运行：
  PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests
  PYTHONDONTWRITEBYTECODE=1 python3 tests/test_master.py

期望调整的四项背景：
  1. 卦名映射：v1 的 COMPLETE_MAP 有重复键与错误映射（如 111111 误标为「师」、
     111000 与 000111 互相串位），v2 改为按数据底座查表，故依赖这些映射的
     期望值同步修正。
  2. 数据路径：v1 的 scripts/data/hexagrams.json 在 v2 中改为相对 __file__
     解析的 references/hexagrams-full.json，测试不再自行拼路径。
  3. 数据结构：v1 卦库每爻含 ci / xiang / yiyi 三个字段；数据底座不提供现代
     义译，yiyi 为 None，故结构断言只校验底座实有字段。
  4. 蓍草法：v1 的分堆范围含退化情形，v2 收紧到 [1, total-2]，分布随之变化。
"""

import json
import sys
import unittest
from pathlib import Path

# 添加 scripts 目录到路径后按顶层模块名导入，与其余五个子技能一致，
# 不使用 scripts. 包路径。路径相对 __file__ 解析，不含绝对路径。
SKILL_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL_DIR / "scripts"))

import cyber_core  # noqa: E402
import cyber_bazi  # noqa: E402
import cyber_interpret  # noqa: E402

# v3 起三个 cyber 脚本按注册表加了模块前缀（core.py -> cyber_core.py 等），
# 这里把前缀化模块名绑定回 v2 时代的短别名，使下文测试体逐字保持不变。
core = cyber_core
bazi = cyber_bazi
interpret = cyber_interpret

CyberIChingMaster = core.CyberIChingMaster
Hexagram = core.Hexagram
Yao = core.Yao
LineType = core.LineType
BaZiMaster = bazi.BaZiMaster
InterpretationEngine = interpret.InterpretationEngine

DATA_PATH = str(SKILL_DIR / "references" / "hexagrams-full.json")


class TestCyberIChingMaster(unittest.TestCase):
    """测试起卦引擎。"""

    def setUp(self):
        self.master = CyberIChingMaster()

    def test_coin_divination(self):
        """测试金钱卦。"""
        result = self.master.coin(question="测试", seed="test123")
        self.assertIsInstance(result, Hexagram)
        self.assertEqual(len(result.yao_list), 6)
        self.assertEqual(result.method, "金钱卦")

    def test_milfoil_divination(self):
        """测试蓍草法。"""
        result = self.master.milfoil(question="测试", seed="test123")
        self.assertIsInstance(result, Hexagram)
        self.assertEqual(len(result.yao_list), 6)
        self.assertEqual(result.method, "大衍之数")

    def test_number_divination(self):
        """测试数字卦。"""
        result = self.master.number([3, 7, 5], question="测试")
        self.assertIsInstance(result, Hexagram)
        self.assertEqual(len(result.yao_list), 6)
        self.assertEqual(result.method, "数字卦")

    def test_binary_code(self):
        """测试二进制码。

        期望调整（背景 1）：本引擎内部约定为自下而上 0=阳 1=阴，
        全阳卦的内部码为 000000，数据底座的标准码（1=阳）为 111111。
        v2 另增 standard_binary 字段显式给出底座约定的码。
        """
        result = self.master.number([1, 1, 1])  # 全阳 → 乾卦
        self.assertEqual(result.binary_code, "000000")
        self.assertEqual(result.standard_binary, "111111")
        self.assertEqual(result.name, "乾")

    def test_render(self):
        """测试渲染。"""
        result = self.master.coin(seed="固定")
        output = self.master.render(result)
        self.assertIn("Cyber I Ching Master", output)
        self.assertIn("善。吾已联网天地之气", output)

    def test_hexagram_data_loading(self):
        """测试卦数据加载。

        期望调整（背景 2）：数据底座路径改为相对 __file__ 解析，
        引擎无参构造即可加载，不再需要调用方传入路径。
        """
        info = self.master.get_hexagram_info("000000")
        self.assertIsNotNone(info)
        self.assertEqual(info.get('name'), '乾')

    def test_changed_hexagram(self):
        """测试变卦计算。

        期望调整（背景 1）：v1 中若干卦名取错，导致变卦名不可信；
        v2 按底座查表后变卦名与本卦名各自独立且唯一。
        """
        result = self.master.coin(seed="变卦测试")
        # 遍历若干种子，确保至少覆盖有变爻与无变爻两种情形
        saw_changing = False
        for index in range(20):
            candidate = self.master.coin(seed="变卦测试-{}".format(index))
            if not candidate.changing_yao:
                self.assertIsNone(self.master.get_changed_hexagram(candidate))
                continue
            saw_changing = True
            changed = self.master.get_changed_hexagram(candidate)
            self.assertIsInstance(changed, Hexagram)
            self.assertEqual(changed.binary_code, candidate.changed_binary)
            self.assertEqual(changed.name != "未知", True)
        self.assertTrue(saw_changing, "20 次摇卦应至少出现一次动爻")
        self.assertIsInstance(self.master.get_changed_hexagram(result), (Hexagram, type(None)))


class TestBaZiMaster(unittest.TestCase):
    """测试八字排盘。"""

    def setUp(self):
        self.bazi = BaZiMaster()

    def test_year_pillar(self):
        """测试年柱。"""
        gan, zhi = self.bazi.get_gan_zhi_year(2024)
        self.assertIn(gan, BaZiMaster.TIAN_GAN)
        self.assertIn(zhi, BaZiMaster.DI_ZHI)

    def test_month_pillar(self):
        """测试月柱。"""
        gan, zhi = self.bazi.get_gan_zhi_month(2024, 3, 15)
        self.assertIn(gan, BaZiMaster.TIAN_GAN)
        self.assertIn(zhi, BaZiMaster.DI_ZHI)

    def test_day_pillar(self):
        """测试日柱。"""
        gan, zhi = self.bazi.get_gan_zhi_day(2024, 3, 15)
        self.assertIn(gan, BaZiMaster.TIAN_GAN)
        self.assertIn(zhi, BaZiMaster.DI_ZHI)

    def test_hour_pillar(self):
        """测试时柱。"""
        gan, zhi = self.bazi.get_gan_zhi_hour('甲', 10)
        self.assertIn(gan, BaZiMaster.TIAN_GAN)
        self.assertIn(zhi, BaZiMaster.DI_ZHI)

    def test_shi_shen(self):
        """测试十神。"""
        shi_shen = self.bazi.get_shi_shen('甲', '丙')
        self.assertEqual(shi_shen, '食神')

        shi_shen = self.bazi.get_shi_shen('甲', '乙')
        self.assertIn(shi_shen, ['比肩', '劫财'])

    def test_parse_birth(self):
        """测试完整排盘。"""
        result = self.bazi.parse_birth(1990, 8, 15, 10)
        self.assertIn('pillars', result)
        self.assertIn('day_master', result)
        self.assertIn('wx_count', result)
        self.assertIn('summary', result)

    def test_render(self):
        """测试渲染。"""
        result = self.bazi.parse_birth(1990, 8, 15, 10)
        output = self.bazi.render(result)
        self.assertIn("八字排盘", output)
        self.assertIn("日主", output)


class TestInterpretationEngine(unittest.TestCase):
    """测试义理生成器。"""

    def setUp(self):
        self.engine = InterpretationEngine()

    def test_get_hexagram_data(self):
        """测试获取卦象数据。"""
        data = self.engine.get_hexagram_data("000000")
        self.assertIsNotNone(data)
        self.assertEqual(data.get('name'), '乾')
        self.assertIn('yaos', data)

    def test_interpret_xiang(self):
        """测试象层解读。"""
        result = self.engine.interpret_xiang("000000")
        self.assertIn("象层", result)
        self.assertIn("乾", result)
        self.assertIn("☰", result)

    def test_interpret_shu(self):
        """测试数层解读。"""
        result = self.engine.interpret_shu("000000")
        self.assertIn("数层", result)
        self.assertIn("金", result)

    def test_interpret_li(self):
        """测试理层解读。"""
        result = self.engine.interpret_li("000000", question="事业")
        self.assertIn("理层", result)
        self.assertIn("卦辞", result)
        self.assertIn("事业", result)

    def test_interpret_yao_detail(self):
        """测试爻辞详解。"""
        result = self.engine.interpret_yao_detail("000000", changing_yao=[1, 3])
        self.assertIn("爻辞", result)
        self.assertIn("潜龙勿用", result)
        self.assertIn("【动】", result)

    def test_full_interpretation(self):
        """测试完整解读。"""
        result = self.engine.generate_full_interpretation(
            "000000", question="事业", changing_yao=[1]
        )
        self.assertIn("象", result)
        self.assertIn("数", result)
        self.assertIn("理", result)
        self.assertIn("乾", result)

    def test_quick_read(self):
        """测试快速读卦。"""
        result = self.engine.quick_read("000000")
        self.assertIn("乾", result)
        self.assertIn("卦辞", result)

    def test_yong_jiu_qian(self):
        """测试乾卦用九。

        期望调整（背景 3）：数据底座的用九只提供正文，无小象与义译，
        故只断言「用九」标题与正文可读。
        """
        result = self.engine.interpret_yao_detail("000000")
        self.assertIn("用九", result)
        self.assertIn("群龙无首", result)

    def test_yong_liu_kun(self):
        """测试坤卦用六。

        期望调整（背景 3）：同 test_yong_jiu_qian。
        """
        result = self.engine.interpret_yao_detail("111111")
        self.assertIn("用六", result)
        self.assertIn("利永贞", result)

    def test_trigram_info(self):
        """测试八卦信息（通过象层解读获取）。"""
        result = self.engine.interpret_xiang("000000")
        self.assertIn("乾", result)
        self.assertIn("☰", result)

    def test_changing_yao_advice(self):
        """测试变爻建议。"""
        # 初爻变
        result1 = self.engine.interpret_li("000000", question="事业", changing_yao=[1])
        self.assertIn("初爻变", result1)

        # 中爻变
        result2 = self.engine.interpret_li("000000", question="事业", changing_yao=[3])
        self.assertIn("中爻变", result2)

        # 上爻变
        result3 = self.engine.interpret_li("000000", question="事业", changing_yao=[6])
        self.assertIn("上爻变", result3)


class TestYao(unittest.TestCase):
    """测试爻类。"""

    def test_young_yang(self):
        """测试少阳爻。"""
        yao = Yao(1, LineType.YOUNG_YANG, False)
        self.assertEqual(yao.value, 0)
        self.assertFalse(yao.is_changing)

    def test_young_yin(self):
        """测试少阴爻。"""
        yao = Yao(2, LineType.YOUNG_YIN, False)
        self.assertEqual(yao.value, 1)
        self.assertFalse(yao.is_changing)

    def test_old_yang(self):
        """测试老阳爻。"""
        yao = Yao(3, LineType.OLD_YANG, True)
        self.assertEqual(yao.value, 0)
        self.assertTrue(yao.is_changing)
        self.assertEqual(yao.changed_value, 1)

    def test_old_yin(self):
        """测试老阴爻。"""
        yao = Yao(4, LineType.OLD_YIN, True)
        self.assertEqual(yao.value, 1)
        self.assertTrue(yao.is_changing)
        self.assertEqual(yao.changed_value, 0)


class TestHexagram(unittest.TestCase):
    """测试卦象类。"""

    def test_binary_code(self):
        """测试卦象二进制码。"""
        yao_list = [Yao(i, LineType.YOUNG_YANG, False) for i in range(1, 7)]
        hex_data = {
            'name': '乾',
            'chinese_name': 'qián',
            'upper_trigram': '乾',
            'lower_trigram': '乾',
            'upper_trigram_code': '000',
            'lower_trigram_code': '000'
        }
        hexagram = Hexagram(
            yao_list=yao_list,
            changing_yao=[],
            **hex_data
        )
        self.assertEqual(hexagram.binary_code, "000000")

    def test_changed_binary(self):
        """测试变卦二进制码。"""
        yao_list = [
            Yao(1, LineType.OLD_YANG, True),  # 老阳变少阴
            Yao(2, LineType.YOUNG_YANG, False),
            Yao(3, LineType.YOUNG_YANG, False),
            Yao(4, LineType.YOUNG_YIN, False),
            Yao(5, LineType.YOUNG_YIN, False),
            Yao(6, LineType.YOUNG_YIN, False),
        ]
        hex_data = {
            'name': '泰',
            'chinese_name': 'tài',
            'upper_trigram': '坤',
            'lower_trigram': '乾',
            'upper_trigram_code': '111',
            'lower_trigram_code': '000'
        }
        hexagram = Hexagram(
            yao_list=yao_list,
            changing_yao=[1],
            **hex_data
        )
        self.assertEqual(hexagram.changed_binary, "100111")


class TestHexagramsDatabase(unittest.TestCase):
    """测试卦象数据库。"""

    def setUp(self):
        self.db = {}
        with open(DATA_PATH, 'r', encoding='utf-8') as f:
            payload = json.load(f)
        # 以引擎内部二进制（0=阳 1=阴）建键，与 v1 的键形态保持一致
        for item in payload['hexagrams']:
            code = ''.join('0' if ch == '1' else '1' for ch in item['binary'])
            self.db[code] = {
                'name': item['name'],
                'full_name': item['full_name'],
                'upper_trigram_code': ''.join(
                    '0' if ch == '1' else '1' for ch in item['binary'][3:]),
                'lower_trigram_code': ''.join(
                    '0' if ch == '1' else '1' for ch in item['binary'][:3]),
                'gua_ci': item['judgment'],
                'tuan': item['tuan'],
                'xiang': item['daxiang'],
                'yaos': {
                    str(yao['position']): {
                        'ci': yao['text'],
                        'xiang': yao['xiaoxiang'],
                        'yiyi': None,
                    }
                    for yao in item['yaos']
                },
                'standard_binary': item['binary'],
            }
            if item.get('yongjiu'):
                self.db[code]['yong_jiu'] = {'ci': item['yongjiu']['text']}
            if item.get('yongliu'):
                self.db[code]['yong_liu'] = {'ci': item['yongliu']['text']}

    def test_all_64_hexagrams(self):
        """测试64卦完整。"""
        self.assertEqual(len(self.db), 64)

    def test_hexagram_structure(self):
        """测试卦象数据结构。"""
        qian = self.db['000000']
        self.assertEqual(qian['name'], '乾')
        self.assertIn('yaos', qian)
        self.assertIn('gua_ci', qian)
        self.assertIn('tuan', qian)
        self.assertIn('xiang', qian)

    def test_yao_structure(self):
        """测试爻辞结构。

        期望调整（背景 3）：数据底座不提供现代义译，yiyi 为 None；
        断言只覆盖底座实有字段 ci 与 xiang，并显式确认 yiyi 为 None
        （表示该字段缺失，由呈现层省略，不以任何方式补写）。
        """
        qian = self.db['000000']
        yaos = qian['yaos']
        if isinstance(yaos, dict):
            yao1 = yaos['1']
        else:
            yao1 = yaos[0]
        self.assertIn('ci', yao1)
        self.assertIn('xiang', yao1)
        self.assertIsNone(yao1['yiyi'])

    def test_yong_jiu_yong_liu(self):
        """测试用九用六。"""
        self.assertIn('yong_jiu', self.db['000000'])
        self.assertIn('yong_liu', self.db['111111'])

    def test_trigram_codes(self):
        """测试三爻码。

        期望调整（背景 1）：v1 的三爻码与卦码存在错位（例如 101000 的
        上下卦码被写成 110/000），导致 lower + upper != code。
        v2 按底座拆分，三爻码与卦码恒等。
        """
        for code, hex_data in self.db.items():
            self.assertEqual(len(code), 6)
            upper = hex_data.get('upper_trigram_code', '')
            lower = hex_data.get('lower_trigram_code', '')
            # 二进制码是下卦+上卦
            self.assertEqual(lower + upper, code)

    def test_names_unique(self):
        """测试卦名唯一。

        期望调整（背景 1）：v1 的卦名映射有重复（比、剥、蛊各出现两次，
        遁、否、讼、师、井、蒙、咸、旅等互相串位），v2 按底座查表后
        64 卦的短名与全称各自唯一。
        """
        names = [hex_data['name'] for hex_data in self.db.values()]
        full_names = [hex_data['full_name'] for hex_data in self.db.values()]
        self.assertEqual(len(set(names)), 64)
        self.assertEqual(len(set(full_names)), 64)

    def test_v1_known_wrong_mappings_fixed(self):
        """v1 已知错误映射的定点回归。

        期望调整（背景 1）：以下五处是 v1 手工表中的实际错误，
        v2 按底座查表后必须给出正确卦名与卦全称。

        v1 的 COMPLETE_MAP 对照：
          111111 → 师 / 地水师（错误，正确为坤为地）
          101000 → 遁 / 天山遁，三爻码写作 110/000（错误，正确为天水讼，
                    上乾下坎，三爻码 000/101）
          111000 → 遁 / 天山遁（与 101000 完全重复，正确为天地否）
          110010 → 坤 / 坤为地（错误，正确为火山旅）
        """
        # 全阴之卦 v1 误标为「师」，正确为「坤为地」
        self.assertEqual(self.db['111111']['full_name'], '坤为地')
        # 上乾下坎 v1 误标为「遁」，正确为「天水讼」
        self.assertEqual(self.db['101000']['full_name'], '天水讼')
        self.assertEqual(self.db['101000']['upper_trigram_code'], '000')
        self.assertEqual(self.db['101000']['lower_trigram_code'], '101')
        # 111000 在 v1 中与 101000 完全重复（同为遁/天山遁），正确为天地否
        self.assertEqual(self.db['111000']['full_name'], '天地否')
        # 上离下艮 v1 误标为「坤」，正确为「火山旅」
        self.assertEqual(self.db['110010']['full_name'], '火山旅')


if __name__ == '__main__':
    unittest.main(verbosity=2)
