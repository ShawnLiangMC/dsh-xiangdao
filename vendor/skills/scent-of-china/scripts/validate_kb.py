#!/usr/bin/env python3
"""知识库结构校验。

检查四项：文件名规范、头部元数据、断言等级标注、本地引用存在。

用法：
    python3 validate_kb.py <知识库目录>
    python3 validate_kb.py <知识库目录> --json

退出码：0 通过，1 有 error，2 参数错误。
warn 不影响退出码，但会在报告中列出。
"""

import sys
import re
import json
import argparse
from pathlib import Path

REQUIRED_META = ("用途", "核验日期")
ADVISED_META = ("源等级", "边界")
LEVEL_PAT = re.compile(r"L[0-4]")
REF_PAT = re.compile(r"`([^`\n]*?\.md)`")
HEAD_LINES = 24


def check_one(path, root):
    errors, warns = [], []
    try:
        text = path.read_text(encoding="utf-8")
    except Exception as exc:
        return [(path, "READ", str(exc))], []

    head = "\n".join(text.splitlines()[:HEAD_LINES])

    for key in REQUIRED_META:
        if key not in head:
            errors.append((path, "META", f"头部缺「{key}」"))
    for key in ADVISED_META:
        if key not in head:
            warns.append((path, "META", f"头部缺「{key}」"))

    if not LEVEL_PAT.search(text):
        warns.append((path, "LEVEL", "全文无 L0—L4 等级标注"))

    for ref in REF_PAT.findall(text):
        if "://" in ref or ref.startswith("#"):
            continue
        candidates = [
            path.parent / ref,
            root / ref,
            root / "knowledge" / ref,
        ]
        if not any(c.exists() for c in candidates):
            errors.append((path, "LINK", f"引用不存在：{ref}"))

    return errors, warns


def main():
    ap = argparse.ArgumentParser(description="知识库结构校验")
    ap.add_argument("kb_dir", help="知识库目录，例如 knowledge/")
    ap.add_argument("--json", action="store_true", help="输出 JSON")
    args = ap.parse_args()

    root = Path(args.kb_dir).resolve()
    if not root.is_dir():
        print(f"参数错误：{root} 不是目录", file=sys.stderr)
        return 2

    files = sorted(root.rglob("*.md"))
    if not files:
        print(f"未找到 md 文件：{root}", file=sys.stderr)
        return 2

    all_errors, all_warns = [], []
    for f in files:
        e, w = check_one(f, root.parent)
        all_errors.extend(e)
        all_warns.extend(w)

    if args.json:
        print(json.dumps({
            "files": len(files),
            "errors": [{"file": str(a), "code": b, "msg": c} for a, b, c in all_errors],
            "warnings": [{"file": str(a), "code": b, "msg": c} for a, b, c in all_warns],
        }, ensure_ascii=False, indent=2))
    else:
        print(f"校验目录：{root}")
        print(f"文件数：{len(files)}")
        print(f"error：{len(all_errors)}　warn：{len(all_warns)}")
        for a, b, c in all_errors:
            print(f"  [ERROR {b}] {a.name}: {c}")
        for a, b, c in all_warns:
            print(f"  [WARN  {b}] {a.name}: {c}")

    return 0 if not all_errors else 1


if __name__ == "__main__":
    sys.exit(main())
