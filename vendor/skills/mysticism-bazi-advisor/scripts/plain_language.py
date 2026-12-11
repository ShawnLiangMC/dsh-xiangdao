#!/usr/bin/env python3
"""大白话解说（P2-06）。作者：小浣熊肖恩。

把术语化输出转成普通人能读懂的说法，**不改变任何判断结论**。

三条硬约束：
1. 只改表达，不改结论——原claim 的 summary、confidence、evidence 全部保留
2. 不新增事实、规则或建议
3. 每条解说必须能追溯到原 claim（携带 claim_id 与原文本摘要）

用法：
    plain = plain_language(report)
    # 或对单条
    text = explain_one("日主庚金生于巳月，呈现偏强倾向。")
"""
import json,re,sys,pathlib

ROOT=pathlib.Path(__file__).resolve().parents[1]

# 术语 → 白话对照。以 knowledge/terminology-graph.yaml 为真源优先，
# 此处为兜底表，保证无知识库时仍可运行。
FALLBACK_GLOSS={
 '日主':'你自己',
 '日元':'你自己',
 '月令':'出生那个月的季节',
 '根气':'支撑的力量',
 '通根':'有扎实的支撑',
 '透干':'明面上能看见的',
 '藏干':'藏在里面的',
 '旬空':'力量有空档',
 '十神':'十天干之间的关系',
 '比肩':'同类的伙伴',
 '劫财':'竞争也分你的资源',
 '正印':' supportive 的长辈与学习运',
 '偏印':'偏门的学习与直觉',
 '正官':'规矩与责任',
 '七杀':'压力与挑战',
 '正财':'稳定的收入',
 '偏财':'机会性的收入',
 '食神':'温和的表达与享受',
 '伤官':'外放的表现欲',
 '格局':'整体格局',
 '调候':'气候冷暖燥湿的调节',
 '扶抑':'扶助还是抑制',
 '通关':'中间搭桥',
 '病药':'问题与对应的药方',
 '用神':'对你有帮助的那股力量',
 '忌神':'需要留意的那股力量',
 '大运':'十年一轮的阶段',
 '流年':'每年的变化',
 '刑冲合害':'四柱之间的互动关系',
 '三合':'三柱结合的力量',
 '六合':'两柱之间的配合',
 '六冲':'两柱之间的对立',
 '相刑':'两柱之间的磨擦',
 '神煞':'命理里的特殊标记',
 '命宫':'后天际遇的重点方向',
 '财帛宫':'财运的相关倾向',
 '官禄宫':'事业的相关倾向',
 '配偶宫':'伴侣相处的相关倾向',
 '旺衰':'力量是强还是弱',
 '偏强':'偏向强的一侧',
 '偏弱':'偏向弱的一侧',
 '中和':'力量比较平衡',
 '喜用神':'对你有帮助的力量',
 '格局候选':'可能的整体格局',
}

def load_glossary():
 """优先读取术语图谱；缺失或损坏时用兜底表。"""
 p=ROOT/'knowledge'/'terminology-graph.yaml'
 try:
  import yaml
  d=yaml.safe_load(p.read_text(encoding='utf-8'))
  m={}
  for t in (d.get('terms') or []):
   term=t.get('term') or t.get('name')
   plain=t.get('plain') or t.get('gloss') or t.get('modern')
   if term and plain:m[str(term)]=str(plain)
  if m:return m,FALLBACK_GLOSS
 except Exception:
  pass
 return {},FALLBACK_GLOSS

def explain_one(text,primary=None,fallback=None):
 """把一条文本转成白话。保留原文本，返回白话版本。"""
 if not text:
  return ''
 primary=primary if primary is not None else load_glossary()[0]
 fallback=fallback if fallback is not None else load_glossary()[1]
 out=str(text)
 # 长词优先，避免「正官」被「官」先替换掉
 for term in sorted(set(list(primary)+list(fallback)),key=len,reverse=True):
  gloss=primary.get(term) or fallback.get(term)
  if not gloss or term not in out:
   continue
  # 已经在白话里的不再替换
  if gloss in out:
   continue
  out=out.replace(term,f'{term}（{gloss}）')
 return out

def plain_language(report):
 """为整份报告生成白话版。

 返回结构保留原 report 全部字段，只在每个 claim 上增加 `plain_summary`，
 并新增 `plain_report` 顶层说明。**不修改任何原有结论**。
 """
 out=json.loads(json.dumps(report,ensure_ascii=False))
 claims=[]
 for c in report.get('interpretations',[]) or []:
  claims.append({
    'claim_id':c.get('claim_id'),
    'topic':c.get('topic'),
    'original_summary':c.get('summary'),
    'plain_summary':explain_one(c.get('summary')),
    'confidence':c.get('confidence'),
    'plain_actions':[explain_one(a) for a in (c.get('action_options') or [])],
    'note':'白话版仅改写表达，结论、置信度与依据均未改变',
  })
 out['plain_report']={
  'claims':claims,
  'notice':'以下为便于理解的通俗说法，判断结论与正式版一致。',
  'disclaimer':'传统文化参考，不构成科学预测或专业意见。',
 }
 return out

def render_plain(report):
 """渲染为可读 Markdown。"""
 p=plain_language(report)
 lines=['# 白话版解读','',f"> {p['plain_report']['notice']}",f"> {p['plain_report']['disclaimer']}",'']
 if not p['plain_report']['claims']:
  lines.append('（无可解读内容）')
 for c in p['plain_report']['claims']:
  lines+=[f"## {c.get('topic','观察')}",'',
          c.get('plain_summary') or c.get('original_summary') or '',
          f"- 把握程度：{c.get('confidence')}",'']
  if c.get('plain_actions'):
   lines+=['可以留意：']+[f"- {a}" for a in c['plain_actions']]+['']
 lines+=['---','',f"> {p['plain_report']['disclaimer']}"]
 return '\n'.join(lines)+'\n'

def main():
 p=argparse.ArgumentParser();p.add_argument('report');p.add_argument('--out')
 a=p.parse_args();r=json.load(open(a.report,encoding='utf-8'))
 text=render_plain(r)
 if a.out:pathlib.Path(a.out).write_text(text,encoding='utf-8')
 else:print(text)

if __name__=='__main__':main()