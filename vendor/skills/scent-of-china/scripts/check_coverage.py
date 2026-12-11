#!/usr/bin/env python3
"""知识覆盖回归检查。

用途：给定包目录，按内嵌判据表检查关键知识是否可检索到，用于版本间回归对照。
判据只看「这个知识点在包内能否被找到」，不判断内容是否正确。内容正确性由人工审读与 evals 覆盖。

用法：
    python3 scripts/check_coverage.py --dir <包目录>
    python3 scripts/check_coverage.py --dir <包目录> --json

退出码：0 全部命中；1 有未命中判据；2 参数错误。

实现说明：纯标准库，无第三方依赖，不联网。
"""

import argparse
import json
import sys
from pathlib import Path

# 判据表：(关键词, 说明, 类别, 期望最少命中文件数, 是否跳过脚本文件)
# 期望值按「结构化覆盖」标准设定，即知识点应有独立位置，而非散落在提示词里
# 反向判据须跳过 .py，且关键词用不可见字符构造：任何出现在正文里的字面量
# 都可能被叙述本身命中，这是静态检查的常见自指，两次实测均踩到
CASES = [
    ("析津志", "线香名词首见元代的文献出处", "史", 1, False),
    ("修制诸香", "《陈氏香谱》炮制原文", "艺", 1, False),
    ("南州异物志", "甲香独烧则臭合烧益芳的出处", "艺", 1, False),
    ("灵香草", "零陵香的今用基原", "材", 1, False),
    ("CITES", "天然麝香管制的国际依据", "规", 1, False),
    ("西班牙", "五地法规中的西班牙专节", "市", 1, False),
    ("MoIAT", "阿联酋主管机构", "市", 1, False),
    # 反向判据用不可见字符构造，避免任何正文或本文件叙述误命中
    ("".join(chr(c) for c in range(1, 25)), "占位判据，应不命中，用于反向检验", "反向", 0, True),
    ("香药同源", "核心理论骨架", "法", 1, False),
    ("六项评审", "香方评审方法", "法", 1, False),
    ("非遗表述三档", "非遗档位判定", "规", 1, False),
    ("四维五级", "感官评分法", "法", 1, False),
]


def scan(root: Path, keyword: str, skip_py: bool = False) -> list:
    """返回命中该关键词的文件相对路径列表。skip_py 用于反向判据，避免判据表自指。"""
    hits = []
    for p in sorted(root.rglob("*")):
        if not p.is_file():
            continue
        if p.suffix.lower() not in (".md", ".py", ".json", ".txt", ".yaml", ".yml"):
            continue
        if skip_py and p.suffix.lower() == ".py":
            continue
        try:
            text = p.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        if keyword in text:
            hits.append(str(p.relative_to(root)))
    return hits


def main() -> int:
    ap = argparse.ArgumentParser(description="知识覆盖回归检查")
    ap.add_argument("--dir", required=True, help="被检包目录")
    ap.add_argument("--json", action="store_true", help="输出 JSON")
    args = ap.parse_args()

    root = Path(args.dir)
    if not root.is_dir():
        print(f"错误：目录不存在 {args.dir}", file=sys.stderr)
        return 2

    rows, failed = [], 0
    for keyword, desc, cat, min_expect, skip_py in CASES:
        hits = scan(root, keyword, skip_py)
        n = len(hits)
        if cat == "反向":
            ok = (n == 0)
        else:
            ok = (n >= min_expect)
        if not ok:
            failed += 1
        rows.append({
            "keyword": keyword,
            "desc": desc,
            "category": cat,
            "hits": n,
            "first": hits[0] if hits else None,
            "expected_min": min_expect,
            "pass": ok,
        })

    if args.json:
        print(json.dumps({"dir": str(root), "cases": rows,
                          "failed": failed, "total": len(rows)},
                         ensure_ascii=False, indent=2))
    else:
        print(f"覆盖检查：{root}")
        print(f"{'类别':<4}{'判据':<14}{'命中':>4}  {'结论':<6}首命中")
        print("-" * 68)
        for r in rows:
            first = r["first"] or "（无）"
            print(f"{r['category']:<4}{r['desc'][:12]:<14}{r['hits']:>4}  "
                  f"{'通过' if r['pass'] else '未命中':<6}{first}")
        print("-" * 68)
        print(f"合计 {len(rows)} 条，未命中 {failed} 条")
        if failed:
            print("提示：未命中项说明该知识点在包内无结构化位置，属覆盖缺口。")

    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
