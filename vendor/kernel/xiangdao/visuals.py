"""文字清洗与数据驱动配图。

plain_text 把任何带 Markdown 语法的文本转成可直接展示的纯文本。
SVG 配图由真实数据生成，不画装饰性假图。
"""
from __future__ import annotations

import re

ELEMENTS = ("木", "火", "土", "金", "水")
ELEMENT_COLOR = {"木": "#3f6b4f", "火": "#b23a2e", "土": "#a8873f", "金": "#8a8f8c", "水": "#2f5d6b"}
BRANCH_CELL = {
    "寅": (3, 0), "卯": (2, 0), "辰": (1, 0), "巳": (0, 0),
    "午": (0, 1), "未": (0, 2), "申": (0, 3), "酉": (1, 3),
    "戌": (2, 3), "亥": (3, 3), "子": (3, 2), "丑": (3, 1),
}


def plain_text(value) -> str:
    """把 Markdown 语法清洗成纯文本，保留语义与换行。"""
    if value is None:
        return ""
    text = str(value)
    text = re.sub(r"```[a-zA-Z]*\n?", "", text)
    text = re.sub(r"`([^`]*)`", r"\1", text)
    text = re.sub(r"!\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r"\1（\2）", text)
    text = re.sub(r"^\s{0,3}#{1,6}\s*", "", text, flags=re.M)
    text = re.sub(r"^\s{0,3}>\s?", "", text, flags=re.M)
    text = re.sub(r"\*\*([^*]+)\*\*", r"\1", text)
    text = re.sub(r"__([^_]+)__", r"\1", text)
    text = re.sub(r"(?<!\*)\*([^*\n]+)\*(?!\*)", r"\1", text)
    text = re.sub(r"^\s*[-*+]\s+", "· ", text, flags=re.M)
    text = re.sub(r"^\s*(\d+)\.\s+", r"\1）", text, flags=re.M)
    text = re.sub(r"^\s*\|?[\s:|-]+\|[\s:|-]*$", "", text, flags=re.M)
    text = re.sub(r"\|", "　", text)
    text = re.sub(r"[ \t]{2,}", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _esc(text) -> str:
    return str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _svg(width, height, body, title):
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" '
        f'role="img" aria-label="{_esc(title)}"><title>{_esc(title)}</title>{body}</svg>'
    )


def wuxing_bars(counts: dict) -> str:
    items = [(e, counts.get(e, 0)) for e in ELEMENTS]
    top = max([v for _, v in items] or [1]) or 1
    rows = []
    for i, (el, value) in enumerate(items):
        y = 14 + i * 26
        width = int(180 * value / top)
        rows.append(
            f'<text x="8" y="{y + 14}" font-size="13" fill="#1f2a26" font-family="PingFang SC,sans-serif">{_esc(el)}</text>'
            f'<rect x="30" y="{y + 3}" width="{max(width, 2)}" height="14" fill="{ELEMENT_COLOR[el]}" rx="1"/>'
            f'<text x="{36 + max(width, 2)}" y="{y + 14}" font-size="12" fill="#5b6661" font-family="SF Mono,monospace">{value}</text>'
        )
    return _svg(300, 148, "".join(rows), "五行分布")


def shichen_scale(hours: list, recommended: list) -> str:
    cells = []
    for i, name in enumerate(hours):
        x = 8 + i * 23
        on = name in recommended
        cells.append(
            f'<rect x="{x}" y="20" width="20" height="26" rx="2" fill="{"#b23a2e" if on else "#f6f7f4"}" '
            f'stroke="#c9cfc9" stroke-width="1"/>'
            f'<text x="{x + 10}" y="38" font-size="12" text-anchor="middle" fill="{"#f6f7f4" if on else "#5b6661"}" '
            f'font-family="PingFang SC,sans-serif">{_esc(name)}</text>'
        )
    note = '<text x="8" y="64" font-size="11" fill="#5b6661" font-family="PingFang SC,sans-serif">朱砂为传统上偏顺的时辰</text>'
    return _svg(300, 72, "".join(cells) + note, "十二时辰")


def ziwei_chart(palaces: list) -> str:
    cells = []
    for palace in palaces:
        cell = BRANCH_CELL.get(palace.get("earthly_branch"))
        if not cell:
            continue
        row, col = cell
        x = 8 + col * 70
        y = 8 + row * 56
        stars = "、".join(
            (s.get("name") if isinstance(s, dict) else str(s)) for s in (palace.get("major_stars") or [])
        )[:8]
        cells.append(
            f'<rect x="{x}" y="{y}" width="66" height="52" fill="#f6f7f4" stroke="#c9cfc9" stroke-width="1"/>'
            f'<text x="{x + 5}" y="{y + 15}" font-size="12" fill="#1f2a26" font-family="PingFang SC,sans-serif">{_esc(palace.get("name", ""))}</text>'
            f'<text x="{x + 5}" y="{y + 31}" font-size="10" fill="#a8873f" font-family="PingFang SC,sans-serif">{_esc(palace.get("earthly_branch", ""))}</text>'
            f'<text x="{x + 5}" y="{y + 45}" font-size="10" fill="#5b6661" font-family="PingFang SC,sans-serif">{_esc(stars)}</text>'
        )
    center = (
        '<rect x="78" y="64" width="212" height="112" fill="#dfe3de" stroke="#c9cfc9" stroke-width="1"/>'
        '<text x="184" y="118" font-size="13" text-anchor="middle" fill="#5b6661" font-family="Songti SC,serif">命盘十二宫</text>'
        '<text x="184" y="138" font-size="11" text-anchor="middle" fill="#5b6661" font-family="PingFang SC,sans-serif">顺时针自左下起</text>'
    )
    return _svg(296, 240, "".join(cells) + center, "紫微命盘十二宫")


def gua_hexagram(binary: str, moving=()) -> str:
    bits = [c for c in str(binary) if c in ("0", "1")]
    if len(bits) != 6:
        bits = ["1", "0", "1", "0", "1", "0"]
    lines = []
    for i, bit in enumerate(bits):
        y = 140 - i * 22
        moving_mark = "动" if (i + 1) in set(moving or []) else ""
        color = "#b23a2e" if moving_mark else "#1f2a26"
        if bit == "1":
            lines.append(f'<rect x="40" y="{y}" width="120" height="10" fill="{color}" rx="1"/>')
        else:
            lines.append(f'<rect x="40" y="{y}" width="52" height="10" fill="{color}" rx="1"/>')
            lines.append(f'<rect x="108" y="{y}" width="52" height="10" fill="{color}" rx="1"/>')
        lines.append(
            f'<text x="28" y="{y + 9}" font-size="11" fill="#5b6661" font-family="SF Mono,monospace">{i + 1}</text>'
            f'<text x="170" y="{y + 9}" font-size="11" fill="{color}" font-family="PingFang SC,sans-serif">{moving_mark}</text>'
        )
    note = '<text x="40" y="168" font-size="11" fill="#5b6661" font-family="PingFang SC,sans-serif">自下而上为初爻到上爻</text>'
    return _svg(220, 180, "".join(lines) + note, "六爻卦象")
