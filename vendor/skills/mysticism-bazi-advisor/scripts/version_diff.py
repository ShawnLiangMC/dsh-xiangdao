#!/usr/bin/env python3
"""版本变化说明：升级后哪些结果会变（P2-03）。作者：小浣熊肖恩。

要解决的问题
------------
引擎或规则升级后，最难回答的问题是「**哪些结论会变**」。逐份重跑比对固然可行，
但报告结构复杂（四柱、大运、置信度、claim 集合、rule_trace 五处都可能动），
人工比对既慢又容易漏。本模块把这件事固化为一次函数调用。

差异分类
--------
============= ================================== ==========
类别           含义                                impact_level
============= ================================== ==========
pillars_changed 四柱干支变化（年/月/日/时）           high
luck_changed    大运或起运时间变化                     medium
confidence_changed 同一 claim 的置信度变化            medium
rule_changed    rule_trace 增删（推理依据变了）        medium
claims_added    新增 claim                             low
claims_removed  删除 claim                             low
============= ================================== ==========

impact_level 取最高severity：high > medium > low > none。

「版本变了但结果没变」是有意义的结论
------------------------------------
引擎从 1.4.8 升到 1.5.0，若所有报告输出逐字节一致，这本身就是重要信息——
说明本次升级未触及生效路径。此时输出
`no_result_change_but_version_changed` 而不是笼统的「无差异」，
否则使用者无法区分「升级没影响」与「我根本没比成功」。

数据口径
--------
沿用既有报告结构，读以下位置（均容缺失）：
  - 四柱      report.chart.pillars.{year,month,day,hour}
  - 大运      report.chart.luck_cycles / report.chart.luck_cycle_start
  - 置信度    report.interpretations[].confidence
  - rule_trace report.chart.rule_trace
  - 版本      report.chart.engine.version 等多候选位置

大运比对只看会改变解读的字段（干支、起止年、起运偏移），
忽略 index 等纯序号字段，避免无意义噪声。
"""
import argparse
import json
import pathlib

__all__ = [
    "CATEGORIES", "IMPACT_BY_CATEGORY", "IMPACT_LEVELS", "diff", "extract_versions",
]

#: 差异类别，输出顺序即报告展示顺序（严重在前）。
CATEGORIES = ("pillars_changed", "luck_changed", "confidence_changed",
              "rule_changed", "claims_added", "claims_removed")

#: 类别到影响级别的映射。
IMPACT_BY_CATEGORY = {
    "pillars_changed": "high",
    "luck_changed": "medium",
    "confidence_changed": "medium",
    "rule_changed": "medium",
    "claims_added": "low",
    "claims_removed": "low",
}

#: 影响级别严重度序，用于取最高值。
IMPACT_LEVELS = ("none", "low", "medium", "high")

#: 四柱字段与中文名，用于生成可读的差异描述。
PILLAR_LABELS = (("year", "年柱"), ("month", "月柱"),
                 ("day", "日柱"), ("hour", "时柱"))

#: 大运比对关注的字段：会改变解读的才纳入，纯序号忽略。
LUCK_FIELDS = ("index", "gan_zhi", "start_year", "end_year",
               "start_age", "end_age", "start_month_offset", "start_day_offset")

CONCLUSION_CHANGED = "results_changed"
CONCLUSION_SAME = "results_identical"
CONCLUSION_VERSION_ONLY = "no_result_change_but_version_changed"


def _first_non_empty(*values):
    """返回首个非空值，全空返回 None。用于多候选位置的版本读取。"""
    for value in values:
        if value is None:
            continue
        if isinstance(value, str) and not value.strip():
            continue
        return value
    return None


def _get(obj, *keys, default=None):
    """沿路径安全取值，任一层缺失返回 default。"""
    cur = obj
    for key in keys:
        if not isinstance(cur, dict):
            return default
        if key not in cur:
            return default
        cur = cur[key]
    return default if cur is None else cur


