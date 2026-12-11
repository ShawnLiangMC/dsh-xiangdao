#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""字体解析与缺字检测（渲染层前置，零第三方依赖）。

为什么需要单独一个模块
--------------------
Pillow 在字体缺字时**不报错**：字被静默渲染成「豆腐块」（□）或干脆
留空，肉眼要等到出图后才看得见。shengxiao-share-card 的教训正是这条 ——
「改文案后必须重跑 build_font.py，否则新字不在字体里，会渲染成豆腐块，
而且 Pillow 不会报错」。本模块把这件事**提前到渲染之前**：给定一段文本
和字体路径，先查该字体是否覆盖全部字符，缺字直接报出来。

降级策略（不崩溃，明确提示）
--------------------------
1. 按 `visual-system.json` 的 `fonts.searchOrder` 依次尝试；
2. 逐个校验「能否覆盖本卡实际用到的全部字符」，覆盖则采用；
3. 全部候选都覆盖不了 → 选覆盖最多的那个，**并在返回值里带上
   `missingChars` 与 `degraded=True`**，由渲染层在图上打出显式提示，
   而不是默默出一张有豆腐块的图；
4. 一个字体都找不到 → 抛 `FontUnavailable`，附已尝试路径清单。

**不使用 `ImageFont.truetype(...)` 的默认兜底**：那会静默换成一个
不含中文的字体，图上全是方块，比报错更难排查。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

__all__ = [
    "FontUnavailable",
    "FontChoice",
    "load_visual_system",
    "candidate_paths",
    "font_coverage",
    "resolve_font",
    "renderable_chars",
]

_HERE = Path(__file__).resolve().parent
_RENDER_ROOT = _HERE.parent
VISUAL_SYSTEM_PATH = _RENDER_ROOT / "assets" / "visual-system.json"


class FontUnavailable(RuntimeError):
    """一个可用字体都找不到。

    Attributes:
        tried: 已尝试过的路径清单（用于提示用户怎么修）。
    """

    def __init__(self, tried: Sequence[str]) -> None:
        super().__init__("未找到任何可用中文字体")
        self.tried = list(tried)


class FontChoice:
    """字体解析结果。

    Attributes:
        path: 实际采用的字体文件路径（**绝对路径**，供 `truetype()` 用）。
        covered: 该字体覆盖的字符数。
        total: 待检字符总数。
        missing_chars: 缺失字符（已去重、已排序）。
        degraded: 是否为降级使用（有缺字）。
        source: `bundled`（随包）/ `system`（系统）/ `none`。
        display_path: 供报告与错误提示使用的展示名（包内相对路径或
            系统路径原名）。**不用 `path` 做展示** —— 那会把本机绝对
            路径写进出参与报告，属于信息脱敏红线。
    """

    def __init__(self, path: Optional[str], covered: int, total: int,
                 missing_chars: Sequence[str], source: str,
                 display_path: Optional[str] = None) -> None:
        self.path = path
        self.covered = covered
        self.total = total
        self.missing_chars = list(missing_chars)
        self.degraded = bool(missing_chars)
        self.source = source
        self.display_path = display_path if display_path is not None else path

    def to_dict(self) -> Dict[str, object]:
        """转为可 JSON 序列化的字典（供门禁与报告使用）。"""
        return {
            "path": self.display_path,
            "covered": self.covered,
            "total": self.total,
            "missingCount": len(self.missing_chars),
            "missingChars": self.missing_chars[:40],
            "degraded": self.degraded,
            "source": self.source,
        }

    def __repr__(self) -> str:  # pragma: no cover - 调试用
        return (f"FontChoice(path={self.path!r}, covered={self.covered}/"
                f"{self.total}, degraded={self.degraded})")


def load_visual_system(path: Optional[Path] = None) -> Dict[str, object]:
    """载入视觉体系配置。

    Args:
        path: 可选的配置路径，默认 `render/assets/visual-system.json`。

    Returns:
        配置字典。

    Raises:
        FileNotFoundError: 配置文件不存在。
        json.JSONDecodeError: 配置 JSON 非法。
    """
    target = path or VISUAL_SYSTEM_PATH
    if not target.exists():
        raise FileNotFoundError(f"视觉体系配置不存在：{target.name}")
    return json.loads(target.read_text(encoding="utf-8"))


