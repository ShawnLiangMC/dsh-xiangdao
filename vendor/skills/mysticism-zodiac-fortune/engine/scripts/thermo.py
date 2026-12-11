#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""节气 · 干支 · 五行：基于 `astro.py` 的确定性推算。

职责边界
--------
* **不重复实现天文算法** —— 全部委托 `astro.py`（架构 L1 内部依赖方向）。
* 节气时刻实时求解，不读外部万年历数据文件；`data/solar-terms.json` 仅作
  落盘审计与交叉校验用（由 `dump_solar_terms()` 生成）。

零第三方依赖、零网络调用。
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date, datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

import astro  # noqa: E402
import lunar  # noqa: E402

__all__ = [
    "SOLAR_TERM_DEGREES",
    "WUXING_SHENGKE",
    "term_datetime",
    "terms_of_year",
    "current_term",
    "ganzhi_of_day",
    "wuxing_of_ganzhi",
    "shengke_relation",
    "dump_solar_terms",
    "solar_terms_path",
    "main",
]

_HERE_DIR = _HERE.parent / "data"
SOLAR_TERMS_PATH = _HERE_DIR / "solar-terms.json"

#: 24 节气名→ 太阳视黄经（度），自 `astro.SOLAR_TERMS` 派生，避免重复定义
SOLAR_TERM_DEGREES: Dict[str, int] = dict(astro.SOLAR_TERMS)

#: 五行相生：木生火、火生土、土生金、金生水、水生木
WUXING_SHENG: Dict[str, str] = {
    "木": "火", "火": "土", "土": "金", "金": "水", "水": "木",
}

#: 五行相克：木克土、土克水、水克火、火克金、金克木
WUXING_KE: Dict[str, str] = {
    "木": "土", "土": "水", "水": "火", "火": "金", "金": "木",
}

#: 天干五行
GAN_WUXING: Tuple[str, ...] = (
    "木", "木", "火", "火", "土", "土", "金", "金", "水", "水",
)

#: 地支五行
ZHI_WUXING: Tuple[str, ...] = (
    "水", "土", "木", "木", "土", "火", "火", "土", "金", "金", "土", "木",
)

#: 纳音简表（六十甲子起头，按五行三局分组）
_NAYIN_STARTS = ("海中金", "炉中火", "大林木", "路旁土", "剑锋金",
                 "山头火", "涧下水", "城头土", "白蜡金", "杨柳木")


def term_datetime(year: int, term_name: str) -> datetime:
    """求某年某节气的东经 120° 标准时时刻。

    Args:
        year: 公历年。
        term_name: 24 节气名。

    Returns:
        带时区的 datetime。

    Raises:
        lunar.LunarError: 节气名非法。
    """
    jd = astro.solar_term_jd(year, term_name)
    return astro.datetime_from_jd(jd)


def terms_of_year(year: int) -> List[Dict[str, object]]:
    """列出某年全部 24 节气时刻，按时间升序。

    Args:
        year: 公历年。

    Returns:
        每项含 `name` / `degree` / `at`。
    """
    out: List[Dict[str, object]] = []
    for name, degree in SOLAR_TERM_DEGREES.items():
        at = term_datetime(year, name)
        out.append({"name": name, "degree": degree,
                    "at": at.strftime("%Y-%m-%d %H:%M")})
    out.sort(key=lambda item: str(item["at"]))
    return out


def current_term(d: date) -> Dict[str, object]:
    """返回某日所处的节气与下一节气。

    Args:
        d: 公历日期。

    Returns:
        含 `current` / `currentAt` / `next` / `nextAt` 的字典。
    """
    entries: List[Tuple[datetime, str]] = []
    for y in (d.year - 1, d.year, d.year + 1):
        for name in SOLAR_TERM_DEGREES:
            entries.append((term_datetime(y, name), name))
    entries.sort()
    ref = datetime(d.year, d.month, d.day, 12,
                   tzinfo=astro.CHINA_TZ)
    current = None
    following = None
    for at, name in entries:
        if at <= ref:
            current = (name, at)
        elif following is None:
            following = (name, at)
            break
    return {
        "current": current[0] if current else None,
        "currentAt": current[1].strftime("%Y-%m-%d %H:%M") if current else None,
        "next": following[0] if following else None,
        "nextAt": following[1].strftime("%Y-%m-%d %H:%M") if following else None,
    }


def ganzhi_of_day(d: date) -> str:
    """日干支。

    Args:
        d: 公历日期。

    Returns:
        两字干支，如「戊申」。
    """
    jd = astro.jd_from_datetime(
        datetime(d.year, d.month, d.day, 12, tzinfo=astro.CHINA_TZ)
    )
    gan, zhi = lunar.ganzhi_day(jd)
    return gan + zhi


