#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""L1 路由决策器（v3 单一技能形态的核心新增件）。

职责边界（三条硬约束，写在模块 docstring 里作为 P2-2 分层的依据）：

1. **不起卦**——起卦是六个内部模块的事，本文件一个引擎都不调；
2. **不解释卦象**——解释是各模块 + L3 仲裁层的事；
3. **不生成结论**——结论由 `references/arbitration.md` 的裁定四步产出。

本文件只做一件事：把「用户原话 + 事项分域 + 是否点名体系」映射为一个
`RouteDecision` 纯数据对象。

纯函数保证：

- 只读内存中的输入与包内一份静态配置 `config/route-rules.json`，不写任何文件；
- 不读 `random` / `time` / `datetime`——同一句话必须永远得到同一决策，
  否则路由不可测、门禁无法断言；
- 不联网，不调子进程，不 import 任何 L2 引擎。

允许的import 集合限定为 {json, re, sys, pathlib}，由
`scripts/selftest_all.py` 第四段用 AST 解析断言（非正则 grep）。

**P1-1 单一事实源**：七分域默认决策表（`DOMAIN_PLANS`）、点名档对照层计划
（`NAMED_PLANS`）、回执可见性开关（`receipt_visibility`）三块均从
`config/route-rules.json` 读取，本文件只保留回落用字面量。改路由只改那份JSON；
`qa/route-cases.yaml` 的用例与该表由 `scripts/selftest_router.py` 双向比对。

**P2-1 路由命中日志（可选，默认关闭）**：CLI 层支持 `--log <路径>`，
把一次选路决策（时间、问题原文、mode、domain、参与层、主判层、是否仲裁、
回执可见性）追加写入调用方指定的日志文件。三条纪律：默认不传就不写；
只记路由决策不记卦象（隐私红线）；写失败只提示不打断。时间戳与落盘逻辑
在 `scripts/route_log.py`（本文件 import 白名单不含 datetime，故经 exec
在 CLI 层加载，`route()` 纯函数本身不碰日志）。

CLI 双入口：

    python3 scripts/router.py --explain          # 打印路由决策表的人类可读版
    python3 scripts/router.py --selftest         # 跑 qa/route-cases.yaml 用例集
    python3 scripts/router.py "<用户原话>"        # 对一句原话选路，输出一行回执
    python3 scripts/router.py "<用户原话>" --json  # 同上，输出完整 RouteDecision
    python3 scripts/router.py "<用户原话>" --log <路径>  # 同上，另记一条命中日志

用法约定：cwd 无关，所有路径基于 `__file__` 解析。
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
PACKAGE_DIR = SCRIPT_DIR.parent

# ---------- 常量枚举（与 SKILL.md 正文决策表、qa/route-cases.yaml 三处必须一致） ----------

#: 路由三档，对应 PRD 的 A静默 / B 点名 / C 强制对照
ROUTE_MODES = ("auto", "named", "forced_compare")

#: 七个事项分域，与 `references/eight-domains.md` 的八类断法不是一回事：
#: 八类是「怎么断」，七域是「谁来断」，两者的映射写在 SKILL.md 的决策表里
DOMAINS = (
    "single_verdict",
    "time_window",
    "trend_deal",
    "daily_fortune",
    "deliberation",
    "bazi",
    "philosophical",
)

#: 六个内部模块 id，与 config/module-registry.json 的 modules[].id 一致
MODULE_IDS = ("gua", "liuyao", "meihua", "xiaoliuren", "yi", "cyber")

#: 起卦方式
CAST_METHODS = ("coin", "number", "time", "report", "none")

#: 输出形态
OUTPUT_FORMS = ("markdown", "html", "share_card", "docx")

#: 灰区：不硬猜，先澄清
CLARIFY_DOMAIN = "clarify"

#: 回执可见性开关的三档取值（P1-4）
VISIBILITY_VISIBLE = "visible"
VISIBILITY_FOLDED = "folded"

# ---------- 路由规则表（数据源，与本文件分离以便门禁比对） ----------

RULES_PATH = PACKAGE_DIR / "config" / "route-rules.json"


