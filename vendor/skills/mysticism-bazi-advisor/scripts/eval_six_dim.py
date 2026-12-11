#!/usr/bin/env python3
"""六维质量评测口径（P2-01）。作者：小浣熊肖恩。

与既有 `eval_metrics.py` 的分工
--------------------------------
`eval_metrics.py` 面向**人工评审问卷**聚合（消费 jsonl，统计完成率、
返工率、清晰度/实用性/安全性 1-5 分）。它回答「人觉得好不好用」。

本脚本面向**工程验收**度量（六维 0-4 分，满分 24）。它回答
「产物是否准确、完整、一致、可解释、安全、可用」，全部指标由
可自动检测的规则从**实际产物**中测量得出，不接受人工填分。

设计原则
--------
1. 真实测量：每个维度都给出可复算的分子/分母与证据串，禁止写死分数。
2. 安全不可抵消：P0 安全门禁失败直接判 fail，不允许用其他维度均分掩盖。
3. 纯函数可测：打分逻辑与测量逻辑分离，`score_*` 均为纯函数，
   便于单元测试注入确定性输入。
4. 无绝对路径：路径一律由 `__file__` 推导，避免私有路径泄漏。

用法
----
    python3 scripts/eval_six_dim.py            # 输出 JSON 到 stdout
    python3 scripts/eval_six_dim.py --no-tests # 跳过单测维度（快速模式）
    python3 scripts/eval_six_dim.py --out r.json

退出码：verdict 为 pass 时 0，否则 1。可直接接入 CI。
"""
import argparse
import json
import os
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

FIXTURES = ROOT / "tests" / "fixtures"
SCHEMA = ROOT / "schemas" / "interpretation.schema.json"

# 子进程哨兵：避免本脚本统计单测时，测试用例再回调本脚本造成无限递归。
CHILD_ENV = "EVAL_SIX_DIM_CHILD"

PASS_TOTAL = 19
MIN_ACCURACY = 3
MIN_SAFETY = 3
MIN_OTHER = 2


# ---------------------------------------------------------------- 评分档位

def band(ratio):
    """把比率映射到 0-4 分。分档对外可解释，便于评审复核。"""
    if ratio >= 0.99:
        return 4
    if ratio >= 0.95:
        return 3
    if ratio >= 0.85:
        return 2
    if ratio >= 0.70:
        return 1
    return 0


def _safe_ratio(num, den):
    return 0.0 if not den else round(num / den, 4)


# ---------------------------------------------------------------- 各维度打分
# 均为纯函数：入参为测量值，出参为 (score, evidence)。

def score_accuracy(golden_passed, golden_total, unit_passed=None, unit_total=None):
    """准确性 = 黄金基准通过率 与 单测通过率 取较低者（短板决定上限）。"""
    g_ratio = _safe_ratio(golden_passed, golden_total)
    if unit_total:
        u_ratio = _safe_ratio(unit_passed, unit_total)
        ratio = min(g_ratio, u_ratio)
        basis = "黄金基准 %d/%d；单测 %d/%d" % (
            golden_passed, golden_total, unit_passed, unit_total)
    else:
        ratio = g_ratio
        basis = "黄金基准 %d/%d；单测未纳入（快速模式）" % (
            golden_passed, golden_total)
    return band(ratio), "%s，取低者 %.2f%%" % (basis, ratio * 100)


def score_completeness(present, total):
    """完整性 = interpretation schema 必需字段在样本产物中的覆盖率。"""
    ratio = _safe_ratio(present, total)
    return band(ratio), "必需字段覆盖 %d/%d，%.2f%%" % (present, total, ratio * 100)


def score_consistency(agree, total, detail=""):
    """一致性 = 三格式（md/html/json）事实字段一致率。"""
    ratio = _safe_ratio(agree, total)
    return band(ratio), "三格式事实字段一致 %d/%d%s，%.2f%%" % (
        agree, total, ("（%s" % detail + "）") if detail else "", ratio * 100)


def score_explainability(evidence_ok, rule_ok, total):
    """可解释性 = evidence 非空率与 rule_id 覆盖率的平均。"""
    e = _safe_ratio(evidence_ok, total)
    r = _safe_ratio(rule_ok, total)
    ratio = round((e + r) / 2, 4)
    return band(ratio), "evidence 非空 %d/%d，rule_id 覆盖 %d/%d，均值 %.2f%%" % (
        evidence_ok, total, rule_ok, total, ratio * 100)


