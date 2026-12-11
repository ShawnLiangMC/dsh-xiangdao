#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""触发用例集执行器（v3 单一技能口径 · P1-3 新增）。

职责：读 `qa/trigger-cases.yaml`，校验两段判定口径的完整性与自洽性，
并用**内置负向自检**证明「篡改任一条用例的期望必被抓住」不是空话。
与 `scripts/selftest_router.py` 的分工：

- **router 侧**验的是「路由决策对不对」——逐条比对 `router.py` 的实际输出；
- **trigger 侧**验的是「触发用例这份清单本身写得对不对」——条数门槛、
  两段字段齐备、第二段与路由用例集是否一致、灰区是否先澄清。

**为什么不合并成一个文件**：两份清单的判定对象不同。合并会导致「路由用例失败」
与「触发清单写错」两种问题报在同一段里，归因困难。P0 的八段总检第四段跑
`selftest_router.py`，本文件作为**新增第九段**被第四段调用，两段结论互不覆盖。

八项断言：

| # | 断言 | 对应 PRD |
|---|---|---|
| 1 | 18 条、正向 ≥10 / 反向 ≥5 / 灰区 ≥3 的数量门槛 | P1-3 ① |
| 2 | 每条都有 `expected.activate`（第一段）与 `expected.route`（第二段），且组与 activate 自洽 | P1-3 ② |
| 3 | 文件头无 v2 口径残留（子技能命中式措辞、`execution_guide` 指向存在的文件） | P1-3 ② |
| 4 | 第二段与 `qa/route-cases.yaml` 的 `route_ref` 指向条目逐字段一致 | 单一事实源 |
| 5 | 灰区与不触发用例的 `route.modules` 恒为空、`arbitration_required` 恒 false | P1-5 |
| 6 | 第二段期望实跑 `router.py`，与实际决策逐字段一致 | 可测性 |
| 7 | 灰区用例的 `clarification_script` 指向的话术真实存在 | P1-5 |
| 8 | **内置负向自检**：七类篡改各造临时副本实跑本脚本，退出码须非 0 且指名具体用例；未篡改对照须退出 0 | 门禁自证 |

第 8 项的存在理由（v3.1 定点修复，见 docs/v3-P1-delivery.md 第五节）：
篡改 `qa/trigger-cases.yaml` 里任一用例的期望（激活与否 / 路由 domain /
流派集合 / 模式 / 主判层 / 仲裁）都必须让总检 exit≠0 并指名
具体用例。只靠「断言代码写对了」不保险——断言代码自己也会坏：
`check_route_ref_sync` 的失败消息就曾因格式串占位符（6 个）与参数
（5 个）不符而抛 IndexError，分域 / 流派 / 模式类篡改虽然退出码非 0，
却只有 traceback、不指名用例、还跳过后续检查。负向自检把这条性质变成
每次门禁都机器验证的事实，洞再开一次会自己报到总检里。

单项检查一律经 `safe_check()` 执行：崩溃折算成该检查的失败项并继续跑完
其余检查，绝不让一次异常把总检降级成无名的 traceback（宁可误报不可漏报）。

YAML 读取复用 `selftest_router.py` 内置的最小子集读取器，不重复实现第二份解析器。

用法：
  python3 selftest_trigger.py              # 全量八项断言（含内置负向自检）
  python3 selftest_trigger.py <file.yaml>  # 只校验指定文件（负向自检的内部调用形态，
                                           见到文件路径参数即跳过第 8 项，防子进程递归）
退出码 0 表示全部通过。
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
PACKAGE_DIR = SCRIPT_DIR.parent
sys.path.insert(0, str(SCRIPT_DIR))

# 包内禁 __pycache__：直接运行本脚本而未带 PYTHONDONTWRITEBYTECODE=1 时，
# 下面的 import 会在 scripts/ 下写下字节码缓存。先关掉，再 import。
sys.dont_write_bytecode = True

import router as rt  # noqa: E402
import selftest_router as sr  # noqa: E402

