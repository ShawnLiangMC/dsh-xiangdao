#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""**随包字体子集构建器**（P2）。

为什么要随包带字体
------------------
本包定位「全部免 API Key 离线可用」，渲染层也就不能假设目标机器装了
中文字体。Pillow 在缺字时**不报错**，字被静默渲染成豆腐块，肉眼要等到
出图后才看得见。所以本包把一个**覆盖全部用字的字体子集**放进
`render/assets/fonts/`，随 zip 一起分发。

为什么必须子集化
----------------
中文字体全集动辄 10-40 MB（STHeiti Medium.ttc 含两个字面约 40 MB），
随包分发太大；而本包实际用字只有数百个。子集化后通常能压到 300 KB 上下，
且**只保留需要的字形** —— 反过来也构成一条约束：以后新增文案若引入
子集外的字，渲染就会缺字，门禁会立刻报出来，逼你重跑本脚本。这正是
我们要的「缺字不可静默」。

字符集口径（与门禁 10 对齐）
---------------------------
`collect_charset()` = 静态 UI 文案 + **真实渲染路径**（730 天 × 12 星座
全量跑引擎取 `text_chars`）+ `font_check.renderable_chars()`（防御性
超集：引擎*可能*输出的动态字符，如节气名、星宿名）。三者取并集 ——
门禁 10 的覆盖判据用的正是 `renderable_chars()`，构建口径与门禁口径
必须一致，否则会出现「门禁要的字构建没给」。

许可证与归属（自动派生，不写死）
--------------------------------
不同源字体许可证完全不同：Noto Sans SC / Source Han Sans 是 SIL OFL 1.1，
macOS 随附的 STHeiti（华文字面，Copyright SinoType）受 Apple 许可约束。
**把任一许可证原文硬编码进本脚本都是错的** —— 换源字体时许可证不会
跟着换，包内就会出现「字体是 A 家的、许可证是 B 家的」的错配。
故本脚本从**源字体自己的 name 表**（版权行 + 许可证描述）派生
`LICENSE.txt` 内容，并附一段固定的子集加工说明。任何源字体都得到
诚实归属。

Reserved Font Name 处理
----------------------
OFL 字体（如 Noto Sans SC）的 Reserved Font Name 条款禁止把修改版以
原名字分发。子集化属于修改，所以本脚本会把字体的内部名改成
`MysticFortuneSans`，无论源字体是什么都执行 —— 这是干净的改名惯例。
非 OFL 源字体（如 STHeiti）虽不受 RFN 约束，同样改名，避免与系统字体
同名造成混淆。

用法
----
::

    python3 render/scripts/build_font.py                        # 用默认源构建
    python3 render/scripts/build_font.py --src X.ttf            # 指定源字体
    python3 render/scripts/build_font.py --src X.ttc --font-index 1  # ttc 选字面
    python3 render/scripts/build_font.py --check                # 只校验不构建
    python3 render/scripts/build_font.py --verbose              # 打印字符集明细

设计约束
--------
* **零硬编码字表**：字符集由数据文件与文案源**扫描**得到，不手抄。手抄
  字表必然漏字，且漏了没人知道。
* **默认源需联网下载**，下载失败时给出明确错误与手动放置指引，不静默
  跳过 —— 静默跳过等于「以为有字体其实没有」。构建机无网络时，可用
  `--src` 指到本地中文字体（如 macOS 的 STHeiti Medium.ttc，
  简体字面为 `--font-index 1`）。
* ``--check`` 供门禁调用：字体缺失或缺字一律非零退出。
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Set, Tuple

_HERE = Path(__file__).resolve().parent
_RENDER_ROOT = _HERE.parent
_PKG_ROOT = _RENDER_ROOT.parent

# 引擎模块（字符集沿真实渲染路径收集时需要）
sys.path.insert(0, str(_PKG_ROOT / "engine" / "scripts"))
import fortune_engine as FE  # noqa: E402

