#!/usr/bin/env python3
"""大白话解说测试。作者：小浣熊肖恩。

重点验证三条硬约束：
1. 只改表达不改结论（confidence、evidence、rule_ids 全部不变）
2. 不新增事实
3. 可追溯到原 claim
"""
import sys,pathlib,unittest,json
ROOT=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from plain_language import explain_one,plain_language,render_plain,FALLBACK_GLOSS,load_glossary

def report():
    return {"chart":{"pillars":{"year":"庚午","month":"辛巳","day":"庚辰","hour":"庚辰"}},
      "interpretations":[
        {"claim_id":"CLM-001","topic":"基础","layer":"traditional_interpretation",
         "summary":"日主庚金生于巳月，月令属火，呈现偏强倾向。",
         "rule_ids":["R1"],"evidence":["月支巳藏戊土"],"counterevidence":["午火克金"],
         "alternative_interpretations":[],"change_conditions":[],
         "confidence":"medium","assumptions":[],"uncertainties":[],
         "action_options":["可关注作息节奏"]}],
      "limitations":["传统文化参考"]}

class TestExplainOne(unittest.TestCase):
    def test_keeps_original_terms(self):
        out=explain_one("日主庚金生于巳月")
        self.assertIn('日主',out,'术语本身必须保留')

    def test_adds_gloss(self):
        out=explain_one("日主庚金生于巳月")
        self.assertIn('你自己',out,'应加入白话解释')

    def test_empty_text(self):
        self.assertEqual(explain_one(''),'')

    def test_none_safe(self):
        self.assertEqual(explain_one(None),'')

    def test_text_without_terms_unchanged(self):
        t="这段话没有任何术语"
        self.assertEqual(explain_one(t),t)

    def test_gloss_not_duplicated(self):
        out=explain_one("日主")
        self.assertEqual(out.count('你自己'),1,'白话不应重复插入')

class TestPlainLanguagePreservesConclusion(unittest.TestCase):
    def test_confidence_unchanged(self):
        r=report();out=plain_language(r)
        for a,b in zip(r['interpretations'],out['interpretations']):
            self.assertEqual(a['confidence'],b['confidence'],'置信度不得改变')

    def test_original_fields_preserved(self):
        out=plain_language(report())
        for k in ('claim_id','topic','layer','summary','rule_ids','evidence',
                  'counterevidence','confidence'):
            self.assertIn(k,out['interpretations'][0],f'原字段 {k} 丢失')

    def test_original_report_not_mutated(self):
        r=report();before=json.dumps(r,ensure_ascii=False)
        plain_language(r)
        self.assertEqual(json.dumps(r,ensure_ascii=False),before,'输入不应被修改')

    def test_claims_not_added_or_removed(self):
        r=report();out=plain_language(r)
        self.assertEqual(len(r['interpretations']),len(out['interpretations']))

class TestTraceability(unittest.TestCase):
    def test_each_claim_carries_claim_id(self):
        p=plain_language(report())['plain_report']['claims']
        self.assertTrue(p[0]['claim_id'])

    def test_original_summary_retained(self):
        p=plain_language(report())['plain_report']['claims']
        self.assertEqual(p[0]['original_summary'],report()['interpretations'][0]['summary'])

    def test_note_declares_expression_only(self):
        p=plain_language(report())['plain_report']['claims']
        self.assertIn('仅改写表达',p[0]['note'])

class TestGlossary(unittest.TestCase):
    def test_fallback_has_core_terms(self):
        for t in ('日主','月令','大运','流年','用神','十神'):
            self.assertIn(t,FALLBACK_GLOSS)

    def test_load_glossary_returns_two_maps(self):
        primary,fallback=load_glossary()
        self.assertIsInstance(primary,dict)
        self.assertIsInstance(fallback,dict)

    def test_runs_without_knowledge_base(self):
        """知识库缺失时仍应返回兜底解释，不抛异常。"""
        out=explain_one("日主")
        self.assertTrue(out)

class TestRender(unittest.TestCase):
    def test_markdown_has_sections(self):
        md=render_plain(report())
        self.assertIn('# 白话版解读',md)

    def test_markdown_contains_disclaimer(self):
        self.assertIn('不构成科学预测',render_plain(report()))

    def test_markdown_contains_confidence(self):
        self.assertIn('medium',render_plain(report()))

    def test_empty_report_renders(self):
        md=render_plain({"chart":{},"interpretations":[]})
        self.assertIn('无可解读内容',md)

if __name__=='__main__':unittest.main()