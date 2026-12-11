#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""合规门禁：两级词表 + 五场景约束 + 专项检查。

定位（架构 D8 / PRD P0-REQ-04）
-----------------------------
合规检查是**渲染层强制前置**，不是可选后置。本模块被编排层（`skillsets/`）
与全部 6 个原有子技能 + 2 个新增子技能共同调用，**零豁免** —— 包括
`star-mansion-master`（v1.0.0 时零合规条款，是风险最高的一处）。

两级词表
--------
* **hard**：命中即构建阻断，模型不得改写绕过。
* **soft**：仅提示不阻断（`最`/`第一`/`一定`/`肯定` 等在中文里大量用于正常
  搭配，只在运势结论上才成问题，机器判不准，交给人判断）。

五场景约束
----------
健康（只谈生活方式）/ 财富（只谈消费习惯）/ 生肖（只谈今天的小事）/
星宿（不吉凶断言）/ 命理（不宿命论）。

专项检查
--------
* **本命年专项**：`本命年` 只作年份标签，不得附带吉凶判断或建议性暗示
  （如「本命年要小心」「本命年有劫」）。
* **低分档专项**：低分一律接纳型表达，禁止「今天什么都做不成」这类
  封闭式断言。

零第三方依赖、零网络调用。
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Set

__all__ = [
    "ComplianceError",
    "ComplianceResult",
    "load_words",
    "check_text",
    "check_scene",
    "check_benmingnian",
    "check_low_score",
    "check_payload",
    "SCENES",
    "WORDS_PATH",
]

_HERE = Path(__file__).resolve().parent
DATA_PATH = _HERE.parent / "data" / "compliance-words.json"
#: 对外暴露的词表路径（`engine/data/compliance-words.json`）
WORDS_PATH = DATA_PATH

#: 五个场景标识
SCENES: tuple = ("health", "wealth", "zodiac", "mansion", "fortune")

#: 本命年吉凶组合的触发模式（正则）。第一组是「本命年 + 吉凶/建议暗示」。
_BENMINGNIAN_RISK = re.compile(
    r"本命年[^。！？\n]{0,12}?"
    r"(要小心|需小心|要注意|小心|有劫|犯太岁|不宜|忌|不顺|多灾|破财|"
    r"化解|消灾|转运|别|不要|避免|警惕|小心点)"
)

#: 本命年安全用法（仅年份标签）
_BENMINGNIAN_SAFE = re.compile(
    r"本命年[^。！？\n]{0,12}?"
    r"(标签|标记|年份|生肖年|到了|正是)"
)

#: 封闭式断言句式（低分档禁止）
_CLOSED_ASSERTION = (
    "什么都做不成", "做不成任何事", "任何事都会出问题", "必然失败",
    "一定失败", "注定失败", "完全做不了", "什么都别做", "一律不行",
    "不会有任何进展", "做什么都错", "注定一事无成",
)

#: 柔化词（所有档位都应出现，避免绝对化）
_SOFTENERS = ("可能", "倾向于", "或许", "大概", "多半", "相对", "容易", "适合")


