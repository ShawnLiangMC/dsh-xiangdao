#!/usr/bin/env python3
"""技能包统一自检入口。作者：小浣熊肖恩。"""
import pathlib,subprocess,sys,json
ROOT=pathlib.Path(__file__).resolve().parents[1]
def run(cmd):
 p=subprocess.run(cmd,cwd=ROOT,text=True,capture_output=True);return {'ok':p.returncode==0,'stdout':p.stdout[-4000:],'stderr':p.stderr[-4000:]}
def main():
 checks={
  'package':run([sys.executable,'scripts/validate_package.py','.']),
  'tests':run([sys.executable,'-m','unittest','discover','-s','tests','-p','test_*.py']),
  'golden':run([sys.executable,'scripts/validate_golden.py']),
  'gate':run([sys.executable,'scripts/validate_gate.py']),
  'metrics':run([sys.executable,'scripts/eval_six_dim.py']),
  'upload_audit':run([sys.executable,'scripts/audit_upload.py','.'])
 }
 checks['security_equivalent']={'ok':checks['package']['ok'] and checks['upload_audit']['ok'],'stdout':'本地等价安全门禁：私有路径/凭据/冗余文件/结构解析；完整15项扫描由上架评审工具执行。','stderr':''}
 ok=all(x['ok'] for x in checks.values());print(json.dumps({'ok':ok,'checks':checks},ensure_ascii=False,indent=2));raise SystemExit(0 if ok else 1)
if __name__=='__main__':main()
