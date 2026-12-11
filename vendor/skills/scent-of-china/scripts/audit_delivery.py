#!/usr/bin/env python3
"""交付对账。

扫描输出目录，核对四件事：上场声明、事实清单、断言等级、数据缺口清单。
另核对交接单八字段是否齐备。

用法：
    python3 audit_delivery.py --dir output/
    python3 audit_delivery.py --dir output/ --json

退出码：0 全部齐备，1 有缺项，2 参数错误。

边界说明：本脚本只查要素是否存在，不判断内容是否正确。
要素齐而内容错，仍需人工审。
"""

import sys
import re
import json
import argparse
from pathlib import Path

CHECKS = {
    "上场声明": re.compile(r"expert_set\s*="),
    "事实清单": re.compile(r"事实清单"),
    "断言等级": re.compile(r"L[0-4]"),
    "数据缺口清单": re.compile(r"数据缺口"),
}

HANDOFF_FIELDS = ("task_id", "input_paths", "source_refs", "deliverable_paths",
                  "acceptance", "status", "blockers", "next_owner")


def audit_file(path):
    text = path.read_text(encoding="utf-8")
    missing = [name for name, pat in CHECKS.items() if not pat.search(text)]
    handoff = [f for f in HANDOFF_FIELDS if f not in text]
    return missing, handoff


def main():
    ap = argparse.ArgumentParser(description="交付对账")
    ap.add_argument("--dir", required=True, help="待对账的输出目录")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    root = Path(args.dir)
    if not root.is_dir():
        print(f"参数错误：{root} 不是目录", file=sys.stderr)
        return 2

    files = sorted(root.rglob("*.md"))
    if not files:
        print(f"目录内无 md 文件：{root}", file=sys.stderr)
        return 2

    report, failed = [], 0
    for f in files:
        missing, handoff = audit_file(f)
        ok = not missing
        if not ok:
            failed += 1
        report.append({
            "file": str(f.relative_to(root)),
            "ok": ok,
            "missing": missing,
            "handoff_missing": handoff,
        })

    if args.json:
        print(json.dumps({
            "dir": str(root), "files": len(files), "failed": failed, "items": report,
        }, ensure_ascii=False, indent=2))
    else:
        print(f"对账目录：{root}")
        print(f"文件数：{len(files)}　不齐：{failed}")
        print()
        print(f"{'文件':<34}{'结果':<10}{'缺项'}")
        for r in report:
            flag = "齐备" if r["ok"] else "缺项"
            miss = "、".join(r["missing"]) if r["missing"] else "无"
            print(f"{r['file']:<34}{flag:<10}{miss}")
        print()
        if failed:
            print(f"结论：{failed} 个文件要素不齐，标未完成，不代写补齐。")
        else:
            print("结论：四要素齐备。内容正确性仍需人工审。")

    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