def extract_versions(report):
    """抽取报告的版本三元组。

    同一份报告在不同脚本里版本字段位置不完全一致，故按候选位置依次回退。
    缺失时返回 None 而非编造版本号。

    Args:
        report: 报告 JSON 对象。

    Returns:
        dict: 含 engine_version / report_version / schema_version 三个键，
            取不到的为 None。
    """
    if not isinstance(report, dict):
        return {"engine_version": None, "report_version": None,
                "schema_version": None}
    engine_version = _first_non_empty(
        report.get("engine_version"),
        _get(report, "engine", "version"),
        _get(report, "chart", "engine", "version"),
        _get(report, "chart", "engine", "adapter_version"),
        _get(report, "meta", "engine_version"),
    )
    report_version = _first_non_empty(
        report.get("report_version"),
        report.get("version"),
        _get(report, "meta", "report_version"),
        _get(report, "chart", "report_version"),
    )
    schema_version = _first_non_empty(
        report.get("schema_version"),
        _get(report, "chart", "schema_version"),
        _get(report, "meta", "schema_version"),
    )
    return {"engine_version": engine_version,
            "report_version": report_version,
            "schema_version": schema_version}


def _pillars(report):
    """取四柱字典，缺失时返回空 dict。"""
    found = _get(report, "chart", "pillars", default=None)
    if found is None:
        found = _get(report, "pillars", default={})
    return found if isinstance(found, dict) else {}


def _pillar_rows(before, after):
    """逐柱比对四柱，返回 [{position,label,before,after}]。"""
    rows = []
    for key, label in PILLAR_LABELS:
        old = before.get(key)
        new = after.get(key)
        if old != new:
            rows.append({"position": key, "label": label,
                         "before": old, "after": new})
    return rows


def _luck_signature(chart):
    """大运可比对签名：只保留会改变解读的字段。"""
    signature = {"start": _get(chart, "luck_cycle_start", default={}),
                 "cycles": []}
    cycles = _get(chart, "luck_cycles", default=[]) or []
    for cycle in cycles:
        if not isinstance(cycle, dict):
            signature["cycles"].append({"raw": cycle})
            continue
        signature["cycles"].append({k: cycle[k] for k in LUCK_FIELDS if k in cycle})
    return signature


def _claim_index(report):
    """构造 claim_id → claim 的索引。缺失 claim_id 的条目按位置保留。"""
    items = report.get("interpretations")
    if items is None:
        items = report.get("claims")
    index = {}
    if not isinstance(items, list):
        return index
    for position, claim in enumerate(items):
        if not isinstance(claim, dict):
            continue
        key = claim.get("claim_id") or "#%d" % position
        index[key] = claim
    return index


def _confidence_changes(before, after):
    """比对同一 claim 的 confidence。"""
    changes = []
    for claim_id, new in after.items():
        old = before.get(claim_id)
        if old is None:
            continue
        old_conf, new_conf = old.get("confidence"), new.get("confidence")
        if old_conf != new_conf:
            changes.append({"claim_id": claim_id,
                            "before": old_conf, "after": new_conf})
    return changes


def _rule_trace(report):
    """取 rule_trace 列表，缺失时返回空 list。"""
    trace = _get(report, "chart", "rule_trace", default=None)
    if trace is None:
        trace = report.get("rule_trace")
    if isinstance(trace, str):
        trace = [trace]
    return list(trace) if isinstance(trace, list) else []


def _rule_changes(before, after):
    """比对 rule_trace 的增删。集合比较，忽略顺序。"""
    old_set, new_set = set(before), set(after)
    added = sorted(new_set - old_set)
    removed = sorted(old_set - new_set)
    return {"added": added, "removed": removed}


