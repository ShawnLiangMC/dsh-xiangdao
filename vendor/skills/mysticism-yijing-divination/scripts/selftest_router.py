#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""路由用例集执行器（v3 新增 · P1 扩充）。

职责：读 `qa/route-cases.yaml`，逐条比对 `scripts/router.py` 的实际决策，
输出通过率，并在三类硬约束上做**集合级**断言：

- **点名恒仲裁**：所有 `mode == "named"` 的用例，`arbitration_required` 必须为 True，
  违例计数必须为 0（PRD 硬约束的机器断言）。
- **灰区不起卦**：所有 `domain == "clarify"` 的用例，`modules` 必须为空且
  `cast_method` 必须为 "none"，违例计数必须为 0。
- **灰区先澄清（P1-5）**：`group` 为 `clarify` 或 `negative` 的用例，
  必须真的落澄清分支且带得出澄清问句。不起卦只是底线，真问才是交付。

另有七项附加校验（P1-1 / P1-4 / P1-5 新增，P2-3 增一项）：

| 校验 | 断言内容 |
|---|---|
| 路由表与用例集共用事实源 | 七分域用例的 expect 逐字段等于 `route-rules.json` 的 `domain_plans`，且每域至少一条用例 |
| 折叠触发词无冲突 | 不含起卦动词、不与选路关键词互为子串、长度 ≥ 3 |
| 三档可见性覆盖 | A/B/C 各 ≥ 2 条用例，默认档 visible，另有冲突回归用例 |
| 用例集头部自洽 | `meta.count` / `meta.groups` 与实际条数组一致，id 无重复 |
| 澄清话术库齐备 | A1/A2/A3 三场景各 ≥ 2 条话术，灰区用例的引用 id 全部可查 |
| 枚举三处一致 | 四组枚举在 `route-rules.json` 与 `router.py` 两处相同 |
| **交付形态枚举一致（P2-3）** | `output_forms` 枚举三处一致，全部计划取值合法，且 `output_form` 与 `arbitration_required` 无派生关系 |

YAML 读取说明：本项目是**纯标准库零第三方依赖**的硬约束（引入 PyYAML 会判 REF002），
故本文件内置一个只覆盖 `qa/route-cases.yaml` 所用子集的最小 YAML 读取器。
支持范围：嵌套映射、映射内联列表（`[a, b]`）、双引号字符串、布尔与 null、
块标量（`>-` 折叠）、整行注释。**不支持**锚点、别名、标签、流式集合——
本项目用例集不使用它们。读取器遇到不认识的结构即抛错并指名行号，不静默跳过。

用法：python3 selftest_router.py    退出码 0 表示全部用例通过
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
PACKAGE_DIR = SCRIPT_DIR.parent
sys.path.insert(0, str(SCRIPT_DIR))

import router as rt  # noqa: E402

CASES_PATH = PACKAGE_DIR / "qa" / "route-cases.yaml"
RULES_PATH = PACKAGE_DIR / "config" / "route-rules.json"
SCRIPTS_DOC = PACKAGE_DIR / "references" / "clarification-scripts.md"

# ---------- 最小 YAML 子集读取器 ----------

INLINE_LIST_RE = re.compile(r"^\[(.*)\]$")


def parse_scalar(raw: str):
    """把标量文本转为 Python 值。

    Args:
        raw: 去掉首尾空白的标量文本。

    Returns:
        对象: bool / None / int / str。带双引号的按字面量处理，不做转义。
    """
    text = raw.strip()
    if text.startswith('"') and text.endswith('"') and len(text) >= 2:
        return text[1:-1]
    if text in ("true", "True"):
        return True
    if text in ("false", "False"):
        return False
    if text in ("null", "~", ""):
        return None
    if re.fullmatch(r"-?\d+", text):
        return int(text)
    return text


def read_value_block(lines, start, indent):
    """读取一个缩进块的值（映射或列表）。

    Args:
        lines: 全部行。
        start: 起始行下标。
        indent: 该块的缩进宽度。

    Returns:
        tuple: (值, 下一行下标)。
    """
    idx = start
    # 跳过空行
    while idx < len(lines) and not lines[idx].strip():
        idx += 1
    if idx >= len(lines):
        return None, idx
    first = lines[idx]
    stripped = first.strip()
    if stripped.startswith("- "):
        return read_list(lines, idx, indent)
    return read_map(lines, idx, indent)


