#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""零依赖 xlsx 写入器（渲染层交付物，纯 stdlib）。

为什么不用 openpyxl
------------------
本包定位「免 API Key 离线可用」，引擎层零第三方依赖是红线；Excel
交付若引一个 openpyxl，用户的机器上就多一个装不上的可能。xlsx 的
本质是 zip + XML，写入只需要 stdlib 的 `zipfile` 与字符串拼接 ——
三百行内可完成的事，不值得引一个依赖。

覆盖的能力（够用为止，不追全格式）
--------------------------------
* 多 sheet、列宽、冻结首行、自动筛选；
* 行内字符串（`inlineStr`，避开 sharedStrings 的索引维护）；
* 数字/日期/文本三类单元格 + **真实公式单元格**（`<f>`，
  Excel/WPS/LibreOffice 打开时自动重算）；
* 表头底色与隔行底色（取自 visual-system.json 的白羊主色系）。

**公式注入防护**：以 `=`/`@`/`+`/`-` 开头的文本单元格会被前置
单引号 —— 否则用户数据里的 `=1+1` 之类会被当公式执行。这是
Web/Excel 交付物的常见坑，`safe_text()` 负责拦。

用法
----
::

    from _xlsx import write_workbook, text, num, Formula
    write_workbook(out, [
        ("说明", [["标题", "内容"]], [16, 60]),
        ("数据", [["日期", "总分"], [date_value("2026-04-11"), num(14)]],
         [12, 8]),
    ])
