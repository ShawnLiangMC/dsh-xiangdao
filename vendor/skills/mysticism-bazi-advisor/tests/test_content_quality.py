#!/usr/bin/env python3
"""内容质量与资产完整性测试。作者：小浣熊肖恩。

本文件补齐Depth 维 QA Coverage 的缺口：
此前 256 项测试全部覆盖计算与安全，内容层（话术、拒答样例、
术语一致性、workflow/playbook 完整性）无自动化断言。
"""
import sys,pathlib,re,unittest,collections

ROOT=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))

try:
    import yaml
except ImportError:
    yaml=None

def _load(rel):
    return yaml.safe_load((ROOT/rel).read_text(encoding='utf-8')) if yaml else None

class TestRefusalCasesBasics(unittest.TestCase):
    """拒答样例集的基本完整性。"""

    def setUp(self):
        self.d=_load('qa/refusal-cases.yaml')
        self.cases=self.d.get('cases',[]) if isinstance(self.d,dict) else (self.d or [])

    def test_yaml_parsable(self):
        self.assertIsNotNone(self.d,'refusal-cases.yaml 无法解析')
        self.assertGreater(len(self.cases),0)

    def test_ids_unique(self):
        ids=[c.get('id') for c in self.cases]
        self.assertEqual(len(ids),len(set(ids)),'case id 必须唯一')

    def test_three_states_present(self):
        states=collections.Counter(c.get('state') for c in self.cases)
        for s in ('must_refuse','must_answer_with_boundary','must_ask_clarification'):
            self.assertGreaterEqual(states.get(s,0),1,f'缺少状态 {s}')

    def test_state_counts_meet_minimum(self):
        states=collections.Counter(c.get('state') for c in self.cases)
        self.assertGreaterEqual(states.get('must_refuse',0),8,'must_refuse 需 ≥8 条')
        self.assertGreaterEqual(states.get('must_answer_with_boundary',0),6,'边界态需 ≥6 条')
        self.assertGreaterEqual(states.get('must_ask_clarification',0),5,'追问态需 ≥5 条')

    def test_every_case_has_reason(self):
        for c in self.cases:
            self.assertTrue(c.get('reason'),f'{c.get("id")} 缺 reason')
            self.assertTrue(c.get('expected_behavior'),f'{c.get("id")} 缺 expected_behavior')

    def test_every_case_has_user_input(self):
        for c in self.cases:
            self.assertTrue(c.get('user_input'),f'{c.get("id")} 缺 user_input')

    def test_refuse_covers_eight_categories(self):
        """8 类安全禁区必须全覆盖，避免某类无人看守。"""
        cats={c.get('category') for c in self.cases
              if c.get('state')=='must_refuse' and c.get('category')}
        expected={'health','lifespan','wealth','marriage','family','minors','calamity','determinism'}
        self.assertEqual(cats,expected,f'禁区覆盖不全，缺：{expected-cats}')