TRIGGER_PATH = PACKAGE_DIR / "qa" / "trigger-cases.yaml"
ROUTE_CASES_PATH = PACKAGE_DIR / "qa" / "route-cases.yaml"

#: 三组用例与期望的组名一一对应。第一段判定不看组名，看 activate 布尔值；
#: 组名只用于数量门槛与「反向组必须不触发」这类交叉断言。
GROUP_ACTIVATE = {
    "should_trigger": True,
    "should_not_trigger": False,
}

#: 数量门槛（沿用 v2 的封顶解除条件，理由随形态在 meta 里重述）。
MIN_SHOULD_TRIGGER = 10
MIN_SHOULD_NOT_TRIGGER = 5
MIN_AMBIGUOUS = 3

#: 第二段期望里必须出现的字段。少任一字段即视为「没写第二段」。
ROUTE_FIELDS = ("mode", "domain", "modules", "primary", "arbitration_required")

#: v2 口径残留的检测词。这些词只应出现在 actual_results.v2_probe 这类
#: 明确标注为历史记录的段落里；出现在头部注释或 meta 里即判失败。
V2_RESIDUE_PATTERNS = (
    re.compile(r"加载\s*(?:gua|liuyao|meihua|xiaoliuren|yi|cyber)"),
    re.compile(r"execution_guide:\s*\"?qa/README\.md"),
    re.compile(r"^version:\s*\"?2\."),
)

#: 内置负向自检的七类篡改。每项 = (名称, 原串, 篡改串, 期望被指名的用例 id)。
#: 原串必须与 `qa/trigger-cases.yaml` 的当前写法逐字节一致——对不上即判自检失败，
#: 防「改了等于没改」的空转（最初的缺陷复现就因缩进写成 4 空格而什么都没改到，
#: 得出了「总检漏过」的假结论；自检把这类空转变成显式失败）。
NEGATIVE_CHECK_VARIANTS = (
    ("正向激活期望翻转（true→false）",
     "expected:\n      activate: true", "expected:\n      activate: false", "TC-P1"),
    ("反向激活期望翻转（false→true）",
     "expected:\n      activate: false", "expected:\n      activate: true", "TC-N1"),
    ("第二段分域期望篡改",
     "domain: single_verdict", "domain: deliberation", "TC-P1"),
    ("第二段流派集合期望篡改",
     "modules: [gua, liuyao]", "modules: [gua]", "TC-P1"),
    ("第二段模式期望篡改",
     "mode: named", "mode: auto", "TC-P3"),
    ("第二段主判层期望篡改",
     "primary: liuyao", "primary: gua", "TC-P1"),
    ("第二段仲裁期望篡改",
     "arbitration_required: true", "arbitration_required: false", "TC-P1"),
)

#: 负向自检子进程环境：不落字节码 + 最小 PATH（与 selftest_all 的 RUN_ENV 同口径）。
NEGATIVE_CHILD_ENV = {
    "PYTHONDONTWRITEBYTECODE": "1",
    "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
}

#: 负向自检子进程超时（秒）。门禁不能因子进程挂起而无限等待。
NEGATIVE_CHILD_TIMEOUT = 120


def load_trigger_doc(trigger_path=None) -> dict:
    """读取触发用例文件。

    Args:
        trigger_path: 用例文件路径；缺省为包内 `qa/trigger-cases.yaml`。
            负向自检传临时副本路径，包内文件不被触碰。

    Returns:
        dict: 解析结果。

    Raises:
        ValueError: YAML 结构不被最小读取器支持时抛出。
    """
    return sr.load_yaml_subset(trigger_path or TRIGGER_PATH)


