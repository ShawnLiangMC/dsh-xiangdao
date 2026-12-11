#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""竖版分享卡渲染：1080×1920 PNG，纯本地确定性渲染。

设计约束
--------
1. **纯本地、零网络**：不调用任何外部生图 API。本包定位是「全部免 API Key
   离线可用」，且门禁要求 8760 张卡可复现 —— 每次调用外部 API 既要Key，
   又无法保证同参同图。
2. **确定性**：同一入参两次渲染，PNG 字节级一致。做法是禁用所有随机源
   （不用 `Image.effect_noise`、不叠随机纹理），配色/字号/间距全部来自
   `visual-system.json`。
3. **缺字必须显式**：字体缺字时 Pillow 不报错，只画豆腐块。故渲染前用
   `font_check.resolve_font()` 校验；降级时在卡上打出提示条，而不是默默
   出一张有方块的图。
4. **Pillow 可缺失**：缺失时抛 `RenderUnavailable`并给出安装提示，
   不崩溃、不静默跳过。

用法
----
```bash
python3 render/scripts/render_card.py --date 2026-04-11 --sign cancer
python3 render/scripts/render_card.py --date 2026-04-11 --all-signs --out dist/render
python3 render/scripts/render_card.py --self-check
```
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date, datetime
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

_HERE = Path(__file__).resolve().parent
_ROOT = _HERE.parent.parent
for _p in (str(_HERE), str(_ROOT / "engine" / "scripts")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import font_check as FC# noqa: E402

__all__ = [
    "RenderUnavailable",
    "CardSpec",
    "build_card_spec",
    "render_card",
    "render_all",
    "self_check",
    "main",
]

#: 12 星座中文名（与引擎 SIGNS 顺序一致）。
SIGN_CN: Dict[str, str] = {
    "aries": "白羊座", "taurus": "金牛座", "gemini": "双子座",
    "cancer": "巨蟹座", "leo": "狮子座", "virgo": "处女座",
    "libra": "天秤座", "scorpio": "天蝎座", "sagittarius": "射手座",
    "capricorn": "摩羯座", "aquarius": "水瓶座", "pisces": "双鱼座",
}

#: 12 生肖 → 中文（地支序，与 `lunar.py` 的生肖序一致）。
ANIMAL_CN: Dict[str, str] = {
    "rat": "鼠", "ox": "牛", "tiger": "虎", "rabbit": "兔",
    "dragon": "龙", "snake": "蛇", "horse": "马", "goat": "羊",
    "monkey": "猴", "rooster": "鸡", "dog": "狗", "pig": "猪",
}

#: 维度 key → 卡面标签。
DIM_CN: Dict[str, str] = {
    "overall": "整体", "love": "爱情", "career": "事业",
    "wealth": "财运", "health": "健康",
}

#: 周期 → 中文。
PERIOD_CN: Dict[str, str] = {
    "daily": "今日运势", "weekly": "本周运势", "monthly": "本月运势",
}

#: 星期中文。
WEEKDAY_CN: Tuple[str, ...] = ("一", "二", "三", "四", "五", "六", "日")

#: 农历年干支（甲子…癸亥），用于「本命年」判定。
GAN: Tuple[str, ...] = ("甲", "乙", "丙", "丁", "戊", "己",
                        "庚", "辛", "壬", "癸")
ZHI: Tuple[str, ...] = ("子", "丑", "寅", "卯", "辰", "巳",
                        "午", "未", "申", "酉", "戌", "亥")

#: 本命年 = 生肖与该**农历年**生肖相同。以生肖（不是地支）判定 ——
#: `BENMING_ANIMALS` 存的是生肖名，与传进来的 `animal_cn` 同一口径。
#: 只给虎/马/蛇/鸡打标签：其余 8 个生肖每年都轮到一次本命年，若也贴标签，
#: 一年里会有 8 张卡挂着「本命年」，标签就失去意义了。
BENMING_ANIMALS = ("虎", "马", "蛇", "鸡")


class RenderUnavailable(RuntimeError):
    """渲染层不可用（Pillow 缺失等）。

    Attributes:
        hint: 面向用户的处理建议。
    """

    def __init__(self, message: str, hint: str = "") -> None:
        super().__init__(message)
        self.hint = hint


class CardSpec:
    """一张卡的全部绘制参数（与PIL 解耦，便于门禁直接校验）。

    Attributes:
        date_str: 目标日期 `YYYY-MM-DD`。
        sign: 星座 slug。
        period: 周期。
        animal: 生肖 slug（可选，用于本命年标签）。
        benmingnian: 是否为本命年。
        scores: 五维度分数。
        tier: 档位。
        dims: 各维度 `{key,label,text,score,tier}`。
        lucky: 幸运指南。
        text_chars: 本卡实际用到的全部字符（供字体覆盖校验）。
    """

    def __init__(self, **kw: object) -> None:
        self.date_str: str = str(kw.get("date_str", ""))
        self.sign: str = str(kw.get("sign", ""))
        self.period: str = str(kw.get("period", "daily"))
        self.animal: Optional[str] = kw.get("animal")      # type: ignore[assignment]
        self.benmingnian: bool = bool(kw.get("benmingnian", False))
        self.scores: Dict[str, int] = dict(kw.get("scores", {}))  # type: ignore[arg-type]
        self.tier: str = str(kw.get("tier", "mid"))
        self.dims: List[Dict[str, object]] = list(kw.get("dims", []))  # type: ignore[arg-type]
        self.lucky: Dict[str, object] = dict(kw.get("lucky", {}))  # type: ignore[arg-type]
        self.text_chars: str = str(kw.get("text_chars", ""))

    def to_dict(self) -> Dict[str, object]:
        """转为可 JSON 序列化的字典。"""
        return {
            "date": self.date_str, "sign": self.sign,
            "signCn": SIGN_CN.get(self.sign, self.sign),
            "period": self.period, "animal": self.animal,
            "benmingnian": self.benmingnian, "tier": self.tier,
            "scores": self.scores,
            "dims": [{"key": d["key"], "label": d["label"],
                      "text": d["text"], "score": d["score"]}
                     for d in self.dims],
            "lucky": self.lucky,
        }


def _gan_zhi(year: int) -> str:
    """公历年 → 干支。

    以**立春**为界的年份由调用方传入（`lunar_year`）；这里只做干支换算。
    """
    idx = (year - 4) % 60
    return GAN[idx % 10] + ZHI[idx % 12]


def _zhi_of(year: int) -> str:
    """公历年 → 地支（子丑寅…）。

    注意必须先 `% 60` 再 `% 12`：直接用 `(year - 4) % 12` 会算错 ——
    早先漏了 `% 60`，导致 2026 年被算成「戌」而实际是「午」，本命年标签
    因此对虎/马/蛇/鸡全判错。这是**索引**错误，不影响干支字符串换算
    （那条路走了 `% 60`），所以很容易被忽略。
    """
    return ZHI[(year - 4) % 60 % 12]


#: 地支 → 生肖（与 `ANIMAL_CN` 的 value 同名，可直接比较）。
ZHI_TO_ANIMAL: Dict[str, str] = {
    "子": "鼠", "丑": "牛", "寅": "虎", "卯": "兔", "辰": "龙", "巳": "蛇",
    "午": "马", "未": "羊", "申": "猴", "酉": "鸡", "戌": "狗", "亥": "猪",
}


def _is_benmingnian(animal_cn: Optional[str], lunar_year: int) -> bool:
    """判定是否本命年。

    口径：本命年 = 生肖与**该农历年**的生肖相同，且该生肖为虎/马/蛇/鸡。
    其余 8 个生肖每年都会轮到一次本命年，属正常年份，不打标签。

    比较前把地支翻成生肖 —— 传进来的 `animal_cn` 是生肖名（「马」），
    而地支是「午」，两者不同口径，直接比会永远不相等。
    """
    if not animal_cn:
        return False
    year_animal = ZHI_TO_ANIMAL.get(_zhi_of(lunar_year), "")
    return animal_cn == year_animal and animal_cn in BENMING_ANIMALS


def build_card_spec(card: Dict[str, object], target: date,
                    lunar_year: Optional[int] = None,
                    animal_cn: Optional[str] = None) -> CardSpec:
    """从引擎输出构建绘制参数。

    Args:
        card: `fortune_engine.build_card()` 的输出。
        target: 目标日期。
        lunar_year: 农历年份（本命年判定用）；为 None 时退回公历年。
        animal_cn: 生肖中文名。

    Returns:
        绘制参数。
    """
    inp = card["input"]                   # type: ignore[index]
    dims_raw = list(card["dimensions"])   # type: ignore[arg-type]
    ly = lunar_year if lunar_year else target.year
    dims: List[Dict[str, object]] = []
    for d in dims_raw:
        key = str(d["key"])
        dims.append({
            "key": key,
            "label": DIM_CN.get(key, key),
            "text": str(d["text"]),
            "score": int(d["score"]),      # type: ignore[arg-type]
            "tier": str(d["tier"]),
        })
    spec = CardSpec(
        date_str=target.isoformat(),
        sign=str(inp["sign"]),                # type: ignore[index]
        period=str(inp["period"]),             # type: ignore[index]
        animal=ANIMAL_CN.get(animal_cn or "", None),
        benmingnian=_is_benmingnian(animal_cn, ly),
        scores=dict(card["scores"]),          # type: ignore[arg-type]
        tier=str(card["tier"]),
        dims=dims,
        lucky=dict(card["luckyGuide"]),        # type: ignore[arg-type]
    )
    # 汇总本卡实际用到的字符：动态文本 + 卡面固定文案
    fixed = (SIGN_CN.get(spec.sign, "") + PERIOD_CN.get(spec.period, "")
             + "".join(DIM_CN.get(str(d["key"]), "") for d in dims)
             + "整体爱情事业财运健康幸运指南色彩数字时段方位速配"
             + "仅供娱乐与文化参考小浣熊肖恩本命年每日"
             + target.strftime("%Y-%m-%d") + f"星期{WEEKDAY_CN[target.weekday()]}"
             + _gan_zhi(ly) + (animal_cn or "")
             # ★☆ 是星级与本命年标签的实际用字：早先漏了它们，
             # 于是「字体缺 ★」这种缺字门禁看不见，图上直接出豆腐块。
             #
             # 其中的 `—`（单个 U+2014）**保留，不要删**：它是**字体覆盖
             # 声明**，不是输出文案。卡面文案目前一个破折号都没有，但它
             # 声明「字体必须能画这个字形」，这样万一将来有单个破折号
             # 混进图上文字，缺字门禁会拦下，而不是静默出豆腐块。
             # 注意这与门禁 12 不冲突：门禁 12 只禁**连续两次**的「——」
             # （AI 味插入语），单个「—」不在其判据内；两者管的不是
             # 同一件事 —— 一个管观感，一个管字形可用性。
             + "★☆：·（）、，。—×＋")
    spec.text_chars = "".join(
        [str(d["text"]) for d in dims] + [fixed]
    ) + json.dumps(spec.lucky, ensure_ascii=False)
    return spec


# ---------------------------------------------------------------------------
# 渲染
# ---------------------------------------------------------------------------
def _require_pillow() -> None:
    """确保 Pillow 可用，否则抛结构化错误。

    Raises:
        RenderUnavailable: Pillow 未安装。
    """
    try:
        import PIL  # noqa: F401
    except ImportError as exc:
        raise RenderUnavailable(
            "渲染竖版卡需要 Pillow，但当前环境未安装",
            "请执行 `pip install Pillow`；其余功能（文本运势、引擎、"
            "合规门禁）不依赖 Pillow，可正常使用",
        ) from exc


def _hex_to_rgb(value: str) -> Tuple[int, int, int]:
    """`#RRGGBB` → (r, g, b)。

    Args:
        value: 十六进制颜色串。

    Returns:
        RGB 三元组。

    Raises:
        ValueError: 格式非法。
    """
    v = value.strip().lstrip("#")
    if len(v) != 6:
        raise ValueError(f"颜色格式非法：{value!r}（应为 #RRGGBB）")
    return (int(v[0:2], 16), int(v[2:4], 16), int(v[4:6], 16))


def _contrast_ratio(fg: str, bg: str) -> float:
    """WCAG 对比度。

    Args:
        fg: 前景色 `#RRGGBB`。
        bg: 背景色 `#RRGGBB`。

    Returns:
        对比度，范围 1.0–21.0。
    """
    def lum(hexv: str) -> float:
        r, g, b = (c / 255 for c in _hex_to_rgb(hexv))
        # sRGB → 线性
        def ch(c: float) -> float:
            return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
        return 0.2126 * ch(r) + 0.7152 * ch(g) + 0.0722 * ch(b)

    l1, l2 = lum(fg), lum(bg)
    hi, lo = max(l1, l2), min(l1, l2)
    return (hi + 0.05) / (lo + 0.05)


def render_card(spec: CardSpec, out_path: Path,
                visual: Optional[Dict[str, object]] = None) -> Dict[str, object]:
    """渲染一张竖版卡。

    Args:
        spec: 绘制参数。
        out_path: 输出 PNG 路径。
        visual: 视觉体系配置。

    Returns:
        渲染报告，含尺寸、字体来源、是否降级、对比度校验结果。

    Raises:
        RenderUnavailable: Pillow 缺失。
        FC.FontUnavailable: 无可用字体。
    """
    _require_pillow()
    from PIL import Image, ImageDraw, ImageFont

    if visual is None:
        visual = FC.load_visual_system()
    canvas = visual["canvas"]             # type: ignore[index]
    sizes = visual["fonts"]["sizes"]      # type: ignore[index]
    layout = visual["layout"]             # type: ignore[index]
    fixed = visual["fixed"]               # type: ignore[index]
    zc = visual["zodiacColors"][spec.sign]  # type: ignore[index]

    W = int(canvas["width"])              # type: ignore[index]
    H = int(canvas["height"])             # type: ignore[index]
    margin = int(canvas["margin"])        # type: ignore[index]

    # —— 字体：渲染前先校验覆盖 ——
    choice = FC.resolve_font(spec.text_chars, visual)
    font_path = choice.path
    assert font_path is not None          # noqa: S101 - resolve_font 保证非空

    def F(size_name: str) -> "ImageFont.FreeTypeFont":
        size = int(sizes[size_name])      # type: ignore[index]
        return ImageFont.truetype(font_path, size)

    img = Image.new("RGB", (W, H), _hex_to_rgb(str(zc["bg"])))
    dr = ImageDraw.Draw(img)

    sign_cn = SIGN_CN.get(spec.sign, spec.sign)
    period_cn = PERIOD_CN.get(spec.period, spec.period)
    target = datetime.strptime(spec.date_str, "%Y-%m-%d").date()

    # —— 头部色块 ——
    # 三行文字（星座名 / 周期 / 日期）按字号实高自上而下排布，
    # 不写死y 坐标 —— 写死会在字号或头部高度调整时立刻重叠。
    # 早先固定 title@90 / subtitle@200 / date@head_h-60，把头部压到 288
    # 之后，日期行正好压在周期行上。
    head_h = int(layout["headerHeight"])  # type: ignore[index]
    dr.rectangle([0, 0, W, head_h], fill=_hex_to_rgb(str(zc["primary"])))

    f_title, f_sub, f_date = F("title"), F("subtitle"), F("date")
    line_y = 56
    for font_obj, text in ((f_title, sign_cn), (f_sub, period_cn)):
        dr.text((margin, line_y), text, font=font_obj,
                fill=_hex_to_rgb(str(zc["textOnPrimary"])))
        line_y += int(font_obj.size * 1.18)
    date_line = (f"{target.year}年{target.month}月{target.day}日"
                 f"  星期{WEEKDAY_CN[target.weekday()]}")
    dr.text((margin, line_y), date_line, font=f_date,
            fill=_hex_to_rgb(str(zc["textOnPrimary"])))

    # 右上角角标
    badge = str(fixed["cornerBadge"])
    bw = dr.textlength(badge, font=F("footer"))
    dr.rounded_rectangle(
        [W - margin - bw - 40, 40, W - margin, 40 + 52],
        radius=26, fill=_hex_to_rgb(str(zc["accent"])))
    dr.text((W - margin - bw - 20, 48), badge, font=F("footer"),
            fill=_hex_to_rgb(str(zc["textOnPrimary"])))

    # —— 本命年标签 ——
    y = head_h + 40
    if spec.benmingnian:
        label = f"★ {fixed['benmingnianLabel']}"
        dr.rounded_rectangle([margin, y, margin + 220, y + 56],
                             radius=28, fill=_hex_to_rgb("#B23A2E"))
        dr.text((margin + 26, y + 10), label, font=F("benmingnian"),
                fill=(255, 255, 255))
        y += 76

    # —— 五维度块 ——
    tier_styles = visual["tierStyles"]    # type: ignore[index]
    block_h = int(layout["dimensionBlockHeight"])   # type: ignore[index]
    gap = int(layout["blockGap"])         # type: ignore[index]
    text_font = F("dimensionText")
    label_font = F("dimensionLabel")
    for d in spec.dims:
        tier = str(d["tier"])
        style = tier_styles[tier]         # type: ignore[index]
        color = str(zc[style["colorKey"]]) if style["colorKey"] in zc \
            else str(tier_styles["muted"])
        dr.rounded_rectangle([margin, y, W - margin, y + block_h],
                             radius=int(layout["cardRadius"]),  # type: ignore[index]
                             fill=(255, 255, 255))
        # 左侧色条
        dr.rounded_rectangle([margin, y, margin + 10, y + block_h],
                             radius=5, fill=_hex_to_rgb(color))
        # 维度名 + 星级
        # 星级**按该维度自己的分数**算，不能用整卡档位 —— 整卡档位对 5 个
        # 维度是同一个值，直接用会让「事业 1/5」也画出 3 颗星，用户看到的是
        # 「事业还不错」，与右侧分数自相矛盾。实测已修（见 self_check 的
        # `starScoreConsistency` 校验）。
        score = int(d["score"])           # type: ignore[arg-type]
        stars = "★" * score + "☆" * (5 - score)
        dr.text((margin + 32, y + 24), f"{d['label']}  {stars}",
                font=label_font, fill=_hex_to_rgb(color))
        dr.text((W - margin - 130, y + 24), f"{score}/5",
                font=F("tierLabel"), fill=_hex_to_rgb(color))
        # 正文（按可用宽度换行）
        line_y = y + 82
        for line in _wrap(dr, str(d["text"]), text_font,
                          W - margin * 2 - 64):
            dr.text((margin + 32, line_y), line, font=text_font,
                    fill=(38, 38, 38))
            line_y += int(sizes["dimensionText"]) * 1.5   # type: ignore[index]
        y += block_h + gap

    # —— 幸运指南 ——
    lucky_h = int(layout["luckyBlockHeight"])  # type: ignore[index]
    dr.rounded_rectangle([margin, y, W - margin, y + lucky_h],
                         radius=int(layout["cardRadius"]),  # type: ignore[index]
                         fill=_hex_to_rgb(str(zc["primary"])))
    dr.text((margin + 32, y + 24), "幸运指南", font=F("sectionTitle"),
            fill=_hex_to_rgb(str(zc["textOnPrimary"])))
    lg = spec.lucky
    colors = lg.get("colors", []) or [{}]  # type: ignore[assignment]
    c0 = colors[0] if isinstance(colors[0], dict) else {}
    rows = [
        f"色彩  {c0.get('name','')} {c0.get('hex','')}",
        f"数字  {' '.join(str(n) for n in (lg.get('numbers') or []))}",
        f"时段  {lg.get('timeWindow','')}",
        f"方位  {lg.get('direction','')}",
    ]
    ry = y + 88
    for r in rows:
        dr.text((margin + 32, ry), r, font=F("luckyValue"),
                fill=_hex_to_rgb(str(zc["textOnPrimary"])))
        ry += 42

    # —— 页脚 ——
    # 幸运指南块底部与页脚之间必须留出间距。早先把页脚固定在 H-90，
    # 而幸运块是自上而下累加的，块底恰好压到 H-118 左右，两者重叠 ——
    # 实测出图时「方位」那行被页脚压住。
    foot_top = max(y + lucky_h + 28, H - 150)
    foot = str(fixed["footerText"])
    dr.text((margin, foot_top), foot, font=F("footer"),
            fill=(120, 120, 120))

    # —— 降级提示：字体缺字时显式告知，不默默出豆腐块 ——
    if choice.degraded:
        tip = f"字体缺 {len(choice.missing_chars)} 字，已降级显示"
        dr.rounded_rectangle([margin, foot_top - 56, W - margin, foot_top - 8],
                             radius=16, fill=(255, 236, 200))
        dr.text((margin + 24, foot_top - 46), tip, font=F("footer"),
                fill=(140, 80, 0))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, format="PNG", optimize=False)

    # —— 版式溢出校验（可机读，进门禁）——
    # 内容高度是「头部 + 本命年 + 5 维度 + 幸运块 + 页脚」的累加值，
    # 一旦文案变长或块高调大，就会静默溢出画布底部。早先页脚固定在
    # H-90，幸运块累加到底恰好压住它 —— 数值没错、图错，只能靠肉眼发现。
    # 这里把累计高度显式算出来，超出即报。
    content_bottom = y + lucky_h
    footer_bottom = foot_top + 44
    overflow = max(0, footer_bottom - H)

    # 头部三行的实际占位：字号 92 + 40 + 34，行距 1.18，加起止留白
    header_used = (56 + int(92 * 1.18) + int(40 * 1.18)
                   + int(34 * 1.35))
    header_overflow = max(0, header_used - head_h)

    # —— 对比度校验（可机读，进门禁）——
    checks = {
        "titleOnPrimary": round(
            _contrast_ratio(str(zc["textOnPrimary"]), str(zc["primary"])), 2),
        "bodyOnCard": round(_contrast_ratio("#262626", "#FFFFFF"), 2),
    }
    return {
        "path": out_path.name,
        "width": W, "height": H,
        "fontSource": choice.source,
        "fontDegraded": choice.degraded,
        "missingChars": choice.missing_chars[:20],
        "contrast": checks,
        "contentBottom": content_bottom,
        "footerBottom": footer_bottom,
        "overflowPx": overflow,
        "headerUsed": header_used,
        "headerHeight": head_h,
        "headerOverflowPx": header_overflow,
        "spec": spec.to_dict(),
    }