#: 随包字体输出位置
FONT_DIR = _RENDER_ROOT / "assets" / "fonts"
FONT_NAME = "MysticFortuneSans-Regular.ttf"
FONT_PATH = FONT_DIR / FONT_NAME
#: 许可证/归属文件。**内容从源字体 name 表自动派生**（见
#: `_license_text_for`）—— 不硬编码任一许可证原文，换源字体时归属
#: 不会错配。历史上这里叫 `OFL.txt` 且写死 Noto 许可证，实际源字体
#: 换成 STHeiti 后许可证与字体对不上，属于会随包发布出去的错配。
LICENSE_PATH = FONT_DIR / "LICENSE.txt"

#: 默认源字体（Google Fonts 官方仓库，OFL 1.1 授权）
DEFAULT_SRC_URL = (
    "https://cdn.jsdelivr.net/gh/google/fonts@main/ofl/notosanssc/"
    "NotoSansSC%5Bwght%5D.ttf"
)
DEFAULT_SRC = Path("/tmp/NotoSansSC-var.ttf")

#: 子集加工说明（附在派生许可证内容之后，与源字体许可证无关的固定段落）。
_SUBSET_PROVENANCE = """\
Derived work notice
--------------------
MysticFortuneSans-Regular.ttf is a subset of the source font named above,
built by mysticism-zodiac-fortune (render/scripts/build_font.py). Only the
glyphs used by this package were retained; glyph outlines were not modified.
The font name was changed to "MysticFortuneSans"; the source font's own name
(and any Reserved Font Name, where the source uses the SIL OFL) is not used
by this derived work.
"""


def _license_text_for(source: "TTFont") -> str:
    """从源字体的 name 表派生许可证/归属文件内容。

    **为什么派生而不写死**：源字体不同，许可证完全不同（OFL 1.1 /
    Apple 许可 / 其他）。写死任一文本，换源字体时包内就会出现
    「字体是 A 家的、许可证是 B 家的」错配 —— 而这种错配会随包发布
    出去，比没有许可证更难发现。派生内容对任何源字体都诚实。

    Args:
        source: 已加载的源字体（子集化之前）。

    Returns:
        许可证/归属文件文本：源字体版权行与许可证描述（若有）在前，
        子集加工说明在后。
    """
    name_table = source["name"]
    copyright_line = name_table.getDebugName(0) or ""
    family = name_table.getDebugName(1) or ""
    subfamily = name_table.getDebugName(2) or ""
    license_desc = name_table.getDebugName(13) or ""

    parts: List[str] = []
    if copyright_line:
        parts.append(copyright_line)
    full_name = " ".join(p for p in (family, subfamily) if p)
    if full_name:
        parts.append(f"Source font: {full_name}")
    if license_desc:
        parts.append(license_desc)
    else:
        parts.append(
            "No license description is embedded in the source font's name "
            "table. Redistribution of this subset is subject to the terms "
            "under which the source font was obtained."
        )
    parts.append(_SUBSET_PROVENANCE)
    return "\n\n".join(parts) + "\n"


# ---------------------------------------------------------------------------
# 字符集扫描
# ---------------------------------------------------------------------------
def _iter_text_sources() -> Iterable[Path]:
    """降级路径用的数据文件清单（仅在渲染路径不可用时启用）。

    注意这是**兜底**：按文件扫会纳入不会上卡的字符（emoji、占位符），
    字符集偏大；也正因为偏大，它不会漏字。真正的判据是
    `_render_path_charset()`，本函数只为「引擎跑不起来」时保底。
    """
    patterns = [
        _PKG_ROOT / "engine" / "data" / "*.json",
        _PKG_ROOT / "knowledge" / "*.json",
        _PKG_ROOT / "knowledge" / "signs" / "*.md",
        _PKG_ROOT / "render" / "assets" / "*.json",
        _PKG_ROOT / "knowledge" / "*.md",
    ]
    seen: Set[Path] = set()
    for pat in patterns:
        for p in sorted(pat.parent.glob(pat.name)):
            if p not in seen:
                seen.add(p)
                yield p


