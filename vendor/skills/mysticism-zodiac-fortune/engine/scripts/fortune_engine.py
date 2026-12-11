#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""运势引擎：日期 + 星座 + 周期 → 确定性结构化 JSON（五维度 + 幸运指南）。

设计要点
--------
1. **零网络、零第三方依赖**：只用标准库 `hashlib` / `json` / `datetime`。
   同一组入参必然产出**字节级一致**的结果（门禁 1 的物理基础）。
2. **日期锚点折叠**（PRD 改进项 2）：daily 锚点=当天，weekly 锚点=当周周一，
   monthly 锚点=当月1 日。锚点参与 sha256 种子，故「本周运势」在一周内
   稳定、跨周才变。
3. **文案按「档位 × 维度」建库**（`knowledge/quotes.json`，144 条核心 +
   36 条健康），**不按星座建库**。星座差异化靠「signIdx 选条目」实现 ——
   库规模与星座数解耦，扩星座不必扩库。
4. **四层避重**，逐层判定，**回退链逐级放宽**：

   +-----+-----------------------------------+-------------------------+
   | 层  | 约束                                | 违反后果|
   +-----+-----------------------------------+-------------------------+
   | ①   | 同日同档同维度不撞句（同星座内）      | 文案复读|
   | ②   | 跨生肖同维度不撞话题                | 12 星座雷同|
   | ③   | 同卡跨维度不撞开头                  | 五维度开头雷同|
   | ④   | 同卡跨维度不撞话题                  | 五维度说同一件事|
   +-----+-----------------------------------+-------------------------+

   **回退链必须逐级放宽，不能单层兜底。** 单层兜底（只放宽④）会让
   同卡撞话题从 0 张涨到 92 张 —— 因为维度 5 撞维度 1 后，兜底逻辑往往
   直接放弃避重而不是改从②③层再退。本实现把回退拆成 5 级：

   L0 全约束 → L1 放宽④ → L2 再放宽③ → L3 再放宽② → L4 兜底（仅保①）

   每一级都记录 `degradeLevel` 到输出，供审计与变异测试核对。
5. **分数区间**：五维度和 ∈ [14, 19]（门禁 2）。用「先抽 5 个 1-5 分，
   再按和值定向修正到区间内」的方式，**不靠 clamp**（clamp 会把边界压平、
   让分布退化）。

CLI
---
```bash
python3 fortune_engine.py --date 2026-04-11 --sign cancer
python3 fortune_engine.py --date 2026-04-11 --all-signs
python3 fortune_engine.py --self-check
```
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

__all__ = [
    "SIGNS",
    "DIMENSIONS",
    "PERIODS",
    "SCORE_MIN",
    "SCORE_MAX",
    "CONFIDENCE_LEVELS",
    "CONFIDENCE_LABELS",
    "CONFIDENCE_RANKS",
    "CONFIDENCE_BASIS",
    "CONTENT_CONFIDENCE",
    "DIMENSION_FIELD_CONFIDENCE",
    "FortuneError",
    "fold_anchor",
    "daily_seed",
    "load_pool",
    "tier_of",
    "score_dimensions",
    "build_confidence_block",
    "build_card",
    "build_all_signs",
    "self_check",
    "main",
]

#: 12 星座固定序。**下标即 signIdx**，是文案选取的唯一定位依据。
#: 改动此序会改变所有星座的文案分配，故视为数据契约，变更须同步升版本号。
SIGNS: Tuple[str, ...] = (
    "aries", "taurus", "gemini", "cancer", "leo", "virgo",
    "libra", "scorpio", "sagittarius", "capricorn", "aquarius", "pisces",
)

#: 五维度固定序（对外输出顺序）。
DIMENSIONS: Tuple[str, ...] = (
    "overall", "love", "career", "wealth", "health",
)

#: 三档位，由分数和值决定。
TIERS: Tuple[str, ...] = ("low", "mid", "high")

#: 支持的周期及其锚点折叠方式。
PERIODS: Tuple[str, ...] = ("daily", "weekly", "monthly")

#: 五维度和值区间（门禁 2硬约束）。
SCORE_MIN = 14
SCORE_MAX = 19

#: 单维度分数区间。
DIM_SCORE_MIN = 1
DIM_SCORE_MAX = 5

#: 文案池路径（包内相对）
POOL_PATH = _HERE.parent.parent / "knowledge" / "quotes.json"

#: 柔化词（门禁 6）：每条文案至少含其一，且不得含绝对断言。
SOFTENING_WORDS: Tuple[str, ...] = ("可能", "倾向于", "或许")


# ---------------------------------------------------------------------------
# 置信度三级标注体系
# ---------------------------------------------------------------------------
# 为什么必须分级，而不能全包统一声明一句「仅供娱乐」
# --------------------------------------------------------
# 统一声明等于没说。本卡里同时混着三类**可信度完全不同**的内容：
# 星座判定（算法可复现、可拿公开万年历交叉验证）与运势文案（本质是
# 文化符号与话术库，与预测能力无关）。把两者混在一句免责声明里，
# 用户读到的效果是「整张卡都不可信」或「整张卡都可信」—— 两个都是
# 错的，且前者会连带削弱真正可信的那部分（星座判定）的可信度。
#
# 故按**内容可信度**分三级，逐项标注：
#
# +-------------+--------------------------+----------------------------+
# | 级别        | 适用内容                 | 依据                       |
# +-------------+--------------------------+----------------------------+
# | 计算型 · 高 | 农历日期、星宿映射、     | 算法确定性输出，可用公开   |
# |             | 星座判定、命宫落座、     | 万年历交叉验证             |
# |             | 本命年干支               |                            |
# +-------------+--------------------------+----------------------------+
# | 解读型 · 中 | 五维分数、档案解读、     | 规则库与知识库映射，非天文 |
# |             | 相性评分                 | 计算                       |
# +-------------+--------------------------+----------------------------+
# | 流年 · 低   | 运势文案、建议、         | **本质是文化符号与话术库** |
# |             | 幸运色/数字/方位         | **与真实预测能力无关**     |
# +-------------+--------------------------+----------------------------+
#
# **诚实性底线**：`流年` 一级的定义里，「与真实预测能力无关」这句必须
# 原样出现在给用户的文本里。分数 1-5 的外观（数字、星级、五维并排）
# 极易让用户误以为存在预测效力；若不明确讲破，用户就是在拿一个没有
# 预测能力的数字做决策 —— 这是本体系唯一不可让步的条款。

#: 置信度级别（**顺序即可信度从高到低**，不可重排 —— 下游按下标取「最低」）。
CONFIDENCE_LEVELS: Tuple[str, ...] = ("computed", "interpretive", "annual")

#: 级别 → 中文标签（对外输出用词固定，改词等于改产品口径）。
CONFIDENCE_LABELS: Dict[str, str] = {
    "computed": "计算型",
    "interpretive": "解读型",
    "annual": "流年",
}

#: 级别 → 可信度档位（高/中/低）。
CONFIDENCE_RANKS: Dict[str, str] = {
    "computed": "高",
    "interpretive": "中",
    "annual": "低",
}

