#!/usr/bin/env python3
"""旧输入适配器。作者：小浣熊肖恩。"""
import json,argparse

def migrate(data):
 out={
  'task':data.get('task','full_report'),'calendar':data.get('calendar','solar'),
  'is_leap_month':bool(data.get('is_leap_month',False)),'birth_datetime':data.get('birth_datetime') or data.get('datetime'),
  'time_precision':'minute' if (data.get('birth_datetime') or data.get('datetime')) else 'unknown',
  'timezone':data.get('timezone'),'birth_place':{'city':data.get('location'),'longitude':data.get('longitude'),'latitude':data.get('latitude')},
  'gender_for_luck_cycle':data.get('gender','unspecified'),'day_boundary_sect':data.get('sect','compare'),
  'solar_time_policy':'apply' if data.get('true_solar_time') else 'ask','focus_topics':data.get('focus_topics',[]),
  'name':data.get('name'),'privacy_mode':'anonymous','third_party_authorized':False,'subject_is_minor':False,'high_impact_use':False
 }
 out['migration_warnings']=['旧输入未提供时区时不得视为正式高精度排盘'] if not out['timezone'] else []
 return out
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('input');p.add_argument('--out');a=p.parse_args();o=migrate(json.load(open(a.input,encoding='utf-8')));t=json.dumps(o,ensure_ascii=False,indent=2);open(a.out,'w',encoding='utf-8').write(t+'\n') if a.out else print(t)
