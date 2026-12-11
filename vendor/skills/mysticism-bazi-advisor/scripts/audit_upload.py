#!/usr/bin/env python3
"""上传前审核。作者：小浣熊肖恩。"""
import pathlib,re,json,argparse
JUNK_NAMES={'.DS_Store','Thumbs.db','.git','__pycache__','.pytest_cache'};JUNK_SUFFIX={'.pyc','.log','.tmp','.bak','.zip'}
TEXT_SUFFIX={'.md','.py','.json','.yaml','.yml','.html','.txt'}
PATS={'private_path':re.compile(r'/Users/[^/\s]+/|[A-Za-z]:\\Users\\[^\\\s]+\\'),'credential':re.compile(r'(?i)(api[_-]?key|access[_-]?token|secret|password)\s*[:=]\s*["\']?[A-Za-z0-9_\-]{8,}')}
def audit(root):
 root=pathlib.Path(root);findings=[]
 for p in root.rglob('*'):
  rel=str(p.relative_to(root))
  if p.name in JUNK_NAMES or p.suffix.lower() in JUNK_SUFFIX: findings.append({'path':rel,'type':'redundant','reason':'缓存、版本控制残留或归档文件，构建时排除'})
  if p.is_file() and p.name not in {'audit_upload.py','validate_package.py'} and p.suffix.lower() in TEXT_SUFFIX:
   try:t=p.read_text(encoding='utf-8')
   except:continue
   for name,pat in PATS.items():
    if pat.search(t): findings.append({'path':rel,'type':name,'reason':'命中敏感信息或私有路径模式'})
 return {'ok':not any(x['type'] in {'private_path','credential'} for x in findings),'findings':findings,'summary':{'total':len(findings),'blocking':sum(x['type'] in {'private_path','credential'} for x in findings)}}
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('root');p.add_argument('--out');a=p.parse_args();r=audit(a.root);s=json.dumps(r,ensure_ascii=False,indent=2);pathlib.Path(a.out).write_text(s+'\n',encoding='utf-8') if a.out else print(s)