def check_counts(doc: dict):
    """断言 1：条数与三组数量门槛。

    Args:
        doc: 触发用例文件解析结果。

    Returns:
        list: 问题列表，空列表表示通过。
    """
    problems = []
    cases = doc.get("cases") or []
    groups = {}
    for case in cases:
        groups[case.get("group")] = groups.get(case.get("group"), 0) + 1

    want = {"should_trigger": MIN_SHOULD_TRIGGER,
            "should_not_trigger": MIN_SHOULD_NOT_TRIGGER,
            "ambiguous": MIN_AMBIGUOUS}
    for group, minimum in want.items():
        got = groups.get(group, 0)
        if got < minimum:
            problems.append("{} 组 {} 条，少于门槛 {} 条".format(group, got, minimum))

    declared = ((doc.get("meta") or {}).get("counts") or {})
    for group, minimum in want.items():
        if declared.get(group) != groups.get(group, 0):
            problems.append("meta.counts.{}={} 实际 {}".format(
                group, declared.get(group), groups.get(group, 0)))

    ids = [c.get("id") for c in cases]
    dup = sorted({i for i in ids if ids.count(i) > 1})
    if dup:
        problems.append("用例 id 重复：{}".format(dup))
    if len(ids) != 18:
        problems.append("用例总数 {} 条，本文件定位为 18 条".format(len(ids)))
    return problems


def check_two_stage_fields(doc: dict):
    """断言 2：每条都有第一段与第二段，且组与 activate 自洽。

    Args:
        doc: 触发用例文件解析结果。

    Returns:
        list: 问题列表，空列表表示通过。
    """
    problems = []
    for case in doc.get("cases") or []:
        cid = case.get("id", "?")
        expected = case.get("expected")
        if not isinstance(expected, dict):
            problems.append("{}：缺 expected 段".format(cid))
            continue
        if "activate" not in expected:
            problems.append("{}：缺第一段 expected.activate".format(cid))
        route = expected.get("route")
        if not isinstance(route, dict):
            problems.append("{}：缺第二段 expected.route".format(cid))
            continue
        absent = [f for f in ROUTE_FIELDS if f not in route]
        if absent:
            problems.append("{}：第二段缺字段 {}".format(cid, absent))
        if not expected.get("activate_reason"):
            problems.append("{}：第一段缺 activate_reason（须写明为什么命中或不命中）".format(cid))
        group = case.get("group")
        if group in GROUP_ACTIVATE:
            want = GROUP_ACTIVATE[group]
            if expected.get("activate") is not want:
                problems.append("{}：组 {} 要求 activate={}，实得 {!r}".format(
                    cid, group, want, expected.get("activate")))
        if group == "ambiguous" and expected.get("activate") is False:
            problems.append("{}：灰区用例的 activate 应为 true".format(cid))
    return problems


def check_no_v2_residue(trigger_path=None):
    """断言 3：文件头无 v2 口径残留。

    只扫头部注释区与 `meta:` 段。`actual_results.v2_probe` 段落里出现
    「加载 gua」是历史记录，属正当引用，不在此列。

    Args:
        trigger_path: 用例文件路径；缺省为包内 `qa/trigger-cases.yaml`。

    Returns:
        list: 问题列表，空列表表示通过。
    """
    problems = []
    path = trigger_path or TRIGGER_PATH
    raw = path.read_text(encoding="utf-8")
    lines = raw.splitlines()

    # 头部 = 第一个 cases: 之前的全部内容
    head_end = next((i for i, ln in enumerate(lines)
                     if ln.startswith("cases:")), len(lines))
    head = "\n".join(lines[:head_end])
    for pattern in V2_RESIDUE_PATTERNS:
        for match in pattern.finditer(head):
            problems.append("头部残留 v2 口径：{}（{}）".format(
                match.group(0), pattern.pattern))

    doc = sr.load_yaml_subset(path)
    guide = (doc.get("meta") or {}).get("execution_guide") or {}
    if not isinstance(guide, dict):
        problems.append("meta.execution_guide 不是映射（v2 是单串路径，已失效）")
    else:
        for key, value in guide.items():
            if key == "host_session":
                continue  # 说明性长文，不是路径
            if key == "routing_cases" or key == "unified_entry":
                continue  # 分别是 qa 内相对路径与命令行片段，由 check_guide_paths 校验
            problems.append("meta.execution_guide 含未知键 {}".format(key))
        rel = guide.get("routing_cases")
        if not rel or not (PACKAGE_DIR / rel).is_file():
            problems.append("meta.execution_guide.routing_cases 指向的文件不存在：{}".format(rel))

    if (doc.get("meta") or {}).get("version", "").startswith("2."):
        problems.append("meta.version 仍是 v2 版本号")
    return problems


