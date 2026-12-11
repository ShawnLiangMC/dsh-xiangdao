#!/usr/bin/env python3
"""技能包静态检查。作者：小浣熊肖恩。"""
import argparse,json,re,pathlib,sys,yaml
REQUIRED=["SKILL.md","README.md","LICENSE","CHANGELOG.md","manifest.json","schemas/input.schema.json","schemas/chart.schema.json","schemas/interpretation.schema.json","schemas/report.schema.json"]
JUNK={".DS_Store","Thumbs.db","__pycache__",".git"}
SENSITIVE=[re.compile(r"/Users/[^/\s]+/"),re.compile(r"[A-Za-z]:\\Users\\[^\\\s]+\\"),re.compile(r"(?i)(api[_-]?key|access[_-]?token|secret)\s*[:=]\s*['\"]?[A-Za-z0-9_-]{12,}")]
def run(root):
    root=pathlib.Path(root); errors=[]; warnings=[]
    for r in REQUIRED:
        if not (root/r).exists(): errors.append(f"缺少必需文件: {r}")
    for p in root.rglob("*"):
        if p.name in JUNK or p.suffix in {".pyc",".log",".tmp"}:
            warnings.append(f"构建时排除冗余文件: {p.relative_to(root)}")
        if p.is_file() and p.name not in {"validate_package.py","audit_upload.py"} and p.suffix.lower() in {".md",".py",".json",".yaml",".yml",".html",".txt"}:
            try: text=p.read_text(encoding="utf-8")
            except Exception: continue
            for pat in SENSITIVE:
                if pat.search(text): errors.append(f"敏感信息或私有路径: {p.relative_to(root)}")
    for p in root.rglob("*.json"):
        try: json.loads(p.read_text(encoding="utf-8"))
        except Exception as e: errors.append(f"JSON 无法解析: {p.relative_to(root)}: {e}")
    for p in list(root.rglob("*.yaml"))+list(root.rglob("*.yml")):
        try: yaml.safe_load(p.read_text(encoding="utf-8"))
        except Exception as e: errors.append(f"YAML 无法解析: {p.relative_to(root)}: {e}")
    return {"ok":not errors,"errors":sorted(set(errors)),"warnings":warnings}
if __name__=="__main__":
    ap=argparse.ArgumentParser();ap.add_argument("root");ap.add_argument("--out");a=ap.parse_args();res=run(a.root);text=json.dumps(res,ensure_ascii=False,indent=2)
    if a.out:pathlib.Path(a.out).write_text(text+"\n",encoding="utf-8")
    print(text);sys.exit(0 if res["ok"] else 1)