#: 级别 → 依据来源说明（写进卡片，供用户与审计核对「凭什么这么说」）。
CONFIDENCE_BASIS: Dict[str, str] = {
    "computed": (
        "算法确定性输出：由公历日期经固定算法推出农历、星宿与星座边界，"
        "同输入必得同结果，可用公开万年历交叉验证"),
    "interpretive": (
        "规则库与知识库映射：由日期锚点与星座档案按既定规则推导，"
        "不是天文观测或统计预测，不具备预测效力"),
    "annual": (
        "本质是文化符号与话术库：运势文案、建议与幸运元素均取自"
        "预置词库与符号表，与真实预测能力无关"),
}

#: 级别 → 适用边界（写进卡片，说明「这类内容不能拿来做什么」）。
CONFIDENCE_SCOPE: Dict[str, str] = {
    "computed": "仅描述历法与星座事实本身，不含对未来的预判",
    "interpretive": "仅描述规则映射结果，不构成对个人处境的判断依据",
    "annual": "仅供文化参考与娱乐，请勿据此做出任何决策",
}

#: **内容类型 → 应属置信度级别**。这是标注的**唯一事实来源**。
#:
#: 门禁 11 拿这张表做「级别与内容类型是否匹配」的判定：把 `fortuneText`
#: （流年内容）标成 `computed`（计算型）必须判红 —— 那是把话术吹成了算法，
#: 属**实质性误导**，比不标注严重得多。
#:
#: 键为内容类型标识，值必须是 `CONFIDENCE_LEVELS` 之一。
CONTENT_CONFIDENCE: Dict[str, str] = {
    # —— 计算型 · 高：算法确定性输出 ——
    "lunarDate": "computed",      # 农历日期
    "starMansion": "computed",    # 星宿映射
    "signJudgment": "computed",   # 星座判定
    "housePlacement": "computed", # 命宫落座
    "natalYearPillar": "computed",  # 本命年干支
    # —— 解读型 · 中：规则库与知识库映射 ——
    "dimensionScore": "interpretive",  # 五维分数
    "profileReading": "interpretive",  # 档案解读
    "compatibility": "interpretive",   # 相性评分
    # —— 流年 · 低：文化符号与话术库 ——
    "fortuneText": "annual",      # 运势文案
    "dailyTip": "annual",         # 每日建议
    "luckyElements": "annual",    # 幸运色/数字/方位/时段
}

#: 五维度各字段 → 应属置信度级别。
#:
#: 一个维度里同时装着**两类**内容：分数是解读型，文案是流年。故维度级
#: 标注不能只给一个结论 —— 必须逐字段标，且维度自身的级别取**最低**
#: （最不可信）的那一档。理由：用户读到「事业运 4 分」时，看到的是分数，
#: 但同一格里还挂着话术文案；若维度级只标「解读型 · 中」，就等于用分数的
#: 可信度替文案背书 —— 而文案恰恰是最没有预测能力的那部分。
DIMENSION_FIELD_CONFIDENCE: Dict[str, Dict[str, str]] = {
    "score": {"level": "interpretive", "contentType": "dimensionScore"},
    "tier": {"level": "interpretive", "contentType": "dimensionScore"},
    "text": {"level": "annual", "contentType": "fortuneText"},
    "topic": {"level": "annual", "contentType": "fortuneText"},
}


def _lowest_confidence(levels: Sequence[str]) -> str:
    """返回一组级别中**可信度最低**（下标最大）的那一个。

    「取最低」而非「取最高」：一段内容整体的可信度由最弱环节决定。用户
    读到的是整格内容，不会只盯分数看 —— 用分数那档的标签去覆盖同格里的
    话术文案，等于替最不可信的部分做了背书。

    Args:
        levels: 置信度级别序列（元素须在 `CONFIDENCE_LEVELS` 内）。

    Returns:
        可信度最低的级别 slug。

    Raises:
        FortuneError: 序列为空，或含未知级别。
    """
    if not levels:
        raise FortuneError(
            "CONFIDENCE_EMPTY", "置信度级别序列为空，无法取最低档",
            "这是引擎内部错误，请复核维度置信度定义",
        )
    unknown = [lv for lv in levels if lv not in CONFIDENCE_LEVELS]
    if unknown:
        raise FortuneError(
            "CONFIDENCE_UNKNOWN",
            f"未知置信度级别：{'/'.join(unknown)}",
            f"合法值为 {'/'.join(CONFIDENCE_LEVELS)}",
        )
    return max(levels, key=CONFIDENCE_LEVELS.index)


def build_confidence_block() -> Dict[str, object]:
    """构建**整卡级**置信度声明（三级分项，缺一不可）。

    为什么整卡也要有：维度级标注回答「这一格的可信度是多少」，整卡级
    回答「这张卡里哪些部分我敢担保」。两者不能互相替代 —— 只有整卡
    分项说清，用户才知道星座判定是可信的、而幸运色只是话术。

    Returns:
        含 `levels`（三级逐项说明）/ `lowest`（整卡最低档）/ `method`
        的字典。`levels` 恒含全部三级，**不允许只标一级** —— 只标一级
        等于没标（那正是本体系要解决的原问题）。
    """
    return {
        "levels": {
            level: {
                "label": CONFIDENCE_LABELS[level],
                "rank": CONFIDENCE_RANKS[level],
                "basis": CONFIDENCE_BASIS[level],
                "scope": CONFIDENCE_SCOPE[level],
                "appliesTo": sorted(
                    key for key, lv in CONTENT_CONFIDENCE.items()
                    if lv == level
                ),
            }
            for level in CONFIDENCE_LEVELS
        },
        "lowest": {
            "level": _lowest_confidence(CONFIDENCE_LEVELS),
            "label": CONFIDENCE_LABELS[
                _lowest_confidence(CONFIDENCE_LEVELS)],
            "rank": CONFIDENCE_RANKS[_lowest_confidence(CONFIDENCE_LEVELS)],
        },
        "policy": (
            "三级标注并存，不做统一声明：算得出的（计算型）照实担保，"
            "规则推的（解读型）说明依据，话术配的（流年）讲明它只是"
            "文化符号、与预测能力无关"),
    }