def _static_ui_text() -> str:
    """卡面与命令行输出的固定文案（不来自数据文件的部分）。"""
    return (
        # 卡面固定文案
        "整体爱情事业财运健康幸运指南"
        "幸运色彩幸运数字幸运时段幸运方位"
        "仅供娱乐与文化参考小浣熊肖恩文化参考，不构成专业建议"
        "本命年每日运势今日本周本月"
        "星期一二三四五六年月日"
        "：·（）、，。！？—－×÷+-/%℃★☆"
        "（）()《》【】、。，；：？！…—·「」『』#"
        "0123456789"
        # 体系名词
        "生肖星座星宿农历公历干支节气立春"
        "青龙白虎朱雀玄武角亢氐房心尾箕斗牛女虚危室壁奎娄胃"
        "昴毕觜参井鬼柳星张翼轸"
        "鼠牛虎兔龙蛇马羊猴鸡狗猪"
        "甲乙丙丁戊己庚辛壬癸子丑寅卯辰巳午未申酉戌亥"
        # 降级提示条（字体缺字时才画，但字必须备着）
        "字体缺字已降级显示"
        # 命令与提示
        "随包字体缺失请运行构建脚本重新生成渲染层不可用"
    )


def _sample_days() -> List[str]:
    """构建字符集时抽样的日期。

    取 2026-01-01 起 730 天（两年，跨一个闰年边界与完整节气周期）。
    730 天是运势门禁的全量口径，字符集构建沿用同一口径 —— 两边不一致
    会出现「门禁跑过的字字体没有」这种对不上的情况。
    """
    from datetime import date, timedelta
    start = date(2026, 1, 1)
    return [(start + timedelta(days=i)).isoformat() for i in range(730)]


def _render_path_charset() -> Tuple[str, int]:
    """沿**真实渲染路径**收集字符：跑引擎 + build_card_spec，取 text_chars。

    为什么不扫数据文件：`quotes.json` 之类文件里有大量**不会上卡**的字符
    （维度 meta 的 emoji、参考文档的占位符）。按文件扫会把它们算进
    字符集，逼字体去包一堆用不着的字形；更糟的是反向 —— 若反过来只信
    文件扫描，哪天渲染路径新增了一处文案，扫描不到就漏字。

    判据只有一个：**能被画到图上的字**。

    Returns:
        ``(字符全集, 卡片数)``。
    """
    sys.path.insert(0, str(_PKG_ROOT / "engine" / "scripts"))
    sys.path.insert(0, str(_RENDER_ROOT / "scripts"))
    import render_card as RC  # type: ignore
    from datetime import date as _date  # noqa: F401

    chars: Set[str] = set()
    count = 0
    for day in _sample_days():
        d = FE._parse_date(day)
        for sign in ("aries", "taurus", "gemini", "cancer", "leo", "virgo",
                     "libra", "scorpio", "sagittarius", "capricorn",
                     "aquarius", "pisces"):
            card = FE.build_card(d, sign, "daily")
            spec = RC.build_card_spec(card, d)
            chars.update(spec.text_chars)
            count += 1
    # 周/月周期的周期名与文案同样要覆盖
    for period in ("weekly", "monthly"):
        d = FE._parse_date("2026-06-15")
        card = FE.build_card(d, "leo", period)
        spec = RC.build_card_spec(card, d)
        chars.update(spec.text_chars)
        count += 1
    return "".join(chars), count