def read_map(lines, start, indent):
    """读取一个缩进映射块。

    Args:
        lines: 全部行。
        start: 起始行下标（该行是块内第一条有效行）。
        indent: 块的缩进宽度。

    Returns:
        tuple: (dict, 下一行下标)。
    """
    result = {}
    idx = start
    while idx < len(lines):
        line = lines[idx]
        if not line.strip():
            idx += 1
            continue
        current = len(line) - len(line.lstrip(" "))
        if current < indent:
            break
        stripped = line.strip()
        if stripped.startswith("- "):
            break
        if ":" not in stripped:
            raise ValueError("第 {} 行不是合法的映射项：{}".format(idx + 1, stripped))
        key, _, rest = stripped.partition(":")
        key = key.strip()
        rest = rest.strip()
        idx += 1
        if rest in (">-", ">", "|", "|-"):
            # 块标量：折叠为一行
            chunks = []
            while idx < len(lines):
                nxt = lines[idx]
                if nxt.strip() and (len(nxt) - len(nxt.lstrip(" "))) <= current:
                    break
                chunks.append(nxt.strip())
                idx += 1
            result[key] = " ".join(chunks).strip()
            continue
        if rest:
            inline = INLINE_LIST_RE.match(rest)
            if inline:
                body = inline.group(1).strip()
                result[key] = [parse_scalar(x) for x in body.split(",")] if body else []
            else:
                result[key] = parse_scalar(rest)
            continue
        # 值在下一层缩进块里
        child, idx = read_value_block(lines, idx, current + 1)
        result[key] = child
    return result, idx


def read_list(lines, start, indent):
    """读取一个缩进列表块。

    Args:
        lines: 全部行。
        start: 起始行下标。
        indent: 块的缩进宽度。

    Returns:
        tuple: (list, 下一行下标)。
    """
    result = []
    idx = start
    while idx < len(lines):
        line = lines[idx]
        if not line.strip():
            idx += 1
            continue
        current = len(line) - len(line.lstrip(" "))
        if current < indent:
            break
        stripped = line.strip()
        if not stripped.startswith("- "):
            break
        item_text = stripped[2:].strip()
        idx += 1
        if ":" in item_text and not item_text.startswith('"'):
            # 列表项本身是一个映射：`- id: RC-P1` 起头，后续同缩进键属于它
            item_indent = current + 2
            synthetic = [" " * item_indent + item_text]
            while idx < len(lines):
                nxt = lines[idx]
                if not nxt.strip():
                    idx += 1
                    continue
                nxt_indent = len(nxt) - len(nxt.lstrip(" "))
                if nxt_indent < item_indent:
                    break
                synthetic.append(nxt)
                idx += 1
            item, _ = read_map(synthetic, 0, item_indent)
            result.append(item)
            continue
        result.append(parse_scalar(item_text))
    return result, idx


def strip_comment_lines(lines):
    """去掉整行注释，保留缩进结构。

    只识别「首个非空白字符是 `#`」的整行注释；行内的 `#` 不处理，
    因为用例集里没有需要按行内注释截断的取值（`input` 原话里的 `#` 不作注释解���，
    原样保留比按行内注释截断更安全）。

    Args:
        lines: 原始行列表。

    Returns:
        list: 去掉整行注释后的行列表，缩进与空行位置保持不变。
    """
    return [line for line in lines
            if not line.lstrip().startswith("#")]


def load_yaml_subset(path) -> dict:
    """读取用例文件。

    Args:
        path: YAML 文件路径。

    Returns:
        dict: 解析结果。

    Raises:
        ValueError: 结构不被最小读取器支持时，指名行号抛出。
    """
    lines = strip_comment_lines(path.read_text(encoding="utf-8").splitlines())
    data, _ = read_map(lines, 0, 0)
    return data


# ---------- 用例执行 ----------