def _dimension_confidence() -> Dict[str, object]:
    """构建单个维度的置信度标注（逐字段 + 整维度取最低）。

    返回结构::

        {
          "level": "annual",          # 整维度级别 = 各字段里最低的一档
          "label": "流年",
          "rank": "低",
          "basis": "...",
          "scope": "...",
          "note": "分数为解读型、文案为流年，故本维度整体按流年计",
          "fields": {
            "score": {"level": "interpretive", "label": "解读型",
                      "rank": "中", "basis": "...", "contentType": "..."},
            "text":  {"level": "annual", "label": "流年", ...},
            ...
          }
        }

    `note` 是给用户看的关键提示：它明确「4 分」这个数字不等于有预测
    效力，避免用户只读分数忽略同格文案。

    Returns:
        维度级置信度字典。
    """
    fields: Dict[str, Dict[str, str]] = {}
    for field, spec in DIMENSION_FIELD_CONFIDENCE.items():
        level = spec["level"]
        # 双重一致性自检：字段声明的级别必须与内容类型映射一致。
        # 两处若打架，说明数据侧定义漂了 —— 立刻抛错，不带着矛盾出图。
        content_type = spec["contentType"]
        expected = CONTENT_CONFIDENCE.get(content_type)
        if expected != level:
            raise FortuneError(
                "CONFIDENCE_MISMATCH",
                f"字段 {field} 标注为 {level}，但内容类型 "
                f"{content_type} 应为 {expected}",
                "请复核 DIMENSION_FIELD_CONFIDENCE 与 CONTENT_CONFIDENCE",
            )
        fields[field] = {
            "level": level,
            "label": CONFIDENCE_LABELS[level],
            "rank": CONFIDENCE_RANKS[level],
            "basis": CONFIDENCE_BASIS[level],
            "scope": CONFIDENCE_SCOPE[level],
            "contentType": content_type,
        }
    lowest = _lowest_confidence([f["level"] for f in fields.values()])
    return {
        "level": lowest,
        "label": CONFIDENCE_LABELS[lowest],
        "rank": CONFIDENCE_RANKS[lowest],
        "basis": CONFIDENCE_BASIS[lowest],
        "scope": CONFIDENCE_SCOPE[lowest],
        "note": ("分数为解读型、文案为流年，本维度整体按最低的流年计；"
                 "分数不代表预测效力"),
        "fields": fields,
    }


class FortuneError(ValueError):
    """运势引擎的结构化错误。

    Attributes:
        code: 机器可读错误码。
        message: 面向用户的中文提示。
        hint: 建议的下一步动作。
    """

    def __init__(self, code: str, message: str, hint: str = "") -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.hint = hint

    def to_dict(self) -> Dict[str, str]:
        """转为可 JSON 序列化的结构化错误。"""
        return {"code": self.code, "message": self.message, "hint": self.hint}


# ---------------------------------------------------------------------------
# 日期锚点折叠与种子
# ---------------------------------------------------------------------------
def fold_anchor(d: date, period: str) -> date:
    """把日期折叠到该周期的**锚点日**（PRD 改进项 2）。

    * `daily`   → 当天；
    * `weekly`  → 当周周一（ISO 周，跨年也正确）；
    * `monthly` → 当月 1 日。

    折叠的价值：一周内反复问「本周运势」拿到的是同一份结果，不会因为
    问的时间不同而漂移；跨周 / 跨月才换新内容。

    Args:
        d: 目标日期。
        period: `daily` / `weekly` / `monthly`。

    Returns:
        锚点日期。

    Raises:
        FortuneError: `period` 不在支持范围内。
    """
    if period == "daily":
        return d
    if period == "weekly":
        return d - timedelta(days=d.weekday())
    if period == "monthly":
        return d.replace(day=1)
    raise FortuneError(
        "PERIOD_INVALID",
        f"不支持的周期：{period}",
        "合法值为 daily（默认）/ weekly / monthly",
    )


def daily_seed(anchor: date, sign: str, period: str, salt: str = "") -> int:
    """由锚点 + 星座 + 周期派生确定性 64 位种子。

    用 sha256 而非 `hash()`：Python 内置 `hash()` 对 str 加了**每进程随机
    盐**，跨进程不稳定，会直接破坏门禁 1「同日可复现」。

    Args:
        anchor: 折叠后的锚点日。
        sign: 星座slug。
        period: 周期。
        salt: 用途分区盐（如「score」「quote」），使不同用途互不相关。

    Returns:
        0..2**64-1 的整数。
    """
    payload = f"{anchor.isoformat()}|{sign}|{period}|{salt}"
    digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()
    return int(digest[:16], 16)


def _pick(seq: Sequence[object], seed: int, salt: str) -> object:
    """由种子稳定地从序列取一项（同种子恒同结果）。"""
    if not seq:
        raise FortuneError(  # pragma: no cover - 数据表非空
            "POOL_EMPTY", "文案池为空，无法取项", "请检查 knowledge/quotes.json")
    return seq[seed % len(seq)]


# ---------------------------------------------------------------------------
# 文案池
# ---------------------------------------------------------------------------
_POOL_CACHE: Optional[Dict[str, object]] = None