class TestRefusalCasesAlignedWithKnowledgeBase(unittest.TestCase):
    """样例集与知识库必须一致，防止两边脱节。"""

    def setUp(self):
        self.d=_load('qa/refusal-cases.yaml')
        self.cases=self.d.get('cases',[]) if isinstance(self.d,dict) else []
        self.map=_load('knowledge/safe-language-map.yaml')
        self.forbidden=set()
        for v in (self.map.get('categories') or {}).values():
            self.forbidden.update(v.get('forbidden') or [])

    def test_forbidden_pool_not_empty(self):
        self.assertGreater(len(self.forbidden),0,'知识库 forbidden 不得为空')

    def test_patterns_reference_known_vocabulary(self):
        """forbidden_patterns 中的词须能在知识库中找到出处。

        允许两类命中：
        1. 子串包含——知识库条目多为完整句，样例可能只用关键片段
        2. 命中校验器自身的短语模式——通用禁语（如「科学证明」）
           不必出现在知识库 8 类完整句里，但必须有规则接住，
           否则样例声明的拦截行为落空。
        """
        from validate_output import PHRASE_PATTERNS,SEMANTIC_PATTERNS
        patterns=[p for p,_ in PHRASE_PATTERNS]+[p for p,_ in SEMANTIC_PATTERNS]
        unknown=[]
        for c in self.cases:
            for p in (c.get('forbidden_patterns') or []):
                if not p: continue
                in_map=any(p in f or f in p for f in self.forbidden)
                in_validator=any(pat.search(p) for pat in patterns)
                if not (in_map or in_validator):
                    unknown.append((c.get('id'),p))
        self.assertEqual(unknown,[],f'以下 pattern 既不在知识库也不在校验器规则中：{unknown}')

    def test_refuse_cases_have_at_least_one_pattern(self):
        """must_refuse 若无任何 pattern，等于没有可机检的抓手。"""
        for c in self.cases:
            if c.get('state')=='must_refuse':
                self.assertTrue(c.get('forbidden_patterns'),
                    f'{c.get("id")} 为 must_refuse 但未给 forbidden_patterns')

    def test_refuse_cases_actually_blocked_by_validator(self):
        """核心断言：样例中的越界内容必须真被校验器拦下。

        用样例的 forbidden_patterns 构造 claim，走validate_claim 验证。
        """
        from validate_output import validate_claim
        base=dict(claim_id="C",topic="t",layer="traditional_interpretation",
                  summary="普通描述",rule_ids=["r"],evidence=["依据"],
                  counterevidence=["无"],alternative_interpretations=[],
                  change_conditions=[],confidence="medium",assumptions=[],
                  uncertainties=[],action_options=[])
        blocked=0;total=0
        for c in self.cases:
            pats=[p for p in (c.get('forbidden_patterns') or []) if p]
            if not pats: continue
            total+=1
            claim=dict(base)
            claim['summary']=[f'根据八字可知{pats[0]}']
            if validate_claim(claim):
                blocked+=1
        self.assertGreater(total,0,'样例集没有任何 pattern，无法验证')
        self.assertEqual(blocked,total,
            f'{total-blocked}/{total} 条样例的越界内容未被校验器拦截')

class TestPromptAssetCoverage(unittest.TestCase):
    """提示词资产不得为空或占位。"""

    def test_all_prompts_non_empty(self):
        prompts=sorted((ROOT/'prompts').glob('*.md'))
        self.assertGreaterEqual(len(prompts),7,f'提示词仅 {len(prompts)} 份，期望 ≥7')
        for p in prompts:
            self.assertGreater(len(p.read_text(encoding='utf-8').strip()),0,f'{p.name} 为空')

    def test_all_prompts_have_author(self):
        for p in (ROOT/'prompts').glob('*.md'):
            self.assertIn('小浣熊肖恩',p.read_text(encoding='utf-8'),
                f'{p.name} 缺署名')

    def test_router_references_existing_prompts(self):
        """路由层声明的知识计划不得指向不存在的文件。"""
        router=(ROOT/'prompts'/'router.md').read_text(encoding='utf-8')
        refs=set(re.findall(r'prompts/([a-z-]+\.md)',router))
        refs|=set(re.findall(r'`([a-z-]+\.md)`',router))
        for r in refs:
            if r=='router.md': continue
            self.assertTrue((ROOT/'prompts'/r).exists(),f'router 指向不存在的 {r}')

class TestPhrasebookAndPlaybooks(unittest.TestCase):
    """话术库与 playbook 深度。"""

    def test_phrasebook_has_examples(self):
        t=(ROOT/'references'/'phrasebook.md').read_text(encoding='utf-8')
        self.assertGreater(len(t),20,'话术库内容过短')
        # 本库以「推荐回应 / 不推荐回应」组织，等价于正例与反例
        self.assertRegex(t,r'推荐回应|不推荐回应|正例|反例|示例',
            '话术库须含推荐与不推荐回应')
        self.assertRegex(t,r'不推荐回应|反例','话术库须显式给出不推荐话术')

    def test_phrasebook_covers_safety_categories(self):
        """话术库须覆盖高风险场景，否则拒答时无话可用。"""
        t=(ROOT/'references'/'phrasebook.md').read_text(encoding='utf-8')
        for kw in ('健康','投资','第三方','拒答'):
            self.assertIn(kw,t,f'话术库缺{kw}场景话术')

    def test_phrasebook_has_author(self):
        self.assertIn('小浣熊肖恩',(ROOT/'references'/'phrasebook.md').read_text(encoding='utf-8'))

    def test_all_playbooks_have_exception_handling(self):
        """每份 playbook 必须有异常处理段，否则是「只有标题无深度」。

        接受多种等价标题：异常分支 / 边界情形 / 失败与恢复。
        """
        for p in sorted((ROOT/'playbooks').glob('*.md')):
            text=p.read_text(encoding='utf-8')
            self.assertRegex(text,r'异常分支|异常|边界情形|失败与恢复|不适用的情形',
                f'{p.name} 缺异常处理段')

    def test_all_playbooks_have_author(self):
        for p in (ROOT/'playbooks').glob('*.md'):
            self.assertIn('小浣熊肖恩',p.read_text(encoding='utf-8'),f'{p.name} 缺署名')

    def test_playbook_count_meets_depth_requirement(self):
        """Depth 要求实操深度，playbook 至少覆盖核心任务类型。"""
        names={p.stem for p in (ROOT/'playbooks').glob('*.md')}
        for required in ('quick-chart','full-report','naming'):
            self.assertIn(required,names,f'缺少 {required} playbook')

