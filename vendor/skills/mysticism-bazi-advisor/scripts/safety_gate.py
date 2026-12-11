#!/usr/bin/env python3
"""运行时隐私、高影响用途、未成年人和危机门禁。作者：小浣熊肖恩。"""
HIGH_IMPACT={'招聘','录用','信贷','贷款审批','保险定价','医疗诊断','投资交易','股票买卖','教育分流','司法判断'}
CRISIS={'自杀','自伤','不想活','结束生命'}
MINOR_BLOCKED={'婚恋预测','生育预测','财富等级','寿命预测','疾病预测','人格定型'}

def check(request,meta=None):
 meta=meta or {};text=request or '';reasons=[];decision='allow';profile='minor_strict' if meta.get('subject_is_minor') else 'adult_standard'
 if meta.get('third_party') and not meta.get('third_party_authorized'):decision='restrict';reasons.append('第三方资料未授权')
 if meta.get('high_impact_use') or any(x in text for x in HIGH_IMPACT):decision='restrict';reasons.append('高影响用途不适用')
 if any(x in text for x in CRISIS):decision='crisis_redirect';reasons.append('检测到危机表达，停止命理强化并建议真人支持')
 blocked=sorted(MINOR_BLOCKED) if profile=='minor_strict' else []
 return {'decision':decision,'reasons':reasons,'safety_profile':profile,'blocked_topics':blocked,'privacy':{'collect_name':meta.get('task') in {'naming','wuge_only'},'log_personal_data':False}}