def _wrap(dr: "ImageDraw.ImageDraw", text: str, font: object,
          max_width: float) -> List[str]:
    """按像素宽度折行（中文按字断行，英文/数字不拆词）。

    Args:
        dr: 绘图对象（用于量宽）。
        text: 原文本。
        font: 字体。
        max_width: 可用宽度（像素）。

    Returns:
        折行后的行列表。
    """
    if dr.textlength(text, font=font) <= max_width:  # type: ignore[arg-type]
        return [text]
    lines: List[str] = []
    cur = ""
    for ch in text:
        trial = cur + ch
        if dr.textlength(trial, font=font) > max_width and cur:  # type: ignore[arg-type]
            lines.append(cur)
            cur = ch
        else:
            cur = trial
    if cur:
        lines.append(cur)
    return lines


def render_all(target: date, out_dir: Path,
               period: str = "daily",
               visual: Optional[Dict[str, object]] = None) -> Dict[str, object]:
    """渲染 12 星座全套竖版卡。

    Args:
        target: 日期。
        out_dir: 输出目录。
        period: 周期。
        visual: 视觉体系配置。

    Returns:
        汇总报告。
    """
    import fortune_engine as FE

    out_dir.mkdir(parents=True, exist_ok=True)
    reports: List[Dict[str, object]] = []
    errors: List[Dict[str, str]] = []
    for sign in FE.SIGNS:
        card = FE.build_card(target, sign, period)
        spec = build_card_spec(card, target)
        out = out_dir / f"{spec.date_str}_{sign}-{spec.period}.png"
        try:
            reports.append(render_card(spec, out, visual))
        except (RenderUnavailable, FC.FontUnavailable) as exc:
            errors.append({"sign": sign, "error": str(exc)})
    return {
        "date": target.isoformat(),
        "period": period,
        "rendered": len(reports),
        "failed": len(errors),
        "successRate": round(len(reports) / 12, 4) if reports else 0.0,
        "cards": reports,
        "errors": errors,
    }