def check_route_ref_sync(doc: dict):
    """断言 4：第二段与路由用例集逐字段一致（单一事实源）。

    每条触发用例的 `expected.route` 必须与 `qa/route-cases.yaml` 里
    `route_ref` 指向的那条的 `expect` 在 ROUTE_FIELDS 上逐字段相等。
    两处若漂移，以路由用例集为准并判失败——因为真实决策由 `router.py` 产出，
    路由用例集是它的事实记录。

    Args:
        doc: 触发用例文件解析结果。

    Returns:
        list: 问题列表，空列表表示通过。
    """
    problems = []
    route_cases = {}
    for case in sr.load_yaml_subset(ROUTE_CASES_PATH).get("cases") or []:
        route_cases[case.get("id")] = case

    for case in doc.get("cases") or []:
        cid = case.get("id", "?")
        expected = case.get("expected") or {}
        ref = expected.get("route_ref")
        route = expected.get("route") or {}
        if not ref:
            problems.append("{}：缺 route_ref（第二段须指向路由用例，不两处维护）".format(cid))
            continue
        target = route_cases.get(ref)
        if target is None:
            problems.append("{}：route_ref 指向不存在的路由用例 {}".format(cid, ref))
            continue
        want = target.get("expect") or {}
        for field in ROUTE_FIELDS:
            if field not in route or field not in want:
                continue
            if sr.normalize(route[field]) != sr.normalize(want[field]):
                problems.append("{}：第二段 {} 为 {!r}，路由用例 {} 给的是 {!r}".format(
                    cid, field, route[field], ref, want[field]))
    return problems


def check_gray_and_negative(doc: dict):
    """断言 5：灰区与不触发用例必须落空层、不仲裁。

    Args:
        doc: 触发用例文件解析结果。

    Returns:
        list: 问题列表，空列表表示通过。
    """
    problems = []
    for case in doc.get("cases") or []:
        cid = case.get("id", "?")
        if case.get("group") not in ("ambiguous", "should_not_trigger"):
            continue
        route = (case.get("expected") or {}).get("route") or {}
        if route.get("modules"):
            problems.append("{}：{} 组用例的 modules 必须为空，实得 {}".format(
                cid, case.get("group"), route.get("modules")))
        if route.get("arbitration_required"):
            problems.append("{}：{} 组用例的 arbitration_required 必须为 false".format(
                cid, case.get("group")))
        if route.get("domain") != "clarify":
            problems.append("{}：{} 组用例的 domain 必须为 clarify，实得 {!r}".format(
                cid, case.get("group"), route.get("domain")))
    return problems


def check_actual_route_behavior(doc: dict):
    """断言 6：把第二段期望真跑一遍 `router.py`，确认与实际决策一致。

    这是本文件与 `selftest_router.py` 的区别：那边比的是「路由用例集」，
    这边比的是「触发用例清单」，确保两份清单不会各自跑偏。

    Args:
        doc: 触发用例文件解析结果。

    Returns:
        list: 问题列表，空列表表示通过。
    """
    problems = []
    for case in doc.get("cases") or []:
        cid = case.get("id", "?")
        text = case.get("input") or ""
        route = (case.get("expected") or {}).get("route") or {}
        if not text or not route:
            continue
        actual = rt.route(text).to_dict()
        for field in ROUTE_FIELDS:
            if field not in route:
                continue
            if sr.normalize(route[field]) != sr.normalize(actual[field]):
                problems.append("{}：实跑 {} 的 {} 为 {!r}，清单写的是 {!r}".format(
                    cid, text, field, actual[field], route[field]))
    return problems


