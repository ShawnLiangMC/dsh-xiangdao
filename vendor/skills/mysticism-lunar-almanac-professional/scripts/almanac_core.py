#!/usr/bin/env python3
"""黄历择吉专业技能 1.2.0 核心，保持 P0/P1 API 兼容。作者：小浣熊肖恩。

1.2.0 变更：
- 新增历法富字段层（L1.5），standard 及以上档位按 Profile 门禁展示，快速档不展示。
- 新增时辰层，standard 及以上档位附时辰建议，仅作软偏好。
- 决策轨迹保留四层结果结构，向后兼容 1.1.0。
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
import copy
from pathlib import Path
from functools import lru_cache
from typing import Any, Dict, List, Tuple

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))
from decision_engine import (minimal_counterfactual, parse_matters, recommendation,
                             score_preferences, resolve_subtype, zodiac_clash)
from renderers import render
from calendar_engines import compare_engines, node_calendar_batch
from hour_engine import hour_advice

VERSION = "1.2.0"
MODES = {"quick", "standard", "professional"}
# 富字段仅在 standard 及以上档位展示，保持快速版信息预算。
RICH_FIELD_MODES = {"standard", "professional"}
CANONICAL_INTENTS = {"daily_query", "date_selection"}
LEGACY_ALIASES = {
    "huangli-daily": "daily_query",
    "lunar-almanac-daily": "daily_query",
    "chinese-almanac-query": "daily_query",
    "huangli-date-selection": "date_selection",
    "auspicious-date-selection": "date_selection",
    "lunar-date-picker": "date_selection",
}
OLD_INTENTS = {
    "daily": "daily_query",
    "day_query": "daily_query",
    "almanac_query": "daily_query",
    "select_date": "date_selection",
    "choose_date": "date_selection",
    "auspicious_date": "date_selection",
}
SUPPORTED_CONSTRAINTS = {
    "exclude_dates", "required_dates", "include_weekdays",
    "exclude_weekdays", "not_before", "not_after",
}
WEEKDAYS_ZH = {1: "星期一", 2: "星期二", 3: "星期三", 4: "星期四", 5: "星期五", 6: "星期六", 7: "星期日"}
UNAVAILABLE_REASON = "历法内核不可用或交叉校验冲突"

class RequestError(ValueError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def _parse_date(value: Any, field: str) -> dt.date:
    if not isinstance(value, str):
        raise RequestError("INVALID_DATE", f"{field} 必须为 YYYY-MM-DD 字符串")
    try:
        return dt.date.fromisoformat(value)
    except ValueError as exc:
        raise RequestError("INVALID_DATE", f"{field} 不是合法日期：{value}") from exc


def _intent(raw: Any) -> Tuple[str, bool]:
    if not isinstance(raw, str) or not raw.strip():
        raise RequestError("MISSING_INTENT", "intent 必填")
    name = raw.strip()
    if name in CANONICAL_INTENTS:
        return name, False
    if name in LEGACY_ALIASES:
        return LEGACY_ALIASES[name], True
    if name in OLD_INTENTS:
        return OLD_INTENTS[name], True
    raise RequestError("UNSUPPORTED_INTENT", "不支持的 intent；请使用 daily_query 或 date_selection")


def normalize_request(request: Dict[str, Any]) -> Dict[str, Any]:
    if not isinstance(request, dict):
        raise RequestError("INVALID_REQUEST", "请求必须是 JSON 对象")
    intent, mapped = _intent(request.get("intent"))
    mode = request.get("mode", "standard")
    if mode not in MODES:
        raise RequestError("INVALID_MODE", "mode 必须为 quick、standard 或 professional")
    timezone = request.get("timezone", "Asia/Shanghai")
    if not isinstance(timezone, str) or not timezone.strip():
        raise RequestError("INVALID_TIMEZONE", "timezone 必须为非空字符串")
    matters = request.get("matters", [])
    if not isinstance(matters, list) or any(not isinstance(v, str) for v in matters):
        raise RequestError("INVALID_MATTERS", "matters 必须是字符串数组")
    constraints = request.get("hard_constraints", [])
    if not isinstance(constraints, list):
        raise RequestError("INVALID_CONSTRAINTS", "hard_constraints 必须是数组")
    soft_preferences = request.get("soft_preferences", [])
    if not isinstance(soft_preferences, list) or any(not isinstance(v, dict) for v in soft_preferences):
        raise RequestError("INVALID_SOFT_PREFERENCES", "soft_preferences 必须是对象数组")
    for item in constraints:
        if not isinstance(item, dict) or item.get("type") not in SUPPORTED_CONSTRAINTS:
            raise RequestError("UNSUPPORTED_CONSTRAINT", "存在未知或格式错误的硬约束")
    avoid_zodiac = request.get("avoid_zodiac")
    if avoid_zodiac is not None and not isinstance(avoid_zodiac, str):
        raise RequestError("INVALID_ZODIAC", "avoid_zodiac 必须是单个生肖名称字符串")
    subtype_hint = request.get("subtype")
    if subtype_hint is not None and not isinstance(subtype_hint, str):
        raise RequestError("INVALID_SUBTYPE", "subtype 必须是字符串")
    profile = request.get("profile")
    profile_status = "not_provided"
    if profile is not None:
        if not isinstance(profile, dict) or profile.get("status") not in {"active", "pending_review", "disabled"}:
            raise RequestError("INVALID_PROFILE", "profile.status 必须为 active、pending_review 或 disabled")
        profile_status = profile["status"]
    normalized = {
        "raw_intent": request.get("intent"), "intent": intent, "legacy_mapped": mapped,
        "mode": mode, "timezone": timezone.strip(), "matters": list(dict.fromkeys(matters)),
        "hard_constraints": constraints, "soft_preferences": soft_preferences,
        "avoid_zodiac": avoid_zodiac, "subtype": subtype_hint,
        "profile_gate": {"status": profile_status, "enabled": profile_status in ("active", "not_provided")},
    }
    if intent == "daily_query":
        if "date" not in request:
            raise RequestError("MISSING_DATE", "daily_query 需要 date")
        normalized["date"] = _parse_date(request["date"], "date")
    else:
        value = request.get("date_range")
        if not isinstance(value, dict) or "start" not in value or "end" not in value:
            raise RequestError("MISSING_DATE_RANGE", "date_selection 需要 date_range.start 和 date_range.end")
        start, end = _parse_date(value["start"], "date_range.start"), _parse_date(value["end"], "date_range.end")
        if end < start:
            raise RequestError("REVERSED_DATE_RANGE", "日期范围结束日不得早于开始日")
        if (end - start).days + 1 > 366:
            raise RequestError("DATE_RANGE_TOO_LARGE", "日期范围最多 366 天")
        normalized["start"], normalized["end"] = start, end
    return normalized


@lru_cache(maxsize=1024)
def _calendar_fields_cached(day: dt.date, timezone: str) -> Dict[str, Any]:
    iso = day.isocalendar()
    unavailable = {"status": "unavailable", "reason": UNAVAILABLE_REASON}
    return {
        "date": day.isoformat(), "weekday": {"iso": day.isoweekday(), "label": WEEKDAYS_ZH[day.isoweekday()]},
        "iso_week": {"year": iso.year, "week": iso.week, "weekday": iso.weekday},
        "timezone": timezone,
        "lunar": dict(unavailable), "ganzhi": dict(unavailable), "solar_terms": dict(unavailable),
    }


RICH_FIELD_CALIBER_NOTE = "富字段属传统通书栏目，按建除通书简化口径输出，不构成国标认证或吉凶断言"
PROFILE_RICH_POLICY = {
    "default": "market-folk-v2",
    "market-folk-v2": "show_with_caliber",
    "xiejibianfang-v2": "verified_only",
}
PROFILE_COMPARISON_RULE = "两套 Profile 并列展示，不合并为唯一结论；原典版无 verified 条目时如实说明证据缺口"


def build_profile_comparison(accepted: List[Dict[str, Any]]) -> Dict[str, Any]:
    """多 Profile 对照：并列展示，不伪共识。"""
    rows = []
    for item in sorted(accepted, key=lambda x: (-x.get("score", 0), x.get("date", ""))):
        rich = _rich_summary(item)
        folk = {
            "profile": PROFILE_RICH_POLICY["default"],
            "status": rich.get("status"),
            "reason": rich.get("reason", ""),
            "caliber": rich.get("caliber", ""),
            "folk_reasons": rich.get("status") == "available" and [
                f"建除{rich.get('zhi_xing')}日" if rich.get("zhi_xing") else "",
                rich.get("tian_shen_type", ""),
                f"{rich.get('xiu')}宿" if rich.get("xiu") else "",
            ] or [],
        }
        folk["folk_reasons"] = [r for r in folk["folk_reasons"] if r]
        rows.append({
            "date": item.get("date"),
            "weekday": dt.date.fromisoformat(item["date"]).isoweekday(),
            "reality_reasons": ["通过全部硬约束"],
            "market_folk_v2": folk,
            "xiejibianfang_v2": {
                "profile": "xiejibianfang-v2",
                "status": "evidence_gap",
                "reason": "未取得《协纪辨方书》可核验原典正文，无 verified 条目，不参与排序",
                "can_score": False,
                "can_veto": False,
            },
        })
    return {
        "profiles": ["market-folk-v2", "xiejibianfang-v2"],
        "comparison_rule": PROFILE_COMPARISON_RULE,
        "rows": rows,
    }


def _apply_profile_gate(rich: Dict[str, Any], profile_status: str) -> Dict[str, Any]:
    """Profile 门禁：仅 active 或未提供（走默认 Profile）时释放内容；
    pending_review / disabled / not_provided 之外的非法值一律门禁。"""
    if profile_status in ("active", "not_provided"):
        return rich
    gated = {}
    for key, value in rich.items():
        if isinstance(value, dict) and value.get("status") in ("available", "available_empty"):
            gated[key] = {
                "status": "gated",
                "reason": f"Profile 状态为 {profile_status}，富字段内容不参与输出",
                "field_available": True,
            }
        else:
            gated[key] = value
    return gated


def calendar_fields(day: dt.date, timezone: str, primary_override: Dict[str, Any] | None = None,
                    mode: str = "standard", profile_status: str = "not_provided") -> Dict[str, Any]:
    fields = copy.deepcopy(_calendar_fields_cached(day, timezone))
    engines = compare_engines(day) if primary_override is None else {"status":"single_engine","primary":primary_override,"secondary":{"status":"not_run","engine":"lao-huangli"},"conflicts":[]}
    fields["engine_validation"] = {"status": engines["status"], "primary": engines["primary"].get("engine"), "secondary": engines["secondary"].get("engine"), "conflicts": engines["conflicts"]}
    primary = engines.get("primary", {})
    if primary.get("status") == "available" and not engines["conflicts"]:
        fields["lunar"] = {"status": "available", **primary["lunar"]}
        fields["ganzhi"] = {"status": "available", **primary["ganzhi"]}
        fields["solar_terms"] = {"status": "available", **primary["solar_terms"]}
        fields["festivals"] = primary.get("festivals", [])
        # 富字段层：仅 standard 及以上档位加载，保持快速版信息预算。
        if mode in RICH_FIELD_MODES:
            rich = primary.get("rich_fields", {})
            fields["rich_fields"] = {
                "caliber_note": RICH_FIELD_CALIBER_NOTE,
                "profile_gate": {
                    "status": profile_status,
                    "policy": "show_with_caliber" if profile_status in ("active", "not_provided") else "gated",
                },
                "fields": _apply_profile_gate(rich, profile_status),
            }
            # 时辰层：仅作软偏好，附日界与精度声明。
            ganzhi_day = primary.get("ganzhi", {}).get("day")
            fields["hour_advice"] = hour_advice(ganzhi_day)
        else:
            fields["rich_fields"] = {"status": "skipped", "reason": "快速档不展示富字段，保持信息预算"}
            fields["hour_advice"] = {"status": "skipped", "reason": "快速档不展示时辰建议"}
    elif engines["conflicts"]:
        for key in ("lunar", "ganzhi", "solar_terms"):
            fields[key] = {"status": "conflicting", "reason": "历法内核输出冲突"}
    return fields


def _values(item: Dict[str, Any]) -> List[Any]:
    value = item.get("values", item.get("value", []))
    return value if isinstance(value, list) else [value]


def evaluate_constraints(day: dt.date, constraints: List[Dict[str, Any]]) -> List[str]:
    reasons: List[str] = []
    for item in constraints:
        kind, values = item["type"], _values(item)
        if kind in {"exclude_dates", "required_dates"}:
            dates = {_parse_date(v, kind) for v in values}
            if kind == "exclude_dates" and day in dates:
                reasons.append("命中排除日期")
            if kind == "required_dates" and day not in dates:
                reasons.append("不在必选日期集合")
        elif kind in {"include_weekdays", "exclude_weekdays"}:
            try:
                weekdays = {int(v) for v in values}
            except (TypeError, ValueError) as exc:
                raise RequestError("INVALID_CONSTRAINT", f"{kind} 必须是 ISO 星期整数") from exc
            if any(v < 1 or v > 7 for v in weekdays):
                raise RequestError("INVALID_CONSTRAINT", f"{kind} 仅允许 1 至 7")
            if kind == "include_weekdays" and day.isoweekday() not in weekdays:
                reasons.append("不在允许星期集合")
            if kind == "exclude_weekdays" and day.isoweekday() in weekdays:
                reasons.append("命中排除星期")
        elif kind in {"not_before", "not_after"}:
            if len(values) != 1:
                raise RequestError("INVALID_CONSTRAINT", f"{kind} 只接受一个日期")
            boundary = _parse_date(values[0], kind)
            if kind == "not_before" and day < boundary:
                reasons.append("早于允许边界")
            if kind == "not_after" and day > boundary:
                reasons.append("晚于允许边界")
    return reasons


def _base_layers(mode: str) -> Dict[str, Dict[str, Any]]:
    return {
        "summary": {"mode": mode}, "evidence": {},
        "constraints": {},
        "guidance": {
            "boundary": "仅供文化信息整理与日程辅助，不构成结果保证或专业意见",
            "reality_checks": ["人员与场地", "天气与交通", "法律与合同", "健康与安全"],
        },
    }


def _apply_patch(request: Dict[str, Any]) -> Dict[str, Any]:
    """将顶层增量 patch 合并到 base_request；不修改调用方对象。"""
    if "patch" not in request:
        return copy.deepcopy(request)
    base = request.get("base_request")
    patch = request.get("patch")
    if not isinstance(base, dict) or not isinstance(patch, dict):
        raise RequestError("INVALID_PATCH", "patch 请求需要对象类型的 base_request 和 patch")
    merged = copy.deepcopy(base)
    for key, value in patch.items():
        if value is None:
            merged.pop(key, None)
        else:
            merged[key] = copy.deepcopy(value)
    merged["_patch_applied"] = True
    return merged


def _rich_summary(item: Dict[str, Any]) -> Dict[str, Any]:
    """从候选的富字段中提取民俗侧关键项，供双列对照使用。"""
    rich = item.get("rich_fields", {})
    if rich.get("status") == "skipped":
        return {"status": "skipped", "reason": "快速档不展示富字段"}
    fields = rich.get("fields", {})
    if fields.get("yi", {}).get("status") == "gated":
        return {"status": "gated", "reason": "Profile 未激活，富字段内容不参与输出"}
    def _val(key: str, field: str) -> Any:
        return fields.get(key, {}).get(field)
    yi = fields.get("yi", {}).get("items", [])
    ji = fields.get("ji", {}).get("items", [])
    return {
        "status": "available",
        "yi_preview": yi[:3],
        "ji_preview": ji[:3],
        "yi_count": len(yi),
        "ji_count": len(ji),
        "zhi_xing": _val("zhiXing", "value"),
        "tian_shen_type": fields.get("tianShenType", {}).get("tradition_label"),
        "chong": _val("chongSha", "shengXiao"),
        "xiu": _val("xiu", "name"),
        "caliber": rich.get("caliber_note"),
    }


def build_comparison(accepted: List[Dict[str, Any]], hard_constraints: List[Dict[str, Any]]) -> Dict[str, Any]:
    """候选双列对照：现实理由与民俗理由分列呈现，两类理由不得混淆。"""
    rows: List[Dict[str, Any]] = []
    for item in sorted(accepted, key=lambda x: (-x.get("score", 0), x.get("date", ""))):
        day = dt.date.fromisoformat(item["date"])
        zodiac_scan = item.get("zodiac_scan")
        reality = [f"通过全部 {len(hard_constraints)} 项硬约束"] if hard_constraints else ["未设置硬约束"]
        if item.get("weekday", {}).get("iso", 0) >= 6:
            reality.append("周末")
        folk: List[str] = []
        rich = _rich_summary(item)
        if rich.get("status") == "available":
            if rich.get("zhi_xing"):
                folk.append(f"建除{rich['zhi_xing']}日")
            if rich.get("tian_shen_type"):
                folk.append(rich["tian_shen_type"])
            if rich.get("xiu"):
                folk.append(f"{rich['xiu']}宿")
        hour = item.get("hour_advice", {})
        if hour.get("status") == "available" and hour.get("yellow_path_hours"):
            folk.append(f"黄道时 {''.join(hour['yellow_path_hours'][:3])}…（软偏好）")
        if zodiac_scan and zodiac_scan.get("clashes"):
            reality.append(zodiac_scan.get("tradition_label", "") + "（软偏好提示）")
        rows.append({
            "date": item["date"],
            "weekday": day.isoweekday(),
            "recommendation": item.get("recommendation"),
            "reality_reasons": reality,
            "folk_reasons": folk,
            "reality_note": "现实条件以场地、许可、人员、档期为准",
            "folk_note": "民俗理由按建除通书简化口径，仅供文化参考",
        })
    return {
        "columns": ["date", "weekday", "recommendation", "reality_reasons", "folk_reasons"],
        "separation_rule": "现实理由与民俗理由必须分列；民俗理由不得覆盖现实不可行",
        "rows": rows,
    }


def build_month_distribution(accepted: List[Dict[str, Any]], rejected: List[Dict[str, Any]],
                             start: dt.date, end: dt.date) -> Dict[str, Any]:
    """月份三态分布：候选、淘汰、信息不足。用于日历热力图渲染。"""
    accepted_dates = {item["date"] for item in accepted}
    rejected_map = {item["date"]: item.get("reasons", []) for item in rejected}
    cells: List[Dict[str, Any]] = []
    day = start
    while day <= end:
        key = day.isoformat()
        if key in accepted_dates:
            state, reasons = "candidate", []
        elif key in rejected_map:
            state, reasons = "rejected", rejected_map[key]
        else:
            state, reasons = "insufficient", []
        cells.append({"date": key, "state": state, "reasons": reasons})
        day += dt.timedelta(days=1)
    summary = {
        "candidate": sum(1 for c in cells if c["state"] == "candidate"),
        "rejected": sum(1 for c in cells if c["state"] == "rejected"),
        "insufficient": sum(1 for c in cells if c["state"] == "insufficient"),
    }
    return {
        "range": {"start": start.isoformat(), "end": end.isoformat()},
        "encoding_rule": "三态须同时用文字标签区分，不仅依赖颜色",
        "states": summary,
        "cells": cells,
    }


def process_request(request: Dict[str, Any]) -> Dict[str, Any]:
    mode = request.get("mode", "standard") if isinstance(request, dict) else "standard"
    mode = mode if mode in MODES else "standard"
    try:
        request = _apply_patch(request)
        patch_applied = bool(request.pop("_patch_applied", False))
        req = normalize_request(request)
        layers = _base_layers(req["mode"])
        activities, unknown_matters = parse_matters(req["matters"])
        decision: Dict[str, Any] = {"activities": activities, "unknown_matters": unknown_matters, "ranking": [], "trace": []}
        # 子类型解析：指定但无法解析时如实标注，不猜测。
        subtype_resolution: Dict[str, Any] = {"requested": req["subtype"], "resolved": None, "status": "not_requested"}
        if req["subtype"] and activities:
            parent = activities[0]
            sub = resolve_subtype(parent, req["subtype"])
            if sub:
                merged_activity = dict(parent)
                merged_activity.update({
                    "id": sub["id"], "name": sub["name"], "parent_id": sub["parent_id"],
                    "parent_name": parent["name"], "hard_constraints": list(sub["hard_constraints"]),
                    "soft_preferences": list(sub["soft_preferences"]),
                })
                activities = [merged_activity]
                subtype_resolution = {"requested": req["subtype"], "resolved": sub["id"], "resolved_name": sub["name"], "status": "resolved"}
            else:
                subtype_resolution = {"requested": req["subtype"], "resolved": None, "status": "unresolved", "reason": "子类型无法解析，按父类事项处理并声明未覆盖"}
        decision["subtype_resolution"] = subtype_resolution
        # 子类型解析后同步回写 decision，避免 decision 持有解析前的旧引用。
        decision["activities"] = activities
        if req["intent"] == "daily_query":
            fields = calendar_fields(req["date"], req["timezone"], mode=req["mode"], profile_status=req["profile_gate"]["status"])
            reasons = evaluate_constraints(req["date"], req["hard_constraints"])
            if req["avoid_zodiac"]:
                day_ganzhi = fields.get("ganzhi", {}).get("day")
                clash = zodiac_clash(req["avoid_zodiac"], day_ganzhi)
                decision["zodiac_scan"] = clash
                # 生肖相冲按软偏好处理：记录但不淘汰，不构成硬约束。
                if clash.get("status") == "available" and clash.get("clashes"):
                    fields.setdefault("guidance_notes", []).append(clash["tradition_label"] + "（软偏好提示，不作否决）")
            score, preference_trace = score_preferences(req["date"], req["soft_preferences"])
            tier = recommendation(score) if not reasons else "not_recommended"
            layers["summary"].update({"date": req["date"].isoformat(), "accepted": not reasons})
            layers["evidence"] = fields
            layers["constraints"] = {"count": len(req["hard_constraints"]), "passed": not reasons, "reasons": reasons}
            decision["ranking"] = [] if reasons else [{"rank": 1, "date": req["date"].isoformat(), "score": score, "recommendation": tier}]
            decision["trace"].append({"date": req["date"].isoformat(), "hard_constraints": {"passed": not reasons, "reasons": reasons}, "soft_preferences": preference_trace})
            if reasons:
                decision["counterfactuals"] = [{"date": req["date"].isoformat(), **minimal_counterfactual(reasons, req["hard_constraints"])}]
            status = "ok" if not reasons else "no_candidate"
        else:
            accepted, rejected = [], []
            days=[]; cursor=req["start"]
            while cursor <= req["end"]:
                days.append(cursor); cursor += dt.timedelta(days=1)
            primary_map=node_calendar_batch(days)
            day = req["start"]
            while day <= req["end"]:
                reasons = evaluate_constraints(day, req["hard_constraints"])
                item = calendar_fields(day, req["timezone"], primary_map.get(day.isoformat()), mode=req["mode"], profile_status=req["profile_gate"]["status"])
                score, preference_trace = score_preferences(day, req["soft_preferences"])
                if req["avoid_zodiac"]:
                    clash = zodiac_clash(req["avoid_zodiac"], item.get("ganzhi", {}).get("day"))
                    if clash.get("status") == "available" and clash.get("clashes"):
                        # 生肖相冲为软偏好：降低排序分并在双列对照中标注，不淘汰候选。
                        score = max(0, score - 10)
                        preference_trace = list(preference_trace) + [{"preference": "avoid_zodiac", "matched": True, "delta": -10, "note": clash["tradition_label"] + "（软偏好，不作否决）"}]
                        item["zodiac_scan"] = clash
                decision["trace"].append({"date": day.isoformat(), "hard_constraints": {"passed": not reasons, "reasons": reasons}, "soft_preferences": preference_trace})
                if reasons:
                    rejected.append({"date": day.isoformat(), "reasons": reasons})
                else:
                    item["score"] = score
                    item["recommendation"] = recommendation(score)
                    accepted.append(item)
                day += dt.timedelta(days=1)
            accepted.sort(key=lambda item: (-item["score"], item["date"]))
            decision["ranking"] = [{"rank": i + 1, "date": item["date"], "score": item["score"], "recommendation": item["recommendation"]} for i, item in enumerate(accepted)]
            decision["counterfactuals"] = [{"date": item["date"], **minimal_counterfactual(item["reasons"], req["hard_constraints"])} for item in rejected]
            # 候选双列对照：现实评价与民俗理由分列，避免两类理由混淆。
            decision["comparison"] = build_comparison(accepted, req["hard_constraints"])
            # 月份分布：三态日历数据（候选、淘汰、信息不足）。
            decision["month_distribution"] = build_month_distribution(accepted, rejected, req["start"], req["end"])
            # 多 Profile 对照：standard 及以上档位提供，原典版如实标注证据缺口。
            if req["mode"] in RICH_FIELD_MODES:
                decision["profile_comparison"] = build_profile_comparison(accepted)
            layers["summary"].update({"range": {"start": req["start"].isoformat(), "end": req["end"].isoformat()}, "candidate_count": len(accepted)})
            layers["evidence"] = {"candidates": accepted}
            layers["constraints"] = {"count": len(req["hard_constraints"]), "rejected_count": len(rejected), "rejected": rejected}
            status = "ok" if accepted else "no_candidate"
        decision["top_recommendation"] = decision["ranking"][0]["recommendation"] if decision["ranking"] else "not_recommended"
        result: Dict[str, Any] = {"status": status, "intent": req["intent"], "mode": req["mode"], "layers": layers, "decision": decision}
        if req["mode"] == "quick":
            layers["constraints"].pop("rejected", None)
        if req["mode"] == "professional":
            result["audit"] = {
                "method_version": VERSION, "raw_intent": req["raw_intent"], "canonical_intent": req["intent"],
                "legacy_mapped": req["legacy_mapped"], "legacy_zip_invoked": False,
                "profile_gate": req["profile_gate"], "matters": req["matters"],
                "patch_applied": patch_applied, "cache": {"calendar": _calendar_fields_cached.cache_info()._asdict()},
            }
        return render(result, req["mode"])
    except RequestError as exc:
        layers = _base_layers(mode)
        layers["summary"]["error"] = exc.message
        layers["guidance"]["next_step"] = "修正请求字段后重试"
        return {"status": "error", "intent": None, "mode": mode, "layers": layers, "error": {"code": exc.code, "message": exc.message}}


def main() -> int:
    parser = argparse.ArgumentParser(description="黄历择吉专业技能 P1（兼容 P0）")
    parser.add_argument("--request", help="JSON 请求；不提供时从标准输入读取")
    args = parser.parse_args()
    raw = args.request if args.request is not None else sys.stdin.read()
    try:
        request = json.loads(raw)
    except json.JSONDecodeError as exc:
        result = process_request({})
        result["error"] = {"code": "INVALID_JSON", "message": f"JSON 解析失败：{exc.msg}"}
    else:
        result = process_request(request)
    print(json.dumps(result, ensure_ascii=False, sort_keys=True, indent=2))
    return 0 if result["status"] != "error" else 2

if __name__ == "__main__":
    raise SystemExit(main())
