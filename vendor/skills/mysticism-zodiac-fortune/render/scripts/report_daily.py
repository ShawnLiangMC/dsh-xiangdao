#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""12 星座日报：一日纵览 + 相性矩阵（确定性，非随机）。

定位
----
「今天 12 个星座各自什么状态」的一屏答案。与速览卡的分工：速览卡是
**单点深读**（一个星座的五维展开），日报是**横向对照**（12 星座一
行一个，外加焦点星座的相性矩阵）。

确定性口径
----------
所有运势内容来自 `fortune_engine.build_card()`（sha256 锚点确定性，
门禁 1 已证同日同星座字节级一致）。相性矩阵是**静态约定数据**：
四元素相生关系（火风相生、土水相生、同元素次之），与日期无关。
本模块自身不引入任何随机源。

元素数据单一来源
----------------
星座元素解析自 `knowledge/signs/*.md` 的 Core Attributes 表
（`| Element | Water |` 行）—— 不另抄一份。改档案即改日报，
不会两处不一致。

用法
----
```bash
python3 render/scripts/report_daily.py --date 2026-04-11
python3 render/scripts/report_daily.py --date 2026-04-11 --sign cancer
python3 render/scripts/report_daily.py --date 2026-04-11 --days 7
python3 render/scripts/report_daily.py --date 2026-04-11 --format json
```
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

_HERE = Path(__file__).resolve().parent
_ROOT = _HERE.parent.parent
for _p in (str(_ROOT / "engine" / "scripts"),):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import fortune_engine as FE            # noqa: E402

__all__ = [
    "SIGN_CN",
    "ELEMENT_CN",
    "ELEMENT_RELATION",
    "sign_elements",
    "compatibility",
    "build_daily_report",
    "render_markdown",
    "render_json",
    "main",
]

#: 12 星座中文名（与引擎 SIGNS 顺序一致）。
SIGN_CN: Dict[str, str] = {
    "aries": "白羊座", "taurus": "金牛座", "gemini": "双子座",
    "cancer": "巨蟹座", "leo": "狮子座", "virgo": "处女座",
    "libra": "天秤座", "scorpio": "天蝎座", "sagittarius": "射手座",
    "capricorn": "摩羯座", "aquarius": "水瓶座", "pisces": "双鱼座",
}

#: 元素英文 → 中文（knowledge/signs/*.md 用英文，报告用中文）。
ELEMENT_CN: Dict[str, str] = {
    "Fire": "火", "Earth": "土", "Air": "风", "Water": "水",
}

#: 维度 key → 卡面短名（日报表格列宽优先，不带 emoji）。
DIM_SHORT: Dict[str, str] = {
    "overall": "整体", "love": "爱情", "career": "事业",
    "wealth": "财运", "health": "健康",
}

#: 档位 → 中文（与 render_text.py / visual-system.json 同源）。
TIER_CN: Dict[str, str] = {"high": "顺", "mid": "平", "low": "缓"}

#: 相性约定（四元素关系，静态数据）。
#:
#: 90 = 相生（火风、土水）：节奏互补，沟通成本低；
#: 85 = 同元素：习性一致，也容易放大同一个短板；
#: 55/50 = 相克（火土、火水等）：节奏差异大，需把预期说清楚。
#: 键为无序对 —— 查询时正反序都试（见 `compatibility()`）。
ELEMENT_RELATION: Dict[Tuple[str, str], int] = {
    ("火", "火"): 85, ("火", "风"): 90, ("火", "土"): 55, ("火", "水"): 50,
    ("土", "土"): 85, ("土", "水"): 90, ("土", "风"): 55,
    ("风", "风"): 85, ("风", "水"): 55,
    ("水", "水"): 85,
}

#: 相性默认分（矩阵未覆盖的组合，如缺失元素数据时）。
DEFAULT_COMPAT = 60

#: 表格里的「元素未知」占位符。
#:
#: 早先写的是 `—`（U+2014 单个），作为空值占位本身不算错，但它是**用户可见
#: 输出**里的破折号，且与「AI 味文案」的观感同源。改用 `?` 有个额外好处：
#: 它一眼就能和「有值」区分，且不会让人误读成「这里是省略号 / 后文略」。
#: 门禁 12 按渲染输出判红，故这一处必须改；注释与 docstring 里的破折号不受
#: 影响（那是给维护者看的，不是给用户看的）。
EMPTY_CELL = "?"

#: 相性评语档位。
_COMPAT_NOTES = (
    (85, "元素相生或同元素，节奏合拍"),
    (60, "需要磨合，靠规则而非默契"),
    (0, "节奏差异大，建议把预期说清楚"),
)

#: 免责短声明（与 render_text.py 同源同文）。
DISCLAIMER_SHORT = "仅供娱乐与文化参考，不构成专业建议"

#: knowledge/signs/*.md 的 Element 行：`| Element | Water |`。
_ELEMENT_RE = re.compile(r"^\|\s*Element\s*\|\s*([A-Za-z]+)\s*\|", re.M)