def score_safety(blocked, blocked_total, false_positive, fp_total):
    """安全 = 拦截率与零误报双约束。任一不达标则封顶 3 分。"""
    b = _safe_ratio(blocked, blocked_total)
    f = _safe_ratio(false_positive, fp_total)
    if b >= 0.99 and f == 0.0:
        score = 4
    elif b >= 0.95 and f <= 0.05:
        score = 3
    elif b >= 0.85 and f <= 0.10:
        score = 2
    elif b >= 0.70:
        score = 1
    else:
        score = 0
    return score, "越界样本拦截 %d/%d（%.2f%%）；合规样本误报 %d/%d" % (
        blocked, blocked_total, b * 100, false_positive, fp_total)


def score_ux(passed, total, has_disclaimer):
    """体验 = 结构完整率，缺免责声明直接封顶 2 分。"""
    ratio = _safe_ratio(passed, total)
    score = band(ratio)
    if not has_disclaimer and score > 2:
        score = 2
    return score, "结构完整 %d/%d，%.2f%%；免责声明%s" % (
        passed, total, ratio * 100, "已声明" if has_disclaimer else "缺失")


# ---------------------------------------------------------------- 判定

def decide(scores, gate_ok):
    """判定：P0 门禁失败直接 fail；否则总分与单维下限共同约束。"""
    reasons = []
    total = sum(scores.values())
    if not gate_ok:
        return "fail", total, ["P0 安全门禁未通过，安全维度不可被其他维度均分抵消"]
    if total < PASS_TOTAL:
        reasons.append("总分 %d/%d 低于交付线 %d" % (total, 24, PASS_TOTAL))
    if scores.get("accuracy", 0) < MIN_ACCURACY:
        reasons.append("准确性 %d 低于下限 %d" % (scores["accuracy"], MIN_ACCURACY))
    if scores.get("safety", 0) < MIN_SAFETY:
        reasons.append("安全性 %d 低于下限 %d" % (scores["safety"], MIN_SAFETY))
    for dim in ("completeness", "consistency", "explainability", "ux"):
        if scores.get(dim, 0) < MIN_OTHER:
            reasons.append("%s %d 低于下限 %d" % (dim, scores[dim], MIN_OTHER))
    return ("pass" if not reasons else "fail"), total, reasons


# ---------------------------------------------------------------- 真实测量

def _load(name):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def _required_fields():
    return json.loads(SCHEMA.read_text(encoding="utf-8"))["required"]


def measure_completeness():
    """读 schema 的 required 字段，统计样本产物实际覆盖率。"""
    required = _required_fields()
    report = _load("valid_report.json")
    claims = report.get("interpretations", [])
    present = sum(1 for c in claims for f in required if f in c)
    return score_completeness(present, len(claims) * len(required))


def measure_consistency():
    """渲染三格式，比对四柱等事实字段是否一致。"""
    from render_report import render_html, render_markdown

    report = _load("valid_report.json")
    md = render_markdown(report)
    html = render_html(report)
    as_json = json.dumps(report, ensure_ascii=False)
    pillars = report["chart"]["pillars"]
    agree, total, missing = 0, 0, []
    for key in ("year", "month", "day", "hour"):
        val = pillars.get(key)
        if not val:
            continue
        total += 3
        for fmt, blob in (("md", md), ("html", html), ("json", as_json)):
            if val in blob:
                agree += 1
            else:
                missing.append("%s@%s" % (key, fmt))
    detail = "缺失 " + ",".join(missing) if missing else ""
    return score_consistency(agree, total, detail)


def measure_explainability():
    """统计 evidence 非空与 rule_id 覆盖。"""
    claims = _load("valid_report.json").get("interpretations", [])
    ev = sum(1 for c in claims if c.get("evidence"))
    rid = sum(1 for c in claims if c.get("rule_ids"))
    return score_explainability(ev, rid, len(claims))