def collect_charset() -> Tuple[str, Dict[str, int]]:
    """得到渲染可能用到的字符全集。

    三个来源取并集，缺一不可：

    1. **静态 UI 文案** —— 卡面固定标签与 CLI 提示；
    2. **真实渲染路径** —— 730 天 × 12 星座全量跑引擎取 `text_chars`，
       这是「能被画到图上的字」的权威集合；
    3. **`font_check.renderable_chars()`** —— 防御性超集（引擎*可能*
       输出的动态字符，如节气名、星宿名）。门禁 10 的覆盖判据用的正是
       它，构建口径必须包含它，否则会出现「门禁要的字构建没给」。

    只保留可打印非空白字符。

    Returns:
        ``(字符全集字符串, 来源统计)``。
    """
    stats: Dict[str, int] = {}
    chars: Set[str] = set()

    fixed = _static_ui_text()
    chars.update(fixed)
    stats["staticUI"] = len(set(fixed))

    try:
        rendered, cards = _render_path_charset()
        chars.update(rendered)
        stats["renderPath"] = len(rendered)
        stats["cardsSampled"] = cards
    except Exception as exc:  # noqa: BLE001
        # 渲染路径不可用（缺引擎/缺依赖）时退化为文件扫描，并在报告里
        # 标记 degraded —— 绝不静默用一个更窄的字符集。
        stats["renderPathError"] = -1
        for src in _iter_text_sources():
            try:
                chars.update(src.read_text(encoding="utf-8"))
            except (UnicodeDecodeError, OSError):
                continue

    # 防御性超集：与门禁 10 的判据同源（font_check.renderable_chars）。
    # 渲染路径跑不通时它更不能缺 —— 那是唯一的兜底。
    try:
        sys.path.insert(0, str(_RENDER_ROOT / "scripts"))
        import font_check as _fc  # noqa: WPS433 - 构建期依赖，仅取字符集
        defensive = _fc.renderable_chars()
        chars.update(defensive)
        stats["renderableChars"] = len(defensive)
    except Exception as exc:  # noqa: BLE001
        # 取不到就明说，不静默用一个更窄的字符集 —— 静默的后果是
        # 门禁 10 拿宽口径判、字体按窄口径建，红得莫名其妙。
        stats["renderableCharsError"] = -1
        print(f"[build_font] 警告：renderable_chars 不可用（{exc}），"
              f"字符集退回渲染路径口径；门禁 10 可能报缺字", file=sys.stderr)

    # 只保留可打印非空白字符
    final = sorted(c for c in chars if c.isprintable() and not c.isspace())
    return "".join(final), stats


# ---------------------------------------------------------------------------
# 构建
# ---------------------------------------------------------------------------
def _ensure_source(src: Optional[Path], verbose: bool) -> Path:
    """确认源字体可用；默认源不存在则尝试下载。"""
    if src is not None:
        if not src.exists():
            raise FileNotFoundError(f"指定的源字体不存在：{src}")
        return src
    if DEFAULT_SRC.exists():
        return DEFAULT_SRC
    # 下载默认源
    import urllib.request
    if verbose:
        print(f"[build_font] 下载默认源字体：{DEFAULT_SRC_URL}")
    DEFAULT_SRC.parent.mkdir(parents=True, exist_ok=True)
    try:
        urllib.request.urlretrieve(DEFAULT_SRC_URL, DEFAULT_SRC)  # noqa: S310
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(
            "无法获取源字体。请手动下载 Noto Sans SC（OFL 1.1）"
            f"并放到 {DEFAULT_SRC}，或用 --src 指定路径。"
            f"原始错误：{exc}"
        ) from exc
    if DEFAULT_SRC.stat().st_size < 100_000:
        raise RuntimeError(
            f"下载到的文件异常小（{DEFAULT_SRC.stat().st_size} 字节），"
            "可能是错误页面而非字体"
        )
    return DEFAULT_SRC


