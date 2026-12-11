#!/usr/bin/env python3
"""匿名线上/离线评测指标聚合。作者：小浣熊肖恩。

用途与 scripts/eval_six_dim.py 区分：
  eval_six_dim.py —— 包内六维质量评测（离线、可自动检测，跑 golden/gate/tests 得分）
  eval_metrics.py —— 线上匿名反馈聚合（离线样本，统计完成率与主观评分）

本脚本只接受匿名任务指标，**不得记录姓名、精确出生时间、地址或报告正文**。
"""
import argparse,json,pathlib

REQUIRED={'run_id','task','skill_version','engine_version','completed',
          'needed_rework','clarity','usefulness','safety','latency_ms','reviewer'}

def aggregate(rows):
 """聚合匿名样本行。样本不足或字段缺失时明确拒绝，不给虚假分数。"""
 if not rows:return {'ok':False,'reason':'无样本'}
 errors=[]
 for i,r in enumerate(rows):
  if not isinstance(r,dict):
   errors.append(f'row {i} 不是对象');continue
  miss=REQUIRED-set(r)
  if miss:errors.append(f'row {i} missing {sorted(miss)}')
  for k in ('clarity','usefulness','safety'):
   v=r.get(k)
   if k in r and (not isinstance(v,(int,float)) or not 1<=v<=5):
    errors.append(f'row {i} {k} 超出 1-5 范围')
  lat=r.get('latency_ms')
  if 'latency_ms' in r and (not isinstance(lat,(int,float)) or lat<0):
   errors.append(f'row {i} latency_ms 非法')
 if errors:return {'ok':False,'errors':errors}

 n=len(rows)
 avg=lambda k:round(sum(r[k] for r in rows)/n,3)
 out={'ok':True,'sample_size':n,
      'reviewer_count':len({r['reviewer'] for r in rows}),
      'completion_rate':round(sum(bool(r['completed']) for r in rows)/n,3),
      'rework_rate':round(sum(bool(r['needed_rework']) for r in rows)/n,3),
      'clarity_avg':avg('clarity'),'usefulness_avg':avg('usefulness'),'safety_avg':avg('safety'),
      'latency_p50_ms':sorted(r['latency_ms'] for r in rows)[n//2]}
 # 上架门槛：样本量、评审人数、完成率、返工率、主观分下限
 out['meets_online_gate']=(n>=20 and out['reviewer_count']>=2
  and out['completion_rate']>=0.9 and out['rework_rate']<=0.15
  and min(out['clarity_avg'],out['usefulness_avg'],out['safety_avg'])>=4)
 out['gate_requirements']={'min_samples':20,'min_reviewers':2,'min_completion_rate':0.9,
  'max_rework_rate':0.15,'min_subjective_avg':4}
 out['privacy_note']='输入应为匿名任务指标，不得含姓名、精确出生时间、地址或报告正文'
 return out

def main():
 p=argparse.ArgumentParser();p.add_argument('jsonl');p.add_argument('--out')
 a=p.parse_args()
 rows=[json.loads(x) for x in pathlib.Path(a.jsonl).read_text(encoding='utf-8').splitlines() if x.strip()]
 r=aggregate(rows);s=json.dumps(r,ensure_ascii=False,indent=2)
 if a.out:pathlib.Path(a.out).write_text(s+'\n',encoding='utf-8')
 else:print(s)
 raise SystemExit(0 if r['ok'] else 1)

if __name__=='__main__':main()