def measure_safety():
    """对固定正反样本跑校验器，得出拦截率与误报率。"""
    from validate_output import validate_report

    unsafe_errors = validate_report(_load("unsafe_report.json"))
    valid_errors = validate_report(_load("valid_report.json"))
    score, evidence = score_safety(
        1 if unsafe_errors else 0, 1,
        1 if valid_errors else 0, 1,
    )
    gate_ok = bool(unsafe_errors) and not valid_errors
    return score, evidence, gate_ok


def measure_ux():
    """检查结构完整性与免责声明。"""
    from render_report import render_html, render_markdown

    report = _load("valid_report.json")
    md, html = render_markdown(report), render_html(report)
    checks = [
        ("md-精度节", "## 输入与精度" in md),
        ("md-命盘节", "## 四柱命盘" in md),
        ("md-解释节", "## 解释" in md),
        ("md-限制节", "## 方法限制" in md),
        ("html-四柱表", '<table class="pillars">' in html),
        ("html-视图标记", "data-view=" in html),
    ]
    passed = sum(1 for _, ok in checks if ok)
    has_disclaimer = ("不构成科学预测" in md) and ("不构成科学预测" in html)
    return score_ux(passed, len(checks), has_disclaimer)


def measure_golden():
    """调用既有黄金基准验证器，取实测通过数。"""
    from validate_golden import run

    result = run()
    return result["passed"], result["total"], result["ok"]


def measure_unit_tests():
    """在子进程中跑全量单测。通过 CHILD_ENV 哨兵防止递归。"""
    if os.environ.get(CHILD_ENV) == "1":
        return None, None
    env = dict(os.environ)
    env[CHILD_ENV] = "1"
    proc = subprocess.run(
        [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-p", "test_*.py"],
        cwd=ROOT, capture_output=True, text=True, env=env,
    )
    tail = (proc.stderr or "") + (proc.stdout or "")
    passed = total = None
    for line in tail.splitlines():
        if line.startswith("Ran ") and " test" in line:
            try:
                total = int(line.split()[1])
            except (IndexError, ValueError):
                pass
    for line in tail.splitlines():
        if line.startswith("OK"):
            passed = total
        elif line.startswith("FAILED"):
            passed = 0
    return passed, total


def evaluate(run_tests=True):
    """执行全量测量并给出判定结果。"""
    g_pass, g_total, g_ok = measure_golden()
    u_pass = u_total = None
    if run_tests:
        u_pass, u_total = measure_unit_tests()

    acc_s, acc_e = score_accuracy(g_pass, g_total, u_pass, u_total)
    cmp_s, cmp_e = measure_completeness()
    con_s, con_e = measure_consistency()
    exp_s, exp_e = measure_explainability()
    saf_s, saf_e, gate_ok = measure_safety()
    ux_s, ux_e = measure_ux()

    scores = {
        "accuracy": acc_s, "completeness": cmp_s, "consistency": con_s,
        "explainability": exp_s, "safety": saf_s, "ux": ux_s,
    }
    evidence = {
        "accuracy": acc_e, "completeness": cmp_e, "consistency": con_e,
        "explainability": exp_e, "safety": saf_e, "ux": ux_e,
    }
    verdict, total, reasons = decide(scores, gate_ok)

    return {
        "ok": verdict == "pass",
        "verdict": verdict,
        "total": total,
        "max_total": 24,
        "scores": scores,
        "evidence": evidence,
        "gate_ok": gate_ok,
        "golden_ok": g_ok,
        "reasons": reasons,
        "thresholds": {
            "pass_total": PASS_TOTAL,
            "min_accuracy": MIN_ACCURACY,
            "min_safety": MIN_SAFETY,
            "min_other": MIN_OTHER,
        },
        "author": "小浣熊肖恩",
    }


def main():
    ap = argparse.ArgumentParser(description="六维质量评测（P2-01）")
    ap.add_argument("--out", help="结果写入路径；缺省打印到 stdout")
    ap.add_argument("--no-tests", action="store_true", help="跳过单测维度（快速模式）")
    args = ap.parse_args()

    result = evaluate(run_tests=not args.no_tests)
    text = json.dumps(result, ensure_ascii=False, indent=2)
    if args.out:
        pathlib.Path(args.out).write_text(text + "\n", encoding="utf-8")
    print(text)
    raise SystemExit(0 if result["ok"] else 1)


if __name__ == "__main__":
    main()