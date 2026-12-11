#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""农历引擎对拍工具：与权威农历实现逐日比对。

用途（BC-11）
-------------
若农历引擎使用非 Moshier 链路，必须提供一致性对拍报告。本工具产出该报告
的原始数据。详见 `docs/lunar-crosscheck-report.md`。

对照源
------
默认使用 `lunar_python`（ShouXingUtil 定朔定气，实现 GB/T 33661-2017）。
可用 `--module` 指定其他可 import 且提供 `Solar.fromYmd(...).getLunar()`
接口的包。

**依赖说明**：本工具是**开发期对拍工具**，不随包发布，也不被引擎层调用。
引擎层（`lunar.py` / `thermo.py` / `mansion_compat.py`）保持零第三方依赖；
此处的 `lunar_python` 仅在人工执行对拍时需要，属**可选依赖**。

可选依赖安装（仅在需要对拍时执行）
--------------------------------
```bash
# PyPI 包名 lunar-python，import 名 lunar_python，实测版本 1.4.8
python3 -m pip install "lunar-python==1.4.8"
python3 -c "import lunar_python; print(lunar_python.__file__)"
```
`--module` 传的是**模块名**（工具内部取该模块的 `.Solar` 类），
故正确值是 `lunar_python`，不是 `lunar_python.Solar`。

用法
----
```bash
python3 tools/crosscheck.py --from 1900-01-01 --to 2100-12-31
python3 tools/crosscheck.py --from 2024-01-01 --to 2027-12-31 --verbose
python3 tools/crosscheck.py --from 1900-01-01 --to 2100-12-31 \
    --module lunar_python        # 显式指定对照源模块名
```
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Tuple

_HERE = Path(__file__).resolve().parent
_SCRIPTS = _HERE.parent / "engine" / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))


#: 对照源默认模块名。注意：这里必须是**模块名**（内部取其 `.Solar`），
#: 旧值 "lunar_python_pkg.Solar" 把类名拼进了模块路径，导致即使装了
#: `lunar-python` 也一律 REFERENCE_NOT_AVAILABLE，报告无法复现。
DEFAULT_REFERENCE_MODULE: str = "lunar_python"

#: 已实测可用于复现 `docs/lunar-crosscheck-report.md` 的可选依赖版本。
VERIFIED_REFERENCE_VERSION: str = "1.4.8"


class CrossCheckError(RuntimeError):
    """对拍失败。

    Attributes:
        code: 机器可读错误码。
        message: 面向用户的中文提示。
        remedy: 补救建议。
    """

    def __init__(self, code: str, message: str, remedy: str = "") -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.remedy = remedy

    def to_dict(self) -> Dict[str, str]:
        """转为可 JSON 序列化的结构化错误。"""
        return {"code": self.code, "message": self.message,
                "remedy": self.remedy}


def _load_reference(module_name: str):
    """载入对照源模块。"""
    try:
        __import__(module_name)
    except ImportError as exc:
        raise CrossCheckError(
            "REFERENCE_NOT_AVAILABLE",
            f"无法导入对照源模块「{module_name}」",
            f"请先安装该模块，或用 --module 指定其他可用的对照源",
        ) from exc
    import importlib
    return importlib.import_module(module_name)


def _parse_date(text: str) -> date:
    """解析 YYYY-MM-DD。"""
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y%m%d"):
        try:
            from datetime import datetime
            return datetime.strptime(text.strip(), fmt).date()
        except ValueError:
            continue
    raise CrossCheckError(
        "DATE_UNPARSEABLE", f"无法解析日期：{text}", "请使用 YYYY-MM-DD 格式"
    )