def candidate_paths(visual: Optional[Dict[str, object]] = None
                    ) -> List[Tuple[str, str, str]]:
    """给出候选字体路径、来源标记与展示名，按优先级排序。

    随包字体排在系统字体之前 —— 别人机器上不一定装了同样的中文字体，
    随包字体是唯一能保证「不出方块」的手段。

    **必须返回绝对路径**：早先这里对相对路径原样返回
    （`"assets/fonts/X.ttf"`），而 `ImageFont.truetype()` 按**进程 CWD**
    解析。于是只要调用方不是从 `render/` 目录启动，随包字体就加载失败，
    `font_coverage` 返回「全缺」，`resolve_font` 静默改判系统字体 ——
    「随包字体优先」这条设计在实测里从未生效过，而报告一直写
    `fontSource: system` 也没人觉得不对。这类「配置写了但没走」的缺陷
    比没有配置更难发现。

    Args:
        visual: 已载入的视觉体系配置；为None 时自行载入。

    Returns:
        `[(绝对路径, 来源, 展示名), ...]`，`来源` ∈ {bundled, system}。
        展示名是**包内相对路径或系统路径原名**，供报告与错误提示用，
        不把本机绝对路径写进出参。
    """
    if visual is None:
        visual = load_visual_system()
    fonts = visual.get("fonts", {})      # type: ignore[assignment]
    order: List[str] = list(fonts.get("searchOrder", []))  # type: ignore[arg-type]
    out: List[Tuple[str, str, str]] = []
    for raw in order:
        p = Path(raw)
        if p.is_absolute():
            if p.exists():
                out.append((str(p), "system", raw))
        else:
            # 相对路径按「render/」为根解析，并转成绝对路径再返回
            resolved = (_RENDER_ROOT / raw).resolve()
            if resolved.exists():
                out.append((str(resolved), "bundled", raw))
    return out


def renderable_chars() -> str:
    """本包渲染时可能用到的字符全集（用于字体覆盖门禁）。

    取自：视觉体系里的中文标签 + 引擎可能输出的动态部分（数字、标点、
    星期、月份、节气名、生肖名、星宿名）。**动态部分必须显式列出** ——
    只查静态文案会漏掉「文案没变但引擎输出变了」的缺字。

    Returns:
        字符全集字符串。
    """
    import sys
    # 引擎与知识库里的动态文本来源
    extra_sources = [
        _RENDER_ROOT.parent / "engine" / "data" / "solar-terms.json",
        _RENDER_ROOT.parent / "engine" / "data" / "birthday-mapping.json",
    ]
    sys.path.insert(0, str(_RENDER_ROOT.parent / "engine" / "scripts"))
    from fortune_engine import DIMENSIONS, SIGNS  # type: ignore

    chars: set = set()
    # 静态文案
    fixed = {
        "仅供娱乐与文化参考", "小浣熊肖恩", "文化参考，不构成专业建议",
        "本命年", "每日运势", "整体运势", "爱情运势", "事业运势",
        "财运运势", "健康运势", "幸运指南", "幸运色彩", "幸运数字",
        "幸运时段", "幸运方位", "速配", "今日", "本周", "本月",
        "年 月 日 星期 一二三四五六", "生肖 星座 星宿 农历 公历",
        "青龙 白虎 朱雀 玄武", "顺 平 缓", "立春 雨水 惊蛰 春分",
        "清明 谷雨 立夏 小满 芒种 夏至 小暑 大暑 立秋 处暑",
        "白露 秋分 寒露 霜降 立冬 小雪 大雪 冬至 小寒 大寒",
        "鼠 牛 虎 兔 龙 蛇 马 羊 猴 鸡 狗 猪",
        "角 亢 氐 房 心 尾 箕 斗 牛 女 虚 危 室 壁 奎 娄 胃",
        "昴 毕 觜 参 井 鬼 柳 星 张 翼 轸",
        "：·（）()、，。！？—－×÷+-/%℃",
        # ★☆ 是星级与本命年标签用字；缺了它们图上直接出豆腐块，
        # 而 `render_card.text_chars` 早先也没列，两层同时漏。
        "★☆",
    }
    # **必须逐条短语展开成单字**：直接 `chars.update(fixed)` 会把整条
    # 短语当成一个集合元素，join 出来的「字符全集」长度按短语累计
    # （541），而去重后真实字符只有 291 —— 长度指标失真，门禁报告里
    # `charsetSize` 也就一直是个虚高的数。
    for phrase in fixed:
        chars.update(phrase)
    for d in DIMENSIONS:
        chars.update(str(d))
    for extra in extra_sources:
        if extra.exists():
            try:
                chars.update(extra.read_text(encoding="utf-8"))
            except (UnicodeDecodeError, OSError):  # pragma: no cover
                pass
    for ch in "0123456789":
        chars.add(ch)
    # 去掉控制字符与不可见字符
    return "".join(sorted(c for c in chars if c.isprintable() and not c.isspace()))