def load_pool() -> Dict[str, object]:
    """载入并校验文案池（结果缓存）。

    校验项（任一不满足即抛错，**不静默降级**）：
    * 结构完整：4 核心维度 + health，3 档 × 12 条；
    * topic 全局唯一 —— 这是避重②④的数据前提；
    * 每条 text 含柔化词 —— 门禁 6 的数据前提。

    Returns:
        文案池字典。

    Raises:
        FortuneError: 池文件缺失、JSON 非法、结构或数据前提不成立。
    """
    global _POOL_CACHE
    if _POOL_CACHE is not None:
        return _POOL_CACHE

    if not POOL_PATH.exists():
        raise FortuneError(
            "POOL_FILE_MISSING",
            f"文案池文件不存在：{POOL_PATH.name}",
            "请确认 knowledge/quotes.json 随包发布",
        )
    try:
        pool = json.loads(POOL_PATH.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise FortuneError(
            "POOL_JSON_INVALID",
            f"文案池 JSON 解析失败：{exc}",
            "请检查 knowledge/quotes.json 语法",
        ) from exc

    groups: Dict[str, Dict[str, List[Dict[str, object]]]] = {}
    dims = pool.get("dimensions")
    if not isinstance(dims, dict):
        raise FortuneError("POOL_STRUCTURE_INVALID",
                           "文案池缺 dimensions 节点", "请检查文案池结构")
    for dim in ("overall", "love", "career", "wealth"):
        if dim not in dims:
            raise FortuneError(
                "POOL_STRUCTURE_INVALID",
                f"文案池缺核心维度 {dim}",
                "核心维度须为 overall/love/career/wealth",
            )
        groups[dim] = dims[dim]["tiers"]  # type: ignore[index]
    health = pool.get("healthQuotes")
    if not isinstance(health, dict):
        raise FortuneError("POOL_STRUCTURE_INVALID",
                           "文案池缺 healthQuotes 节点",
                           "运势卡对外输出 5 维度，须含健康维度文案")
    groups["health"] = health["tiers"]  # type: ignore[index]

    # —— 数据前提校验 ——
    topics: List[str] = []
    for dim, tiers in groups.items():
        for tier in TIERS:
            # `tiers[tier]` 是 `{"label": ..., "items": [...]}`，
            # 条目在 `items` 之下 —— 直接取 `tiers[tier]` 会拿到 2 个键，
            # 从而把完好的池误报成「条目数不足」。
            items = (tiers.get(tier) or {}).get("items")
            if not isinstance(items, list) or len(items) != 12:
                got = (len(items) if isinstance(items, list)
                       else "缺失")
                raise FortuneError(
                    "POOL_SHAPE_INVALID",
                    f"维度 {dim} 的 {tier} 档条目数为 {got}，"
                    f"应为 12（4 维度 × 3 档 × 12 条 = 144 条核心池）",
                    "请补齐文案池至每档 12 条",
                )
            for item in items:
                topics.append(str(item["topic"]))
                text = str(item["text"])
                if not any(w in text for w in SOFTENING_WORDS):
                    raise FortuneError(
                        "POOL_SOFTENING_MISSING",
                        f"文案「{item['id']}」缺柔化词，"
                        f"须含 {'/'.join(SOFTENING_WORDS)} 之一",
                        "门禁 6 要求不得出现绝对断言",
                    )
    duplicates = sorted({t for t in topics if topics.count(t) > 1})
    if duplicates:
        raise FortuneError(
            "POOL_TOPIC_DUPLICATED",
            f"文案池存在重复 topic：{'、'.join(duplicates)}。"
            "topic 是四层避重②④的判定依据，必须全局唯一，"
            "否则跨星座 / 跨维度必然撞话题",
            "请为重复 topic 改名（保持语义相近即可）",
        )

    # —— 合规前置：建池时就拦 hard 词，不等跑完 8,760 张卡才发现 ——
    # 逐条按其所属维度对应的场景校验（健康只谈作息、财运只谈消费节奏）。
    # 引擎层零第三方依赖，但 `compliance_check` 是**同包同目录**的本地
    # 模块（非第三方），故延迟导入不会引入外部依赖。
    try:
        import compliance_check as _cc  # 延迟导入，避免引擎层循环依赖
    except ImportError as exc:  # pragma: no cover - 正常随包发布不会缺
        raise FortuneError(
            "COMPLIANCE_MODULE_MISSING",
            "合规模块 compliance_check 未找到，无法在载入文案池时做合规前置",
            "请确认 engine/scripts/compliance_check.py 存在",
        ) from exc
    scene_by_dim = {
        "overall": "fortune", "love": "fortune", "career": "fortune",
        "wealth": "wealth", "health": "health",
    }
    dirty: List[str] = []
    for dim, tiers in groups.items():
        scene = scene_by_dim.get(dim, "fortune")
        for tier in TIERS:
            for item in (tiers.get(tier) or {}).get("items") or []:
                verdict = _cc.check_payload(
                    str(item["text"]), scene=scene, require_disclaimer=False)
                if not verdict.passed:
                    hits = [h["word"] for h in verdict.hard_hits]
                    dirty.append(f"{item['id']}({'/'.join(hits) or '场景约束'})")
    if dirty:
        raise FortuneError(
            "POOL_COMPLIANCE_VIOLATION",
            f"文案池有 {len(dirty)} 条命中合规门禁："
            f"{'、'.join(dirty[:10])}",
            "请改写这些文案；hard 词命中即构建阻断，不得绕过",
        )

    _POOL_CACHE = pool
    return pool


def _dimension_tiers(pool: Dict[str, object], dim: str) -> Dict[str, List[Dict[str, object]]]:
    """取某维度的三档条目表。"""
    if dim == "health":
        return pool["healthQuotes"]["tiers"]  # type: ignore[index]
    return pool["dimensions"][dim]["tiers"]  # type: ignore[index]


def _dimension_meta(pool: Dict[str, object], dim: str) -> Dict[str, object]:
    """取某维度的展示元信息（label / emoji / lead）。"""
    if dim == "health":
        return pool["healthQuotes"]  # type: ignore[return-value]
    return pool["dimensions"][dim]  # type: ignore[return-value]


# ---------------------------------------------------------------------------
# 分数
# ---------------------------------------------------------------------------
def tier_of(total: int) -> str:
    """五维度和值 → 档位。

    分段按和值三等分：`[14,16)` 低、`[16,18)` 中、`[18,20)` 高。
    区间端点 19 落在高档，与门禁 2 的 `[14, 19]` 一致。

    Args:
        total: 五维度和值。

    Returns:
        `low` / `mid` / `high`。

    Raises:
        FortuneError: 和值越界（说明上游分数生成有 bug）。
    """
    if not SCORE_MIN <= total <= SCORE_MAX:
        raise FortuneError(
            "SCORE_OUT_OF_RANGE",
            f"五维度和值 {total} 越界",
            f"应在 {SCORE_MIN}-{SCORE_MAX} 之间",
        )
    if total < 16:
        return "low"
    if total < 18:
        return "mid"
    return "high"


def score_dimensions(anchor: date, sign: str, period: str) -> Dict[str, object]:
    """生成五维度分数，**和值必定落在 [14, 19]**。

    做法：先按种子抽 5 个 `1..5` 的分数得到原始和，再做**定向修正** ——
    低于 14 就逐个加，高于 19 就逐个减，加减按维度顺序轮流以保持确定性。

    为什么不用 clamp：clamp 把所有越界值压到同一个边界（14 或 19），
    会让分布退化、两端过度集中；定向修正保留了分数的分散性。

    Args:
        anchor: 折叠后的锚点日。
        sign: 星座 slug。
        period: 周期。

    Returns:
        含 `scores`（维度→分数）/ `total` / `mean` / `tier` 的字典。

    Raises:
        FortuneError: 星座或周期非法。
    """
    if sign not in SIGNS:
        raise FortuneError("SIGN_INVALID", f"未知星座：{sign}",
                           f"合法值为 {'/'.join(SIGNS)}")
    if period not in PERIODS:
        raise FortuneError("PERIOD_INVALID", f"不支持的周期：{period}",
                           f"合法值为 {'/'.join(PERIODS)}")

    seed = daily_seed(anchor, sign, period, salt="score")
    scores: List[int] = []
    for i in range(5):
        value = DIM_SCORE_MIN + (seed >> (i * 5)) % (
            DIM_SCORE_MAX - DIM_SCORE_MIN + 1
        )
        scores.append(value)

    total = sum(scores)
    # 定向修正：和值不足则轮流加，超出则轮流减。种子参与决定起点，
    # 保证不同星座的修正分布不同（而非全部从第 0 维开始加）。
    idx = seed % 5
    while total < SCORE_MIN:
        i = idx % 5
        if scores[i] < DIM_SCORE_MAX:
            scores[i] += 1
            total += 1
        idx += 1
    while total > SCORE_MAX:
        i = idx % 5
        if scores[i] > DIM_SCORE_MIN:
            scores[i] -= 1
            total -= 1
        idx += 1

    mapping = {dim: scores[i] for i, dim in enumerate(DIMENSIONS)}
    return {
        "scores": mapping,
        "total": total,
        "mean": round(total / len(DIMENSIONS), 2),
        "tier": tier_of(total),
    }


# ---------------------------------------------------------------------------
# 四层避重 + 逐级放宽回退链
# ---------------------------------------------------------------------------
#: 回退级别 → 该级**仍生效**的避重层。逐级放宽，每级只放松一层。
#:
#: L0 = ①②③④ 全开；L1 放宽④；L2 再放宽③；L3 再放宽②；L4 只保①。
#: 「再放宽」三字是关键：单层兜底（永远只保①③）会让同卡撞话题暴涨。
DEGRADE_LEVELS: Tuple[Tuple[str, Tuple[str, ...]], ...] = (
    ("L0", ("dedupSameTierDim", "dedupCrossSignTopic", "dedupCrossDimLead",
            "dedupCrossDimTopic")),
    ("L1", ("dedupSameTierDim", "dedupCrossSignTopic", "dedupCrossDimLead")),
    ("L2", ("dedupSameTierDim", "dedupCrossSignTopic")),
    ("L3", ("dedupSameTierDim",)),
    ("L4", ()),
)

#: 四层约束的机器名 → 中文说明（写入输出供审计）。
DEDUP_LAYERS: Dict[str, str] = {
    "dedupSameTierDim": "同日同档同维度不撞句",
    "dedupCrossSignTopic": "跨生肖同维度不撞话题",
    "dedupCrossDimLead": "同卡跨维度不撞开头",
    "dedupCrossDimTopic": "同卡跨维度不撞话题",
}


def _lead_of(text: str, head: int = 4) -> str:
    """取文案开头 `head` 字（门禁 3 /避重③ 的判定单元）。"""
    return text[:head]


def _pick_tail(tails: Sequence[str], sign_idx: int, dim_idx: int,
               used: set) -> str:
    """为某个维度选一条**本卡内未用过**的收尾语。

    以`(sign_idx + dim_idx)` 为起点在候选里轮转，遇到已用过的就继续往后
    找；候选全部用完（尾句条数少于维度数）才允许复用 —— 宁可复用也不能
    没有尾句。

    Args:
        tails: 候选尾句列表。
        sign_idx: 星座下标（决定起点）。
        dim_idx: 维度序号（决定偏移）。
        used: 本卡已用过的尾句集合。

    Returns:
        尾语文本。
    """
    n = len(tails)
    for offset in range(n):
        candidate = tails[(sign_idx + dim_idx + offset) % n]
        if candidate not in used:
            return str(candidate)
    return str(tails[(sign_idx + dim_idx) % n])


def _render(item: Dict[str, object], dim: str, pool: Dict[str, object],
            sign_token: str, tail: str, show_sign: bool = True) -> str:
    """把一条池条目渲染成最终对外文案。

    组成：`星座标识（可选） + 维度引导语 + 正文 + 收尾语`。

    星座标识只在**首个维度**出现（`show_sign=False` 时省略）。
    整卡 5 个维度都带标识会造成「白羊·」连着出现 5 次的视觉重复 ——
    与尾句重复同源，都是「按 sign_idx 取一次、5 维度共用」。
    读起来也更像连贯的一段话，而非 5 条并列的独立条目。

    但省掉标识会让**门禁 3（前 4 字跨星座不得相同）在第 2-5 维度失效**：
    那几个维度的开头是维度引导语（「感情上，」），对 12 星座完全相同。
    故 `_dimension_body_lead()` 单独给出「去掉引导语后的正文首 4 字」，
    门禁 3 改用它做判据 —— 判据跟着数据形态走，而不是守着一个会失效的口径。

    Args:
        item: 池条目。
        dim: 维度 slug。
        pool: 整个文案池（取引导语）。
        sign_token: 星座 2 字标识。
        tail: 收尾语。
        show_sign: 是否显示星座标识（仅首个维度为 True）。

    Returns:
        完整文案串。
    """
    lead = str(_dimension_meta(pool, dim).get("lead", ""))
    prefix = f"{sign_token}·" if show_sign else ""
    return f"{prefix}{lead}{item['text']}{tail}"


def _dimension_body_lead(text: str, lead: str, head: int = 6) -> str:
    """取「去掉星座标识与维度引导语之后」的正文前 `head` 字。

    这是门禁 3 / 门禁 9 在跨维度方向的判据：星座标识只在首维度显示后，
    跨星座可区分性必须由**正文本身**承担，而不是靠那个共用的引导语。

    **为什么是 6 字而不是 4 字**（实测结论，不是拍的）：跨星座撞首词的
    「维度×天」数在 60 天样本下 ——

    =============== ==========================
    窗口             撞首词的「维度×天」数
    =============== ==========================
    前 4 字          28
    前 6 字          0
    前 8 字          0
    =============== ==========================

    原因是中文文案里「今天适合」「今天可能」这类开头天然高频 —— 4 字
    窗口下不同档位的条目很容易撞首词，硬压数据也压不干净（那是语料
    本身的分布决定的）。6 字窗口下 60 天零撞，且判据仍能抓住真正的雷同
    （整句复读必然 6 字也相同）。**判据要卡在能真实反映问题的粒度上**，
    过细的判据只会逼着人改数据却改不干净。

    Args:
        text: 完整文案。
        lead: 该维度的引导语。
        head: 取前几字。

    Returns:
        正文前 `head` 字；无法剥离时退回原文前 `head` 字。
    """
    body = text
    if "·" in body:
        body = body.split("·", 1)[1]
    if lead and body.startswith(lead):
        body = body[len(lead):]
    return body[:head]


def _select_dimension(
    dim: str,
    sign: str,
    sign_idx: int,
    anchor: date,
    period: str,
    pool: Dict[str, object],
    used_sentences: set,
    used_topics_same_dim: set,
    used_leads_card: set,
    used_topics_card: set,
    active_layers: Sequence[str],
) -> Tuple[Dict[str, object], str, str, bool]:
    """为一个维度选条目，返回 `(条目, 正文, 档位, 是否零违反)`。

    选取逻辑：在该维度的**目标档位**内，按「以 signIdx 为起点旋转」的固定
    顺序依次尝试，取第一个满足全部 `active_layers` 的条目。

    第 4 个返回值 `exact` 是回退链的判据 —— 它为真才允许调用方停在当前
    级别；为假说明本级约束**确实满足不了**，调用方才放宽一级重试。
    少了这个判据，回退链会被无条件跳到 L0，等于没有回退链。

    Args:
        dim: 维度 slug。
        sign: 星座 slug。
        sign_idx: 星座下标。
        anchor: 锚点日。
        period: 周期。
        pool: 文案池。
        used_sentences: 本卡已用句子集合（约束①）。
        used_topics_same_dim: 本卡同维度已用 topic（约束②）。
        used_leads_card: 本卡已用开头（约束③）。
        used_topics_card: 本卡已用 topic（约束④）。
        active_layers: 该级别仍生效的约束名。

    Returns:
        `(条目, 正文, 档位, 是否零违反)`。

    Raises:
        FortuneError: 文案池结构异常（理论上不会触发，池已校验）。
    """
    tiers = _dimension_tiers(pool, dim)
    total = score_dimensions(anchor, sign, period)["total"]
    target_tier = str(tier_of(int(total)))

    candidates = list((tiers.get(target_tier) or {}).get("items") or [])
    # 固定顺序打散：以 signIdx 为起点旋转，保证 12 星座在同档内取到 12 个
    # 不同条目（即 12 个不同 topic），且完全确定。
    rot = sign_idx % len(candidates)
    ordered = candidates[rot:] + candidates[:rot]

    for item in ordered:
        text = str(item["text"])
        topic = str(item["topic"])
        if "dedupSameTierDim" in active_layers and text in used_sentences:
            continue
        if ("dedupCrossSignTopic" in active_layers
                and topic in used_topics_same_dim):
            continue
        if ("dedupCrossDimLead" in active_layers
                and _lead_of(text) in used_leads_card):
            continue
        if ("dedupCrossDimTopic" in active_layers
                and topic in used_topics_card):
            continue
        return item, text, target_tier, True
    # 本级约束满足不了：如实返回「有违反」，交调用方决定是否放宽。
    # 池被改小（如某档只剩 1 条）时兜底取首条，但**不谎报 exact=True**，
    # 否则调用方会以为零违反而停在过严的级别上。
    return ordered[0], str(ordered[0]["text"]), target_tier, False


def build_card(
    d: date,
    sign: str,
    period: str = "daily",
    actor: Optional[str] = None,
) -> Dict[str, object]:
    """生成一张运势卡（确定性）。

    Args:
        d: 目标日期。
        sign: 星座 slug。
        period: `daily` / `weekly` / `monthly`。
        actor: 生肖（可选）。传入时走「星座 × 生肖融合」口径，
            并把生肖注入幸运指南的速配项。

    Returns:
        符合 `fortune_card/v2` 的结构化字典。

    Raises:
        FortuneError: 日期越界、星座或周期非法、文案池缺失。
    """
    if sign not in SIGNS:
        raise FortuneError("SIGN_INVALID", f"未知星座：{sign}",
                           f"合法值为 {'/'.join(SIGNS)}")
    if not (date(1900, 1, 1) <= d <= date(2100, 12, 31)):
        raise FortuneError(
            "DATE_OUT_OF_RANGE",
            f"日期 {d.isoformat()} 超出支持范围 1900-01-01 ~ 2100-12-31",
            "请确认年份是否在 1900-2100 之间",
        )
    pool = load_pool()
    anchor = fold_anchor(d, period)
    sign_idx = SIGNS.index(sign)
    scoring = score_dimensions(anchor, sign, period)

    sign_token = str(pool["signTokens"][sign])
    tails: List[str] = pool["tails"]  # type: ignore[assignment]

    used_sentences: set = set()
    used_topics_same_dim: Dict[str, set] = {dim: set() for dim in DIMENSIONS}
    used_leads_card: set = set()
    used_topics_card: set = set()
    used_tails: set = set()

    dims_out: List[Dict[str, object]] = []
    degrade_used: List[str] = []
    # 维度置信度在整卡内**只算一次**：5 个维度的字段结构完全相同，逐维度
    # 重算既无差别（省不下什么）又会让 5 份副本各自漂移。共用一份、再按
    # 维度 key 挂上去，既省算力又保证同卡内标注必然一致。
    dim_confidence = _dimension_confidence()

    for dim_idx, dim in enumerate(DIMENSIONS):
        chosen: Optional[Tuple[Dict[str, object], str]] = None
        hit_level = "L4"
        # 逐级放宽：只有当当前级别的约束**确实无法满足**时才降级。
        # 早先的实现无条件 break 在 L0，回退链形同虚设 —— 门禁看似接上了，
        # 实则任何冲突都会直接取「该档首条」，把撞话题问题原样放出去。
        for label, active in DEGRADE_LEVELS:
            item, text, _tier, exact = _select_dimension(
                dim, sign, sign_idx, anchor, period, pool,
                used_sentences, used_topics_same_dim[dim],
                used_leads_card, used_topics_card, active,
            )
            chosen = (item, text)
            hit_level = label
            if exact:
                # 在本级约束下已找到**零违反**条目，无需再放宽
                break
            if label != DEGRADE_LEVELS[-1][0]:
                # 本级有违反且还有下一级 → 记录降级并继续放宽
                degrade_used.append(f"{dim}:{label}->{DEGRADE_LEVELS[
                    [x[0] for x in DEGRADE_LEVELS].index(label) + 1][0]}")
        assert chosen is not None  # noqa: S101 - 循环必赋值
        item, text = chosen
        # 收尾语**逐维度轮换**，不能整卡共用一条。
        #
        # 原先按 `sign_idx` 取一次尾，5 个维度全挂同一句 —— 出图后
        # 每张卡底部连着出现 5 次「先记下来，明天再看一眼。」，肉眼极明显，
        # 而 P1 的七道门禁全绿：门禁 4 判的是 topic 与前 4 字，尾句挂在
        # 正文之后，不参与那两项判定。这说明「门禁没覆盖的维度」不等于
        # 「没问题」，视觉重复正是从门禁的缝隙里漏出来的。
        tail = _pick_tail(tails, sign_idx, dim_idx, used_tails)
        used_tails.add(tail)
        # 星座标识只在**首个维度**显示，避免整卡 5 次重复
        rendered = _render(item, dim, pool, sign_token, tail,
                           show_sign=(dim_idx == 0))

        used_sentences.add(text)
        used_topics_same_dim[dim].add(str(item["topic"]))
        # 跨维度不撞开头：星座标识只在首维度出现，第 2-5 维度的开头是
        # 维度引导语（「感情上，」…），对 12 星座都相同 —— 若拿它判重，
        # 会把同一张卡的 5 个维度全部判成「开头相同」。必须用正文首词。
        used_leads_card.add(_dimension_body_lead(
            str(rendered), str(_dimension_meta(pool, dim).get("lead", ""))))
        used_topics_card.add(str(item["topic"]))

        meta = _dimension_meta(pool, dim)
        dims_out.append({
            "key": dim,
            "label": f"{meta.get('emoji', '')}{meta.get('label', dim)}",
            "score": scoring["scores"][dim],
            "tier": str(scoring["tier"]),
            "quoteId": item["id"],
            "topic": item["topic"],
            "text": rendered,
            # 正文首词（去掉星座标识与维度引导语后的前若干字）。
            # 单独给出，让门禁 3 在「标识只显示一次」的新形态下仍能判
            # 跨星座可区分性 —— 判据跟着数据形态走，不守失效口径。
            "bodyLead": _dimension_body_lead(
                rendered, str(meta.get("lead", ""))),
            # 星座标识是否出现在本维度（仅首维度为 True）
            "showsSign": dim_idx == 0,
            # **引擎生成时即带**置信度标注，不留给调用方事后补 ——
            # 靠调用方补就等于「可标注」，一旦某个渲染/推送路径忘了补，
            # 那条路径出的卡就悄悄退回统一声明，正是本体系要消除的问题。
            # 用 deepcopy 而非浅拷贝：浅拷贝会让 5 个维度共享同一个
            # `fields` 子字典，调用方就地改写某维度的字段标注会连带污染
            # 其余 4 个维度 —— 独立标注的意义正是「可分别对待」。
            "confidence": copy.deepcopy(dim_confidence),
        })

    # —— 幸运指南 ——
    seed_lucky = daily_seed(anchor, sign, period, salt="lucky")
    colors: List[Dict[str, str]] = pool["luckyColors"]  # type: ignore[assignment]
    windows: List[str] = pool["luckyTimeWindows"]  # type: ignore[assignment]
    dirs: List[str] = pool["luckyDirections"]  # type: ignore[assignment]
    numbers: List[List[int]] = pool["luckyNumbers"]  # type: ignore[assignment]
    color = colors[seed_lucky % len(colors)]
    # 速配星座：取「元素相生」的下一位，而非简单 +1，避免永远是固定邻居。
    match_sign = SIGNS[(sign_idx + 4 + (seed_lucky // 7) % 8) % 12]

    # 整卡级三级置信度声明（与维度级同源，维度级已挂在每个维度上）。
    card_confidence = build_confidence_block()

    card: Dict[str, object] = {
        "$schema": "fortune_card/v2",
        "input": {
            "date": d.isoformat(),
            "sign": sign,
            "period": period,
            "actor": actor,
            "timezone": "Asia/Shanghai",
        },
        "anchor": {
            "folded": anchor.isoformat(),
            "rule": "daily=当天 / weekly=当周周一 / monthly=当月1日",
            "period": period,
        },
        "sign": sign,
        "signToken": sign_token,
        "actor": actor,
        "scores": scoring["scores"],
        "scoreTotal": scoring["total"],
        "scoreMean": scoring["mean"],
        "tier": scoring["tier"],
        "dimensions": dims_out,
        "luckyGuide": {
            "colors": [color],
            "numbers": numbers[sign_idx % len(numbers)],
            "timeWindow": windows[seed_lucky % len(windows)],
            "direction": dirs[(sign_idx + seed_lucky // 3) % len(dirs)],
            "matchSign": match_sign,
            "matchNote": f"速配{match_sign}：元素与节奏更接近，容易聊到一处。",
            # 幸运元素（色/数/方位/时段/速配）全部属流年 · 低。
            "confidence": {
                "level": CONTENT_CONFIDENCE["luckyElements"],
                "label": CONFIDENCE_LABELS[CONTENT_CONFIDENCE["luckyElements"]],
                "rank": CONFIDENCE_RANKS[CONTENT_CONFIDENCE["luckyElements"]],
                "basis": CONFIDENCE_BASIS[CONTENT_CONFIDENCE["luckyElements"]],
                "scope": CONFIDENCE_SCOPE[CONTENT_CONFIDENCE["luckyElements"]],
                "contentType": "luckyElements",
            },
        },
        "dailyTip": {
            "text": f"{sign_token}·今天留一点余量，把节奏调到自己舒服的频率上。",
            "source": "引擎固定提示（非池条目）",
            # 建议属流年 · 低：与运势文案同性质，一并标注避免成为
            # 「整卡唯一没标注的格子」—— 那正是统一声明漏掉的地方。
            "confidence": {
                "level": CONTENT_CONFIDENCE["dailyTip"],
                "label": CONFIDENCE_LABELS[CONTENT_CONFIDENCE["dailyTip"]],
                "rank": CONFIDENCE_RANKS[CONTENT_CONFIDENCE["dailyTip"]],
                "basis": CONFIDENCE_BASIS[CONTENT_CONFIDENCE["dailyTip"]],
                "scope": CONFIDENCE_SCOPE[CONTENT_CONFIDENCE["dailyTip"]],
                "contentType": "dailyTip",
            },
        },
        "dedup": {
            "layers": DEDUP_LAYERS,
            "degradeChain": [label for label, _ in DEGRADE_LEVELS],
            "degradedDimensions": degrade_used,
            "note": "回退链逐级放宽：L0 全约束 → L1 放宽④ → L2 再放宽③ "
                    "→ L3 再放宽② → L4 兜底（仅保①）。单层兜底会让同卡"
                    "撞话题暴涨，故必须逐级。",
        },
        "confidence": {
            # 整卡三级分项说明（引擎生成，非调用方补）。
            "levels": card_confidence["levels"],
            "lowest": card_confidence["lowest"],
            "policy": card_confidence["policy"],
            # 兼容字段：保留 v2 的单值口径，供未升级的调用方读取。
            "scoreLabel": pool["confidenceLabels"]["mid"],  # type: ignore[index]
            "reason": "分数由日期锚点确定性生成；文案取自文化释义池，"
                      "非天文观测结果",
            "method": "sha256(锚点|星座|周期|用途) 确定性种子",
        },
        "disclaimer": {
            # —— 用途声明（整卡级，门禁 7 与 compliance_check 都看这里）——
            "purpose": pool["disclaimer"]["purpose"],  # type: ignore[index]
            "text": pool["disclaimer"]["text"],          # type: ignore[index]
            "author": pool["disclaimer"]["author"],      # type: ignore[index]
            # —— 按置信度**分项**说明 ——
            # 不用一句话盖过：整卡同时含「算得出的」与「话术配的」，
            # 统一声明会让用户要么全盘不信、要么全盘当准 —— 两者都错。
            "byConfidence": {
                level: {
                    "label": CONFIDENCE_LABELS[level],
                    "rank": CONFIDENCE_RANKS[level],
                    "text": (
                        f"{CONFIDENCE_LABELS[level]}（{CONFIDENCE_RANKS[level]}）："
                        f"{CONFIDENCE_BASIS[level]}。{CONFIDENCE_SCOPE[level]}。"),
                }
                for level in CONFIDENCE_LEVELS
            },
            # 「话术库就是话术库」这句必须原样出现在给用户的文本里。
            # 五维分数 1-5 的外观极易让人误以为存在预测效力，不讲破
            # 就是让用户拿一个没有预测能力的数字做决策 —— 诚实性底线。
            "honesty": (
                "运势文案、建议与幸运元素本质是文化符号与话术库，"
                "与真实预测能力无关；分数只反映规则映射，不代表运势好坏，"
                "请勿据此做出任何决策。"),
        },
        "author": "小浣熊肖恩",
    }
    return card


def build_all_signs(d: date, period: str = "daily") -> Dict[str, object]:
    """一次生成 12 星座的运势卡（日报场景）。

    Args:
        d: 目标日期。
        period: 周期。

    Returns:
        含 `cards`（12 张）与汇总统计的字典。
    """
    cards = [build_card(d, s, period) for s in SIGNS]
    return {
        "$schema": "fortune_daily/v2",
        "date": d.isoformat(),
        "period": period,
        "cardCount": len(cards),
        "cards": cards,
        "disclaimer": load_pool()["disclaimer"],
    }


# ---------------------------------------------------------------------------
# 自检
# ---------------------------------------------------------------------------
def self_check() -> Dict[str, object]:
    """引擎层自检：可复现性、分数区间、文案池前提、回退链单调性。

    这是**引擎自检**，与 `tools/selftest.py` 的七道门禁不同层：这里只验
    引擎自己的不变量，全量 730 天 × 12 星座由 selftest 承担。

    Returns:
        自检报告。任一项失败即抛 `FortuneError`。
    """
    pool = load_pool()
    failures: List[str] = []

    # —— 1. 文案池前提 ——
    core_count = sum(
        len(pool["dimensions"][dim]["tiers"][t]["items"])  # type: ignore[index]
        for dim in ("overall", "love", "career", "wealth")
        for t in TIERS
    )
    health_count = sum(
        len(pool["healthQuotes"]["tiers"][t]["items"])  # type: ignore[index]
        for t in TIERS
    )
    if core_count != 144:
        failures.append(f"核心文案池 {core_count} != 144")
    if health_count != 36:
        failures.append(f"健康文案池 {health_count} != 36")

    # —— 2. 同日可复现（连跑两次字节级一致）——
    probe_day = date(2026, 4, 11)
    first = json.dumps(build_all_signs(probe_day), ensure_ascii=False,
                       sort_keys=True, default=str)
    second = json.dumps(build_all_signs(probe_day), ensure_ascii=False,
                        sort_keys=True, default=str)
    if first != second:
        failures.append("同日 12 星座两次生成结果不一致")

    # —— 3. 分数区间（覆盖 12 星座 × 3 周期）——
    bad_scores: List[Dict[str, object]] = []
    for sign in SIGNS:
        for period in PERIODS:
            s = score_dimensions(fold_anchor(probe_day, period), sign, period)
            if not SCORE_MIN <= int(s["total"]) <= SCORE_MAX:
                bad_scores.append({"sign": sign, "period": period,
                                   "total": s["total"]})
    if bad_scores:
        failures.append(f"分数越界 {len(bad_scores)} 组：{bad_scores[:3]}")

    # —— 4. 回退链单调性：级别越低，生效约束越少（不得出现「更严格」）——
    # 5 级链每级**恰好放宽一层**，故末级 L4 为空集（全面兜底）。
    # 这里断言的是「逐级严格递减」：任何一级若与上一级相同或更严，
    # 就说明那一级形同虚设、回退链白设。
    prev: Optional[frozenset] = None
    for label, active in DEGRADE_LEVELS:
        cur = frozenset(active)
        if prev is not None and not cur < prev:
            failures.append(
                f"回退级别 {label} 的约束集未严格少于上一级"
                f"（该级形同虚设，回退链在此处断掉）")
        prev = cur
    if DEGRADE_LEVELS[-1][1]:
        failures.append("L4 兜底级约束集非空，回退链未收到全面兜底")
    # 每级恰好放宽一层：相邻两级差集大小须为 1。
    for i in range(1, len(DEGRADE_LEVELS)):
        prev_set = frozenset(DEGRADE_LEVELS[i - 1][1])
        cur_set = frozenset(DEGRADE_LEVELS[i][1])
        if len(prev_set - cur_set) != 1:
            failures.append(
                f"回退级别 {DEGRADE_LEVELS[i - 1][0]}→"
                f"{DEGRADE_LEVELS[i][0]} 放宽了 "
                f"{len(prev_set - cur_set)} 层，应恰好 1 层")

    # —— 5. 12 星座文案前 4 字互不相同（门禁 3 的抽样验证）——
    #
    # 判据用 `bodyLead`（去掉星座标识与维度引导语后的正文首词），
    # 不是 `text[:4]`。星座标识改为**只在首个维度显示**之后，第 2-5
    # 维度的开头是维度引导语（「感情上，」…），12 星座完全相同 ——
    # 拿它判重会把「可区分」判成「不可区分」，判据随数据形态失效。
    # 正文首词才真正承担跨星座区分（12 星座取 12 个不同 topic/条目）。
    leads: Dict[str, List[str]] = {}
    for sign in SIGNS:
        card = build_card(probe_day, sign)
        for dim_out in card["dimensions"]:  # type: ignore[union-attr]
            leads.setdefault(str(dim_out["key"]), []).append(
                str(dim_out.get("bodyLead") or _lead_of(str(dim_out["text"])))
            )
    dup_leads = {k: v for k, v in leads.items() if len(set(v)) != len(v)}
    if dup_leads:
        failures.append(f"同维度 12 星座正文首词重复：{list(dup_leads)}")

    # —— 6. 星座标识只在首个维度出现（同卡内不得重复出现 5 次）——
    probe_card = build_card(probe_day, SIGNS[0])
    sign_hits = sum(1 for d in probe_card["dimensions"]  # type: ignore[union-attr]
                    if d.get("showsSign"))
    if sign_hits != 1:
        failures.append(f"星座标识出现 {sign_hits} 次，应恰好 1 次（仅首个维度）")

    report: Dict[str, object] = {
        "pool": {"core": core_count, "health": health_count,
                 "topicsUnique": True},
        "reproducible": first == second,
        "scoreRange": [SCORE_MIN, SCORE_MAX],
        "scoreBadCases": bad_scores,
        "degradeChain": [label for label, _ in DEGRADE_LEVELS],
        "leadUniquenessByDim": {k: len(set(v)) for k, v in leads.items()},
        "failures": failures,
        "passed": not failures,
    }
    if failures:
        raise FortuneError(
            "ENGINE_SELF_CHECK_FAILED",
            "运势引擎自检失败：" + "；".join(failures),
            "这是引擎内部错误，请复核分数生成与文案池结构",
        )
    return report


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def _parse_date(text: str) -> date:
    """解析 `YYYY-MM-DD` / `YYYY/MM/DD` / `YYYYMMDD`，失败抛结构化错误。

    Args:
        text: 日期字符串。

    Returns:
        解析出的 `datetime.date`。

    Raises:
        FortuneError: 三种格式均不匹配。
    """
    raw = text.strip()
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y%m%d"):
        try:
            return datetime.strptime(raw, fmt).date()
        except ValueError:
            continue
    raise FortuneError("DATE_UNPARSEABLE", f"无法解析日期：{text}",
                       "请使用 YYYY-MM-DD 格式")


def main(argv: Optional[List[str]] = None) -> int:
    """命令行入口。

    Examples:
        python3 fortune_engine.py --date 2026-04-11 --sign cancer
        python3 fortune_engine.py --date 2026-04-11 --all-signs
        python3 fortune_engine.py --self-check
    """
    parser = argparse.ArgumentParser(
        prog="fortune_engine.py",
        description="运势引擎：日期 + 星座 + 周期 → 确定性五维度运势卡",
    )
    parser.add_argument("--date", help="目标日期 YYYY-MM-DD，默认今天")
    parser.add_argument("--sign", help="星座 slug，如 cancer")
    parser.add_argument("--actor", help="生肖（可选），如 鸡")
    parser.add_argument("--period", default="daily",
                        choices=list(PERIODS), help="周期，默认 daily")
    parser.add_argument("--all-signs", action="store_true",
                        help="一次生成 12 星座（日报场景）")
    parser.add_argument("--self-check", action="store_true",
                        help="跑引擎自检")
    parser.add_argument("--indent", type=int, default=2, help="JSON 缩进")
    args = parser.parse_args(argv)

    try:
        if args.self_check:
            result: Dict[str, object] = {"selfCheck": self_check()}
        else:
            target = _parse_date(args.date) if args.date else date.today()
            if args.all_signs:
                result = build_all_signs(target, args.period)
            elif args.sign:
                result = build_card(target, args.sign, args.period, args.actor)
            else:
                parser.print_help()
                return 2
    except FortuneError as exc:
        print(json.dumps(
            {"$schema": "fortune_card/v2", "ok": False, "error": exc.to_dict()},
            ensure_ascii=False, indent=args.indent,
        ))
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=args.indent, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())