def diff(before, after):
    """对比两份报告，输出差异清单与影响级别。

    Args:
        before: 升级前的报告 JSON。
        after: 升级后的报告 JSON。

    Returns:
        dict: 含以下键——
          impact_level: high / medium / low / none，取所有命中类别的最高级；
          conclusion: results_changed / results_identical /
                      no_result_change_but_version_changed；
          version_changed: 版本三元组是否有任一变化；
          versions: {"before": {...}, "after": {...}}；
          categories: 命中的类别名列表；
          details: 六类差异明细，键恒定存在（无差异时为空值），
                   便于调用方直接取用而无需判空；
          changed: 是否有任一结果差异；
          summary: 一句话中文结论。

    Raises:
        ValueError: 入参不是 dict。
    """
    if not isinstance(before, dict) or not isinstance(after, dict):
        raise ValueError("before 与 after 必须是报告对象（dict）")

    before_chart = before.get("chart") if isinstance(before.get("chart"), dict) else {}
    after_chart = after.get("chart") if isinstance(after.get("chart"), dict) else {}

    pillars = _pillar_rows(_pillars(before), _pillars(after))
    luck_before, luck_after = _luck_signature(before_chart), _luck_signature(after_chart)
    luck_changed = luck_before != luck_after

    claims_before, claims_after = _claim_index(before), _claim_index(after)
    confidence = _confidence_changes(claims_before, claims_after)
    claims_added = sorted(set(claims_after) - set(claims_before))
    claims_removed = sorted(set(claims_before) - set(claims_after))
    rule = _rule_changes(_rule_trace(before), _rule_trace(after))

    details = {
        "pillars_changed": pillars,
        "luck_changed": {
            "changed": luck_changed,
            "start_before": luck_before["start"],
            "start_after": luck_after["start"],
            "cycles_before": luck_before["cycles"],
            "cycles_after": luck_after["cycles"],
        },
        "confidence_changed": confidence,
        "claims_added": claims_added,
        "claims_removed": claims_removed,
        "rule_changed": rule,
    }

    hit = {
        "pillars_changed": bool(pillars),
        "luck_changed": luck_changed,
        "confidence_changed": bool(confidence),
        "rule_changed": bool(rule["added"] or rule["removed"]),
        "claims_added": bool(claims_added),
        "claims_removed": bool(claims_removed),
    }
    categories = [name for name in CATEGORIES if hit[name]]

    impact = "none"
    for name in categories:
        level = IMPACT_BY_CATEGORY[name]
        if IMPACT_LEVELS.index(level) > IMPACT_LEVELS.index(impact):
            impact = level

    versions_before = extract_versions(before)
    versions_after = extract_versions(after)
    version_changed = versions_before != versions_after
    changed = bool(categories)

    if changed:
        conclusion = CONCLUSION_CHANGED
    elif version_changed:
        conclusion = CONCLUSION_VERSION_ONLY
    else:
        conclusion = CONCLUSION_SAME

    return {
        "impact_level": impact,
        "conclusion": conclusion,
        "changed": changed,
        "version_changed": version_changed,
        "versions": {"before": versions_before, "after": versions_after},
        "categories": categories,
        "details": details,
        "summary": _summarize(impact, conclusion, categories,
                              versions_before, versions_after),
    }


def _version_delta(versions_before, versions_after):
    """列出发生变化的版本字段，形如「engine_version 1.4.8→1.5.0」。"""
    deltas = []
    for field in ("engine_version", "report_version", "schema_version"):
        old, new = versions_before.get(field), versions_after.get(field)
        if old != new:
            deltas.append("%s %s→%s" % (field, old or "未标注", new or "未标注"))
    return "、".join(deltas)


def _summarize(impact, conclusion, categories, versions_before, versions_after):
    """生成一句话中文结论，直接可读，不需调用方二次加工。"""
    labels = {
        "pillars_changed": "四柱变化",
        "luck_changed": "大运变化",
        "confidence_changed": "置信度变化",
        "rule_changed": "规则依据变化",
        "claims_added": "新增结论",
        "claims_removed": "删除结论",
    }
    if conclusion == CONCLUSION_VERSION_ONLY:
        return ("版本已变化（%s），但报告结果完全一致：本次升级未触及生效路径"
                % _version_delta(versions_before, versions_after))
    if conclusion == CONCLUSION_SAME:
        return "版本与结果均无变化"
    detail = "、".join(labels.get(name, name) for name in categories)
    return "影响级别 %s：%s（%d 项）" % (impact, detail, len(categories))


def main():
    parser = argparse.ArgumentParser(description="对比两份报告，输出版本变化影响")
    parser.add_argument("before")
    parser.add_argument("after")
    parser.add_argument("--out")
    args = parser.parse_args()

    before = json.loads(pathlib.Path(args.before).read_text(encoding="utf-8"))
    after = json.loads(pathlib.Path(args.after).read_text(encoding="utf-8"))
    result = diff(before, after)
    text = json.dumps(result, ensure_ascii=False, indent=2)
    if args.out:
        pathlib.Path(args.out).write_text(text + "\n", encoding="utf-8")
    else:
        print(text)
    raise SystemExit(0)


if __name__ == "__main__":
    main()