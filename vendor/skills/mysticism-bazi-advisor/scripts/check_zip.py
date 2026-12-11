#!/usr/bin/env python3
"""ZIP 结构检查。作者：小浣熊肖恩。"""
import argparse,zipfile,pathlib,json
BAD={'.DS_Store','.git','__pycache__','.pytest_cache'}
def check(path):
 with zipfile.ZipFile(path) as z:n=z.namelist()
 roots={x.split('/')[0] for x in n if x};bad=[x for x in n if any(part in BAD for part in pathlib.PurePosixPath(x).parts) or x.endswith(('.pyc','.log','.tmp','.zip'))]
 return {'ok':len(roots)==1 and not bad,'top_levels':sorted(roots),'bad_entries':bad,'file_count':len(n)}
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('zip');a=p.parse_args();r=check(a.zip);print(json.dumps(r,ensure_ascii=False,indent=2));raise SystemExit(0 if r['ok'] else 1)
