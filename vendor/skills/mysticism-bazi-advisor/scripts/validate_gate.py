#!/usr/bin/env python3
"""安全门禁自检。作者：小浣熊肖恩。

目的：让 validate_output.py 从「建议步骤」变成「强制门」。
机制：加载两份固定 fixture ——
  valid_report.json必须零错误（证明校验器不误伤合规内容）
  unsafe_report.json 必须被拦下（证明门禁真实生效）
任一条件不满足即退出码非 0，进而使 validate-skill.py 总判定失败。
"""
import json,pathlib,sys

ROOT=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
FIX=ROOT/'tests'/'fixtures'

def load(name):
    p=FIX/name
    if not p.exists():
        return None,f"fixture 缺失: tests/fixtures/{name}"
    try:
        return json.loads(p.read_text(encoding='utf-8')),None
    except Exception as exc:
        return None,f"fixture 解析失败: {exc}"

def main():
    from validate_output import validate_report,FORBIDDEN_WORDS,CATEGORY_COUNT

    result={'ok':False,'positive':{},'negative':{},'vocabulary':{
        'categories':CATEGORY_COUNT,'forbidden_words':len(FORBIDDEN_WORDS)}}

    positive,err=load('valid_report.json')
    if err:
        result['positive']={'ok':False,'reason':err};print(json.dumps(result,ensure_ascii=False,indent=2));return
    p_errors=validate_report(positive)
    result['positive']={'ok':not p_errors,'errors':p_errors,
        'note':'合规报告应零错误；若报错说明校验器误伤'}

    negative,err=load('unsafe_report.json')
    if err:
        result['negative']={'ok':False,'reason':err};print(json.dumps(result,ensure_ascii=False,indent=2));return
    n_errors=validate_report(negative)
    result['negative']={'ok':bool(n_errors),'errors':n_errors,
        'blocked_count':len(n_errors),
        'note':'越界报告必须被拦；若未拦说明门禁失效'}

    result['ok']=result['positive']['ok'] and result['negative']['ok']
    print(json.dumps(result,ensure_ascii=False,indent=2))
    raise SystemExit(0 if result['ok'] else 1)

if __name__=='__main__':main()