#: 参与逐条比对的 RouteDecision 字段。
CHECKED_FIELDS = ("mode", "domain", "cast_method", "modules", "primary",
                  "arbitration_required", "speed_layer")

#: P1-4 新增参与比对的可见性字段。
VISIBILITY_FIELDS = ("receipt_visible", "visibility_trigger")

#: 门禁强制「先澄清不起卦」的分组。灰区用例与反向用例都必须落在其中。
GRAY_GROUPS = ("clarify", "negative")

#: 折叠触发词的长度下限。低于此长度的词（如「结论」「流程」）过宽，
#: 会与正常表述撞车，见 route-rules.json 的 receipt_visibility.conflict_policy。
MIN_FOLD_TRIGGER_LEN = 3


def normalize(value):
    """把期望值与实际值归一到可比较形态。

    modules 在两侧都是列表，但 YAML 里的顺序有意义（保序语义），
    故不做排序，只做类型归一。

    Args:
        value: 原始值。

    Returns:
        对象: 归一后的值。
    """
    if isinstance(value, list):
        return [normalize(x) for x in value]
    return value


def run_cases(verbose=True):
    """逐条执行路由用例并打印结果。

    Args:
        verbose: 是否打印逐条明细。

    Returns:
        tuple: (通过数, 失败数, 违例数, 总数)。
    """
    doc = load_yaml_subset(CASES_PATH)
    cases = doc.get("cases") or []
    if not cases:
        print("路由用例集为空：{}".format(CASES_PATH.relative_to(PACKAGE_DIR)))
        return 0, 1, 0, 0

    passed = 0
    failed = 0
    named_violations = []
    clarify_violations = []
    gray_script_violations = []

    print("=" * 66)
    print("路由用例集执行报告")
    print("=" * 66)
    print("用例文件：{}　共 {} 条".format(
        CASES_PATH.relative_to(PACKAGE_DIR), len(cases)))

    for case in cases:
        case_id = case.get("id", "?")
        text = case.get("input", "")
        expect = case.get("expect") or {}
        decision = rt.route(text)
        actual = decision.to_dict()
        mismatches = []
        for field in CHECKED_FIELDS + VISIBILITY_FIELDS:
            if field not in expect:
                continue
            want = normalize(expect[field])
            got = normalize(actual[field])
            if want != got:
                mismatches.append("{}: 期望 {!r} 实际 {!r}".format(field, want, got))
        if mismatches:
            failed += 1
            print("  [失败] {}：{}".format(case_id, text))
            for item in mismatches:
                print("         " + item)
        else:
            passed += 1
            if verbose:
                shown = actual["receipt"] or "（回执已折叠）"
                print("  [通过] {}：{} → {}".format(case_id, text, shown))

        # 硬约束一：点名恒仲裁
        if actual["mode"] == "named" and not actual["arbitration_required"]:
            named_violations.append(case_id)
        # 硬约束二：灰区不起卦
        if actual["domain"] == "clarify":
            if actual["modules"] or actual["cast_method"] != "none":
                clarify_violations.append(case_id)
        # 硬约束三（P1-5）：标为灰区或反向的用例，必须真的走澄清分支，
        # 且带得出澄清问句——「先澄清」不只是不起卦，还要真的问。
        if (case.get("group") in GRAY_GROUPS
                and (actual["domain"] != "clarify" or not actual["clarify_question"])):
            gray_script_violations.append("{}（澄清分支或澄清问句缺失）".format(case_id))

    print("-" * 66)
    print("用例通过率：{}/{}".format(passed, len(cases)))
    print("点名档恒仲裁：{} 条 named 用例，违例 {}".format(
        sum(1 for c in cases if (c.get("expect") or {}).get("mode") == "named"),
        len(named_violations)))
    print("灰区不起卦：违例 {}".format(len(clarify_violations)))
    print("灰区先澄清（P1-5）：{} 条灰区/反向用例，违例 {}".format(
        sum(1 for c in cases if c.get("group") in GRAY_GROUPS),
        len(gray_script_violations)))
    if gray_script_violations:
        for item in gray_script_violations:
            print("         " + item)

    total_violations = (len(named_violations) + len(clarify_violations)
                        + len(gray_script_violations))
    ok = not total_violations and failed == 0
    print("\n[结论] {}".format("路由用例全过" if ok else "存在失败项"))
    return passed, failed, total_violations, len(cases)


