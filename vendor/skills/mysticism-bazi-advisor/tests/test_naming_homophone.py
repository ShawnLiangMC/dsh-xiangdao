#!/usr/bin/env python3
"""谐音风险与真实使用评估测试。作者：小浣熊肖恩。"""
import sys,pathlib,unittest
ROOT=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from naming_engine import homophone_risk,load_homophone_rules,evaluate,generate

def meta(ch,py,tone,meaning='测试',elem='木'):
    return {'char':ch,'pinyin':py,'tone':tone,'meaning':meaning,'element_hint':elem,'style':[]}

class TestHomophoneRules(unittest.TestCase):
    def test_rules_loaded(self):
        rules=load_homophone_rules()
        self.assertIsInstance(rules,list)
        self.assertGreater(len(rules),0,'谐音规则库不应为空')

    def test_exact_sequence_match(self):
        hits=homophone_risk('si-wang')
        self.assertTrue(hits,'si-wang 应命中阻断规则')
        self.assertEqual(hits[0]['sequence'],'si-wang')

    def test_suffix_match(self):
        self.assertTrue(homophone_risk('zhang-si-wang'))

    def test_prefix_match(self):
        self.assertTrue(homophone_risk('si-wang-wei'))

    def test_middle_match(self):
        self.assertTrue(homophone_risk('li-si-wang-xin'))

    def test_no_false_positive(self):
        self.assertEqual(homophone_risk('zhang-wei'),[],'正常音节不应误报')

    def test_hit_carries_note(self):
        hits=homophone_risk('si-wang')
        self.assertTrue(hits[0].get('note'),'命中项必须带说明')

    def test_hit_declares_scope(self):
        hits=homophone_risk('si-wang')
        self.assertIn('scope',hits[0])
        self.assertIn('普通话',hits[0]['scope'])

class TestEvaluateIntegration(unittest.TestCase):
    def test_homophone_field_always_present(self):
        r=evaluate('测试名',[meta('测','ce',4),meta('试','shi',4)])
        self.assertIn('homophone',r)
        self.assertEqual(r['homophone']['status'],'no_match')

    def test_homophone_hit_marks_status(self):
        r=evaluate('死亡',[meta('死','si',3),meta('亡','wang',2)])
        self.assertEqual(r['homophone']['status'],'rule_match')

    def test_homophone_hit_appends_risk(self):
        r=evaluate('死亡',[meta('死','si',3),meta('亡','wang',2)])
        self.assertTrue(any('谐音风险' in x for x in r['risks']),'命中应写入 risks')

    def test_gb18030_check_reflects_reality(self):
        """GB18030 是全 Unicode 编码空间设计，常见汉字与扩展区均可编码。

        因此本项验证的是「检查函数如实反映编码能力」，
        而非构造不存在的反例——生僻字风险主要由规则库与人工复核兜底。
        """
        self.assertTrue(evaluate('李',[meta('李','li',3),meta('安','an',1)])['gb18030_compatible'])
        self.assertTrue(evaluate('𠮷',[meta('𠮷','ji',3),meta('x','x',1)])['gb18030_compatible'])

    def test_gb18030_check_detects_unencodable(self):
        """构造真正的反例：孤立代理项无法编码，应被标记。"""
        unencodable='\ud800'          # 孤立代理，GB18030 与 UTF-8 皆无法编码
        r=evaluate(f'张{unencodable}',[meta('张','zhang',1),meta(unencodable,'x',1)])
        self.assertFalse(r['gb18030_compatible'])
        self.assertTrue(any('GB18030' in x for x in r['risks']))

    def test_same_tone_flagged(self):
        r=evaluate('平平',[meta('平','ping',2),meta('平','ping',2)])
        self.assertTrue(any('声调' in x for x in r['risks']))

    def test_varied_tone_not_flagged(self):
        r=evaluate('张伟',[meta('张','zhang',1),meta('伟','wei',3)])
        self.assertFalse(any('声调' in x for x in r['risks']))

    def test_unverified_by_default(self):
        r=evaluate('张伟',[meta('张','zhang',1),meta('伟','wei',3)])
        self.assertEqual(r['dialect']['status'],'unverified')
        self.assertEqual(r['frequency']['status'],'unverified')

class TestGenerateStillWorks(unittest.TestCase):
    def test_generate_produces_candidates(self):
        out=generate('李',count=5)
        self.assertGreater(len(out['candidates']),0)

    def test_generate_declares_data_limits(self):
        out=generate('李',count=3)
        self.assertTrue(out.get('data_limits'),'必须声明数据边界')

    def test_candidates_carry_homophone_field(self):
        out=generate('李',count=3)
        for c in out['candidates']:
            self.assertIn('homophone',c)

if __name__=='__main__':unittest.main()