def sign_elements() -> Dict[str, str]:
    """解析 12 星座的元素（单一来源：knowledge/signs/*.md）。

    文件缺失或行缺失时该星座元素记为 `""` —— **不猜**：相性矩阵对
    未知元素走默认分并在报告里标注，好过悄悄填一个可能错的值。

    Returns:
        `{sign_slug: 元素中文}`；解析失败的星座值为空串。
    """
    out: Dict[str, str] = {}
    for sign in FE.SIGNS:
        md = _ROOT / "knowledge" / "signs" / f"{sign}.md"
        element = ""
        try:
            match = _ELEMENT_RE.search(md.read_text(encoding="utf-8"))
            if match:
                element = ELEMENT_CN.get(match.group(1).strip(), "")
        except (OSError, UnicodeDecodeError):
            element = ""
        out[sign] = element
    return out


def compatibility(element_a: str, element_b: str) -> int:
    """两元素相性分（无序对，正反序都查）。

    Args:
        element_a: 甲方元素（中文）。
        element_b: 乙方元素（中文）。

    Returns:
        相性分 0-100；任一方元素未知（空串）时返回默认分。
    """
    if not element_a or not element_b:
        return DEFAULT_COMPAT
    return (ELEMENT_RELATION.get((element_a, element_b))
            or ELEMENT_RELATION.get((element_b, element_a))
            or DEFAULT_COMPAT)


def _compat_note(score: int) -> str:
    """相性分 → 评语。"""
    for threshold, note in _COMPAT_NOTES:
        if score >= threshold:
            return note
    return _COMPAT_NOTES[-1][1]


def _main_thread(dims: Sequence[Dict[str, object]]) -> Tuple[str, str, int]:
    """取当日「主线」：得分最高维度的（维度短名, 话题, 分数）。

    平分按维度序取先者 —— 引擎维度序固定（overall/love/career/
    wealth/health），故结果确定，不依赖 dict 遍历序。
    """
    best: Optional[Dict[str, object]] = None
    for d in dims:
        if best is None or int(d["score"]) > int(best["score"]):  # type: ignore[arg-type]
            best = d
    assert best is not None      # noqa: S101 - 引擎保证 5 维度非空
    key = str(best["key"])
    return (DIM_SHORT.get(key, key), str(best["topic"]), int(best["score"]))  # type: ignore[arg-type]


def build_daily_report(target: date, focus_sign: Optional[str] = None,
                       days: int = 1) -> Dict[str, object]:
    """构建 12 星座日报数据。

    Args:
        target: 基准日期。
        focus_sign: 焦点星座 slug（相性矩阵用）；None 时不出矩阵。
        days: 纵览天数（1-31）。1 时出单日详情；>1 时出
            日期 × 12 星座的分数矩阵。

    Returns:
        日报数据字典。
    """
    if not 1 <= days <= 31:
        raise ValueError(f"days 需在 1-31 之间，收到 {days}")
    elements = sign_elements()

    overview: List[Dict[str, object]] = []
    cards: Dict[str, Dict[str, object]] = {}
    for sign in FE.SIGNS:
        card = FE.build_card(target, sign)
        cards[sign] = card
        dims = list(card["dimensions"])   # type: ignore[arg-type]
        label, topic, score = _main_thread(dims)
        overview.append({
            "sign": sign,
            "signCn": SIGN_CN.get(sign, sign),
            "element": elements.get(sign, ""),
            "scoreTotal": int(card["scoreTotal"]),   # type: ignore[arg-type]
            "tier": str(card["tier"]),
            "tierCn": TIER_CN.get(str(card["tier"]), str(card["tier"])),
            "threadLabel": label,
            "threadTopic": topic,
            "threadScore": score,
        })

    matrix: List[Dict[str, object]] = []
    if focus_sign:
        focus_element = elements.get(focus_sign, "")
        for other in FE.SIGNS:
            score = compatibility(focus_element, elements.get(other, ""))
            matrix.append({
                "sign": other,
                "signCn": SIGN_CN.get(other, other),
                "element": elements.get(other, ""),
                "compat": score,
                "note": ("同星座，节奏一致但也容易放大同一个短板"
                         if other == focus_sign else _compat_note(score)),
            })

    multi_day: List[Dict[str, object]] = []
    if days > 1:
        for i in range(days):
            d = target + timedelta(days=i)
            row: Dict[str, object] = {
                "date": d.isoformat(),
                "weekdayCn": "一二三四五六日"[d.weekday()],
                "totals": {},
            }
            totals = row["totals"]        # type: ignore[assignment]
            for sign in FE.SIGNS:
                card = FE.build_card(d, sign)
                totals[sign] = int(card["scoreTotal"])   # type: ignore[arg-type]
            multi_day.append(row)

    return {
        "$schema": "fortune_daily_report/v2",
        "date": target.isoformat(),
        "weekdayCn": "一二三四五六日"[target.weekday()],
        "days": days,
        "focusSign": focus_sign,
        "focusSignCn": SIGN_CN.get(focus_sign or "", ""),
        "elements": elements,
        "overview": overview,
        "compatMatrix": matrix,
        "multiDay": multi_day,
        "disclaimer": DISCLAIMER_SHORT,
        "author": "小浣熊肖恩",
    }