def build(src: Optional[Path] = None, verbose: bool = False,
          font_index: int = 0) -> Dict[str, object]:
    """执行字体子集构建。

    Args:
        src: 源字体路径；None 时用默认源（不存在则下载）。
        verbose: 打印明细。
        font_index: `.ttc` 字体集合的字面索引（0 起）。单字体文件
            （`.ttf`/`.otf`）忽略本参数。macOS 的 STHeiti Medium.ttc
            含两个字面：0 = Heiti TC Medium（繁体）、1 = Heiti SC
            Medium（简体）—— 本包用简体，须传 1。

    Returns:
        构建报告（字符数、体积、缺失字等）。

    Raises:
        RuntimeError: fontTools 不可用或源字体不可用。
    """
    try:
        from fontTools import subset  # type: ignore
        from fontTools.ttLib import TTFont  # type: ignore
        from fontTools.varLib.instancer import instantiateVariableFont  # type: ignore
    except ImportError as exc:
        raise RuntimeError(
            "字体子集化需要 fontTools。请执行 `pip install fontTools`；"
            "该依赖仅构建期需要，运行期不依赖。"
        ) from exc

    source = _ensure_source(src, verbose)
    charset, stats = collect_charset()
    if verbose:
        print(f"[build_font] 源字体：{source}（字面索引 {font_index}）")
        print(f"[build_font] 字符集大小：{len(charset)}")
        for k, v in sorted(stats.items(), key=lambda kv: -kv[1])[:12]:
            print(f"    {k}: +{v}")

    font = TTFont(str(source), fontNumber=font_index)

    # 许可证/归属文本**趁名字表还没被改名前**取好 —— 改名后 name 表里
    # 已是 MysticFortuneSans，再派生就会把「源字体」写成自己。
    license_text = _license_text_for(font)
    # 源字体的名字同样先留档（name[13] 归属描述要用）
    src_family = font["name"].getDebugName(1) or source.name
    src_full = font["name"].getDebugName(4) or src_family

    # 可变字体先实例化成静态 Regular（wght=400），否则子集后仍带变异轴，
    # Pillow 加载行为不可控。
    is_variable = "fvar" in font
    if is_variable:
        if verbose:
            print("[build_font] 检测到可变字体，实例化 wght=400")
        instantiateVariableFont(font, {"wght": 400}, inplace=True)

    # Reserved Font Name：改名，避免以原名字分发修改版
    name_table = font["name"]
    for nid in (1, 3, 4, 6, 16, 17):
        name_table.setName("MysticFortuneSans", nid, 3, 1, 0x409)  # Windows
        name_table.setName("MysticFortuneSans", nid, 1, 0, 0x409)  # Mac
    name_table.setName("Regular", 2, 3, 1, 0x409)
    name_table.setName("Regular", 2, 1, 0, 0x409)
    name_table.setName("MysticFortuneSans-Regular", 4, 3, 1, 0x409)
    name_table.setName("MysticFortuneSans-Regular", 4, 1, 0, 0x409)
    # 归属描述**按实际源字体派生** —— 写死「Noto Sans SC」会在换源后
    # 变成错配的假陈述（字体明明是别家派生的）。
    name_table.setName(
        f"Derived from {src_full}. Subset built by "
        "mysticism-zodiac-fortune.", 13, 3, 1, 0x409,
    )

    options = subset.Options()
    options.name_IDs = ["*"]
    options.notdef_outline = True
    options.recalc_bounds = True
    # GSUB/GPOS/GDEF/morx 是排版整形表，本包不做字符级整形（无连字、
    # 无 Arabic 形态），Pillow 基础排版也不用 —— 且它们常常比 glyf 还大。
    # hdmx/bsln/VDMX/LTSH 是设备度量与基线表，服务屏幕微调与特定
    # 渲染器，Pillow 一概不读 —— Heiti SC Medium 的 hdmx 实测 21KB，
    # 纯属白带。
    options.drop_tables += ["GSUB", "GPOS", "GDEF", "morx",
                            "hdmx", "bsln", "VDMX", "LTSH"]
    options.layout_features = []
    subsetter = subset.Subsetter(options=options)
    subsetter.populate(text=charset)
    subsetter.subset(font)

    FONT_DIR.mkdir(parents=True, exist_ok=True)
    font.save(str(FONT_PATH))
    # 许可证/归属文件**每次重建都刷新**：换源字体重建时，旧的许可证
    # 内容不会自动跟着换，留着就是「字体是 A 家、许可证是 B 家」。
    # 早先这里是 `if not exists` 才写 —— 那正是错配能长期存在的原因。
    LICENSE_PATH.write_text(license_text, encoding="utf-8")

    size = FONT_PATH.stat().st_size
    report: Dict[str, object] = {
        "ok": True,
        "fontPath": str(FONT_PATH.relative_to(_PKG_ROOT)),
        "sourceFont": source.name,
        "sourceFace": src_full,
        "fontIndex": font_index,
        "wasVariable": is_variable,
        "charsetSize": len(charset),
        "fileBytes": size,
        "sourceStats": stats,
        "license": str(LICENSE_PATH.relative_to(_PKG_ROOT)),
        "author": "小浣熊肖恩",
    }
    if verbose:
        print(f"[build_font] 已写出 {FONT_PATH}（{size} 字节）")
    return report


