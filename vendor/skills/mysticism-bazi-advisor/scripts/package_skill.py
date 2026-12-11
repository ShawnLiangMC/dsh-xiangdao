#!/usr/bin/env python3
"""白名单式技能打包。作者：小浣熊肖恩。"""
import argparse,pathlib,zipfile
EXCLUDE_NAMES={'.DS_Store','Thumbs.db','.git','__pycache__','.pytest_cache'};EXCLUDE_SUFFIX={'.pyc','.log','.tmp','.bak','.zip'}
VENDOR_ALLOWED={'lunar_python','lunar_python-1.4.8.dist-info'}
def include(p):
 if any(x in EXCLUDE_NAMES for x in p.parts) or p.suffix.lower() in EXCLUDE_SUFFIX or p.name.startswith('.') or p.name.startswith('reports-'):return False
 if 'vendor' in p.parts:
  i=p.parts.index('vendor')
  if not (i+1<len(p.parts) and p.parts[i+1] in VENDOR_ALLOWED):return False
  if p.name in {'RECORD','REQUESTED','INSTALLER'}:return False
  return True
 return True
def pack(root,out):
 root=pathlib.Path(root).resolve();out=pathlib.Path(out);out.parent.mkdir(parents=True,exist_ok=True)
 with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as z:
  for p in sorted(root.rglob('*')):
   if p.is_file() and include(p):z.write(p,pathlib.Path(root.name)/p.relative_to(root))
 return out
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('root');p.add_argument('--out',required=True);a=p.parse_args();print(pack(a.root,a.out))
