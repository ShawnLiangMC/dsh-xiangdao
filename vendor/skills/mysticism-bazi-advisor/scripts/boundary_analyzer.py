#!/usr/bin/env python3
"""输入边界分析。作者：小浣熊肖恩。"""
def analyze(normalized):
 issues=[]; candidates=[]
 if normalized.get('time_precision')=='unknown': issues.append('unknown_hour');candidates.append('three_pillars')
 if normalized.get('day_boundary_sect')=='compare': issues.append('day_boundary_profile');candidates+=['early_zi','late_zi']
 if normalized.get('solar_time_policy') in {'apply','compare'} and not normalized.get('birth_place',{}).get('longitude'):
  issues.append('missing_longitude')
 if not normalized.get('timezone'): issues.append('missing_timezone')
 return {'is_boundary_case':bool(issues),'issues':issues,'candidate_modes':sorted(set(candidates)),'can_produce_unique_chart':not issues}