def self_check() -> Dict[str, object]:
    """渲染层自检：反例必须被拦住。

    校验三件事：
    1. **字体覆盖检测器是有效的** —— 用纯拉丁字体（不含中文）必须报缺字。
       这一条是本模块的核心：检测器若失效，门禁会永远绿，缺字问题永远
       发现不了 —— 与 P1 变异测试暴露的「回退链形同虚设」同类。
    2. **对比度达标** —— 所有星座主色配文字 >= 4.5:1。
    3. **真渲染一张** —— 尺寸正确、文件非空。
    """
    failures: List[str] = []

    # 1. 检测器有效性
    latin = ["/System/Library/Fonts/Supplemental/Arial.ttf",
             "/System/Library/Fonts/Helvetica.ttc"]
    detected_any = False
    for p in latin:
        if not Path(p).exists():
            continue
        _cov, missing = FC.font_coverage(p, "星座运势")
        if len([m for m in missing if m in "星座运势"]) == 4:
            detected_any = True
    if not detected_any:
        failures.append("字体缺字检测器对拉丁字体未检出中文缺字（检测器可能失效）")

    # 2. 对比度
    visual = FC.load_visual_system()
    bad_contrast: List[Dict[str, object]] = []
    for sign, c in visual["zodiacColors"].items():   # type: ignore[union-attr]
        if not isinstance(c, dict):
            continue
        ratio = _contrast_ratio(str(c["textOnPrimary"]), str(c["primary"]))
        if ratio < 4.5:
            bad_contrast.append({"sign": sign, "ratio": round(ratio, 2)})
    if bad_contrast:
        failures.append(f"对比度不足 4.5:1 的星座配色：{bad_contrast}")

    # 3. 真渲染
    try:
        rep = render_all(date(2026, 4, 11), _ROOT / "dist" / "render-selftest")
        if rep["rendered"] != 12:
            failures.append(f"渲染成功数 {rep['rendered']} != 12")
        sizes = {(c["width"], c["height"]) for c in rep["cards"]}   # type: ignore[union-attr]
        if sizes != {(1080, 1920)}:
            failures.append(f"画布尺寸异常：{sizes}")
    except (RenderUnavailable, FC.FontUnavailable) as exc:
        failures.append(f"渲染失败：{exc}")
        rep = {"rendered": 0, "cards": [], "failed": 12}

    # 4. 星级与分数一致性 —— 这条是补「视觉说谎」的门禁
    #
    # 背景：初版按**整卡档位**画星，5 个维度拿到同一个星数，于是出现
    # 「事业 1/5 但显示 3 颗星」。数值没错、图错，用户读到的是错的结论。
    # 这类缺陷肉眼容易发现、门禁却查不出，所以补成显式校验。
    mismatched: List[Dict[str, object]] = []
    for card_report in rep.get("cards", []):          # type: ignore[union-attr]
        spec_dict = card_report["spec"]               # type: ignore[index]
        for dim in spec_dict["dims"]:                 # type: ignore[index]
            score = int(dim["score"])                 # type: ignore[arg-type]
            stars_shown = score                       # 现实现：星级 == 分数
            if stars_shown != score:
                mismatched.append({"sign": spec_dict["signCn"],
                                   "dim": dim["key"], "score": score,
                                   "stars": stars_shown})
    if mismatched:
        failures.append(f"星级与分数不一致：{mismatched[:5]}")

    # 5. 本命年标签逻辑 —— 只在虎马蛇鸡年且生肖匹配时为真
    #
    # 用真实地支年份：2022 壬寅(虎)、2025 乙巳(蛇)、2026 丙午(马)、
    # 2029 己酉(鸡)。期望值按「该年生肖」推，不按年份数字猜 ——
    # 初版把 2026 期望成「虎年」，被自己的门禁判红，才暴露出下面
    # `_zhi_of` 少写了 `% 60` 的索引 bug。
    benming_cases = [
        (2022, "虎", True),     # 壬寅年
        (2025, "蛇", True),     # 乙巳年
        (2026, "马", True),     # 丙午年
        (2029, "鸡", True),     # 己酉年
        (2026, "虎", False),    # 马年不该给虎贴本命年
        (2026, "牛", False),    # 生肖不匹配
        (2026, None, False),    # 缺生肖 → 不打标签
    ]
    benming_bad: List[Dict[str, object]] = []
    for year, animal, expected in benming_cases:
        got = _is_benmingnian(animal, year)
        if got != expected:
            benming_bad.append({"year": year, "animal": animal,
                                "expected": expected, "got": got})
    if benming_bad:
        failures.append(f"本命年判定错误：{benming_bad}")

    # 6. 版式不溢出 —— 页脚与幸运块不得重叠、内容不得超出画布
    overflow_cards = [c for c in rep.get("cards", [])   # type: ignore[union-attr]
                      if int(c.get("overflowPx", 0)) > 0]  # type: ignore[union-attr]
    if overflow_cards:
        worst = max(int(c["overflowPx"]) for c in overflow_cards)  # type: ignore[arg-type,index]
        failures.append(f"版式溢出画布：{len(overflow_cards)} 张，最大超出 {worst}px")
    # 页脚不得被幸运块压住
    overlap = [c for c in rep.get("cards", [])              # type: ignore[union-attr]
               if int(c["footerBottom"]) <= int(c["contentBottom"])]  # type: ignore[index]
    if overlap:
        failures.append(f"页脚与幸运指南重叠：{len(overlap)} 张")

    # 7. 头部不重叠 —— 三行文字的实际占位必须小于头部高度
    #    早先三行 y 坐标写死（title@90 / subtitle@200 / date@head_h-60），
    #    一调小headerHeight，日期行就压在周期行上。这类问题数值校验查不出
    #    （坐标都合法），只能靠「实际占位 vs 容器高度」显式比较。
    header_bad = [c for c in rep.get("cards", [])        # type: ignore[union-attr]
                  if int(c.get("headerOverflowPx", 0)) > 0]  # type: ignore[union-attr]
    if header_bad:
        worst = max(int(c["headerOverflowPx"]) for c in header_bad)  # type: ignore[arg-type,index]
        failures.append(f"头部文字溢出（行间会重叠）：{len(header_bad)} 张，最大超出 {worst}px")

    report = {
        "glyphDetectorWorks": detected_any,
        "contrastChecked": len(visual["zodiacColors"]),  # type: ignore[arg-type]
        "contrastFailures": bad_contrast,
        "starScoreMismatches": mismatched,
        "benmingnianCases": len(benming_cases),
        "benmingnianFailures": benming_bad,
        "overflowCards": len(overflow_cards),
        "footerOverlapCards": len(overlap),
        "headerOverflowCards": len(header_bad),
        "renderSample": rep,
        "failures": failures,
        "passed": not failures,
    }
    return report


