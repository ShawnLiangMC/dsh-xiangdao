#!/usr/bin/env python3
"""
置信度评估：按 signals 同向共振规则计算三级置信度

设计原则：主动暴露不确定性，比声称全知更可信。
本模块只做「依据强度评估」，不产出解读结论本身。

依据 references/confidence-rules.json 的规范实现。
"""

from __future__ import annotations

import json
import pathlib
from typing import Any, Dict, List

REF_DIR = pathlib.Path(__file__).resolve().parent.parent / "references"
SHA_STARS = {"擎羊", "陀罗", "火星", "铃星", "地空", "地劫"}


def _load_rules() -> Dict[str, Any]:
    try:
        return json.loads((REF_DIR / "confidence-rules.json").read_text(encoding="utf-8"))
    except Exception:
        # 规则文件缺失时使用内置最小口径，不静默失效
        return {
            "levels": {"high": {"min_signals": 3}, "medium": {"min_signals": 2}, "low": {"min_signals": 1}},
            "signals": {},
        }


def collect_signals(chart: Dict[str, Any], analysis: Dict[str, Any] | None = None,
                    palace: str = "命宫") -> Dict[str, Any]:
    """采集某宫的置信度信号。"""
    analysis = analysis or {}
    palaces = {p["name"]: p for p in chart.get("palaces", [])}
    target = palaces.get(palace)
    if not target:
        return {"signals": [], "positive_count": 0, "negative_count": 0}

    stars = target.get("major_stars", []) + target.get("minor_stars", [])
    sig: List[Dict[str, Any]] = []

    # 生年四化入本宫
    mutagens = [s for s in stars if s.get("mutagen")]
    if mutagens:
        sig.append({"type": "sihua_lands", "weight": 1.0,
                    "label": "生年四化入本宫",
                    "detail": "、".join(f"{s['name']}化{s['mutagen']}" for s in mutagens)})

    # 星曜得地
    strong = [s["name"] for s in target.get("major_stars", [])
              if s.get("brightness") in ("庙", "旺")]
    fallen = [s["name"] for s in target.get("major_stars", [])
              if s.get("brightness") in ("陷", "不")]
    if strong:
        sig.append({"type": "brightness_strong", "weight": 0.5, "label": "主星得地",
                    "detail": "、".join(strong)})

    # 见煞
    sha = [s["name"] for s in stars if s.get("name") in SHA_STARS]
    if sha:
        sig.append({"type": "negative_sha", "weight": -1.0, "label": "见煞",
                    "detail": "、".join(sha), "is_negative": True})

    # 主星落陷
    if fallen:
        sig.append({"type": "negative_fallen", "weight": -1.0, "label": "主星落陷",
                    "detail": "、".join(fallen), "is_negative": True})

    # 化忌入宫
    ji = [s["name"] for s in stars if s.get("mutagen") == "忌"]
    if ji:
        sig.append({"type": "negative_ji", "weight": -0.5, "label": "化忌入本宫",
                    "detail": "、".join(ji), "is_negative": True})

    # 空宫
    if not target.get("major_stars"):
        sig.append({"type": "negative_empty", "weight": -0.5, "label": "空宫",
                    "detail": "命宫无主星，需借对宫论", "is_negative": True})

    # 三方四正同论
    idx = target.get("index")
    if isinstance(idx, int) and 0 <= idx < 12:
        idx_list = chart.get("palaces", [])
        counterparts = [idx_list[(idx + 6) % 12], idx_list[(idx + 4) % 12], idx_list[(idx + 8) % 12]]
        soul = (chart.get("soul_palace") or {}).get("major_stars") or []
        same = []
        for cp in counterparts:
            for s in cp.get("major_stars", []):
                if s.get("name") in soul and s.get("name") not in same:
                    same.append(s.get("name"))
        if same:
            sig.append({"type": "sanfang_lit", "weight": 1.0, "label": "三方四正同论",
                        "detail": f"{'、'.join(same)} 于三方四正再现"})

    # 飞化焦点
    feihua = analysis.get("feihua_chain") or {}
    if feihua.get("focus_palace") == palace:
        sig.append({"type": "focus_palace", "weight": 0.5, "label": "飞化焦点",
                    "detail": f"多宫飞化所汇（{feihua.get('focus_count', 0)} 向）"})

    positive = sum(1 for s in sig if s["weight"] > 0)
    negative = sum(1 for s in sig if s.get("is_negative"))
    return {"signals": sig, "positive_count": positive, "negative_count": negative}


