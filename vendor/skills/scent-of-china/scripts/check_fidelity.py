#!/usr/bin/env python3
"""八项保真比对。

改写前后逐项对照：数字、单位、归因、否定、范围、条件、时间关系、立场。
任一项出现差异即判不通过。

用法：
    python3 check_fidelity.py before.md after.md
    python3 check_fidelity.py before.md after.md --json

退出码：0 无差异，1 有差异，2 参数错误。

边界说明：本脚本做特征级比对，不做语义理解。
数字与单位的遗漏可查，改写导致的语义反转需人工复核。
"""

import sys
import re
import json
import argparse
from pathlib import Path

NUM_PAT = re.compile(r"\d+(?:\.\d+)?")
CN_NUM_PAT = re.compile(r"([一二三四五六七八九十百千两半]+)\s*(两|钱|分|克|毫升|升|寸|尺|支|片|枚)")
UNIT_WORDS = ("两", "钱", "分", "克", "千克", "毫升", "升", "寸", "尺", "厘米", "毫米",
              "摄氏度", "度", "小时", "分钟", "天", "年", "个月", "%", "％")
NEG_WORDS = ("不", "无", "未", "非", "否", "没有", "不得", "禁止", "免")
RANGE_WORDS = ("全部", "所有", "均", "皆", "都", "多数", "大部分", "部分", "少数",
               "有些", "个别", "至少", "至多", "不超过", "不少于")
COND_WORDS = ("若", "如果", "假如", "前提", "条件", "除非", "只有", "一旦", "当")
TIME_WORDS = ("之前", "之后", "以前", "以后", "先", "后", "同时", "期间",
              "初期", "中期", "末期", "当时", "此后", "此前")
STANCE_WORDS = ("存疑", "待考", "一般认为", "学界", "公认", "确定", "证实", "推测",
                "可能", "或许", "据传", "相传", "不成立", "需修正")
ATTRIB_PAT = re.compile(r"(据[^，。；\s]{1,12})|(引自[^，。；\s]{1,12})|(《[^》]{1,20}》)")


def extract(text):
    feats = {}
    feats["数字"] = sorted(NUM_PAT.findall(text)
                          + [f"{a}{b}" for a, b in CN_NUM_PAT.findall(text)])
    feats["单位"] = sorted({u for u in UNIT_WORDS if u in text})
    feats["归因"] = sorted({m[0] or m[1] or m[2] for m in ATTRIB_PAT.findall(text)})
    for name, words in (("否定", NEG_WORDS), ("范围", RANGE_WORDS),
                        ("条件", COND_WORDS), ("时间关系", TIME_WORDS),
                        ("立场", STANCE_WORDS)):
        feats[name] = sorted({w for w in words if w in text})
    return feats


def diff(before, after):
    rows = []
    for key in before:
        b, a = before[key], after[key]
        if b == a:
            rows.append((key, "一致", "", ""))
            continue
        only_b = [x for x in b if x not in a]
        only_a = [x for x in a if x not in b]
        rows.append((key, "差异", only_b, only_a))
    return rows


def main():
    ap = argparse.ArgumentParser(description="八项保真比对")
    ap.add_argument("before", help="改写前文件")
    ap.add_argument("after", help="改写后文件")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    p1, p2 = Path(args.before), Path(args.after)
    for p in (p1, p2):
        if not p.is_file():
            print(f"参数错误：找不到 {p}", file=sys.stderr)
            return 2

    fb = extract(p1.read_text(encoding="utf-8"))
    fa = extract(p2.read_text(encoding="utf-8"))
    rows = diff(fb, fa)

    bad = [r for r in rows if r[1] == "差异"]

    if args.json:
        print(json.dumps({
            "before": str(p1), "after": str(p2),
            "result": "pass" if not bad else "fail",
            "items": [{"项": a, "判定": b, "仅原文有": c, "仅改后有": d} for a, b, c, d in rows],
        }, ensure_ascii=False, indent=2))
    else:
        print(f"比对：{p1.name} → {p2.name}")
        print(f"{'项':<8}{'判定':<8}{'仅原文有'}")
        for a, b, c, d in rows:
            flag = "OK  " if b == "一致" else "DIFF"
            extra = ""
            if c:
                extra += f" 原文:{'/'.join(c)}"
            if d:
                extra += f" 改后:{'/'.join(d)}"
            print(f"{flag} {a:<8}{extra}")
        print()
        if bad:
            print(f"结论：不通过，{len(bad)} 项存在差异，须退回核对。")
        else:
            print("结论：通过，八项未检出差异。语义层面仍需人工复核。")

    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