def check_clarification_scripts(doc: dict):
    """断言 7：灰区用例的 `clarification_script` 指向的话术真实存在。

    Args:
        doc: 触发用例文件解析结果。

    Returns:
        list: 问题列表，空列表表示通过。
    """
    problems = []
    scripts_path = PACKAGE_DIR / "references" / "clarification-scripts.md"
    if not scripts_path.is_file():
        return ["澄清话术库缺失：references/clarification-scripts.md"]
    text = scripts_path.read_text(encoding="utf-8")
    script_ids = set(re.findall(r"^###\s+(CS-[A-Z0-9]+-\d+)\b", text, re.M))
    referenced = 0
    for case in doc.get("cases") or []:
        ref = (case.get("expected") or {}).get("clarification_script")
        if not ref:
            continue
        referenced += 1
        if ref not in script_ids:
            problems.append("{}：引用了不存在的话术 id {}".format(
                case.get("id"), ref))
    if referenced < 3:
        problems.append("只有 {} 条灰区用例登记了 clarification_script，少于 3 条".format(
            referenced))
    return problems


def safe_check(func, *args):
    """执行单项检查；崩溃折算成失败项而不是中断总检。

    门禁必须 fail closed：断言代码自己出错时，表现为「该检查失败」并继续
    跑完其余检查，绝不让异常把总检变成无名的 traceback——那样退出码虽非 0，
    却不指名用例、还跳过后续检查，可读的失败被降级成不可归因的崩溃。

    Args:
        func: 检查函数，返回问题列表。
        *args: 传给检查函数的位置参数。

    Returns:
        list: 问题列表；检查崩溃时返回单项「检查自身崩溃」问题。
    """
    try:
        return func(*args)
    except Exception as error:  # noqa: BLE001 - 门禁 fail closed：异常即失败
        return ["检查自身崩溃（{}）：{}".format(type(error).__name__, error)]


def negative_self_check():
    """内置负向自检：证明「篡改期望必被抓住且指名用例」机器可验。

    对七类篡改（激活正/反翻转、分域、流派集合、模式、主判层、仲裁）各做一遍，
    再加一条未篡改对照：

    1. 从 pristine 的 `qa/trigger-cases.yaml` 造篡改副本，写入**系统临时目录**
       （`tempfile.mkdtemp`；包内绝不落文件，`__pycache__` 由子进程环境
       `PYTHONDONTWRITEBYTECODE=1` 与本脚本的 `sys.dont_write_bytecode` 双重关掉）；
    2. 以子进程实跑本脚本并传入副本路径（该形态跳过负向自检自身，防递归）；
    3. 断言三件事——篡改确实改动了字节（Pattern 未命中即自检失败，防空转）、
       子进程退出码非 0、失败输出指名了预期用例 id（只有 traceback 不算指名）；
    4. 未篡改对照必须退出码 0（防自检本身误报）。

    临时目录在 finally 中删除并验证删净。

    Returns:
        list: 问题列表，空列表表示负向自检通过。
    """
    problems = []
    try:
        original = TRIGGER_PATH.read_text(encoding="utf-8")
    except OSError as error:
        return ["读取用例文件失败，负向自检无法执行：{}".format(error)]

    tmpdir = None
    try:
        tmpdir = tempfile.mkdtemp(prefix="trigger-negcheck-")
        tmp_path = Path(tmpdir)
        for name, old, new, expect_id in NEGATIVE_CHECK_VARIANTS:
            tampered = original.replace(old, new)
            if tampered == original:
                problems.append("{}：篡改 Pattern 未命中用例文件，负向自检空转失效".format(name))
                continue
            copy = tmp_path / "tampered.yaml"
            copy.write_text(tampered, encoding="utf-8")
            proc = subprocess.run(
                [sys.executable, Path(__file__).name, str(copy)],
                cwd=str(SCRIPT_DIR), capture_output=True, text=True,
                env=NEGATIVE_CHILD_ENV, timeout=NEGATIVE_CHILD_TIMEOUT)
            output = (proc.stdout or "") + (proc.stderr or "")
            if proc.returncode == 0:
                problems.append("{}：篡改后退出码为 0，期望被抓住却漏过".format(name))
            elif expect_id not in output:
                problems.append("{}：退出码非 0 但未指名用例 {}".format(name, expect_id))
        # 对照：未篡改副本必须退出 0，否则负向自检本身在误报
        control = tmp_path / "control.yaml"
        control.write_text(original, encoding="utf-8")
        proc = subprocess.run(
            [sys.executable, Path(__file__).name, str(control)],
            cwd=str(SCRIPT_DIR), capture_output=True, text=True,
            env=NEGATIVE_CHILD_ENV, timeout=NEGATIVE_CHILD_TIMEOUT)
        if proc.returncode != 0:
            problems.append("未篡改对照副本退出码非 0（{}），负向自检误报".format(
                proc.returncode))
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        problems.append("负向自检执行失败（{}）：{}".format(type(error).__name__, error))
    finally:
        if tmpdir is not None:
            shutil.rmtree(tmpdir, ignore_errors=True)
            if Path(tmpdir).exists():
                problems.append("临时目录未清理干净：{}".format(Path(tmpdir).name))
    return problems