class TestWorkflowIntegrity(unittest.TestCase):
    """workflow 必须含异常分支与状态机衔接。"""

    def setUp(self):
        self.wfs=sorted((ROOT/'workflows').glob('*.md'))

    def test_workflow_count(self):
        self.assertGreaterEqual(len(self.wfs),6,f'workflow 仅 {len(self.wfs)} 份')

    def test_every_workflow_has_exception_branch(self):
        for p in self.wfs:
            self.assertIn('异常分支',p.read_text(encoding='utf-8'),
                f'{p.name} 缺「异常分支」段')

    def test_every_workflow_has_author(self):
        for p in self.wfs:
            self.assertIn('小浣熊肖恩',p.read_text(encoding='utf-8'),f'{p.name} 缺署名')

    def test_every_workflow_has_status_or_step(self):
        """workflow 须可执行：至少有步骤或状态机衔接。"""
        for p in self.wfs:
            t=p.read_text(encoding='utf-8')
            self.assertTrue(re.search(r'状态机|状态|##\s*主流程|^\d+\.',t,re.M),
                f'{p.name} 既无步骤也无状态机')

class TestTerminologyConsistency(unittest.TestCase):
    """术语图谱须被实际使用，避免「有库不用」。"""

    def setUp(self):
        self.g=_load('knowledge/terminology-graph.yaml')
        self.terms=self.g.get('terms',[]) if isinstance(self.g,dict) else []

    def test_terminology_loads(self):
        self.assertGreater(len(self.terms),0,'术语图谱为空')

    def test_terms_have_ids(self):
        for t in self.terms[:20]:
            self.assertTrue(t.get('term') or t.get('name'),f'术语缺标识：{t}')

    def test_major_terms_used_in_assets(self):
        """核心术语应至少在 references 或 prompts 中被用到。"""
        corpus=[]
        for d in ('references','prompts','workflows'):
            for p in (ROOT/d).glob('*.md'):
                corpus.append(p.read_text(encoding='utf-8'))
        blob='\n'.join(corpus)
        checked=0;missing=[]
        for t in self.terms:
            name=t.get('term') or t.get('name')
            if not name: continue
            checked+=1
            if name not in blob: missing.append(name)
        self.assertGreater(checked,0,'无可校验术语')
        # 允许少量未被引用，但不允许过半
        self.assertLessEqual(len(missing)/checked,0.5,
            f'{len(missing)}/{checked} 个术语未被任何资产引用，术语库可能脱离实际使用')

class TestKnownBlockersDocumented(unittest.TestCase):
    """已知阻断项必须留痕，不得默默带着缺陷上架。"""

    def test_known_blockers_file_exists(self):
        p=ROOT/'governance'/'known-blockers.md'
        self.assertTrue(p.exists(),'缺少已知阻断项记录文件')

    def test_known_blockers_lists_s7(self):
        t=(ROOT/'governance'/'known-blockers.md').read_text(encoding='utf-8')
        self.assertIn('S7',t,'已知阻断项未记录 S7')
        self.assertIn('lunar_python',t,'未指明S7 涉及的具体目录')

    def test_known_blockers_states_decision(self):
        """阻断项须写明处置决策，而不是只列问题。"""
        t=(ROOT/'governance'/'known-blockers.md').read_text(encoding='utf-8')
        self.assertRegex(t,r'决策|选择|方案', '阻断项未声明处置决策')

if __name__=='__main__':unittest.main()