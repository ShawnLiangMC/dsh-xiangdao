#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""单星座速览卡：聊天内直接渲染的紧凑文本形态（L3 渲染层·文本）。

定位
----
竖版分享卡（`render_card.py`）是「发出去」的物料；本模块是「聊起来」
的形态 —— 一段可以直接贴进对话框的 Markdown，或一份可被前端直接
消费的 JSON。两者内容同源（都走 `fortune_engine.build_card()`），
差别只在**裁剪**：速览卡只留一眼能读完的信息，不重复免责全文
（保留一行短声明），不做多行折行考量。

设计约束
--------
1. **确定性**：内容全部来自引擎，无随机数。同一天同星座两次输出
   字节级一致（与门禁 1 同一判据）。
2. **零第三方依赖**：纯 stdlib。聊天场景不该要求 Pillow/fontTools。
3. **合规不裁剪**：短声明、置信度标注随卡输出 —— 形态变了，
   「仅供娱乐与文化参考」的边界不能变（门禁 7 的同源要求）。
4. **不泄路径**：报告与错误提示只用包内相对路径（脱敏红线）。

用法
----
```bash
python3 render/scripts/render_text.py --date 2026-04-11 --sign cancer
python3 render/scripts/render_text.py --date 2026-04-11 --sign cancer --format json
python3 render/scripts/render_text.py --date 2026-04-11 --sign cancer --out dist/cancer.md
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
for _p in (str(_ROOT / "engine" / "scripts"),):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import fortune_engine as FE            # noqa: E402

__all__ = [
    "SIGN_CN",
    "TIER_CN",
    "build_quick_view",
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

#: 档位 → 中文（与 visual-system.json tierStyles 的 label 同源）。
TIER_CN: Dict[str, str] = {"high": "顺", "mid": "平", "low": "缓"}

#: 速览卡的短声明。**不是免责全文的截断**，而是与整卡免责同源的
#: 一句话版本 —— 门禁 7 要求用途声明含「娱乐/文化参考」与「不构成
#: 专业建议」两个要素，一句话里都在。
DISCLAIMER_SHORT = "仅供娱乐与文化参考，不构成专业建议"

#: 置信度短标（引擎 confidence.scoreLabel 的同源简写）。
CONFIDENCE_SHORT = "中（文化释义，非天文观测）"


def build_quick_view(card: Dict[str, object], target: date) -> Dict[str, object]:
    """从引擎卡片构建速览卡数据（形态无关的中间层）。

    先构建与渲染形态无关的数据，再分别渲染 Markdown / JSON ——
    两种形态共用同一份数据，不会出现「Markdown 这么说、JSON 那么说」。

    Args:
        card: `fortune_engine.build_card()` 的输出。
        target: 目标日期。

    Returns:
        速览卡数据字典。
    """
    sign = str(card["sign"])
    dims: List[Dict[str, object]] = []
    for item in card["dimensions"]:     # type: ignore[index]
        dims.append({
            "key": str(item["key"]),
            "label": str(item["label"]),
            "score": int(item["score"]),   # type: ignore[arg-type]
            "tier": str(item["tier"]),
            "tierCn": TIER_CN.get(str(item["tier"]), str(item["tier"])),
            "text": str(item["text"]),
        })
    lucky = dict(card["luckyGuide"])   # type: ignore[arg-type]
    colors = lucky.get("colors") or []
    color0 = colors[0] if colors and isinstance(colors[0], dict) else {}
    return {
        "date": target.isoformat(),
        "weekdayCn": "一二三四五六日"[target.weekday()],
        "sign": sign,
        "signCn": SIGN_CN.get(sign, sign),
        "period": str(card["input"]["period"]),   # type: ignore[index]
        "tier": str(card["tier"]),
        "tierCn": TIER_CN.get(str(card["tier"]), str(card["tier"])),
        "scores": dict(card["scores"]),           # type: ignore[arg-type]
        "scoreTotal": int(card["scoreTotal"]),    # type: ignore[arg-type]
        "scoreMean": float(card["scoreMean"]),    # type: ignore[arg-type]
        "dimensions": dims,
        "lucky": {
            "color": f"{color0.get('name', '')} {color0.get('hex', '')}".strip(),
            "numbers": list(lucky.get("numbers") or []),
            "timeWindow": str(lucky.get("timeWindow", "")),
            "direction": str(lucky.get("direction", "")),
            "matchSign": SIGN_CN.get(str(lucky.get("matchSign", "")),
                                     str(lucky.get("matchSign", ""))),
        },
        "dailyTip": str(card["dailyTip"]["text"]),   # type: ignore[index]
        "confidence": CONFIDENCE_SHORT,
        "disclaimer": DISCLAIMER_SHORT,
        "author": "小浣熊肖恩",
    }


def render_markdown(view: Dict[str, object]) -> str:
    """速览卡数据 → 聊天用 Markdown。

    版式固定为：标题行 → 分数行 → 五行维度 → 幸运指南 → 每日提示 →
    声明行。**不折行、不动态缩进** —— 聊天窗口宽度不一，固定短行
    比「智能折行」更可预期。

    Args:
        view: `build_quick_view()` 的输出。

    Returns:
        Markdown 文本。
    """
    scores = view["scores"]               # type: ignore[index]
    dim_lines: List[str] = []
    for d in view["dimensions"]:          # type: ignore[index]
        stars = "★" * int(d["score"]) + "☆" * (5 - int(d["score"]))
        # 分隔符用全角冒号，**不用「——」**：破折号是这层要拦的「AI 味」
        # 文案特征（门禁 12 按渲染输出判定），冒号同样分出「档位标记 +
        # 正文」两层次，且不会把 5 条维度行连成一片横线。
        dim_lines.append(f"- {d['label']} {stars} {d['score']}/5"
                         f"（{d['tierCn']}）：{d['text']}")
    lucky = view["lucky"]                 # type: ignore[index]
    numbers = " ".join(str(n) for n in lucky["numbers"])  # type: ignore[index]
    lines = [
        f"## {view['signCn']} · {view['date']} 星期{view['weekdayCn']}",
        f"**综合 {view['scoreTotal']}/25 · 档位 {view['tierCn']}**"
        f"（整体{scores['overall']} 爱情{scores['love']} "
        f"事业{scores['career']} 财运{scores['wealth']} "
        f"健康{scores['health']}）",
        "",
        *dim_lines,
        "",
        f"**幸运指南**：色彩 {lucky['color']} ｜ 数字 {numbers} ｜ "
        f"时段 {lucky['timeWindow']} ｜ 方位 {lucky['direction']} ｜ "
        f"速配 {lucky['matchSign']}",
        "",
        f"每日提示：{view['dailyTip']}",
        "",
        f"置信度：{view['confidence']}",
        f"{view['disclaimer']} · {view['author']}",
    ]
    return "\n".join(lines)


def render_json(view: Dict[str, object]) -> str:
    """速览卡数据 → JSON 文本。

    Args:
        view: `build_quick_view()` 的输出。

    Returns:
        JSON 文本（ensure_ascii=False，缩进 2）。
    """
    payload = {"$schema": "fortune_quick_view/v2", **view}
    return json.dumps(payload, ensure_ascii=False, indent=2)


def main(argv: Optional[Sequence[str]] = None) -> int:
    """命令行入口。

    Examples:
        python3 render/scripts/render_text.py --date 2026-04-11 --sign cancer
        python3 render/scripts/render_text.py --sign cancer --format json
    """
    parser = argparse.ArgumentParser(
        prog="render_text.py",
        description="单星座速览卡（聊天内 Markdown / JSON，纯 stdlib）")
    parser.add_argument("--date", help="日期 YYYY-MM-DD，默认今天")
    parser.add_argument("--sign", required=True,
                        help="星座 slug，如 cancer")
    parser.add_argument("--period", default="daily",
                        choices=("daily", "weekly", "monthly"))
    parser.add_argument("--format", default="md", choices=("md", "json"))
    parser.add_argument("--out", default=None, help="输出文件；缺省打印")
    parser.add_argument("--indent", type=int, default=2)
    args = parser.parse_args(argv)

    try:
        target = (datetime.strptime(args.date, "%Y-%m-%d").date()
                  if args.date else date.today())
        card = FE.build_card(target, args.sign, args.period)
    except (FE.FortuneError, ValueError) as exc:
        detail = exc.to_dict() if isinstance(exc, FE.FortuneError) \
            else {"error": str(exc)}
        print(json.dumps({"ok": False, "error": detail},
                         ensure_ascii=False, indent=args.indent))
        return 1

    view = build_quick_view(card, target)
    text = render_markdown(view) if args.format == "md" else render_json(view)
    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text + "\n", encoding="utf-8")
        print(json.dumps({"ok": True, "out": out.name,
                          "format": args.format, "sign": args.sign,
                          "author": "小浣熊肖恩"},
                         ensure_ascii=False, indent=args.indent))
    else:
        print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