"""

from __future__ import annotations

import datetime as dt
import html
import math
import re
import zipfile
from pathlib import Path
from typing import List, Optional, Sequence, Tuple, Union

__all__ = [
    "Formula",
    "text",
    "safe_text",
    "num",
    "date_value",
    "write_workbook",
]

#: 表头底色（白羊座主色，visual-system.json zodiacColors.aries.primary）。
HEADER_FILL = "FFC8452F"

#: 隔行底色（白羊座背景色同色系）。
ZEBRA_FILL = "FFFDF3EF"

#: 只拦真正会被当公式的写法：以 = 或 @ 开头，或 +/- 后面紧跟字母/
# 括号/等号；"-38.4%" 这类负数保持原样。
_INJECT = re.compile(r"^(?:[=@]|[+\-](?=[A-Za-z(=]))")


class Formula:
    """真实公式单元格（区别于被当文本记录的「公式口径」）。

    Attributes:
        expr: 公式本体（不含前导 `=`），如 `SUM(B2:B6)`。
        cached: 打开时的缓存显示值；None 表示不写缓存
            （Excel 打开会重算，WPS/LibreOffice 同样）。
    """

    def __init__(self, expr: str, cached: Optional[float] = None) -> None:
        self.expr = expr
        self.cached = cached


def text(value: object) -> str:
    """值 → 展示文本（float 去掉无意义尾零）。"""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float):
        if math.isnan(value):
            return ""
        if value == int(value) and abs(value) < 1e15:
            return str(int(value))
        return f"{value:.4f}".rstrip("0").rstrip(".")
    return str(value)


def safe_text(value: object) -> str:
    """防公式注入的文本：危险开头前置单引号。"""
    s = text(value).strip()
    if _INJECT.match(s):
        return "'" + s
    return s


def num(value: object) -> Optional[float]:
    """值 → 数字（不可转时返回 None，由调用方决定是否记缺失）。"""
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        v = float(value)
    elif isinstance(value, str):
        try:
            v = float(value.strip().replace(",", ""))
        except ValueError:
            return None
    else:
        return None
    return v if math.isfinite(v) else None


def date_value(value: object) -> Optional[dt.date]:
    """值 → 日期（YYYY-MM-DD 为主，兼容 / 与 . 分隔）。"""
    if value is None or value == "":
        return None
    s = str(value).strip()[:10].replace("/", "-").replace(".", "-")
    try:
        return dt.date.fromisoformat(s)
    except ValueError:
        return None


def _col(n: int) -> str:
    """列号（1 起）→ 列字母（A..Z, AA..）。"""
    out = ""
    while n:
        n, r = divmod(n - 1, 26)
        out = chr(65 + r) + out
    return out


def _cell(ref: str, value: object, style: int) -> str:
    """单元格 → XML。公式走 `<f>`，日期走序列值，其余走 inlineStr。"""
    if isinstance(value, Formula):
        cached = ("" if value.cached is None
                  else f"<v>{value.cached}</v>")
        return f'<c r="{ref}" s="{style}"><f>{html.escape(value.expr)}</f>{cached}</c>'
    if isinstance(value, (dt.date, dt.datetime)):
        # Excel 日期序列值：1899-12-30 为第 0 天（兼容 1900 闰年 bug）
        d = value.date() if isinstance(value, dt.datetime) else value
        serial = (d - dt.date(1899, 12, 30)).days
        return f'<c r="{ref}" s="{style}"><v>{serial}</v></c>'
    if value is None or isinstance(value, str):
        shown = safe_text(value)
        return (f'<c r="{ref}" s="{style}" t="inlineStr">'
                f'<is><t xml:space="preserve">{html.escape(shown)}</t></is></c>')
    if isinstance(value, bool):
        return f'<c r="{ref}" s="{style}" t="b"><v>{1 if value else 0}</v></c>'
    return f'<c r="{ref}" s="{style}"><v>{value}</v></c>'


def _sheet_xml(rows: Sequence[Sequence[object]],
               widths: Optional[Sequence[int]] = None) -> str:
    """行数据 → worksheet XML（冻结首行 + 自动筛选 + 隔行底色）。"""
    if not rows:
        rows = [["（空）"]]
    ncol = max(len(r) for r in rows)
    widths = list(widths or []) + [16] * max(0, ncol - len(widths or []))
    cols = "".join(
        f'<col min="{i}" max="{i}" width="{w}" customWidth="1"/>'
        for i, w in enumerate(widths[:ncol], 1))
    body: List[str] = []
    for ri, row in enumerate(rows, 1):
        style = 1 if ri == 1 else (2 if ri % 2 == 0 else 0)
        cells = "".join(_cell(f"{_col(ci)}{ri}", v, style)
                        for ci, v in enumerate(row, 1))
        body.append(f'<row r="{ri}">{cells}</row>')
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<worksheet xmlns="http://schemas.openxmlformats.org/'
            'spreadsheetml/2006/main">'
            '<sheetViews><sheetView workbookViewId="0">'
            '<pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" '
            'state="frozen"/></sheetView></sheetViews>'
            f'<cols>{cols}</cols><sheetData>{"".join(body)}</sheetData>'
            f'<autoFilter ref="A1:{_col(ncol)}{len(rows)}"/></worksheet>')


_STYLES = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
    '<fonts count="2">'
    '<font><sz val="10"/><name val="PingFang SC"/></font>'
    '<font><b/><color rgb="FFFFFFFF"/><sz val="10"/><name val="PingFang SC"/></font>'
    '</fonts>'
    '<fills count="3">'
    '<fill><patternFill patternType="none"/></fill>'
    f'<fill><patternFill patternType="solid"><fgColor rgb="{HEADER_FILL}"/></patternFill></fill>'
    f'<fill><patternFill patternType="solid"><fgColor rgb="{ZEBRA_FILL}"/></patternFill></fill>'
    '</fills>'
    '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>'
    '<cellXfs count="3">'
    '<xf numFmtId="0" fontId="0" fillId="0" borderId="0"/>'
    '<xf numFmtId="0" fontId="1" fillId="1" borderId="0" applyFill="1"/>'
    '<xf numFmtId="0" fontId="0" fillId="2" borderId="0" applyFill="1"/>'
    '</cellXfs></styleSheet>')


def write_workbook(output: Union[str, Path],
                   sheets: Sequence[Tuple[str, Sequence[Sequence[object]],
                                          Optional[Sequence[int]]]]) -> Path:
    """写出 xlsx 工作簿。

    Args:
        output: 输出路径（.xlsx）。
        sheets: `[(表名, 行数据, 列宽), ...]`；行数据首行是表头。
            单元格可为 str / int / float / bool / date / Formula / None。

    Returns:
        输出文件路径。

    Raises:
        ValueError: 表名为空或超过 31 字符（Excel 限制）。
    """
    out = Path(output)
    out.parent.mkdir(parents=True, exist_ok=True)
    for name, _rows, _w in sheets:
        if not name:
            raise ValueError("sheet 名不能为空")
        if len(name) > 31:
            raise ValueError(f"sheet 名超长（31 字符上限）：{name!r}")
    n = len(sheets)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(
            "[Content_Types].xml",
            '<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://'
            'schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.'
            'openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/xl/workbook.xml" ContentType='
            '"application/vnd.openxmlformats-officedocument.spreadsheetml.'
            'sheet.main+xml"/>'
            '<Override PartName="/xl/styles.xml" ContentType='
            '"application/vnd.openxmlformats-officedocument.spreadsheetml.'
            'styles+xml"/>'
            + "".join(f'<Override PartName="/xl/worksheets/sheet{i}.xml" '
                      f'ContentType="application/vnd.openxmlformats-'
                      f'officedocument.spreadsheetml.worksheet+xml"/>'
                      for i in range(1, n + 1))
            + "</Types>")
        zf.writestr(
            "_rels/.rels",
            '<?xml version="1.0"?><Relationships xmlns="http://'
            'schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.'
            'org/officeDocument/2006/relationships/officeDocument" '
            'Target="xl/workbook.xml"/></Relationships>')
        zf.writestr(
            "xl/workbook.xml",
            '<?xml version="1.0"?><workbook xmlns="http://schemas.'
            'openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://'
            'schemas.openxmlformats.org/officeDocument/2006/relationships">'
            "<sheets>"
            + "".join(f'<sheet name="{html.escape(name[:31])}" '
                      f'sheetId="{i}" r:id="rId{i}"/>'
                      for i, (name, _r, _w) in enumerate(sheets, 1))
            + "</sheets></workbook>")
        zf.writestr(
            "xl/_rels/workbook.xml.rels",
            '<?xml version="1.0"?><Relationships xmlns="http://schemas.'
            'openxmlformats.org/package/2006/relationships">'
            + "".join(f'<Relationship Id="rId{i}" Type="http://schemas.'
                      f'openxmlformats.org/officeDocument/2006/'
                      f'relationships/worksheet" Target="worksheets/'
                      f'sheet{i}.xml"/>' for i in range(1, n + 1))
            + f'<Relationship Id="rId{n + 1}" Type="http://schemas.'
              f'openxmlformats.org/officeDocument/2006/relationships/'
              f'styles" Target="styles.xml"/></Relationships>')
        zf.writestr("xl/styles.xml", _STYLES)
        for i, (_name, rows, widths) in enumerate(sheets, 1):
            zf.writestr(f"xl/worksheets/sheet{i}.xml",
                        _sheet_xml(rows, widths))
    return out
