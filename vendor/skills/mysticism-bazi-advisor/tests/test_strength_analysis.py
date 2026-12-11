#!/usr/bin/env python3
"""旺衰推理链测试。作者：小浣熊肖恩。"""
import sys,pathlib,unittest
ROOT=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from derive_facts import derive
from strength_analysis import assess_strength,analyze,_season_element,_dm_relation

def chart(y,m,d,h):
    return {'pillars':{'year':y,'month':m,'day':d,'hour':h}}

class TestSeasonElement(unittest.TestCase):
    def test_all_twelve_branches_mapped(self):
        for z in '子丑寅卯辰巳午未申酉戌亥':
            self.assertIsNotNone(_season_element(z),f'{z} 缺月令归属')

    def test_four_seasons(self):
        self.assertEqual(_season_element('寅'),'木')
        self.assertEqual(_season_element('午'),'火')
        self.assertEqual(_season_element('申'),'金')
        self.assertEqual(_season_element('子'),'水')

    def test_earth_months(self):
        for z in ('辰','戌','丑','未'):
            self.assertEqual(_season_element(z),'土')

class TestCampLogic(unittest.TestCase):
    def test_same_element_is_same_camp(self):
        self.assertEqual(_dm_relation('庚','金'),'same')

    def test_resource_generating_me_is_same(self):
        # 戊土生庚金 → 同党
        self.assertEqual(_dm_relation('庚','土'),'same')

    def test_output_draining_me_classified_by_ten_god_camp(self):
        """泄气（庚金生壬水）在 _dm_relation 中按五行关系判same，
        但旺衰票制按十神阵营归类——食伤属耗泄，计入异党。
        此测试固化两个函数的分工，避免混淆。"""
        # 关系函数只回答五行生克，不回答旺衰阵营
        self.assertEqual(_dm_relation('庚','水'),'same')
        # 真正的旺衰阵营以十神为准，见 strength 中的 PRO_SAME/PRO_OPPOSE
        from strength_analysis import PRO_SAME,PRO_OPPOSE
        self.assertNotIn('食神',PRO_SAME)
        self.assertIn('食神',PRO_OPPOSE)
        self.assertNotIn('伤官',PRO_SAME)
        self.assertIn('伤官',PRO_OPPOSE)

    def test_officer_killing_me_is_oppose(self):
        # 丙火克庚金 → 异党
        self.assertEqual(_dm_relation('庚','火'),'oppose')

    def test_wealth_is_oppose(self):
        # 甲木被庚金克（我克者为财）→ 异党
        self.assertEqual(_dm_relation('庚','木'),'oppose')

class TestStrengthAssessment(unittest.TestCase):
    def test_metal_in_fire_month_is_not_weak_label(self):
        """庚金生巳月：火旺但金有根，不应判为极弱。"""
        s=assess_strength(derive(chart('庚午','辛巳','庚辰','庚辰')))
        self.assertEqual(s['status'],'ok')
        self.assertIn(s['strength'],('偏强','中和偏强'))
        self.assertNotEqual(s['strength'],'偏弱')

    def test_month_command_has_highest_weight(self):
        s=assess_strength(derive(chart('庚午','辛巳','庚辰','庚辰')))
        month=[e for e in s['evidence'] if e['factor']=='月令'][0]
        others=[e for e in s['evidence'] if e['factor']!='月令']
        self.assertGreater(month['weight'],max(e['weight'] for e in others),
            '月令权重必须高于其他因素')

    def test_every_evidence_has_rule_id(self):
        s=assess_strength(derive(chart('庚午','辛巳','庚辰','庚辰')))
        for e in s['evidence']:
            self.assertTrue(e.get('rule_id'),f'依据缺 rule_id: {e}')

    def test_every_evidence_has_readable_note(self):
        s=assess_strength(derive(chart('庚午','辛巳','庚辰','庚辰')))
        for e in s['evidence']:
            self.assertTrue(e.get('note'),'依据必须给出可读说明')

    def test_score_uses_tally_not_percentage(self):
        """输出为票制计数，不应是 0-100 的神秘百分比。"""
        s=assess_strength(derive(chart('庚午','辛巳','庚辰','庚辰')))
        for k,v in s['score'].items():
            self.assertIsInstance(v,(int,float))
            self.assertLessEqual(abs(v),60,'票制分数不应像百分比')

    def test_method_note_declares_limitations(self):
        s=assess_strength(derive(chart('庚午','辛巳','庚辰','庚辰')))
        self.assertIn('不代表吉凶',s['method_note'])

    def test_insufficient_input_returns_status(self):
        s=assess_strength({'pillars':{},'day_master':{}})
        self.assertEqual(s['status'],'insufficient')
        self.assertIsNone(s['strength'])

    def test_missing_day_pillar_is_insufficient(self):
        s=assess_strength({'pillars':{'month':'辛巳'},'day_master':{}})
        self.assertEqual(s['status'],'insufficient')

    def test_unknown_hour_pillar_tolerated(self):
        """时柱未知不应导致崩溃，评估仍可进行。"""
        c={'pillars':{'year':'庚午','month':'辛巳','day':'庚辰','hour':None}}
        s=assess_strength(derive(c))
        self.assertEqual(s['status'],'ok')

    def test_transform_fields_present(self):
        s=assess_strength(derive(chart('庚午','辛巳','庚辰','庚辰')))
        for k in ('has_officer_killer','has_seal_resource','has_output','opposing_count'):
            self.assertIn(k,s['transform'])

    def test_rule_trace_returned(self):
        s=assess_strength(derive(chart('庚午','辛巳','庚辰','庚辰')))
        self.assertTrue(s['rule_trace'])

    def test_analyze_preserves_original_facts(self):
        f=derive(chart('庚午','辛巳','庚辰','庚辰'))
        out=analyze(f)
        self.assertIn('pillars',out)
        self.assertIn('strength_assessment',out)
        self.assertEqual(out['day_master'],f['day_master'])

    def test_analyze_does_not_mutate_input(self):
        f=derive(chart('庚午','辛巳','庚辰','庚辰'))
        before=len(f.get('strength_assessment',[]))
        analyze(f)
        self.assertEqual(len(f.get('strength_assessment',[])),before,'输入不应被修改')

    def test_boundary_case_gets_low_confidence(self):
        """票制差距小时必须给 low 置信度，不硬给高置信。"""
        s=assess_strength(derive(chart('庚午','辛巳','庚辰','庚辰')))
        if abs(s['score']['diff'])<2.0:
            self.assertEqual(s['confidence'],'low')

if __name__=='__main__':unittest.main()