def wuxing_of_ganzhi(ganzhi: str) -> Dict[str, str]:
    """取干支的天干五行与地支五行。

    Args:
        ganzhi: 两字干支。

    Returns:
        `{"gan": 五行, "zhi": 五行, "naYin": 纳音}`。

    Raises:
        lunar.LunarError: 干支非法。
    """
    if len(ganzhi) != 2:
        raise lunar.LunarError(
            "GANZHI_INVALID", f"干支 {ganzhi!r} 非法", "干支须为两字，如「戊申」"
        )
    gan, zhi = ganzhi[0], ganzhi[1]
    if gan not in lunar.HEAVENLY_STEMS:
        raise lunar.LunarError(
            "GAN_INVALID", f"天干 {gan!r} 非法",
            "合法天干：" + "".join(lunar.HEAVENLY_STEMS),
        )
    if zhi not in lunar.EARTHLY_BRANCHES:
        raise lunar.LunarError(
            "ZHI_INVALID", f"地支 {zhi!r} 非法",
            "合法地支：" + "".join(lunar.EARTHLY_BRANCHES),
        )
    gan_idx = lunar.HEAVENLY_STEMS.index(gan)
    zhi_idx = lunar.EARTHLY_BRANCHES.index(zhi)
    # 六十甲子序号
    sexa = next(
        i for i in range(60)
        if i % 10 == gan_idx and i % 12 == zhi_idx
    )
    return {
        "gan": GAN_WUXING[gan_idx],
        "zhi": ZHI_WUXING[zhi_idx],
        "naYin": _NAYIN_STARTS[sexa // 5],
    }


def shengke_relation(ganzhi_a: str, ganzhi_b: str) -> str:
    """判断两个干支的五行生克关系。

    仅作**文化参考**输出，不作任何吉凶断言（对齐合规约束）。

    Args:
        ganzhi_a: 干支 A。
        ganzhi_b: 干支 B。

    Returns:
        `同气` / `相生` / `相克` 三者之一。
    """
    a = wuxing_of_ganzhi(ganzhi_a)
    b = wuxing_of_ganzhi(ganzhi_b)
    a_x, b_x = a["gan"], b["gan"]
    if a_x == b_x:
        return "同气"
    if WUXING_SHENG[a_x] == b_x or WUXING_SHENG[b_x] == a_x:
        return "相生"
    return "相克"


def dump_solar_terms(
    start_year: int = 1900, end_year: int = 2100,
    path: Optional[Path] = None,
) -> Path:
    """把 24 节气时刻落盘为 `solar-terms.json`（1900-2100）。

    落盘仅供审计与交叉校验；运行时仍走 `astro.py` 实时求解。

    Args:
        start_year: 起始年（含）。
        end_year: 结束年（含）。
        path: 输出路径，默认为 `engine/data/solar-terms.json`。

    Returns:
        实际写入的路径。
    """
    target = path or SOLAR_TERMS_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "$schema": "solar_terms/v2",
        "meta": {
            "engineVersion": "2.0.0",
            "timezone": "Asia/Shanghai",
            "range": f"{start_year}-{end_year}",
            "termCount": len(SOLAR_TERM_DEGREES),
            "yearCount": end_year - start_year + 1,
            "method": "Meeus ch.25 太阳视黄经 + 牛顿迭代定气",
            "precisionNote": "时刻误差 < 10 分钟；仅供审计，运行时实时求解",
            "generatedBy": "engine/scripts/thermo.py",
        },
        "degrees": dict(SOLAR_TERM_DEGREES),
        "years": {
            str(y): {name: at for name, at in (
                (t["name"], t["at"]) for t in terms_of_year(y)
            )}
            for y in range(start_year, end_year + 1)
        },
    }
    target.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return target


def solar_terms_path() -> Path:
    """返回节气数据文件路径。"""
    return SOLAR_TERMS_PATH


def main(argv: Optional[List[str]] = None) -> int:
    """命令行入口。

    Examples:
        python3 thermo.py --date 2026-02-04
        python3 thermo.py --year 2026
        python3 thermo.py --dump --from-year 1900 --to-year 2100
    """
    parser = argparse.ArgumentParser(
        prog="thermo.py", description="节气 / 干支 / 五行"
    )
    parser.add_argument("--date", help="公历日期 YYYY-MM-DD")
    parser.add_argument("--year", type=int, help="输出某年 24 节气")
    parser.add_argument("--ganzhi", help="干支，如「戊申」，输出五行与生克")
    parser.add_argument("--compare", help="与另一干支比较生克")
    parser.add_argument("--dump", action="store_true", help="落盘节气数据")
    parser.add_argument("--from-year", type=int, default=1900)
    parser.add_argument("--to-year", type=int, default=2100)
    parser.add_argument("--indent", type=int, default=2)
    args = parser.parse_args(argv)

    try:
        if args.dump:
            path = dump_solar_terms(args.from_year, args.to_year)
            result = {"dumped": str(path.name)}
        elif args.year:
            result = {"year": args.year, "terms": terms_of_year(args.year)}
        elif args.ganzhi:
            result = {"ganzhi": args.ganzhi,
                      "wuxing": wuxing_of_ganzhi(args.ganzhi)}
            if args.compare:
                result["relation"] = shengke_relation(args.ganzhi, args.compare)
                result["comparedWith"] = args.compare
        elif args.date:
            d = lunar.parse_date_arg(args.date)
            result = {
                "date": args.date,
                "solarTerm": current_term(d),
                "ganzhi": ganzhi_of_day(d),
                "wuxing": wuxing_of_ganzhi(ganzhi_of_day(d)),
            }
        else:
            parser.print_help()
            return 2
    except lunar.LunarError as exc:
        print(json.dumps({"ok": False, "error": exc.to_dict()},
                         ensure_ascii=False, indent=args.indent))
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=args.indent))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())