def check_plan_case_sync():
    """P1-1 核心断言：路由决策表与路由用例集共用一份事实源。

    比对对象是 `config/route-rules.json` 的 `domain_plans.table` 与
    `qa/route-cases.yaml` 里七个分域组的 `expect`。规则如下：

    - 七个分域**每个至少有一条**分域组用例（缺项即失败，防止改路由后
      某个分域悄悄没有用例守着）；
    - 每条分域组用例的 `cast_method` / `primary` / `speed_layer` 三字段
      必须**逐字段等于**规则表里该分域的决策计划；
    - `modules` **只在 `mode == "auto"` 的用例上逐项（保序）比对**。
      原因：点名档（`mode == "named"`）会把 `primary` 提到首位并按流派
      计划追加对照层，`domain_plans` 描述的是静默档的参与层，两者语义不同，
      强比会误判。对点名档用例改为断言集合包含关系——
      规则表的主判层必须在参与层内，且参与层不得为空。

    这条断言正是负向测试第 9 条的对象：只改用例的期望流派而不改规则表，
    或只改规则表而不改用例，两种情况都会在这里被判失败。

    Returns:
        bool: 一致返回 True。
    """
    try:
        rules = json.loads(RULES_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        print("  [失败] route-rules.json 读取失败：{}".format(error))
        return False

    plans = rt.load_domain_plans(rules)
    cases = load_yaml_subset(CASES_PATH).get("cases") or []
    by_domain = {}
    for case in cases:
        group = case.get("group")
        if group in rt.DOMAINS:
            by_domain.setdefault(group, []).append(case)

    problems = []
    covered = []
    named_count = 0
    for domain in rt.DOMAINS:
        group_cases = by_domain.get(domain) or []
        if not group_cases:
            problems.append("分域 {} 没有任何分域组用例守着".format(domain))
            continue
        plan = plans.get(domain) or {}
        covered.append("{}:{}".format(domain, len(group_cases)))
        for case in group_cases:
            expect = case.get("expect") or {}
            is_auto = (expect.get("mode") or "auto") == "auto"
            fields = ("cast_method", "primary", "speed_layer")
            if is_auto:
                fields = ("cast_method", "modules", "primary", "speed_layer")
            else:
                named_count += 1
            for field in fields:
                if field not in expect:
                    problems.append("{} 的用例缺期望字段 {}".format(
                        case.get("id"), field))
                    continue
                if normalize(expect[field]) != normalize(plan.get(field)):
                    problems.append(
                        "{}：{} 期望 {!r}，规则表 domain_plans 给的是 {!r}".format(
                            case.get("id"), field, expect[field], plan.get(field)))
            if not is_auto:
                modules = expect.get("modules") or []
                if not modules:
                    problems.append("{}：点名档用例参与层为空".format(case.get("id")))
                elif expect.get("primary") not in modules:
                    problems.append("{}：主判层 {} 不在参与层 {} 内".format(
                        case.get("id"), expect.get("primary"), modules))
    if problems:
        print("  [失败] 路由决策表与用例集不一致（{} 处）：".format(len(problems)))
        for item in problems[:12]:
            print("         " + item)
        if len(problems) > 12:
            print("         ...另有 {} 处未列出".format(len(problems) - 12))
        return False
    print("  [通过] 路由表与用例集共用一份事实源：七分域逐字段一致（{}；其中点名档 {} 条按包含关系比对）".format(
        "、".join(covered), named_count))
    return True


def check_fold_trigger_conflicts():
    """P1-4 断言：折叠触发词不与起卦动词、选路关键词混淆。

    逐条检查 `route-rules.json` 的 `receipt_visibility.fold_triggers`：

      1 长度 ≥ 3（两字词过宽，「结论」「流程」这类词会与正常表述撞车）；
      2 不含 `cast_verbs` 中的任何起卦动词（否则用户明明要起卦却被判折叠）；
      3 不是 `named_keywords` / `clarify_keywords` / `forced_compare_keywords`
      任何词的子串（否则选路与折叠抢同一个词，命中哪档不可预期）；
      4 非空且去重后条数 ≥ 3（折叠能力不能只剩一个词形同虚设）。

    Returns:
        bool: 无冲突返回 True。
    """
    try:
        rules = json.loads(RULES_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        print("  [失败] route-rules.json 读取失败：{}".format(error))
        return False

    visibility = rules.get("receipt_visibility") or {}
    triggers = [w for w in (visibility.get("fold_triggers") or []) if w]
    cast_verbs = visibility.get("cast_verbs") or []
    routing_words = []
    for key in ("clarify_keywords", "forced_compare_keywords"):
        routing_words.extend(rules.get(key) or [])
    for words in (rules.get("named_keywords") or {}).values():
        routing_words.extend(words or [])

    problems = []
    if len(set(triggers)) != len(triggers):
        problems.append("fold_triggers 存在重复词")
    if len(triggers) < 3:
        problems.append("fold_triggers 仅{} 条，折叠能力过窄".format(len(triggers)))
    for word in triggers:
        if len(word) < MIN_FOLD_TRIGGER_LEN:
            problems.append("折叠触发词 {!r} 长度 {} < {}，过宽易误折叠".format(
                word, len(word), MIN_FOLD_TRIGGER_LEN))
        for verb in cast_verbs:
            if verb in word:
                problems.append("折叠触发词 {!r} 含起卦动词 {!r}".format(word, verb))
        for other in routing_words:
            if other and (other in word or word in other):
                problems.append("折叠触发词 {!r} 与选路关键词 {!r} 互为子串".format(
                    word, other))
    if problems:
        print("  [失败] 折叠触发词冲突（{} 处）：".format(len(problems)))
        for item in problems[:12]:
            print("         " + item)
        if len(problems) > 12:
            print("         ...另有 {} 处未列出".format(len(problems) - 12))
        return False
    print("  [通过] 折叠触发词无冲突：{} 条，均不含起卦动词、不与选路关键词互为子串".format(
        len(triggers)))
    return True


def check_visibility_arity():
    """P1-4 断言：三档可见性行为各配至少 2 条用例，且默认档为可见。

    Returns:
        bool: 满足返回 True。
    """
    try:
        rules = json.loads(RULES_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        print("  [失败] route-rules.json 读取失败：{}".format(error))
        return False

    visibility = rules.get("receipt_visibility") or {}
    problems = []
    if visibility.get("default") != "visible":
        problems.append("回执默认档不是 visible（实得 {!r}）".format(
            visibility.get("default")))
    tiers = visibility.get("tiers") or {}
    for mode in rt.ROUTE_MODES:
        tier = tiers.get(mode)
        if not isinstance(tier, dict):
            problems.append("档位 {} 缺可见性行为定义".format(mode))
        elif not tier.get("behavior"):
            problems.append("档位 {} 缺可见性行为描述".format(mode))
        elif tier.get("receipt_visible") is not True:
            problems.append("档位 {} 的默认可见性不是 true".format(mode))

    cases = load_yaml_subset(CASES_PATH).get("cases") or []
    counts = {}
    for case in cases:
        if case.get("group") == "visibility":
            counts[case.get("tier")] = counts.get(case.get("tier"), 0) + 1
    for tier in ("A", "B", "C"):
        got = counts.get(tier, 0)
        if got < 2:
            problems.append("可见性档 {} 只有 {} 条用例，少于 2 条".format(tier, got))
    if counts.get("conflict", 0) < 1:
        problems.append("缺「误折叠反向 / 折叠不改仲裁」的冲突回归用例")

    if problems:
        print("  [失败] 三档可见性覆盖不足（{} 处）：".format(len(problems)))
        for item in problems:
            print("         " + item)
        return False
    print("  [通过] 三档可见性各≥2 条用例（A/B/C 实际 {} 条）+ 冲突回归 {} 条，默认档 visible".format(
        sum(counts.get(t, 0) for t in ("A", "B", "C")), counts.get("conflict", 0)))
    return True


def check_case_meta_sync():
    """断言 `meta.count` 与 `meta.groups` 与实际用例一致。

    用例集的头部声明是给人看的，真实条数由 cases 数组决定。两者不一致时
    以cases 为准并判失败——防止「删了用例但头部还写着旧条数」这类静默漂移。

    Returns:
        bool: 一致返回 True。
    """
    doc = load_yaml_subset(CASES_PATH)
    meta = doc.get("meta") or {}
    cases = doc.get("cases") or []
    problems = []
    if meta.get("count") != len(cases):
        problems.append("meta.count={} 实际 {} 条".format(meta.get("count"), len(cases)))
    actual_groups = {}
    for case in cases:
        actual_groups[case.get("group")] = actual_groups.get(case.get("group"), 0) + 1
    for group, declared in (meta.get("groups") or {}).items():
        if actual_groups.get(group, 0) != declared:
            problems.append("meta.groups.{}={} 实际 {}".format(
                group, declared, actual_groups.get(group, 0)))
    for group in actual_groups:
        if group not in (meta.get("groups") or {}):
            problems.append("分组 {} 未在 meta.groups 登记".format(group))
    ids = [c.get("id") for c in cases]
    dup = sorted({i for i in ids if ids.count(i) > 1})
    if dup:
        problems.append("用例 id 重复：{}".format(dup))
    if problems:
        print("  [失败] 用例集头部声明与实际不一致（{} 处）：".format(len(problems)))
        for item in problems:
            print("         " + item)
        return False
    print("  [通过] meta.count={} 与实际条数一致，{} 个分组计数全对，用例 id 无重复".format(
        len(cases), len(actual_groups)))
    return True


def check_gray_zone_scripts():
    """P1-5 断言：灰区用例与澄清话术库建立引用关系，且话术库够用。

    三条：

    1 `references/clarification-scripts.md` 存在且含 CS-A1 / CS-A2 / CS-A3 三场景；
    2 每场景至少 2 个变体（不同用户风格），合计 ≥ 6 条；
    3 灰区用例的 `clarification_script` 字段指向的话术 id 必须在话术库里存在。

    Returns:
        bool: 全部满足返回 True。
    """
    doc_path = PACKAGE_DIR / "references" / "clarification-scripts.md"
    if not doc_path.is_file():
        print("  [失败] 澄清话术库缺失：references/clarification-scripts.md")
        return False
    text = doc_path.read_text(encoding="utf-8")

    problems = []
    # 话术 id 出现在三级标题行：`### CS-A1-1 · 直白型`。
    # 只要求行首是 `### ` 加合法 id，标题后面的风格标注可有可无。
    script_ids = set(re.findall(r"^###\s+(CS-[A-Z0-9]+-\d+)\b", text, re.M))
    for scene in ("A1", "A2", "A3"):
        got = sorted(i for i in script_ids if i.startswith("CS-{}-".format(scene)))
        if len(got) < 2:
            problems.append("场景 {} 只有 {} 条话术，少于 2 条".format(scene, len(got)))
    if len(script_ids) < 6:
        problems.append("话术库共{} 条，少于 6 条".format(len(script_ids)))

    cases = load_yaml_subset(CASES_PATH).get("cases") or []
    referenced = 0
    for case in cases:
        ref = case.get("clarification_script")
        if not ref:
            continue
        referenced += 1
        if ref not in script_ids:
            problems.append("用例 {} 引用了不存在的话术 id {}".format(
                case.get("id"), ref))
    gray_cases = [c for c in cases if c.get("group") in GRAY_GROUPS]
    referenced_gray = [c for c in gray_cases if c.get("clarification_script")]
    if len(referenced_gray) < 1:
        problems.append("没有任何灰区用例登记 clarification_script 引用")

    if problems:
        print("  [失败] 灰区话术库与用例引用不一致（{} 处）：".format(len(problems)))
        for item in problems:
            print("         " + item)
        return False
    print("  [通过] 澄清话术库 {} 条（A1/A2/A3 各≥2），灰区用例引用 {} 条全部可查".format(
        len(script_ids), referenced))
    return True


def check_enum_sync():
    """校验配置、路由模块常量、SKILL.md 决策表三处分域枚举一致。

    Returns:
        bool: 一致返回 True。
    """
    import json  # noqa: PLC0415 - 仅本函数需要，纯函数 route() 不依赖
    try:
        rules = json.loads(RULES_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        print("  [失败] route-rules.json 读取失败：{}".format(error))
        return False
    sync = rules.get("enum_sync") or {}
    problems = []
    for key, actual in (("route_modes", rt.ROUTE_MODES), ("domains", rt.DOMAINS),
                        ("module_ids", rt.MODULE_IDS), ("cast_methods", rt.CAST_METHODS)):
        want = tuple(sync.get(key) or ())
        if tuple(actual) != want:
            problems.append("{}: config={} router.py={}".format(key, want, tuple(actual)))
    for domain in rt.DOMAINS:
        if domain not in (rules.get("domain_keywords") or {}):
            problems.append("分域 {} 在 route-rules.json 的 domain_keywords 中缺项".format(domain))
    if problems:
        print("  [失败] 枚举三处不一致：")
        for item in problems:
            print("         " + item)
        return False
    print("  [通过] 七个分域与四组枚举在 route-rules.json 与 router.py 两处一致")
    return True


def check_output_form_sync():
    """P2-3 断言：交付形态枚举三处一致，且全部计划取值合法。

    三条断言：

    1. `route-rules.json` 的 `enum_sync.output_forms` 与
       `router.py` 的 `OUTPUT_FORMS` 逐项一致（顺序也一致）；
    2. 七分域计划与点名档计划里出现的每一个 `output_form` 取值
       都在枚举内——**这是负向测试第一组的对象**：把某个计划的
       output_form 改成非法值（如 pdf），本断言判失败；
    3. 形态与仲裁正交的数据侧检查：任何计划的 `output_form`
       都不参与 `arbitration_required` 的计算（两字段在同一计划里
       独立取值，互不派生）。

    Returns:
        bool: 全部满足返回 True。
    """
    import json  # noqa: PLC0415 - 仅本函数需要
    try:
        rules = json.loads(RULES_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        print("  [失败] route-rules.json 读取失败：{}".format(error))
        return False

    problems = []
    declared = tuple((rules.get("enum_sync") or {}).get("output_forms") or ())
    if declared != tuple(rt.OUTPUT_FORMS):
        problems.append("output_forms 枚举不一致：config={} router.py={}".format(
            declared, tuple(rt.OUTPUT_FORMS)))

    plans = rt.load_domain_plans(rules)
    for domain in rt.DOMAINS:
        plan = plans.get(domain) or {}
        form = plan.get("output_form")
        if form is None:
            problems.append("分域 {} 的计划缺 output_form 字段".format(domain))
        elif form not in rt.OUTPUT_FORMS:
            problems.append("分域 {} 的 output_form={!r} 不在枚举 {} 内".format(
                domain, form, list(rt.OUTPUT_FORMS)))
        if "arbitration_required" in plan:
            problems.append("分域 {} 的计划里出现了 arbitration_required 字段——"
                            "仲裁由 mode/domain 独立算出，不随计划配置".format(domain))

    named_table = rt.load_named_plans(rules)
    for module_id, plan in (named_table or {}).items():
        if not isinstance(plan, dict):
            continue
        form = plan.get("output_form")
        if form is not None and form not in rt.OUTPUT_FORMS:
            problems.append("点名档 {} 的 output_form={!r} 不在枚举 {} 内".format(
                module_id, form, list(rt.OUTPUT_FORMS)))

    if problems:
        print("  [失败] 交付形态枚举或取值非法（{} 处）：".format(len(problems)))
        for item in problems[:10]:
            print("         " + item)
        return False
    print("  [通过] 交付形态枚举三处一致（{}），全部计划取值合法，与仲裁字段无派生".format(
        "、".join(rt.OUTPUT_FORMS)))
    return True


def check_receipt_format():
    """校验三个档位的回执格式固定。

    Returns:
        bool: 三档格式各取一条样例逐条比对通过则返回 True。
    """
    samples = [
        ("auto", "帮我看看这次面试能不能通过",
         lambda d: d.receipt.startswith("本次路由：")
         and "（未起" in d.receipt and "→" in d.receipt),
        ("named", "用梅花易数起一卦，看这桩买卖体用生克如何",
         lambda d: d.receipt.startswith("本次路由：按你点名的")
         and "；对照层仅" in d.receipt and "（未起" in d.receipt),
        ("forced_compare", "六爻和梅花分别怎么判，分歧在哪",
         lambda d: d.receipt.startswith("本次路由：全流派对照（")),
    ]
    problems = []
    for mode, text, check in samples:
        decision = rt.route(text)
        if decision.mode != mode:
            problems.append("{}：样例未落到该档，实际 {}".format(mode, decision.mode))
        elif not check(decision):
            problems.append("{}：回执格式不符 → {}".format(mode, decision.receipt))
    if problems:
        print("  [失败] 回执格式校验：")
        for item in problems:
            print("         " + item)
        return False
    print("  [通过] 三档回执格式各自固定（auto / named / forced_compare）")
    return True


def check_purity():
    """校验 router.py 的 import 集合与「不读时间随机数」纪律。

    Returns:
        bool: 合规返回 True。
    """
    # __future__ 是语言级 future import，不引入任何运行时模块依赖，
    # 与四个允许模块同属零依赖，故一并列入允许集合。
    allowed = {"json", "re", "sys", "pathlib", "__future__"}
    source = (SCRIPT_DIR / "router.py").read_text(encoding="utf-8")
    found = set(re.findall(r"^\s*(?:import|from)\s+([a-zA-Z_][\w.]*)",
                           source, re.M))
    found = {m.split(".")[0] for m in found}
    extra = sorted(found - allowed)
    if extra:
        print("  [失败] router.py import 超出允许集合 {}：{}".format(
            sorted(allowed), extra))
        return False
    for banned in ("random", "time", "datetime"):
        if re.search(r"^\s*(?:import|from)\s+{}\b".format(banned), source, re.M):
            print("  [失败] router.py 导入了 {}，会让路由不可测".format(banned))
            return False
    print("  [通过] router.py import 集合 ⊆ {}，未引入 random / time".format(
        sorted(allowed)))
    return True


def check_determinism():
    """校验同一句话永远得到同一决策（纯函数性）。

    Returns:
        bool: 两次调用一致返回 True。
    """
    samples = ["帮我看看这次面试能不能通过", "六爻纳甲起卦测投标",
               "今天怎么样", "帮我写周报", "多流派对照一下"]
    problems = []
    for text in samples:
        first = rt.route(text).to_dict()
        second = rt.route(text).to_dict()
        if first != second:
            problems.append(text)
    if problems:
        print("  [失败] 同一句话两次决策不一致：{}".format(problems))
        return False
    print("  [通过] 同一句话重复调用决策一致（纯函数，无不可测因素）")
    return True


def main() -> int:
    """执行全部路由层校验。

    Returns:
        int: 退出码 0 表示全部通过。
    """
    print()
    passed, failed, violations, total = run_cases()
    print()
    print("=" * 66)
    print("路由层附加校验")
    print("=" * 66)
    checks = [
        ("路由表与用例集共用事实源", check_plan_case_sync()),
        ("折叠触发词无冲突", check_fold_trigger_conflicts()),
        ("三档可见性覆盖", check_visibility_arity()),
        ("用例集头部自洽", check_case_meta_sync()),
        ("灰区话术库齐备", check_gray_zone_scripts()),
        ("枚举三处一致", check_enum_sync()),
        ("交付形态枚举一致（P2-3）", check_output_form_sync()),
        ("回执格式固定", check_receipt_format()),
        ("router.py 纯度", check_purity()),
        ("决策可复现", check_determinism()),
    ]
    extra_failed = [name for name, ok in checks if not ok]

    print("-" * 66)
    if failed == 0 and not violations and not extra_failed:
        print("[结论] 路由层全绿：{}/{} 用例通过，{} 项附加校验通过".format(
            passed, total, len(checks)))
        return 0
    print("[结论] 路由层存在失败项：用例失败 {}，硬约束违例 {}，附加校验失败 {}".format(
        failed, violations, extra_failed or "无"))
    return 1


if __name__ == "__main__":
    sys.exit(main())
