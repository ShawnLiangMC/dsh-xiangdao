#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Excel 五表结构：运势记录工作台（表头 + 示例行 + 公式口径 + 使用说明 + 待补齐表）。

定位
----
给深度用户的「二次加工」形态：拿到底层数据与口径，自己接着算。
与日报/速览卡的分工：那两者是**结论**，本表是**原料 + 量具** ——
表头定义字段、示例行示范填法、公式口径写清算法、待补齐表显式列出
还缺什么。绝不给一个「打开全是空」的表。

五张表
------
1. **使用说明** —— 工作台是什么、每张表干什么、怎么填、免责声明；
2. **每日记录** —— 主表：表头 + 3 行引擎实算示例（2026-04-11 三个星座）；
3. **公式口径** —— 每个计算字段的算法与 Excel 公式文本（不带 `=` 前缀，
   防公式注入；输入时自补）；
4. **汇总看板** —— **活公式**：直接引用「每日记录」做 COUNTIF /
   AVERAGEIF / SUMIF，打开即算，示例行改公式结果跟着变；
5. **待补齐表** —— 显式列出尚未补齐的字段与状态，不装作已经齐了。

设计约束
--------
* 零第三方依赖（stdlib `zipfile` 写 xlsx，见 `_xlsx.py`）；
* 示例行来自引擎实算（确定性），不是手编的假数据；
* 公式注入防护：文本单元格以 `=`/`@`/`+`/`-` 开头会被前置单引号
  （`_xlsx.safe_text`）；口径表的公式文本一律不带 `=` 前缀。

用法
----
```bash
python3 render/scripts/render_xlsx.py --out dist/fortune-workbench.xlsx
python3 render/scripts/render_xlsx.py --date 2026-04-11 --out dist/x.xlsx
```
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date, datetime
from pathlib import Path
from typing import Dict, List, Optional, Sequence