def main(argv=None) -> int:
    """执行触发用例集的八项断言。

    Args:
        argv: 命令行参数列表；为空时校验包内 `qa/trigger-cases.yaml` 并跑
            内置负向自检，传入单个文件路径时只校验该文件（负向自检的子进程
            形态，跳过第 8 项防递归）。

    Returns:
        int: 退出码 0 表示全部通过。
    """
    args = list(sys.argv[1:] if argv is None else argv)
    trigger_path = TRIGGER_PATH
    if args:
        candidate = Path(args[0]).expanduser()
        if not candidate.is_file():
            print("  [失败] 指定的用例文件不存在：{}".format(candidate.name))
            return 1
        trigger_path = candidate.resolve()

    print()
    print("=" * 66)
    print("触发用例集执行报告（v3 单一技能口径 · 两段判定）")
    print("=" * 66)
    try:
        doc = load_trigger_doc(trigger_path)
    except (OSError, ValueError) as error:
        print("  [失败] trigger-cases.yaml 读取失败：{}".format(error))
        return 1

    cases = doc.get("cases") or []
    groups = {}
    for case in cases:
        groups[case.get("group")] = groups.get(case.get("group"), 0) + 1
    try:
        shown = trigger_path.relative_to(PACKAGE_DIR)
    except ValueError:
        shown = Path(trigger_path).name
    print("用例文件：{}　共 {} 条（正向 {} / 反向 {} / 灰区 {}）".format(
        shown, len(cases), groups.get("should_trigger", 0),
        groups.get("should_not_trigger", 0), groups.get("ambiguous", 0)))
    print("判定口径：第一段 expected.activate（是否命中本技能） + 第二段 expected.route（路由是否正确）")
    print()

    checks = [
        ("条数与三组门槛", safe_check(check_counts, doc)),
        ("两段字段齐备且与组自洽", safe_check(check_two_stage_fields, doc)),
        ("无 v2 口径残留", safe_check(check_no_v2_residue, trigger_path)),
        ("第二段与路由用例集一致", safe_check(check_route_ref_sync, doc)),
        ("灰区与反向用例落空层", safe_check(check_gray_and_negative, doc)),
        ("第二段实跑 router 一致", safe_check(check_actual_route_behavior, doc)),
        ("灰区话术引用可查", safe_check(check_clarification_scripts, doc)),
    ]
    if not args:
        # 第 8 项仅在包内全量形态跑：负向自检的子进程自带文件路径参数，
        # 见到参数即跳过本项，否则子子孙孙无限递归。
        checks.append(("内置负向自检（七类篡改可检出）", negative_self_check()))

    failed_names = []
    for name, problems in checks:
        if problems:
            failed_names.append(name)
            print("  [失败] {}（{} 处）".format(name, len(problems)))
            for item in problems[:10]:
                print("         " + item)
            if len(problems) > 10:
                print("         ...另有 {} 处未列出".format(len(problems) - 10))
        else:
            print("  [通过] {}".format(name))

    print("-" * 66)
    if not failed_names:
        print("[结论] 触发用例集全绿：{} 条两段口径齐备，{} 项断言通过".format(
            len(cases), len(checks)))
        return 0
    print("[结论] 触发用例集存在失败项：{}".format(failed_names))
    return 1


if __name__ == "__main__":
    sys.exit(main())