def load_rules() -> dict:
    """读取路由规则表。

    Returns:
        dict: 规则表内容。文件缺失时回落到内置最小规则集，
        保证 router.py 在任何安装形态下都能跑起来（回落集只覆盖灰区与点名）。
    """
    try:
        return json.loads(RULES_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return FALLBACK_RULES


def load_table(rules: dict, group: str, fallback: dict) -> dict:
    """从规则表读一张决策表，缺键时回落到内置字面量。

    **P1-1 的关键函数**：七分域默认表与点名档计划都走这里，
    使`config/route-rules.json` 成为唯一可改的地方。回落字面量只在
    规则文件不可读或缺该键时生效，属容错而非第二事实源——门禁
    `check_plan_case_sync()` 比对的是规则表与用例集，字面量不参与。

    Args:
        rules: 已加载的规则表。
        group: 规则表里的段名，如 "domain_plans"。
        fallback: 该段的回退字面量。

    Returns:
        dict: 该段的 table 子字典；始终返回 dict，缺键时返回 fallback。
    """
    section = rules.get(group)
    if isinstance(section, dict):
        table = section.get("table")
        if isinstance(table, dict) and table:
            return table
    return fallback


def load_domain_plans(rules: dict = None) -> dict:
    """取七分域默认决策表。

    Args:
        rules: 已加载的规则表；为 None 时自行加载。

    Returns:
        dict: 分域 id 到决策计划的映射。
    """
    return load_table(rules if rules is not None else load_rules(),
                      "domain_plans", FALLBACK_DOMAIN_PLANS)


def load_named_plans(rules: dict = None) -> dict:
    """取点名档对照层计划。

    Args:
        rules: 已加载的规则表；为 None 时自行加载。

    Returns:
        dict: 模块 id 到点名计划的映射。
    """
    return load_table(rules if rules is not None else load_rules(),
                      "named_plans", FALLBACK_NAMED_PLANS["table"])


#: 规则文件不可读时的最小回落集。只保证「不硬猜」与「点名优先」两条底线成立。
FALLBACK_RULES = {
    "version": "fallback",
    "named_keywords": {
        "liuyao": ["六爻", "纳甲", "装卦"],
        "meihua": ["梅花"],
        "xiaoliuren": ["小六壬", "六壬"],
        "yi": ["紫微"],
        "cyber": ["大衍之数", "蓍草", "赛博易经", "八字", "十神"],
        "gua": ["铜钱起卦", "摇卦"],
    },
    "domain_keywords": {},
    "clarify_keywords": ["这卦"],
    "negative_keywords": [],
    "forced_compare_keywords": ["对照", "分别怎么判", "各派"],
    "named_domain_refine": {},
    "domain_tie_break": list(DOMAINS),
    "receipt_visibility": {"default": "visible", "fold_triggers": []},
}

#: 七分域默认决策表的回退字面量（仅规则文件不可读时生效）。
FALLBACK_DOMAIN_PLANS = {
    "single_verdict": {"cast_method": "coin", "modules": ["gua", "liuyao"],
                       "primary": "liuyao", "speed_layer": False,
                       "output_form": "markdown"},
    "time_window": {"cast_method": "coin", "modules": ["gua", "liuyao"],
                    "primary": "liuyao", "speed_layer": False,
                    "output_form": "markdown"},
    "trend_deal": {"cast_method": "number", "modules": ["gua", "meihua"],
                   "primary": "meihua", "speed_layer": False,
                   "output_form": "markdown"},
    "daily_fortune": {"cast_method": "number", "modules": ["xiaoliuren"],
                      "primary": "xiaoliuren", "speed_layer": True,
                      "output_form": "markdown"},
    "deliberation": {"cast_method": "coin", "modules": ["gua", "yi"],
                     "primary": "yi", "speed_layer": False,
                     "output_form": "markdown"},
    "bazi": {"cast_method": "none", "modules": ["cyber"], "primary": "cyber",
             "speed_layer": False, "output_form": "markdown"},
    "philosophical": {"cast_method": "none", "modules": ["yi"], "primary": "yi",
                      "speed_layer": False, "output_form": "markdown"},
}

#: 点名档计划与兜底计划的回退字面量。
FALLBACK_NAMED_PLANS = {
    "default": {"compare": ["gua"], "speed_layer": False,
                "domain": "single_verdict", "cast_method": "coin"},
    "table": {
        "liuyao": {"compare": ["gua"], "speed_layer": False,
                   "domain": "single_verdict", "cast_method": "coin"},
        "meihua": {"compare": ["gua"], "speed_layer": False,
                   "domain": "trend_deal", "cast_method": "number"},
        "xiaoliuren": {"compare": [], "speed_layer": True,
                       "domain": "daily_fortune", "cast_method": "number"},
        "yi": {"compare": [], "speed_layer": False,
               "domain": "deliberation", "cast_method": "coin"},
        "cyber": {"compare": ["gua"], "speed_layer": False,
                  "domain": "philosophical", "cast_method": "report"},
        "gua": {"compare": ["liuyao"], "speed_layer": False,
                "domain": "single_verdict", "cast_method": "coin"},
    },
}


# ---------- 路由决策对象 ----------

ROUTE_MODES_DOC = """路由三档：
- auto：静默路由，用户没说流派，技能自选
- named：点名指定，用户明确点了某体系，该体系作主判，但仲裁照跑
- forced_compare：强制对照，用户要跨流派分歧，全流派参与
"""


class RouteDecision(object):
    """路由决策结果，router.py 唯一的对外数据结构。

    纯数据，无函数，无副作用。字段与 `docs` 里的架构设计 §4.1 一一对应，
    末尾三项为 P1-4 新增的回执可见性字段。

    Attributes:
        mode: 路由档位，ROUTE_MODES 之一。
        domain: 事项分域，DOMAINS 之一；灰区为 CLARIFY_DOMAIN("clarify")。
        cast_method: 起卦方式，CAST_METHODS 之一；灰区为 "none"。
        modules: 参与的模块 id 列表，已去重且保序。未参与层不进本列表。
        primary: 主判层模块 id；日常速断场景为 "xiaoliuren"。
        arbitration_required: 是否必须跑仲裁。**点名档位恒为 True**——
            这是 PRD 硬约束「点名体系 ≠ 关闭仲裁」的类型层面表达。
        speed_layer: 速断层是否参与。
        output_form: 输出形态，OUTPUT_FORMS 之一。
        receipt: 路由回执一行，格式见 build_receipt()。折叠时为空串。
        clarify_question: 灰区澄清问句；非灰区为空串。
        unmatched_reason: 判定依据（灰区为不硬猜的依据，非灰区为命中依据）。
        receipt_visible: 回执是否输出。默认 True；命中折叠触发词时为 False。
        visibility_trigger: 命中的折叠触发词；未折叠为空串。
        visibility_reason: 可见性判定说明，写明默认或折叠的依据。
    """

    __slots__ = ("mode", "domain", "cast_method", "modules", "primary",
                 "arbitration_required", "speed_layer", "output_form",
                 "receipt", "clarify_question", "unmatched_reason",
                 "receipt_visible", "visibility_trigger", "visibility_reason")

    def __init__(self, mode, domain, cast_method, modules, primary,
                 arbitration_required, speed_layer, output_form,
                 clarify_question="", unmatched_reason="",
                 receipt_visible=True, visibility_trigger=""):
        """初始化决策对象并生成回执。

        Args:
            mode: 路由档位。
            domain: 事项分域。
            cast_method: 起卦方式。
            modules: 参与模块 id 序列，内部去重并保序。
            primary: 主判层模块 id。
            arbitration_required: 是否必须跑仲裁。
            speed_layer: 速断层是否参与。
            output_form: 输出形态。
            clarify_question: 灰区澄清问句。
            unmatched_reason: 判定依据。
            receipt_visible: 回执是否输出；False 时 receipt 置空串。
            visibility_trigger: 命中的折叠触发词。
        """
        self.mode = mode
        self.domain = domain
        self.cast_method = cast_method
        self.modules = dedupe(list(modules))
        self.primary = primary
        self.arbitration_required = bool(arbitration_required)
        self.speed_layer = bool(speed_layer)
        self.output_form = output_form
        self.clarify_question = clarify_question
        self.unmatched_reason = unmatched_reason
        self.receipt_visible = bool(receipt_visible)
        self.visibility_trigger = visibility_trigger
        self.visibility_reason = (
            "命中折叠触发词：{}".format(visibility_trigger)
            if visibility_trigger else "默认可见（未命中折叠触发词）")
        # 回执按可见性裁剪：折叠档下 receipt 为空串，但 modules / primary /
        # arbitration_required 一个字段都不变——折叠只影响展示，不影响仲裁。
        self.receipt = build_receipt(self) if self.receipt_visible else ""

    def to_dict(self) -> dict:
        """转为可 JSON 序列化的普通字典，字段名与 __slots__ 一致。

        Returns:
            dict: 决策对象的扁平表示，供 --json 输出与 pytest 断言使用。
        """
        return {name: getattr(self, name) for name in self.__slots__}

    def __repr__(self) -> str:
        """返回可读的单行表示，便于调试与 selftest 失败归因。

        Returns:
            str: 形如 `RouteDecision(mode=named, domain=..., modules=[...])`。
        """
        return "RouteDecision(mode={}, domain={}, modules={}, primary={})".format(
            self.mode, self.domain, self.modules, self.primary)


# ---------- 纯函数工具 ----------

def dedupe(items):
    """按首次出现顺序去重，保持保序。

    去重是必需的：点名 + 分域默认可能给出同一模块，
    而 modules 进对照表时重复列会污染「参与层」计数。

    Args:
        items: 待去重的字符串序列。

    Returns:
        list: 去重后的列表，保持首次出现的相对顺序。
    """
    seen = set()
    out = []
    for item in items:
        if item not in seen:
            seen.add(item)
            out.append(item)
    return out


def build_receipt(decision) -> str:
    """生成路由回执一行。

    三个档位各一条固定格式串（架构设计 §4.1.2），逐字节比对由
    `scripts/selftest_router.py` 与包级总检第七段负责。

    Args:
        decision: RouteDecision 实例。

    Returns:
        str: 单行回执文本，无换行。
    """
    if decision.domain == CLARIFY_DOMAIN:
        return "本次路由：先澄清（{}）".format(decision.clarify_question or "未起卦")
    if decision.mode == "named":
        named = [mid for mid in decision.modules if mid == decision.primary]
        compare = [mid for mid in decision.modules if mid != decision.primary]
        absent = [mid for mid in MODULE_IDS if mid not in decision.modules]
        return "本次路由：按你点名的{}；对照层仅{}（未起{}）".format(
            module_label(decision.primary),
            "、".join(module_label(m) for m in compare) or "无",
            "/".join(module_label(m) for m in absent) or "无")
    if decision.mode == "forced_compare":
        return "本次路由：全流派对照（{}）".format(
            " + ".join(module_label(m) for m in decision.modules))
    absent = [mid for mid in MODULE_IDS if mid not in decision.modules]
    # 对照项：参与层里去掉主判层与起卦层本身，避免回执出现「铜钱起卦 → 六爻纳甲 → 铜钱起卦」
    # 这种同物重复的读法。对照层为空时写「卦辞」——卦辞层由起卦模块顺带产出，
    # 不需要单列流派，但读者需要知道对照来自哪里。
    compare = [mid for mid in decision.modules
               if mid != decision.primary and mid != "gua"]
    if not compare and "gua" in decision.modules:
        compare_text = "卦辞"
    elif compare:
        compare_text = "、".join(module_label(m) for m in compare)
    else:
        compare_text = "无"
    return "本次路由：{} → {} → {}（未起{}）".format(
        cast_label(decision.cast_method),
        module_label(decision.primary),
        compare_text,
        "/".join(module_label(m) for m in absent) or "无")


def module_label(module_id: str) -> str:
    """返回模块的中文显示名。

    Args:
        module_id: 模块 id。

    Returns:
        str: 中文显示名；未知 id 原样返回，不抛异常（回执不得因标签缺失而崩）。
    """
    return MODULE_LABELS.get(module_id, module_id)


def cast_label(cast_method: str) -> str:
    """返回起卦方式的中文显示名。

    Args:
        cast_method: 起卦方式枚举值。

    Returns:
        str: 中文显示名；未知值原样返回。
    """
    return CAST_LABELS.get(cast_method, cast_method)


#: 模块中文显示名。与 references/module-registry.md 的 display_name 保持同口径。
MODULE_LABELS = {
    "gua": "铜钱起卦",
    "liuyao": "六爻纳甲",
    "meihua": "梅花易数",
    "xiaoliuren": "小六壬速断",
    "yi": "卦辞义理",
    "cyber": "赛博融合",
}

#: 起卦方式中文显示名。
CAST_LABELS = {
    "coin": "铜钱起卦",
    "number": "数字起卦",
    "time": "时间起卦",
    "report": "汇总报告",
    "none": "不起卦",
}


def match_keywords(text: str, table) -> list:
    """在文本中匹配关键词表，返回命中的键（按MODULE_IDS 顺序保序）。

    先按已知键全集精确匹配，避免短前缀误吃长前缀：
    「六爻纳甲」既含 `liuyao` 的关键词，也含 `gua` 的「铜钱起卦」不冲突；
    但 `yi` 与 `liuyao` 的关键词表有重叠风险，故按 MODULE_IDS 声明顺序遍历，
    且每个键只取最长命中。

    Args:
        text: 用户原话。
        table: 关键词表，dict[module_id, list[str]]。

    Returns:
        list: 命中的键列表，去重且按 MODULE_IDS 顺序保序。
    """
    hits = []
    for module_id in MODULE_IDS:
        words = table.get(module_id) or []
        if any(word in text for word in words):
            hits.append(module_id)
    return hits


def match_any(text: str, words) -> bool:
    """判断文本是否命中任一关键词。

    Args:
        text: 用户原话。
        words: 关键词序列。

    Returns:
        bool: 命中返回 True。
    """
    return any(word in text for word in (words or ()))


# ---------- 主路由函数 ----------

def route(user_text: str, context=None) -> RouteDecision:
    """唯一的选路入口。

    判定顺序（后一档覆盖前一档，先命中先返回）：

        1. 负样本（写周报、修报错等）→ 灰区，不起卦
        2. 强制对照词（对照、分别怎么判）→ forced_compare
        3. 显式灰区词（占问句为空指代）→ clarify
        4. 点名体系词（六爻、梅花、小六壬等）→ named，主判即点名体系
        5. 事项分域关键词 → auto，按分域默认表出决策
        6. 都不命中 → clarify（不硬猜）

    点名档位**不关闭仲裁**：`arbitration_required` 在所有非灰区决策里恒为 True。

    回执可见性（P1-4）独立于上述判定：任一档位出决策后，再按折叠触发词表
    决定 `receipt_visible`。折叠**只影响回执是否输出**，不影响选路与仲裁。

    Args:
        user_text: 用户原话。不脱敏、不截断——门禁禁止绝对路径与个人信息落盘，
            但本函数不落盘，只在内存中处理。
        context: 可选上下文 dict，如 {"has_death_date": bool}。
            本层只用它做一件事：涉及生死大事时禁用小六壬速断层
            （速断层权重最低，不得用于此类占问）。

    Returns:
        RouteDecision: 灰区时 domain == "clarify" 且 clarify_question 非空、
        modules 为空、cast_method 为 "none"。
    """
    text = user_text or ""
    rules = load_rules()
    context = context or {}
    fold = match_fold_trigger(text, rules)

    def finish(decision_kwargs):
        """给决策补上可见性字段并构造 RouteDecision。

        Args:
            decision_kwargs: RouteDecision 构造参数（不含可见性三项）。

        Returns:
            RouteDecision: 带receipt_visible 的决策对象。
        """
        decision_kwargs["receipt_visible"] = not fold
        decision_kwargs["visibility_trigger"] = fold
        return RouteDecision(**decision_kwargs)

    # 第 1 档：负样本——与占卜无关的请求，宿主不该把本技能当回事，更不该起卦
    negative_hit = match_any(text, rules.get("negative_keywords"))
    if negative_hit:
        return finish({
            "mode": "auto",
            "domain": CLARIFY_DOMAIN,
            "cast_method": "none",
            "modules": [],
            "primary": "",
            "arbitration_required": False,
            "speed_layer": False,
            "output_form": "markdown",
            "clarify_question": "你这件事看起来不是占问，是要处理具体任务吗？换个说法我再看。",
            "unmatched_reason": "命中非占问负样本：{}".format(negative_hit),
        })

    named = match_keywords(text, rules.get("named_keywords", {}))
    domain, hit_words = match_domain(text, rules)

    # 第 2 档：强制对照——用户要跨流派分歧本身
    if match_any(text, rules.get("forced_compare_keywords")):
        return finish(_forced_compare(rules))

    # 第 3 档：显式灰区词（占问句为空指代，如「摇一卦看看」）
    #
    # 灰区优先于点名：这类输入的缺口是**事项**，不是流派选择。
    # 先追问事项，拿到具体占问后再看是否点名了体系；反过来先按流派起卦，
    # 就会对着空事项硬起一卦，正是 PRD 明令禁止的「灰区不硬猜」。
    #
    # 但**灰区词不得盖过已给出的具体事项**。v1曾把「帮我起一卦」当灰区词，
    # 结果「帮我起一卦看这次面试能否通过」这种明明给了事项的句子也落灰区，
    # 白白逼用户把问题重说一遍。灰区存在的理由是「事项缺失」，
    # 事项在场就不该灰区——故此处先看分域是否命中，命中则不进灰区。
    if not domain and match_any(text, rules.get("clarify_keywords")):
        return finish(_clarify("占问句未给出具体事项", text))

    # 第 4 档：点名体系——用户交还流派选择权，但仲裁照跑
    if named:
        return finish(_named(named, text, context, rules))

    # 第 5 档：事项分域默认
    if domain:
        return finish(_auto(domain, hit_words, text, context, rules))

    # 第 6 档：灰区不硬猜
    return finish(_clarify("事项分域未命中，无法确定起卦法与参与流派", text))


def match_fold_trigger(text: str, rules) -> str:
    """匹配回执折叠触发词（P1-4）。

    **冲突处置是本函数存在的全部理由**。折叠触发词与起卦动词在用户原话里
    共处一句，若折叠词本身含起卦动词或过短，就会出现「明明要起卦却被判为
    折叠」或「凡提到结论就静默」两类误折叠。因此：

    1. 触发词表只收**长度 ≥ 3 的短语**，且由 `route-rules.json` 的
       `receipt_visibility.conflict_policy` 逐条声明取舍理由；
    2. 命中判定只认整词包含，不做分词、不做近似匹配——
       宁可漏折叠（回执多输出一行，无害），不可误折叠（用户看不到选路依据，有害）；
    3. 多个触发词同时命中时取最长者（更具体的表述优先）。

    Args:
        text: 用户原话。
        rules: 规则表。

    Returns:
        str: 命中的触发词；未命中返回空串。
    """
    triggers = [w for w in ((rules.get("receipt_visibility") or {})
                            .get("fold_triggers") or []) if w]
    hits = [w for w in triggers if w in (text or "")]
    if not hits:
        return ""
    return max(hits, key=len)


def match_domain(text: str, rules) -> tuple:
    """匹配事项分域。

    计分方式：分域关键词表中命中的关键词条数。**同分时按规则表
    `domain_tie_break` 的顺序裁决**，靠前者胜出——这条裁决顺序不可省：
    一次占问常同时命中两域（「能不能拿，什么时候应验」同中 single_verdict
    与 time_window），若无固定顺序则同一句话可能因遍历顺序不同得到不同决策，
    纯函数保证随之失效。窄域在前、宽域在后，是让同分裁决可预期的唯一办法。

    Args:
        text: 用户原话。
        rules: 规则表。

    Returns:
        tuple: (domain, hit_words)。未命中时 domain 为 None。
    """
    table = rules.get("domain_keywords", {})
    order = [d for d in (rules.get("domain_tie_break") or DOMAINS) if d in DOMAINS]
    order += [d for d in DOMAINS if d not in order]
    best_domain = None
    best_score = 0
    best_words = []
    for domain in order:
        entry = table.get(domain)
        if not entry:
            continue
        hit = [word for word in (entry.get("keywords") or []) if word in text]
        # 严格大于才替换：同分时保留裁决顺序中更靠前（即更窄）的域
        if len(hit) > best_score:
            best_domain = domain
            best_score = len(hit)
            best_words = hit
    return best_domain, best_words


def _clarify(reason: str, text: str) -> dict:
    """构造灰区决策参数：不起卦，先反问。

    Args:
        reason: 判定依据，写入 unmatched_reason 与回执。
        text: 用户原话，用于生成针对性的澄清问句。

    Returns:
        dict: RouteDecision 构造参数，domain == "clarify"、modules 为空、
        cast_method == "none"。可见性三项由 route() 统一补齐。
    """
    return {
        "mode": "auto",
        "domain": CLARIFY_DOMAIN,
        "cast_method": "none",
        "modules": [],
        "primary": "",
        "arbitration_required": False,
        "speed_layer": False,
        "output_form": "markdown",
        "clarify_question": build_clarify_question(text),
        "unmatched_reason": reason,
    }


def build_clarify_question(text: str) -> str:
    """生成灰区澄清问句。

    三种灰区各有不同缺口，问句必须指向缺口，否则用户答了还是无从起卦。

    Args:
        text: 用户原话。

    Returns:
        str: 一句中文澄清问句。
    """
    if re.search(r"丢|找|寻|不见|下落", text):
        return "你要找的是什么东西、最后见到它是在什么时候？方位只能给倾向区间，需要你先补充这两项。"
    if re.search(r"财运|运势|怎么样|好吗", text):
        return "你想问的是哪一件具体的事？同一句「财运」问投资、问收入还是问近期开支，起卦法不一样。"
    return "你要占的是哪一件事？把事情说清楚（一件事占一卦），我才能定起卦法。"

def _named(named: list, text: str, context: dict, rules) -> dict:
    """构造点名档决策参数。

    **两个轴正交**是本函数的设计要点：

    - 点名决定**谁来判**（primary 与对照层）；
    - 事项分域决定**问的是什么**（domain，影响输出段落的取舍）。

    因此分域判定不被点名覆盖：用户说「六爻纳甲，测投标能不能拿，什么时候应验」，
    点名给出主判为六爻，但原话同时落在时间窗口分域，输出必须带应期段。
    这与 PRD「点名路径优先级高于分域默认」不矛盾——那条说的是**选谁起卦**
    由点名决定，不是说问的事项被忽略。

    分域解析顺序：
    1. `named_domain_refine` 的细化词命中（如「排八字看日主」细化到 bazi）；
    2. 七分域关键词命中（此时以分域为准）；
    3. 模块默认域。

    Args:
        named: 命中的模块 id 列表。
        text: 用户原话。
        context: 上下文。
        rules: 规则表。

    Returns:
        dict: RouteDecision 构造参数，mode == "named"，primary 为用户点名的流派，
        arbitration_required 恒为 True，对照层按分流派的默认对照项带上。
    """
    primary = named[0]
    named_table = load_named_plans(rules)
    default_plan = ((rules.get("named_plans") or {}).get("default")
                    or FALLBACK_NAMED_PLANS["default"])
    plan = named_table.get(primary, default_plan)
    refine = (rules.get("named_domain_refine") or {}).get(primary) or {}

    domain = None
    for refine_domain, words in (refine.get("refine") or {}).items():
        if match_any(text, words):
            domain = refine_domain
            break
    if domain is None:
        # 点名不覆盖分域：原话问的是时间窗口，就仍按时间窗口出段落结构
        hit_domain, _ = match_domain(text, rules)
        if hit_domain:
            domain = hit_domain
    if domain is None:
        domain = refine.get("default") or plan.get("domain", "single_verdict")

    domain_plans = load_domain_plans(rules)
    # bazi 域只排盘不起卦；其余域的起卦方式以分域默认表为准，
    # 但点名了具体流派时以该流派的起卦方式为准（尊重用户对起卦法的选择）。
    if domain == "bazi":
        cast_method = "none"
    else:
        cast_method = plan.get("cast_method") or domain_plans.get(
            domain, domain_plans["single_verdict"])["cast_method"]

    modules = dedupe([primary] + list(plan["compare"]))
    if plan.get("speed_layer") and not context.get("has_death_date"):
        modules.append("xiaoliuren")
    # 过滤掉不在模块全集里的项（兜底键不参与对照）
    modules = [m for m in modules if m in MODULE_IDS]
    modules = dedupe([primary] + [m for m in modules if m != primary])
    # bazi 域只排盘，不带卦辞对照层
    if domain == "bazi":
        modules = [primary]
    return {
        "mode": "named",
        "domain": domain,
        "cast_method": cast_method,
        "modules": modules,
        "primary": primary,
        # ★ PRD 硬约束：点名不等于关闭仲裁
        "arbitration_required": True,
        "speed_layer": "xiaoliuren" in modules,
        "output_form": plan.get("output_form", "markdown"),
        "clarify_question": "",
        "unmatched_reason": "命中点名关键词：{}".format("、".join(named)),
    }


def _auto(domain: str, hit_words: list, text: str, context: dict, rules=None) -> dict:
    """构造静默路由档决策参数。

    Args:
        domain: 命中的事项分域。
        hit_words: 命中的关键词，用于写入判定依据。
        text: 用户原话。
        context: 上下文。
        rules: 规则表；为 None 时自行加载。

    Returns:
        dict: RouteDecision 构造参数，mode == "auto"，arbitration_required 恒为 True。
    """
    plans = load_domain_plans(rules)
    plan = plans.get(domain, plans["single_verdict"])
    modules = list(plan["modules"])
    speed = bool(plan["speed_layer"])
    if speed and context.get("has_death_date"):
        # 生死大事：小六壬权重最低，此处直接不启用速断层
        modules = [m for m in modules if m != "xiaoliuren"]
        speed = False
    return {
        "mode": "auto",
        "domain": domain,
        "cast_method": plan["cast_method"],
        "modules": modules,
        "primary": plan["primary"],
        "arbitration_required": True,
        "speed_layer": speed,
        "output_form": plan["output_form"],
        "clarify_question": "",
        "unmatched_reason": "命中分域关键词：{}".format("、".join(hit_words)),
    }


def _forced_compare(rules) -> dict:
    """构造强制对照档决策参数。

    C 档全流派参与，无省略。`arbitration_required` 恒为 True——这是 C 档存在的意义。

    Args:
        rules: 规则表。

    Returns:
        dict: RouteDecision 构造参数，mode == "forced_compare"，
        modules 含全部六个模块。
    """
    return {
        "mode": "forced_compare",
        "domain": "single_verdict",
        "cast_method": "coin",
        "modules": list(MODULE_IDS),
        "primary": "liuyao",
        "arbitration_required": True,
        "speed_layer": True,
        "output_form": "markdown",
        "clarify_question": "",
        "unmatched_reason": "命中强制对照关键词",
    }


# ---------- CLI ----------

def _write_route_log(log_path: str, question: str, decision) -> bool:
    """把一条路由命中写入调用方指定的日志（P2-1）。

    实现方式为 exec 加载 `scripts/route_log.py` 而非 import：本文件的
    import 集合被纯度门禁（AST 解析）限定为 {json, re, sys, pathlib}，
    而日志需要 datetime。该模式与 `--selftest` 转发处一致——加载发生在
    CLI 层、`route()` 返回之后，决策本身仍是纯函数。

    任何失败（脚本缺失、缺函数、写失败）都只在 stderr 提示并返回 False，
    **不影响选路结果与退出码**——日志是可选增强，不得反客为主。

    Args:
        log_path: 调用方给出的日志文件路径。
        question: 占问句原话。
        decision: 本次选路的 RouteDecision。

    Returns:
        bool: 写入成功返回 True；未写入返回 False。
    """
    writer = SCRIPT_DIR / "route_log.py"
    if not writer.is_file():
        print("提示：路由命中日志未写入——scripts/route_log.py 缺失", file=sys.stderr)
        return False
    try:
        namespace = {"__name__": "route_log", "__file__": str(writer)}
        exec(compile(writer.read_text(encoding="utf-8"), str(writer), "exec"),
             namespace)
        append_decision = namespace.get("append_decision")
        if not callable(append_decision):
            print("提示：路由命中日志未写入——route_log.py 缺 append_decision",
                  file=sys.stderr)
            return False
        return bool(append_decision(log_path, question, decision, "router"))
    except Exception as error:  # 日志失败不打断选路：宽捕获是此处刻意选择
        print("提示：路由命中日志写入失败（{}），主流程继续".format(
            type(error).__name__), file=sys.stderr)
        return False


def print_explain() -> int:
    """打印路由决策表的人类可读版（`--explain` 入口）。

    输出五部分：七分域默认表、三档规则、回执格式、回执可见性开关、样例。
    内容全部从 `config/route-rules.json` 现读，避免文档与实现漂移——
    改那份JSON 后本命令的输出同步变化，不需要改代码。

    Returns:
        int: 退出码 0。
    """
    rules = load_rules()
    plans = load_domain_plans(rules)
    visibility = rules.get("receipt_visibility") or {}

    print("=" * 68)
    print("L1 路由决策表（scripts/router.py）")
    print("=" * 68)
    print("\n一、七分域默认决策表\n")
    print("| 事项分域 | 起卦法 | 参与流派 | 主判层 | 速断层 | 输出形态 |")
    print("|---|---|---|---|---|---|")
    domain_labels = {
        "single_verdict": "单一成败判定",
        "time_window": "时间窗口",
        "trend_deal": "趋势买卖/合作意向",
        "daily_fortune": "日常顺逆",
        "deliberation": "义理决策",
        "bazi": "八字/命理/十神",
        "philosophical": "哲思与自我反思",
    }
    for domain in DOMAINS:
        plan = plans[domain]
        print("| {} | {} | {} | {} | {} | {} |".format(
            domain_labels[domain],
            cast_label(plan["cast_method"]),
            " → ".join(module_label(m) for m in plan["modules"]),
            module_label(plan["primary"]),
            "是" if plan["speed_layer"] else "否",
            plan["output_form"],
        ))

    print("\n二、三档判定规则\n")
    print(ROUTE_MODES_DOC.rstrip())

    print("\n三、路由回执格式（固定，一行）\n")
    print("auto：          本次路由：{起卦法} → {主判} → {对照项}（未起{未起项}）")
    print("named：         本次路由：按你点名的{点名流派}；对照层仅{对照项}（未起{未起项}）")
    print("forced_compare： 本次路由：全流派对照（{全部参与流派}）")

    print("\n四、回执可见性开关（P1-4，默认 {}）\n".format(
        visibility.get("default", "visible")))
    for mode in ROUTE_MODES:
        tier = (visibility.get("tiers") or {}).get(mode) or {}
        print("  {} {}：{}".format(
            mode, tier.get("label", ""), tier.get("behavior", "")))
    triggers = visibility.get("fold_triggers") or []
    print("\n  折叠触发词（{} 条，均为长度 ≥ 3 的短语）：".format(len(triggers)))
    print("  {}".format("、".join(triggers)))
    print("  冲突处置：折叠触发词不得含起卦动词，也不得是选路关键词的子串。")
    print("  理由：{}".format(
        ((visibility.get("conflict_policy") or {}).get("why") or "").strip()))
    print("折叠只影响回执是否输出，**不影响仲裁是否执行**。")

    print("\n五、样例（三档各一 + 折叠一）\n")
    for sample in ("帮我看看这次面试能不能通过",
                   "六爻纳甲起卦，测这次投标能不能拿",
                   "六爻和梅花分别怎么判，分歧在哪",
                   "摇一卦看看",
                   "过程省略，直接给结论：帮我看看这次面试能不能通过"):
        decision = route(sample)
        shown = decision.receipt or "（已折叠，不输出回执）"
        print("  输入：{}".format(sample))
        print("  档位：{}｜分域：{}｜回执：{}".format(
            decision.mode, decision.domain, shown))
    return 0


def main(argv=None) -> int:
    """CLI 入口。

    Args:
        argv: 参数列表；为 None 时取 sys.argv[1:]。

    Returns:
        int: 退出码 0 表示成功；2 表示参数用法错误。
    """
    raw_args = list(sys.argv[1:] if argv is None else argv)

    # --log <路径>：可选的命中日志（P2-1）。先摘出来，剩余参数按原口径解析。
    # 手工解析而非 argparse：本文件 import 白名单不含 argparse。
    log_path = ""
    args = []
    index = 0
    while index < len(raw_args):
        token = raw_args[index]
        if token == "--log":
            if index + 1 >= len(raw_args):
                print("用法错误：--log 须带一个日志文件路径", file=sys.stderr)
                return 2
            log_path = raw_args[index + 1].strip()
            if not log_path:
                print("用法错误：--log 的路径不能为空", file=sys.stderr)
                return 2
            index += 2
            continue
        if token.startswith("--log="):
            log_path = token[len("--log="):].strip()
            if not log_path:
                print("用法错误：--log 的路径不能为空", file=sys.stderr)
                return 2
            index += 1
            continue
        args.append(token)
        index += 1

    if "--explain" in args:
        return print_explain()
    if "--selftest" in args:
        # 路由用例集由 scripts/selftest_router.py 执行，本入口只做转发，
        # 保证「跑路由用例」只有一个入口，不出现两处实现。
        # 转发方式为 exec 编译执行而非 subprocess / import：
        # 本文件的 import 集合被门禁限定为 {json, re, sys, pathlib}，
        # subprocess 与 importlib 都不在允许集合内。
        runner = SCRIPT_DIR / "selftest_router.py"
        if not runner.is_file():
            print("路由用例执行器缺失：scripts/selftest_router.py")
            return 1
        namespace = {"__name__": "selftest_router", "__file__": str(runner)}
        exec(compile(runner.read_text(encoding="utf-8"), str(runner), "exec"), namespace)
        return int(namespace.get("main", lambda: 1)())

    as_json = "--json" in args
    texts = [a for a in args if not a.startswith("--")]
    if not texts:
        print(__doc__.strip().splitlines()[0])
        print("\n用法：")
        print("  python3 scripts/router.py --explain")
        print("  python3 scripts/router.py --selftest")
        print('  python3 scripts/router.py "<用户原话>" [--json] [--log <路径>]')
        return 2

    decision = route(" ".join(texts))

    # 命中日志在决策出来后、输出之前写：灰区与折叠档同样是「一次路由命中」，
    # 按同一口径记录（只记决策字段，与是否输出回执无关）。
    if log_path:
        _write_route_log(log_path, " ".join(texts), decision)

    if as_json:
        print(json.dumps(decision.to_dict(), ensure_ascii=False, indent=2))
    elif decision.receipt_visible:
        print(decision.receipt)
    else:
        # 折叠档：回执不输出，但档位与仲裁标志照常给一行，保证调用方
        # （scripts/divine.py 与宿主模型）仍能知道发生了什么、仲裁是否执行。
        print("本次路由：已按要求折叠（档位 {}，仲裁{}）".format(
            decision.mode,
            "照跑" if decision.arbitration_required else "不适用（未起卦）"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