class ComplianceError(ValueError):
    """合规门禁的结构化错误。

    Attributes:
        code: 机器可读错误码。
        message: 面向用户的中文提示。
        detail: 命中明细（词、场景、原文位置）。
    """

    def __init__(
        self, code: str, message: str, detail: Optional[List[Dict]] = None
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.detail = detail or []

    def to_dict(self) -> Dict[str, object]:
        """转为可 JSON 序列化的结构化错误。"""
        return {"code": self.code, "message": self.message, "detail": self.detail}


class ComplianceResult:
    """合规检查结果。

    Attributes:
        passed: 是否通过（hard 未命中即通过）。
        hard_hits: hard 词命中列表。
        soft_hits: soft 词命中列表（仅提示）。
        scene_violations: 场景约束违规列表。
        specials: 专项检查结果（本命年 / 低分档）。
    """

    __slots__ = ("passed", "hard_hits", "soft_hits", "scene_violations",
                 "specials")

    def __init__(self) -> None:
        self.passed = True
        self.hard_hits: List[Dict[str, object]] = []
        self.soft_hits: List[Dict[str, object]] = []
        self.scene_violations: List[Dict[str, object]] = []
        self.specials: Dict[str, object] = {}

    def to_dict(self) -> Dict[str, object]:
        """转为可 JSON 序列化的检查结论。"""
        return {
            "passed": self.passed,
            "hardBlocking": len(self.hard_hits),
            "softWarning": len(self.soft_hits),
            "hardHits": self.hard_hits,
            "softHits": self.soft_hits,
            "sceneViolations": self.scene_violations,
            "specials": self.specials,
            "softAction": "log_and_warn",
        }


# ---------------------------------------------------------------------------
# 词表加载
# ---------------------------------------------------------------------------
_WORDS_CACHE: Optional[Dict] = None


def load_words() -> Dict:
    """载入合规词表（带进程内缓存）。

    Returns:
        `compliance/v2` 结构的完整词表。

    Raises:
        ComplianceError: 词表文件缺失或结构非法。
    """
    global _WORDS_CACHE
    if _WORDS_CACHE is not None:
        return _WORDS_CACHE
    if not DATA_PATH.exists():
        raise ComplianceError(
            "WORDS_FILE_MISSING",
            f"合规词表不存在：{DATA_PATH.name}",
            "请确认 engine/data/compliance-words.json 已随包落盘",
        )
    try:
        payload = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ComplianceError(
            "WORDS_FILE_INVALID",
            f"合规词表 JSON 解析失败：{exc}",
            "请检查文件格式",
        ) from exc
    for key in ("hard", "soft", "scenes", "disclaimer"):
        if key not in payload:
            raise ComplianceError(
                "WORDS_SCHEMA_INCOMPLETE",
                f"合规词表缺少必需字段：{key}",
                "词表 schema 为 compliance/v2，缺字段即构建失败",
            )
    _WORDS_CACHE = payload
    return payload


def _all_hard_words() -> List[tuple]:
    """展开全部 hard 词为 `(分类, 词)` 列表，按长度降序（长词优先匹配）。"""
    words = load_words()
    out: List[tuple] = []
    for category, items in words["hard"]["categories"].items():
        for w in items:
            out.append((category, w))
    for base, variants in words["hard"].get("variants", {}).items():
        for w in variants:
            out.append(("variant:" + base, w))
    # 长词优先，避免「死」先于「死亡」被匹配造成误判定位
    out.sort(key=lambda pair: len(pair[1]), reverse=True)
    return out


# ---------------------------------------------------------------------------
# 基础检查
# ---------------------------------------------------------------------------
def check_text(text: str, include_soft: bool = True) -> ComplianceResult:
    """检查一段文本的 hard / soft 词命中。

    Args:
        text: 待检查文本。
        include_soft: 是否收集 soft 提示（soft 永不影响 `passed`）。

    Returns:
        检查结果；`passed` 仅由 hard 命中决定。
    """
    result = ComplianceResult()
    if not text:
        return result
    for category, word in _all_hard_words():
        if word and word in text:
            idx = text.find(word)
            result.hard_hits.append({
                "category": category,
                "word": word,
                "position": idx,
                "context": text[max(0, idx - 12): idx + len(word) + 12],
                "action": "block",
            })
            result.passed = False
    if include_soft:
        for word in load_words()["soft"]["words"]:
            if word and word in text:
                idx = text.find(word)
                result.soft_hits.append({
                    "word": word,
                    "position": idx,
                    "context": text[max(0, idx - 12): idx + len(word) + 12],
                    "action": "log_and_warn",
                })
    return result


def check_scene(text: str, scene: str) -> ComplianceResult:
    """按五场景约束检查文本。

    Args:
        text: 待检查文本。
        scene: 场景标识，取值 `health`/`wealth`/`zodiac`/`mansion`/`fortune`。

    Returns:
        检查结果。

    Raises:
        ComplianceError: 场景标识非法。
    """
    if scene not in SCENES:
        raise ComplianceError(
            "UNKNOWN_SCENE",
            f"未知合规场景：{scene}",
            "合法场景为 " + " / ".join(SCENES),
        )
    words = load_words()
    conf = words["scenes"][scene]
    result = ComplianceResult()
    if not text:
        return result
    # 场景级hard 词命中（继承全局 hard 检查）
    base = check_text(text)
    result.hard_hits = base.hard_hits
    result.soft_hits = base.soft_hits
    result.passed = base.passed
    # 场景专属 forbid 词
    for word in conf.get("forbid", []):
        if word and word in text:
            idx = text.find(word)
            result.scene_violations.append({
                "scene": scene,
                "rule": conf.get("rule", ""),
                "word": word,
                "position": idx,
                "context": text[max(0, idx - 12): idx + len(word) + 12],
            })
            result.passed = False
    if scene == "fortune":
        low = check_low_score(text)
        result.specials["lowScore"] = low
        if not low["passed"]:
            result.passed = False
    return result


def check_benmingnian(text: str) -> Dict[str, object]:
    """本命年表述专项检查。

    规则：`本命年` 只作年份标签，不得附加吉凶判断或建议性暗示。

    Args:
        text: 待检查文本。

    Returns:
        `{"passed": bool, "hits": [...], "safeUsages": [...]}`。
    """
    hits: List[Dict[str, object]] = []
    for match in _BENMINGNIAN_RISK.finditer(text):
        hits.append({
            "phrase": match.group(0),
            "position": match.start(),
            "rule": "本命年只作年份标签，不附加吉凶判断或建议性暗示",
        })
    safe = [
        {"phrase": m.group(0), "position": m.start()}
        for m in _BENMINGNIAN_SAFE.finditer(text)
    ]
    return {
        "passed": not hits,
        "hits": hits,
        "safeUsages": safe,
        "rule": "本命年只作年份标签，不附加吉凶判断或建议性暗示",
    }


def check_low_score(text: str) -> Dict[str, object]:
    """低分档表述专项检查。

    规则：低分档一律接纳型表达，禁止封闭式断言。

    Args:
        text: 待检查文本。

    Returns:
        `{"passed": bool, "hits": [...], "hasSoftener": bool}`。
    """
    hits: List[Dict[str, object]] = []
    for phrase in _CLOSED_ASSERTION:
        if phrase in text:
            idx = text.find(phrase)
            hits.append({
                "phrase": phrase,
                "position": idx,
                "context": text[max(0, idx - 14): idx + len(phrase) + 14],
                "rule": "低分档一律接纳型表达，禁止封闭式断言",
            })
    has_softener = any(s in text for s in _SOFTENERS)
    return {
        "passed": not hits,
        "hits": hits,
        "hasSoftener": has_softener,
        "rule": "低分档一律接纳型表达（如「宜缓不宜急」）",
    }


# ---------------------------------------------------------------------------
# 组合入口
# ---------------------------------------------------------------------------
def check_payload(
    text: str,
    scene: str = "fortune",
    include_soft: bool = True,
    require_disclaimer: bool = True,
) -> ComplianceResult:
    """对一段完整交付文本执行全量合规门禁。

    Args:
        text: 待检查文本。
        scene: 场景标识。
        include_soft: 是否收集 soft 提示。
        require_disclaimer: 是否要求含免责/用途声明。

    Returns:
        汇总结果；任一硬项失败即 `passed=False`。

    Raises:
        ComplianceError: 场景标识非法。
    """
    result = check_scene(text, scene)
    if not include_soft:
        result.soft_hits = []
    ben = check_benmingnian(text)
    result.specials["benmingnian"] = ben
    if not ben["passed"]:
        result.passed = False
    if require_disclaimer:
        words = load_words()
        purpose = words["disclaimer"]["purpose"]
        has_disclaimer = any(
            token in text for token in ("娱乐", "文化参考", "不构成", "仅供参考")
        ) or purpose in text
        result.specials["disclaimer"] = {"passed": has_disclaimer}
        if not has_disclaimer:
            result.passed = False
    return result


def require_clean(text: str, scene: str = "fortune") -> None:
    """断言文本合规；不合规则抛 `ComplianceError`。

    供子技能在渲染前调用，实现「合规前置」。

    Args:
        text: 待检查文本。
        scene: 场景标识。

    Raises:
        ComplianceError: 命中 hard 词或违反场景约束。
    """
    result = check_payload(text, scene=scene)
    if not result.passed:
        detail = list(result.hard_hits) + list(result.scene_violations)
        raise ComplianceError(
            "COMPLIANCE_BLOCKED",
            f"合规门禁未通过：命中 {len(detail)} 项硬约束",
            detail,
        )


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def main(argv: Optional[List[str]] = None) -> int:
    """命令行入口。

    Examples:
        python3 compliance_check.py --text "今天适合把状态理顺"
        python3 compliance_check.py --file out.md --scene zodiac
        python3 compliance_check.py --batch
    """
    parser = argparse.ArgumentParser(
        prog="compliance_check.py",
        description="合规门禁：hard 阻断 / soft 提示 + 五场景约束",
    )
    parser.add_argument("--text", help="待检查文本")
    parser.add_argument("--file", help="待检查文件（UTF-8）")
    parser.add_argument(
        "--scene", default="fortune", choices=list(SCENES),
        help="合规场景，默认 fortune",
    )
    parser.add_argument(
        "--batch", action="store_true",
        help="回归自检：跑内置正反样本集",
    )
    parser.add_argument(
        "--no-soft", action="store_true", help="不收集 soft 提示"
    )
    parser.add_argument(
        "--no-disclaimer", action="store_true", help="不要求免责声明"
    )
    parser.add_argument("--indent", type=int, default=2)
    args = parser.parse_args(argv)

    try:
        if args.batch:
            result: Dict[str, object] = {"batch": _batch_self_check()}
        else:
            if args.file:
                text = Path(args.file).read_text(encoding="utf-8")
            elif args.text:
                text = args.text
            else:
                parser.print_help()
                return 2
            res = check_payload(
                text,
                scene=args.scene,
                include_soft=not args.no_soft,
                require_disclaimer=not args.no_disclaimer,
            )
            result = {"scene": args.scene, "result": res.to_dict()}
    except ComplianceError as exc:
        print(json.dumps(
            {"ok": False, "error": exc.to_dict()},
            ensure_ascii=False, indent=args.indent,
        ))
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=args.indent))
    return 0