def evaluate(chart: Dict[str, Any], analysis: Dict[str, Any] | None = None,
             palace: str = "命宫") -> Dict[str, Any]:
    """
    计算置信度。

    判定：正信号 >=3 高 / ==2 中 / <=1 低；含负信号降一档；
    命中流派分歧强制低。
    """
    rules = _load_rules()
    levels = rules.get("levels", {})
    col = collect_signals(chart, analysis, palace)

    pos, neg = col["positive_count"], col["negative_count"]
    downgrade_reasons: List[str] = []

    if pos >= 3:
        level = "high"
    elif pos == 2:
        level = "medium"
    else:
        level = "low"
        if pos == 0:
            downgrade_reasons.append("未采集到任何正向依据")

    if neg >= 1:
        downgrade_reasons.append(f"存在 {neg} 项负向信号")
        order = {"high": "medium", "medium": "low", "low": "low"}
        level = order[level]

    # 流派分歧强制低
    disputes = rules.get("dispute_points", [])
    hit_dispute = _check_dispute(chart)
    if hit_dispute:
        level = "low"
        downgrade_reasons.append(f"命中流派分歧：{'、'.join(hit_dispute)}")
    del disputes

    label = (levels.get(level) or {}).get("label", level)
    basis = f"正向依据 {pos} 条"
    if neg:
        basis += f"，负向信号 {neg} 项"
    if hit_dispute:
        basis += f"，涉流派分歧（{'、'.join(hit_dispute)}）"

    return {
        "palace": palace,
        "level": level,
        "label": label if level != "low" or not hit_dispute else "低（流派分歧）",
        "score": round(min(1.0, pos / 3) * (1.0 - min(0.4, neg * 0.2)), 2),
        "basis": basis,
        "signals": col["signals"],
        "downgrade_reason": "；".join(downgrade_reasons) if downgrade_reasons else None,
        "rule_source": "references/confidence-rules.json",
    }


def _check_dispute(chart: Dict[str, Any]) -> List[str]:
    """
    检查是否命中流派分歧主题。

    判定原则：只有当**该结论本身依赖争议口径**时才标记，
    而非「本盘采用了某种口径」就一律降级。
    否则所有命盘都会被强制降为低置信，规则失去区分度。
    """
    hits = []
    cal = chart.get("calibration") or {}
    tp = (cal.get("time_policy") or {}).get("rule")
    # 仅当用户未显式选择口径（即沿用默认）时，子时口径才构成争议
    # 若已显式声明口径，则该口径已是既定前提，不构成不确定来源
    if tp and cal.get("time_policy_explicit") is False:
        hits.append("子时换日（沿用默认口径，未显式确认）")

    lon = cal.get("longitude") or {}
    # 经度降级会直接影响时辰判定，属实质争议
    if lon.get("fallback_applied"):
        hits.append("时辰精度（经度降级估算）")
    return hits


def main() -> int:
    import sys
    raw = sys.stdin.read().strip()
    if not raw:
        print(json.dumps({"success": False, "error": "empty stdin"}, ensure_ascii=False))
        return 1
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as e:
        print(json.dumps({"success": False, "error": str(e)}, ensure_ascii=False))
        return 1
    chart = payload.get("chart") or payload
    if isinstance(chart, dict) and "data" in chart and "canonical_chart_version" not in chart:
        chart = chart["data"]
    analysis = payload.get("analysis") or {}
    palace = payload.get("palace", "命宫")
    result = evaluate(chart, analysis, palace)
    print(json.dumps({"success": True, "data": result}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    import sys
    sys.exit(main())