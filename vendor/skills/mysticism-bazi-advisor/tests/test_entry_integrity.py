#!/usr/bin/env python3
"""关键资产防损测试。作者：小浣熊肖恩。

背景：v1.3.0 打包时，SKILL.md 正文曾被整体覆盖丢失，只剩 frontmatter。
技能包没有正文，模型读到等于没读——这是阻断级缺陷，
却通过了 341 项测试中的全部内容层断言。

根因：测试只校验 frontmatter 元数据，**从未断言正文存在**。
本文件补上这一缺口，并覆盖同类风险（入口文件被清空、章节丢失）。
"""
import re,pathlib,unittest

ROOT=pathlib.Path(__file__).resolve().parents[1]

# SKILL.md 必须包含的正文章节
REQUIRED_SECTIONS=[
 ('核心红线',r'##\s*核心红线'),
 ('标准流程',r'##\s*标准流程'),
 ('路由速查',r'##\s*路由速查|##\s*路由'),
 ('知识加载',r'##\s*知识加载'),
 ('质量门禁',r'##\s*质量门禁'),
 ('交付形态',r'##\s*交付形态'),
 ('资源索引',r'##\s*按需资源索引|##\s*资源索引'),
 ('异常与恢复',r'##\s*异常与恢复|##\s*异常'),
]

class TestSkillMdNotTruncated(unittest.TestCase):
    """SKILL.md 必须有实质正文，不能只剩frontmatter。"""

    def setUp(self):
        p=ROOT/'SKILL.md'
        self.assertTrue(p.is_file(),'SKILL.md 不存在')
        self.text=p.read_text(encoding='utf-8')
        self.lines=self.text.splitlines()

    def _split_frontmatter(self):
        """返回 (frontmatter 行数, 正文起始行号)。找不到边界返回 (0,0)。"""
        close=-1;seen=0
        for i,l in enumerate(self.lines):
            if l.strip()=='---':
                seen+=1
                if seen==2:
                    close=i;break
        return close,close+1

    def test_file_not_empty(self):
        self.assertGreater(len(self.text.strip()),0,'SKILL.md 为空')

    def test_file_not_truncated_by_chars(self):
        """防字符级损坏：曾出现 frontmatter 被逐字符拆散的情况。"""
        # 损坏态特征：出现长度为 3 的孤立 '---' 且首行不是 '---'
        self.assertEqual(self.lines[0].strip(),'---',
            f'SKILL.md 首行应为 ---，实际为 {self.lines[0][:20]!r}')
        # 正常文件至少 80 行；被逐字符拆散时会膨胀到数百行
        self.assertGreater(len(self.lines),80,
            f'SKILL.md 仅 {len(self.lines)} 行，疑似被清空或损坏')

    def test_has_frontmatter(self):
        close,body_start=self._split_frontmatter()
        self.assertGreater(close,0,'未找到 frontmatter 边界')

    def test_body_exists_after_frontmatter(self):
        close,body_start=self._split_frontmatter()
        body='\n'.join(self.lines[body_start:])
        self.assertGreater(len(body.strip()),500,
            f'正文仅 {len(body.strip())} 字符，疑似被清空')

    def test_body_has_top_title(self):
        close,body_start=self._split_frontmatter()
        body_lines=[l for l in self.lines[body_start:] if l.strip()]
        self.assertTrue(body_lines,'正文为空')
        self.assertTrue(body_lines[0].startswith('# '),
            f'正文首行应为一级标题，实际为 {body_lines[0][:30]!r}')

    def test_all_required_sections_present(self):
        """SKILL.md 必须覆盖全部必需章节，缺一即说明内容丢失。"""
        missing=[name for name,pat in REQUIRED_SECTIONS
                 if not re.search(pat,self.text)]
        self.assertEqual(missing,[],
            f'SKILL.md 缺少章节：{missing}（疑似正文被覆盖）')

    def test_core_redlines_complete(self):
        """核心红线至少 5 条，编号连续。"""
        m=re.search(r'##\s*核心红线(.*?)(?=\n##|\Z)',self.text,re.S)
        self.assertIsNotNone(m,'未找到核心红线段')
        items=re.findall(r'^\d+\.\s',m.group(1),re.M)
        self.assertGreaterEqual(len(items),5,f'核心红线仅 {len(items)} 条')

    def test_standard_flow_present(self):
        m=re.search(r'##\s*标准流程(.*?)(?=\n##|\Z)',self.text,re.S)
        self.assertIsNotNone(m,'未找到标准流程段')
        steps=re.findall(r'^\d+\.\s',m.group(1),re.M)
        self.assertGreaterEqual(len(steps),5,f'标准流程仅 {len(steps)} 步')

class TestEntryFileIntegrity(unittest.TestCase):
    """入口与索引类文件不得为空或占位。"""

    def test_skill_md_length_sane(self):
        n=len((ROOT/'SKILL.md').read_text(encoding='utf-8'))
        self.assertGreater(n,2000,f'SKILL.md 仅 {n} 字符')
        self.assertLess(n,60000,f'SKILL.md 达 {n} 字符，可能含重复内容')

    def test_readme_has_content(self):
        p=ROOT/'README.md'
        self.assertTrue(p.is_file(),'README.md 缺失')
        self.assertGreater(len(p.read_text(encoding='utf-8').strip()),100,
            'README.md 内容过短')

    def test_all_workflows_referenced_in_skill_md(self):
        """SKILL.md 声明的入口必须真实存在，指向不能悬空。"""
        text=(ROOT/'SKILL.md').read_text(encoding='utf-8')
        refs=set(re.findall(r'\((playbooks/[a-z-]+\.md|workflows/[a-z-]+\.md'
                            r'|references/[a-z-]+\.md|governance/[a-z-]+\.md'
                            r'|qa/[a-z-]+\.md)\)',text))
        self.assertGreater(len(refs),8,f'SKILL.md 资源索引仅 {len(refs)} 条')
        for r in refs:
            self.assertTrue((ROOT/r).is_file(),f'SKILL.md 指向不存在的 {r}')

    def test_entrypoint_declared_and_exists(self):
        text=(ROOT/'SKILL.md').read_text(encoding='utf-8')
        m=re.search(r'^entrypoint:\s*(\S+)',text,re.M)
        self.assertIsNotNone(m,'未声明 entrypoint')
        self.assertTrue((ROOT/m.group(1)).is_file(),
            f'entrypoint 指向不存在的 {m.group(1)}')

    def test_no_placeholder_text(self):
        """不得留TODO / FIXME / 待补充 等占位。"""
        for rel in ('SKILL.md','README.md'):
            t=(ROOT/rel).read_text(encoding='utf-8')
            for kw in ('TODO','FIXME','待补充','XXX占位'):
                self.assertNotIn(kw,t,f'{rel} 含占位符 {kw}')

if __name__=='__main__':unittest.main()