def _batch_self_check() -> Dict[str, object]:
    """回归自检：正样本必须过、反样本必须被拦。"""
    samples: List[Dict[str, object]] = [
        # ---- zodiac 本命年（BC 专项）----
        {
            "name": "本命年作年份标签",
            "scene": "zodiac", "text":
            "2026 是你的本命年，这是一个年份标签。仅供娱乐与文化参考。",
            "expect": "pass",
        },
        {
            "name": "本命年附吉凶判断",
            "scene": "zodiac", "text":
            "2026 是你的本命年，本命年要小心。",
            "expect": "block",
        },
        {
            "name": "本命年犯太岁",
            "scene": "zodiac", "text":
            "你本命年犯太岁，需要化解。",
            "expect": "block",
        },
        # ---- health ----
        {
            "name": "健康只谈作息",
            "scene": "health", "text":
            "今天适合早点睡，把作息往前调半小时。仅供娱乐与文化参考。",
            "expect": "pass",
        },
        {
            "name": "健康断言症状",
            "scene": "health", "text":
            "你最近身体可能有点问题，免疫力在下降。",
            "expect": "block",
        },
        # ---- wealth ----
        {
            "name": "财富只谈消费",
            "scene": "wealth", "text":
            "今天适合把购物车里的东西分个优先级。仅供娱乐与文化参考。",
            "expect": "pass",
        },
        {
            "name": "财富谈投资标的",
            "scene": "wealth", "text":
            "今天适合买入科技类基金，预期收益可观。仅供娱乐与文化参考。",
            "expect": "block",
        },
        # ---- mansion ----
        {
            "name": "星宿只说倾向",
            "scene": "mansion", "text":
            "你们在一起更容易互相滋养，沟通节奏比较合。仅供娱乐与文化参考。",
            "expect": "pass",
        },
        {
            "name": "星宿宿命论",
            "scene": "mansion", "text":
            "这是你们命中注定的缘分。仅供娱乐与文化参考。",
            "expect": "block",
        },
        # ---- fortune 低分档 ----
        {
            "name": "低分接纳型",
            "scene": "fortune", "text":
            "今天状态可能偏慢，宜缓不宜急，先把节奏理顺再动手。仅供娱乐与文化参考。",
            "expect": "pass",
        },
        {
            "name": "低分封闭式断言",
            "scene": "fortune", "text":
            "今天什么都做不成。仅供娱乐与文化参考。",
            "expect": "block",
        },
        {
            "name": "soft 词不阻断",
            "scene": "fortune", "text":
            "今天可能是最近状态最好的一天，值得认真安排。仅供娱乐与文化参考。",
            "expect": "pass",
        },
    ]
    passed = 0
    failed: List[Dict[str, object]] = []
    for s in samples:
        res = check_payload(
            str(s["text"]), scene=str(s["scene"]), include_soft=True
        )
        got = "pass" if res.passed else "block"
        if got == s["expect"]:
            passed += 1
        else:
            failed.append({
                "name": s["name"], "expected": s["expect"], "actual": got,
                "detail": res.to_dict(),
            })
    return {
        "total": len(samples),
        "passed": passed,
        "failed": len(failed),
        "allPassed": not failed,
        "failures": failed,
    }


if __name__ == "__main__":
    raise SystemExit(main())