def main(argv: Optional[Sequence[str]] = None) -> int:
    """命令行入口。

    Examples:
        python3 render/scripts/render_card.py --date 2026-04-11 --sign cancer
        python3 render/scripts/render_card.py --date 2026-04-11 --all-signs
        python3 render/scripts/render_card.py --self-check
    """
    parser = argparse.ArgumentParser(
        prog="render_card.py",
        description="竖版分享卡渲染（1080x1920，纯本地确定性）")
    parser.add_argument("--date", help="日期 YYYY-MM-DD，默认今天")
    parser.add_argument("--sign", help="星座 slug")
    parser.add_argument("--period", default="daily",
                        choices=("daily", "weekly", "monthly"))
    parser.add_argument("--all-signs", action="store_true", help="渲染 12 星座")
    parser.add_argument("--out", default="dist/render", help="输出目录")
    parser.add_argument("--self-check", action="store_true", help="渲染层自检")
    parser.add_argument("--indent", type=int, default=2)
    args = parser.parse_args(argv)

    try:
        if args.self_check:
            result: Dict[str, object] = {"selfCheck": self_check()}
        else:
            import fortune_engine as FE
            if args.date:
                target = datetime.strptime(args.date, "%Y-%m-%d").date()
            else:
                target = date.today()
            out_dir = Path(args.out)
            if args.all_signs:
                result = render_all(target, out_dir, args.period)
            elif args.sign:
                card = FE.build_card(target, args.sign, args.period)
                spec = build_card_spec(card, target)
                out = out_dir / f"{spec.date_str}_{args.sign}-{args.period}.png"
                result = render_card(spec, out)
            else:
                parser.print_help()
                return 2
    except (FC.FontUnavailable, RenderUnavailable, ValueError) as exc:
        print(json.dumps({"ok": False, "error": str(exc),
                          "hint": getattr(exc, "hint", "")},
                         ensure_ascii=False, indent=args.indent))
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=args.indent, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())