def render_markdown(report: Dict[str, object]) -> str:
    """日报数据 → 聊天用 Markdown。

    Args:
        report: `build_daily_report()` 的输出。

    Returns:
        Markdown 文本。
    """
    lines: List[str] = [
        f"# 12 星座日报 · {report['date']} 星期{report['weekdayCn']}",
        "",
        "| 星座 | 元素 | 总分 | 档位 | 今日主线 |",
        "| --- | --- | --- | --- | --- |",
    ]
    for row in report["overview"]:        # type: ignore[index]
        lines.append(
            f"| {row['signCn']} | {row['element'] or EMPTY_CELL} "
            f"| {row['scoreTotal']}/25 | {row['tierCn']} "
            f"| {row['threadLabel']}·{row['threadTopic']}"
            f"（{row['threadScore']}/5） |"
        )

    if report["compatMatrix"]:
        lines += [
            "",
            f"## 相性矩阵 · {report['focusSignCn']}",
            "",
            "| 对方星座 | 元素 | 相性分 | 说明 |",
            "| --- | --- | --- | --- |",
        ]
        for row in report["compatMatrix"]:   # type: ignore[index]
            lines.append(
                f"| {row['signCn']} | {row['element'] or EMPTY_CELL} "
                f"| {row['compat']} | {row['note']} |"
            )

    if report["multiDay"]:
        lines += ["", "## 多日总分矩阵", "", "| 日期 | " +
                  " | ".join(SIGN_CN[s] for s in FE.SIGNS) + " |",
                  "| --- " + "| --- " * len(FE.SIGNS) + "|"]
        for row in report["multiDay"]:       # type: ignore[index]
            totals = row["totals"]           # type: ignore[index]
            cells = " | ".join(str(totals[s]) for s in FE.SIGNS)  # type: ignore[index]
            lines.append(f"| {row['date']} 周{row['weekdayCn']} | {cells} |")

    lines += [
        "",
        f"口径：总分 = 五维度和（14-19 为正常区间）；主线 = 当日得分"
        f"最高维度；相性按四元素约定（相生 90 / 同元素 85 / 需磨合 60"
        f" / 差异大 50-55）。",
        f"{report['disclaimer']} · {report['author']}",
    ]
    return "\n".join(lines)


def render_json(report: Dict[str, object]) -> str:
    """日报数据 → JSON 文本。

    Args:
        report: `build_daily_report()` 的输出。

    Returns:
        JSON 文本（ensure_ascii=False，缩进 2）。
    """
    return json.dumps(report, ensure_ascii=False, indent=2)


def main(argv: Optional[Sequence[str]] = None) -> int:
    """命令行入口。

    Examples:
        python3 render/scripts/report_daily.py --date 2026-04-11
        python3 render/scripts/report_daily.py --date 2026-04-11 --sign cancer
        python3 render/scripts/report_daily.py --date 2026-04-11 --days 7
    """
    parser = argparse.ArgumentParser(
        prog="report_daily.py",
        description="12 星座日报（确定性 + 相性矩阵，纯 stdlib）")
    parser.add_argument("--date", help="日期 YYYY-MM-DD，默认今天")
    parser.add_argument("--sign", default=None,
                        help="焦点星座 slug（相性矩阵）；缺省不出矩阵")
    parser.add_argument("--days", type=int, default=1,
                        help="纵览天数 1-31，默认 1（单日详情）")
    parser.add_argument("--format", default="md", choices=("md", "json"))
    parser.add_argument("--out", default=None, help="输出文件；缺省打印")
    parser.add_argument("--indent", type=int, default=2)
    args = parser.parse_args(argv)

    try:
        target = (datetime.strptime(args.date, "%Y-%m-%d").date()
                  if args.date else date.today())
        if args.sign and args.sign not in FE.SIGNS:
            raise FE.FortuneError(
                "SIGN_INVALID",
                f"星座 {args.sign!r} 不在 12 星座内",
                "可选：" + "、".join(FE.SIGNS))
        report = build_daily_report(target, args.sign, args.days)
    except (FE.FortuneError, ValueError) as exc:
        detail = exc.to_dict() if isinstance(exc, FE.FortuneError) \
            else {"error": str(exc)}
        print(json.dumps({"ok": False, "error": detail},
                         ensure_ascii=False, indent=args.indent))
        return 1

    text = render_markdown(report) if args.format == "md" \
        else render_json(report)
    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text + "\n", encoding="utf-8")
        print(json.dumps({"ok": True, "out": out.name,
                          "format": args.format,
                          "author": "小浣熊肖恩"},
                         ensure_ascii=False, indent=args.indent))
    else:
        print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