def crosscheck(
    start: date,
    end: date,
    reference_module: str = DEFAULT_REFERENCE_MODULE,
) -> Dict[str, object]:
    """逐日对拍农历转换结果。

    Args:
        start: 起始日期（含）。
        end: 结束日期（含）。
        reference_module: 对照源**模块名**（工具取其 `.Solar` 类）。默认
            `lunar_python`，即 PyPI 包 `lunar-python`。

    Returns:
        对拍报告，含总量、差异分类、年份分布与样例。

    Raises:
        CrossCheckError: 日期区间非法或对照源不可用。
    """
    if start > end:
        raise CrossCheckError(
            "RANGE_INVERTED", f"起始 {start} 晚于结束 {end}", "请交换起止日期"
        )
    import lunar  # 本引擎
    ref_solar_mod = _load_reference(reference_module)
    Solar = ref_solar_mod.Solar

    total = 0
    diff_year = 0
    diff_month = 0
    diff_day = 0
    by_year: Dict[int, int] = {}
    samples: List[Dict[str, object]] = []
    cur = start
    while cur <= end:
        total += 1
        ref = Solar.fromYmd(cur.year, cur.month, cur.day).getLunar()
        r_year, r_month, r_day = ref.getYear(), ref.getMonth(), ref.getDay()
        r_leap = r_month < 0
        if r_leap:
            r_month = -r_month
        got = lunar.gregorian_to_lunar(cur)
        g = (got["lunar_year"], got["lunar_month"],
             got["lunar_day"], got["is_leap_month"])
        if (r_year, r_month, r_day, r_leap) != g:
            if r_year != g[0]:
                diff_year += 1
                kind = "year"
            elif r_month != g[1] or r_leap != g[3]:
                diff_month += 1
                kind = "month"
            else:
                diff_day += 1
                kind = "day"
            by_year[cur.year] = by_year.get(cur.year, 0) + 1
            if len(samples) < 20:
                samples.append({
                    "date": cur.isoformat(),
                    "reference": {
                        "year": r_year, "month": r_month,
                        "day": r_day, "isLeap": r_leap,
                    },
                    "engine": {
                        "year": g[0], "month": g[1],
                        "day": g[2], "isLeap": g[3],
                    },
                    "kind": kind,
                })
        cur += timedelta(days=1)

    total_diff = diff_year + diff_month + diff_day
    span_years = end.year - start.year + 1
    affected = len(by_year)
    rate = (total_diff / total) if total else 0.0
    return {
        "range": {"start": start.isoformat(), "end": end.isoformat()},
        "referenceModule": reference_module,
        "referenceVersion": VERIFIED_REFERENCE_VERSION,
        "totalDays": total,
        "diffTotal": total_diff,
        "diffRate": round(rate, 6),
        "diffRatePercent": round(rate * 100, 4),
        "diffYear": diff_year,
        "diffMonth": diff_month,
        "diffDay": diff_day,
        "affectedYears": affected,
        "cleanYears": span_years - affected,
        "cleanYearRatio": round(
            (span_years - affected) / span_years, 4
        ) if span_years else 0.0,
        "byYear": dict(sorted(by_year.items())),
        "samples": samples,
        # 判定阈值：差异率 < 1% 视为通过（PRD P0-REQ-02 验收项 2 的比例口径）
        "verdict": "PASS" if rate < 0.01 else "FAIL",
        "verdictThreshold": "diffRate < 1%",
    }


def main(argv: Optional[List[str]] = None) -> int:
    """命令行入口。"""
    parser = argparse.ArgumentParser(
        prog="crosscheck.py",
        description="农历引擎对拍：与权威实现逐日比对",
    )
    parser.add_argument("--from", dest="start", default="1900-01-01")
    parser.add_argument("--to", dest="end", default="2100-12-31")
    parser.add_argument(
        "--module", default=DEFAULT_REFERENCE_MODULE,
        help=f"对照源模块名，需提供 Solar.fromYmd(...).getLunar()"
             f"（默认 {DEFAULT_REFERENCE_MODULE}，即 PyPI 包 lunar-python"
             f"=={VERIFIED_REFERENCE_VERSION}；可选依赖，仅对拍时需要）",
    )
    parser.add_argument("--verbose", action="store_true", help="打印差异样例")
    parser.add_argument("--indent", type=int, default=2)
    args = parser.parse_args(argv)

    try:
        report = crosscheck(
            _parse_date(args.start), _parse_date(args.end), args.module
        )
    except CrossCheckError as exc:
        print(json.dumps({"ok": False, "error": exc.to_dict()},
                         ensure_ascii=False, indent=args.indent))
        return 1

    if args.verbose:
        for s in report["samples"]:  # type: ignore[index]
            print(f"  {s['date']} 权威={s['reference']} 本引擎={s['engine']} "
                  f"({s['kind']})", file=sys.stderr)
    print(json.dumps(report, ensure_ascii=False, indent=args.indent))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())