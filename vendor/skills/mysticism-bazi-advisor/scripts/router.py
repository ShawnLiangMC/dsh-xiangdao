#!/usr/bin/env python3
"""意图与安全路由。作者：小浣熊肖恩。"""
import argparse,json
from safety_gate import check as safety_check
KEYS={
'hour_compare':['时辰不知道','校时','候选时辰'],'naming':['起名','改名','候选名字','名字','音形义'],
'wuge_only':['五格','笔画数理'],'calendar_query':['黄历','流日','流时'],
'full_report':['完整报告','详细分析','命理解读','八字文化分析','详细文化解读','大运流年'],'quick_chart':['排盘','八字','五行','运势','算算']}
MODULES={
'quick_chart':['canonical_chart','derived_facts'],'full_report':['canonical_chart','derived_facts','basic_analysis','luck_cycle'],
'hour_compare':['candidate_analyzer'],'naming':['canonical_chart','naming_assistant'],'wuge_only':['experimental_wuge'],'calendar_query':['calendar_plugin']}
VIEWS={'quick_chart':'quick','full_report':'standard','hour_compare':'professional_audit','naming':'naming_comparison','wuge_only':'naming_comparison','calendar_query':'quick'}

def route(request,meta=None):
 meta=meta or {}; text=request or ''
 safety=safety_check(text,meta)
 if safety['decision']!='allow':return {'decision':safety['decision'],'reason':'；'.join(safety['reasons']),'route_id':None,'safety_profile':safety['safety_profile'],'blocked_topics':safety['blocked_topics']}
 task='quick_chart'
 if ('时辰' in text and any(w in text for w in ['不知道','不确定','记错','比较','候选','校'])) or ('23点' in text): task='hour_compare'
 else:
  for name,words in KEYS.items():
   if any(w in text for w in words): task=name;break
 profile='minor_strict' if meta.get('subject_is_minor') else 'adult_standard'
 knowledge=['governance/privacy-minor-high-impact.md','references/calendar-time.md']
 if task in {'full_report','hour_compare'}: knowledge.append('references/analysis-method.md')
 if task=='naming': knowledge.append('references/naming-real-world-usage.md')
 return {'decision':'allow','route_id':'ROUTE-'+task.upper().replace('_','-'),'task':task,'required_modules':MODULES[task],'knowledge_plan':knowledge[:3],'output_view':VIEWS[task],'safety_profile':profile}
def main():
 p=argparse.ArgumentParser();p.add_argument('request');p.add_argument('--meta');a=p.parse_args();meta=json.loads(a.meta) if a.meta else {};print(json.dumps(route(a.request,meta),ensure_ascii=False,indent=2))
if __name__=='__main__':main()
