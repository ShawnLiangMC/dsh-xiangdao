#!/usr/bin/env python3
"""版本一致性校验与发布打包。作者：小浣熊肖恩。

版本号**只从 SKILL.md frontmatter 读取**，其余文件一律由本脚本同步。
这样避免手工改漏——过去就出现过 SKILL.md 升到 1.3.0、manifest 停在 1.2.0、
CHANGELOG 还写 1.1.0 的不一致。

用法
----
    python3 scripts/version_sync.py --check     # 只校验，不修改
    python3 scripts/version_sync.py --sync      # 把 manifest/CHANGELOG 同步到 frontmatter
    python3 scripts/version_sync.py --package   # 同步后打包并验证

约定
----
* zip 文件名带版本号：<name>-v<MAJOR>.<MINOR>.<PATCH>.zip
* 包内目录名**不带**版本号，须与 frontmatter name 完全一致（否则 PKG004阻断）
"""
import argparse,json,pathlib,re,shutil,subprocess,sys,zipfile
from pathlib import Path

ROOT=pathlib.Path(__file__).resolve().parents[1]

def read_version():
    """唯一版本真源：SKILL.md frontmatter。"""
    raw=(ROOT/'SKILL.md').read_text(encoding='utf-8')
    m=re.search(r'^version:\s*["\']?([0-9]+\.[0-9]+\.[0-9]+[0-9A-Za-z.+-]*)',raw,re.M)
    if not m:
        raise SystemExit('SKILL.md frontmatter 未找到合法 version')
    return m.group(1)

def read_name():
    raw=(ROOT/'SKILL.md').read_text(encoding='utf-8')
    m=re.search(r'^name:\s*["\']?([a-z0-9-]+)',raw,re.M)
    if not m:
        raise SystemExit('SKILL.md frontmatter 未找到合法 name')
    return m.group(1)

def sync_manifest(version):
    p=ROOT/'manifest.json'
    data=json.loads(p.read_text(encoding='utf-8'))
    before=data.get('version')
    data['version']=version
    if data.get('license')!='MIT-0':
        data['license']='MIT-0'
    p.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    return before,version

def sync_changelog(version):
    """确保 CHANGELOG 顶部有该版本条目；没有则提示而非编造内容。"""
    p=ROOT/'CHANGELOG.md'
    text=p.read_text(encoding='utf-8')
    top=re.search(r'^##\s+([0-9]+\.[0-9]+\.[0-9]+)',text,re.M)
    if not top or top.group(1)==version:
        return True,None
    return False,top.group(1)

def build_zip(name,version,outdir=None):
    """打包并做解压验证。包内目录名不带版本号。"""
    out=pathlib.Path(outdir) if outdir else ROOT.parent
    zip_path=out/f'{name}-v{version}.zip'
    if zip_path.exists():
        zip_path.unlink()
    with zipfile.ZipFile(zip_path,'w',zipfile.ZIP_DEFLATED) as z:
        for p in sorted(ROOT.rglob('*')):
            if not p.is_file():
                continue
            rel=p.relative_to(ROOT)
            if any(x in rel.parts for x in ('__pycache__','.git')):
                continue
            if p.suffix=='.pyc' or p.name=='.DS_Store' or p.name.endswith('.artifact.json'):
                continue
            z.write(p,str(Path(name)/rel))
    return zip_path

def verify_zip(zip_path,name):
    """解压到临时目录，比对内容并跑一次包内自检。"""
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        with zipfile.ZipFile(zip_path) as z:
            z.extractall(td)
        extracted=pathlib.Path(td)/name
        if not extracted.is_dir():
            raise SystemExit(f'包内目录名应为 {name}')
        src=sorted(str(p.relative_to(ROOT)) for p in ROOT.rglob('*')
                   if p.is_file() and '__pycache__' not in p.parts
                   and p.suffix!='.pyc' and not p.name.endswith('.artifact.json'))
        got=sorted(str(p.relative_to(extracted)) for p in extracted.rglob('*') if p.is_file())
        if src!=got:
            only_src=set(src)-set(got); only_zip=set(got)-set(src)
            raise SystemExit(f'解压内容与源目录不一致\n  仅源目录:{sorted(only_src)}\n  仅压缩包:{sorted(only_zip)}')
        r=subprocess.run([sys.executable,'scripts/validate-skill.py'],
                         cwd=extracted,capture_output=True,text=True)
        return len(got),r.returncode==0

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--check',action='store_true')
    ap.add_argument('--sync',action='store_true')
    ap.add_argument('--package',action='store_true')
    ap.add_argument('--outdir')
    a=ap.parse_args()

    version=read_version();name=read_name()
    manifest=json.loads((ROOT/'manifest.json').read_text(encoding='utf-8'))
    mv=manifest.get('version')
    changelog_ok,changelog_top=sync_changelog(version)

    report={'name':name,'version':version,
            'manifest_version':mv,
            'manifest_match':mv==version,
            'changelog_match':changelog_ok,
            'zip_name':f'{name}-v{version}.zip',
            'package_dir':name}
    if not a.check or a.sync or a.package:
        if a.sync or a.package:
            before,after=sync_manifest(version)
            report['manifest_synced']={'from':before,'to':after}
            report['manifest_match']=True
    if not changelog_ok:
        report['changelog_warning']=(
            f'CHANGELOG 顶部为 {changelog_top}，与 frontmatter {version} 不一致。'
            '请人工补写该版本条目——本脚本不代写变更内容。')

    ok=report['manifest_match'] and changelog_ok
    report['ok']=ok

    if a.package:
        zip_path=build_zip(name,version,a.outdir)
        count,passed=verify_zip(zip_path,name)
        report['zip_path']=str(zip_path)
        report['zip_files']=count
        report['zip_selfcheck_passed']=passed
        report['ok']=ok and passed

    print(json.dumps(report,ensure_ascii=False,indent=2))
    raise SystemExit(0 if report['ok'] else 1)

if __name__=='__main__':main()