_HERE = Path(__file__).resolve().parent
_ROOT = _HERE.parent.parent
for _p in (str(_HERE), str(_ROOT / "engine" / "scripts")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import fortune_engine as FE            # noqa: E402
from _xlsx import Formula, date_value, num, write_workbook  # noqa: E402

__all__ = [
    "SIGN_CN",
    "TIER_CN",
    "build_workbook",
    "main",
]

#: 12 星座中文名（与引擎 SIGNS 顺序一致）。
SIGN_CN: Dict[str, str] = {
    "aries": "白羊座", "taurus": "金牛座", "gemini": "双子座",
    "cancer": "巨蟹座", "leo": "狮子座", "virgo": "处女座",
    "libra": "天秤座", "scorpio": "天蝎座", "sagittarius": "射手座",
    "capricorn": "摩羯座", "aquarius": "水瓶座", "pisces": "双鱼座",
}

#: 档位 → 中文（与 render_text.py 同源）。
TIER_CN: Dict[str, str] = {"high": "顺", "mid": "平", "low": "缓"}

#: 主表列定义（表头即口径，改列必须同步公式口径表）。
RECORD_HEADERS: Sequence[str] = (
    "日期", "星座", "总分", "档位", "整体", "爱情", "事业", "财运",
    "健康", "幸运色", "幸运数字", "幸运时段", "幸运方位", "速配星座",
    "当日主线", "备注",
)

#: 免责声明（与 render_text.py 同源同文）。
DISCLAIMER = "仅供娱乐与文化参考，不构成专业建议"


def _lucky_summary(card: Dict[str, object]) -> Dict[str, str]:
    """从卡片取幸运指南摘要（主表示例行）。"""
    lucky = dict(card["luckyGuide"])   # type: ignore[arg-type]
    colors = lucky.get("colors") or []
    c0 = colors[0] if colors and isinstance(colors[0], dict) else {}
    numbers = lucky.get("numbers") or []
    return {
        "color": f"{c0.get('name', '')} {c0.get('hex', '')}".strip(),
        "numbers": " ".join(str(n) for n in numbers),
        "timeWindow": str(lucky.get("timeWindow", "")),
        "direction": str(lucky.get("direction", "")),
        "matchSign": SIGN_CN.get(str(lucky.get("matchSign", "")),
                                 str(lucky.get("matchSign", ""))),
    }


def _main_thread(card: Dict[str, object]) -> str:
    """当日主线：得分最高维度的「维度·话题」。

    平分取维度序先者（引擎维度序固定），不依赖 dict 遍历序。
    """
    dims = list(card["dimensions"])     # type: ignore[arg-type]
    best: Optional[Dict[str, object]] = None
    for d in dims:
        if best is None or int(d["score"]) > int(best["score"]):  # type: ignore[arg-type]
            best = d
    assert best is not None      # noqa: S101 - 引擎保证 5 维度非空
    key = str(best["key"])
    short = {"overall": "整体", "love": "爱情", "career": "事业",
             "wealth": "财运", "health": "健康"}.get(key, key)
    return f"{short}·{best['topic']}（{best['score']}/5）"


def _record_rows(target: date) -> List[List[object]]:
    """主表行：表头 + 3 行引擎实算示例。"""
    rows: List[List[object]] = [list(RECORD_HEADERS)]
    for sign in ("aries", "cancer", "libra"):
        card = FE.build_card(target, sign)
        scores = dict(card["scores"])   # type: ignore[arg-type]
        lucky = _lucky_summary(card)
        rows.append([
            date_value(target.isoformat()),
            SIGN_CN.get(sign, sign),
            num(int(card["scoreTotal"])),     # type: ignore[arg-type]
            TIER_CN.get(str(card["tier"]), str(card["tier"])),
            num(scores["overall"]), num(scores["love"]),
            num(scores["career"]), num(scores["wealth"]),
            num(scores["health"]),
            lucky["color"], lucky["numbers"], lucky["timeWindow"],
            lucky["direction"], lucky["matchSign"],
            _main_thread(card),
            "示例行（引擎实算，可删）",
        ])
    return rows


def build_workbook(target: date) -> List[tuple]:
    """构建五张表的数据。

    Args:
        target: 示例行基准日期。

    Returns:
        `[(表名, 行数据, 列宽), ...]`，可直接交 `write_workbook()`。
    """
    # —— 1. 使用说明 ——
    usage: List[List[object]] = [
        ["生肖星座运势 · 记录工作台", ""],
        ["版本", "v2.0.0"],
        ["作者", "小浣熊肖恩"],
        ["定位", "底层数据 + 量具：自己接着算，不做结论代餐"],
        ["", ""],
        ["表名", "干什么"],
        ["每日记录", "主表。一行 = 一个星座一天。前 3 行是引擎实算示例，"
                    "可删可改；新增行请从第 5 行开始往下续（公式已按"
                    "区域留好）。"],
        ["公式口径", "每个计算字段的算法与 Excel 公式文本。公式一律不带 "
                    "= 前缀（防注入），输入时自补。"],
        ["汇总看板", "活公式表：COUNTIF / AVERAGEIF / SUMIF 直接引用"
                    "「每日记录」，改示例行公式结果跟着变。"],
        ["待补齐表", "显式列出尚未补齐的字段与状态：缺什么写什么，"
                    "不装作已经齐了。"],
        ["", ""],
        ["怎么填", "1) 在「每日记录」按列填；2) 维度分只填 1-5 的整数；"
                   "3) 总分与档位建议用公式（见公式口径），不要手填；"
                   "4) 填完看「汇总看板」的统计。"],
        ["数据来源", "运势内容由确定性引擎按日期锚点生成；同一天同一"
                    "星座两次结果一致。"],
        ["免责", DISCLAIMER],
    ]

    # —— 2. 每日记录（表头 + 示例行）——
    records = _record_rows(target)

    # —— 3. 公式口径 ——
    formulas: List[List[object]] = [
        ["字段", "口径", "Excel 公式（输入时补 = 前缀）", "注意"],
        ["总分", "五维度和", "SUM(E2:I2)",
         "正常区间 14-19；越界说明数据填错，不是运势异常"],
        ["五维均值", "总分 / 5", "AVERAGE(E2:I2)",
         "正常区间 2.8-3.8；与总分二选一，别两处各填各的"],
        ["档位", "和 >= 16 平；>= 18 顺；其余缓",
         "IF(C2>=18,\"顺\",IF(C2>=16,\"平\",\"缓\"))",
         "与引擎档位同源；手填与公式不一致时以公式为准"],
        ["记录天数", "每日记录的行数（不含表头）",
         "COUNTA(每日记录!A2:A1000)", "区域按实际行数调整"],
        ["星座出现次数", "某星座被记录的次数",
         "COUNTIF(每日记录!B:B,\"白羊座\")", "列名随主表列序"],
        ["星座平均总分", "某星座总分的均值",
         "AVERAGEIF(每日记录!B:B,\"白羊座\",每日记录!C:C)",
         "配合上方次数看，次数为 0 时均值无意义"],
        ["单维度均值", "某维度全部记录的平均",
         "AVERAGE(每日记录!E2:E1000)", "例：整体 = E 列"],
        ["最佳维度", "五维中均值最高的一列",
         "INDEX($E$1:$I$1,MATCH(MAX(AVERAGE 区域),AVERAGE 区域,0))",
         "数组公式，需按 Ctrl+Shift+Enter（旧版 Excel）"],
        ["", "", "", ""],
        ["口径说明", "总分 = 整体+爱情+事业+财运+健康，各维 1-5；"
                    "均值 = 总分/5；档位三档（顺/平/缓）与引擎一致；"
                    "相性矩阵见 report_daily.py 输出，不入本表。", "", ""],
    ]

    # —— 4. 汇总看板（活公式）——
    dash: List[List[object]] = [
        ["指标", "值", "公式口径"],
        ["记录条数", Formula("COUNTA(每日记录!A2:A1000)", len(records) - 1),
         "COUNTA(每日记录!A2:A1000)"],
        ["白羊座条数", Formula("COUNTIF(每日记录!B:B,\"白羊座\")"),
         "COUNTIF(每日记录!B:B,\"白羊座\")"],
        ["巨蟹座条数", Formula("COUNTIF(每日记录!B:B,\"巨蟹座\")"),
         "COUNTIF(每日记录!B:B,\"巨蟹座\")"],
        ["天秤座条数", Formula("COUNTIF(每日记录!B:B,\"天秤座\")"),
         "COUNTIF(每日记录!B:B,\"天秤座\")"],
        ["全体平均总分", Formula("AVERAGE(每日记录!C2:C1000)"),
         "AVERAGE(每日记录!C2:C1000)"],
        ["白羊平均总分", Formula(
            "IFERROR(AVERAGEIF(每日记录!B:B,\"白羊座\",每日记录!C:C),\"\")"),
         "IFERROR(AVERAGEIF(每日记录!B:B,\"白羊座\",每日记录!C:C),\"\")"],
        ["整体维度均值", Formula("AVERAGE(每日记录!E2:E1000)"),
         "AVERAGE(每日记录!E2:E1000)"],
        ["爱情维度均值", Formula("AVERAGE(每日记录!F2:F1000)"),
         "AVERAGE(每日记录!F2:F1000)"],
        ["事业维度均值", Formula("AVERAGE(每日记录!G2:G1000)"),
         "AVERAGE(每日记录!G2:G1000)"],
        ["财运维度均值", Formula("AVERAGE(每日记录!H2:H1000)"),
         "AVERAGE(每日记录!H2:H1000)"],
        ["健康维度均值", Formula("AVERAGE(每日记录!I2:I1000)"),
         "AVERAGE(每日记录!I2:I1000)"],
        ["", "", ""],
        ["说明", "本表全部为活公式：改「每日记录」的值，这里自动重算。"
                "预留计算区域到第 1000 行，示例行删了也不影响公式。", ""],
    ]

    # —— 5. 待补齐表 ——
    pending: List[List[object]] = [
        ["待补齐项", "所属表", "现状", "状态", "下一步"],
        ["用户生日档案", "（包外）", "未随包：属个人数据，按 PRD 不发布",
         "待用户提供", "用户在「每日记录」自行填写"],
        ["生肖/本命年字段", "每日记录", "引擎侧已有（lunar.py），主表未开列",
         "待增列", "如需要，按 lunar 输出增「生肖」列"],
        ["相性矩阵列", "每日记录", "四元素相性在日报脚本输出，未入工作台",
         "待增列", "可增「相性分」列并注明四元素口径"],
        ["周/月周期行", "每日记录", "示例仅 daily；weekly/monthly 口径相同",
         "待补示例", "用 render_text.py --period weekly 生成后粘入"],
        ["历史数据回填", "每日记录", "仅 3 行示例", "待用户回填",
         "可用 report_daily.py --days N 批量生成后导入"],
        ["图表看板", "汇总看板", "仅数值公式，无图表", "待增",
         "xlsx 图表 XML 复杂度高，按需再扩（当前够用）"],
    ]

    widths_usage = [22, 84]
    widths_record = [12, 10, 8, 8, 7, 7, 7, 7, 7, 16, 12, 12, 10, 10, 22, 18]
    widths_formula = [16, 30, 52, 40]
    widths_dash = [18, 14, 56]
    widths_pending = [20, 14, 40, 12, 36]
    return [
        ("使用说明", usage, widths_usage),
        ("每日记录", records, widths_record),
        ("公式口径", formulas, widths_formula),
        ("汇总看板", dash, widths_dash),
        ("待补齐表", pending, widths_pending),
    ]


def main(argv: Optional[Sequence[str]] = None) -> int:
    """命令行入口。

    Examples:
        python3 render/scripts/render_xlsx.py --out dist/fortune-workbench.xlsx
        python3 render/scripts/render_xlsx.py --date 2026-04-11 --out dist/x.xlsx
    """
    parser = argparse.ArgumentParser(
        prog="render_xlsx.py",
        description="Excel 五表：表头 + 示例行 + 公式口径 + 使用说明 + 待补齐表")
    parser.add_argument("--date", help="示例行基准日期 YYYY-MM-DD，默认今天")
    parser.add_argument("--out", required=True, help="输出 xlsx 路径")
    parser.add_argument("--indent", type=int, default=2)
    args = parser.parse_args(argv)

    try:
        target = (datetime.strptime(args.date, "%Y-%m-%d").date()
                  if args.date else date.today())
        sheets = build_workbook(target)
        out = write_workbook(args.out, sheets)
    except (ValueError, OSError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)},
                         ensure_ascii=False, indent=args.indent))
        return 1

    print(json.dumps({
        "ok": True,
        "out": out.name,
        "sheets": [name for name, _r, _w in sheets],
        "sheetCount": len(sheets),
        "bytes": out.stat().st_size,
        "author": "小浣熊肖恩",
    }, ensure_ascii=False, indent=args.indent))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