def font_coverage(font_path: str, text: str) -> Tuple[int, List[str]]:
    """检测字体对文本的覆盖情况。

    **不能用「宽度是否与豆腐块一致」判定** —— 实测中文与拉丁字体多为
    等宽，一排汉字的 advance 恰好等于 `.notdef` 方块宽度，会把221 个正常
    汉字全判成缺字（假阴性更糟：门禁永远红）。

    **也不能用 `getmask() is None`** —— 缺字时 Pillow照样返回豆腐块
    bitmap，Arial 对 `座` 也返回非空。

    可靠做法是**比对字形位图本身**：先渲染私用区码位（`.notdef` 豆腐块）
    作为基准，再把待检字符的位图与之逐像素比较。
    * 真缺字 → 位图与豆腐块**完全一致**；
    * 真有字→ 位图与豆腐块**必然不同**（哪怕宽高相同，笔画分布也不同）。

    对空位图（纯空白字符，如全角空格）单独放行 —— 它有真字形，只是没笔画。

    Args:
        font_path: 字体文件路径。
        text: 待检文本。

    Returns:
        `(覆盖字符数, 缺失字符列表)`。
    """
    from PIL import ImageFont

    try:
        font = ImageFont.truetype(font_path, 24)
    except Exception:  # noqa: BLE001 - 字体损坏也按「不可用」处理
        return 0, sorted(set(text))

    def bitmap_of(ch: str) -> Optional[bytes]:
        """取单字符位图的原始字节；失败返回 None。"""
        try:
            mask = font.getmask(ch)
            size = mask.size
            if not size or size[0] == 0 or size[1] == 0:
                return b""          # 空白但有真字形
            return bytes(mask)      # type: ignore[arg-type]
        except Exception:  # noqa: BLE001
            return None

    # 取私用区码位作豆腐块基准（任一即可，取第一个能渲染出非空位图的）
    notdef_bm: Optional[bytes] = None
    for probe in ("\ue05f", "\ue05e", "\ue0ff", "\uf8ff"):
        bm = bitmap_of(probe)
        if bm:
            notdef_bm = bm
            break

    missing: List[str] = []
    covered = 0
    for ch in sorted(set(text)):
        if ch.isspace():
            covered += 1
            continue
        bm = bitmap_of(ch)
        if bm is None:
            missing.append(ch)
            continue
        if notdef_bm is not None and bm == notdef_bm:
            # 与豆腐块逐字节相同 → 确认缺字
            missing.append(ch)
            continue
        covered += 1
    return covered, missing


def resolve_font(text: str,
                 visual: Optional[Dict[str, object]] = None,
                 size: int = 32) -> FontChoice:
    """为一段文本挑选覆盖度最高的字体。

    优先选「完全覆盖」的；若无，则选覆盖最多的并标记 `degraded=True`，
    由调用方决定是否在图上打出提示。

    Args:
        text: 将要渲染的文本（决定需要哪些字形）。
        visual: 视觉体系配置。
        size: 试渲染用的字号（仅影响 Pillow 加载，不影响判定）。

    Returns:
        字体选择结果。

    Raises:
        FontUnavailable: 一个候选字体都不存在。
    """
    if visual is None:
        visual = load_visual_system()
    cands = candidate_paths(visual)
    if not cands:
        raise FontUnavailable(list(visual.get("fonts", {}).get(
            "searchOrder", [])))  # type: ignore[union-attr]

    best: Optional[FontChoice] = None
    tried: List[str] = []
    for path, source, display in cands:
        tried.append(display)
        covered, missing = font_coverage(path, text)
        choice = FontChoice(path, covered, len(set(text)), missing, source)
        # 报告里用展示名（包内相对路径），不暴露本机绝对路径
        choice.display_path = display
        if not missing:
            return choice# 完全覆盖，直接用
        if best is None or choice.covered > best.covered:
            best = choice
    assert best is not None      # noqa: S101 - cands 非空则 best 必赋值
    return best