# ---------------------------------------------------------------------------
# 校验（门禁用）
# ---------------------------------------------------------------------------
def check(verbose: bool = False) -> Tuple[bool, Dict[str, object]]:
    """校验随包字体存在且覆盖全部用字。

    这是**门禁判据**，不是提示：缺失或缺字都算失败。

    Returns:
        ``(是否通过, 报告)``。
    """
    report: Dict[str, object] = {"author": "小浣熊肖恩"}
    if not FONT_PATH.exists():
        report.update({"ok": False, "reason": "FONT_MISSING",
                       "expected": str(FONT_PATH.relative_to(_PKG_ROOT))})
        return False, report

    try:
        from fontTools.ttLib import TTFont  # type: ignore
    except ImportError as exc:
        report.update({"ok": False, "reason": "FONTTOOLS_MISSING",
                       "detail": str(exc)})
        return False, report

    charset, _ = collect_charset()
    font = TTFont(str(FONT_PATH))
    cmap = font.getBestCmap()
    missing = [c for c in charset if ord(c) not in cmap]
    report.update({
        "ok": not missing,
        "reason": None if not missing else "CHARS_MISSING",
        "charsetSize": len(charset),
        "covered": len(charset) - len(missing),
        "missingCount": len(missing),
        "missingChars": missing[:60],
        "fontPath": str(FONT_PATH.relative_to(_PKG_ROOT)),
        "fileBytes": FONT_PATH.stat().st_size,
        "licensePresent": LICENSE_PATH.exists(),
    })
    if not LICENSE_PATH.exists():
        report["ok"] = False
        report["reason"] = "LICENSE_MISSING"
    if verbose:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    return bool(report["ok"]), report


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="build_font.py",
        description="随包中文字体子集构建与校验（P2）",
    )
    parser.add_argument("--src", default=None,
                        help="源字体路径；缺省用 Noto Sans SC 可变字体")
    parser.add_argument("--font-index", type=int, default=0,
                        help=".ttc 字体集合的字面索引（0 起）；单字体文件忽略。"
                             "STHeiti Medium.ttc：0=繁体 Heiti TC，"
                             "1=简体 Heiti SC（本包用简体，传 1）")
    parser.add_argument("--check", action="store_true",
                        help="只校验随包字体，不构建")
    parser.add_argument("--verbose", action="store_true")
    parser.add_argument("--indent", type=int, default=2)
    args = parser.parse_args(argv)

    if args.check:
        ok, report = check(verbose=args.verbose)
        if not args.verbose:
            print(json.dumps(report, ensure_ascii=False, indent=args.indent))
        return 0 if ok else 1

    try:
        report = build(Path(args.src) if args.src else None,
                       verbose=args.verbose, font_index=args.font_index)
    except (RuntimeError, FileNotFoundError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)},
                         ensure_ascii=False, indent=args.indent))
        return 1
    print(json.dumps(report, ensure_ascii=False, indent=args.indent))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
