"""编排入口：校验请求、校准、取线索、融合、闸门、出稿。

对外只返回方案与脱敏留痕，不返回也不记录出生数据原文。
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime

from .adapters import almanac_line, bazi_line, natal_line, yijing_line, ziwei_line, zodiac_line, birth_key
from .i18n import translate_plan
from .narrate import apply_narrative, narrate
from .core import Content, calibrate
from .fusion import arbitrate, build_iiv, compose
from .gate import run_gate

HIGH_RISK_TERMS = ("治病", "病", "投资", "股票", "基金", "官司", "诉讼", "离婚", "结婚", "诊断", "用药")


def validate_request(req: dict):
    errors = []
    birth = req.get("birth") or {}
    for key in ("datetime", "timezone"):
        if not birth.get(key):
            errors.append(f"birth.{key} 必填")
    if birth.get("datetime"):
        try:
            datetime.fromisoformat(birth["datetime"])
        except ValueError:
            errors.append("birth.datetime 需为 ISO 8601")
    if not req.get("use_date"):
        errors.append("use_date 必填")
    else:
        try:
            datetime.strptime(req["use_date"], "%Y-%m-%d")
        except ValueError:
            errors.append("use_date 需为 YYYY-MM-DD")
    if not req.get("scene"):
        errors.append("scene 必填")
    if req.get("use_hour") is not None and not (0 <= int(req["use_hour"]) <= 23):
        errors.append("use_hour 需在 0 至 23 之间")
    return errors


def plan_id_for(req: dict) -> str:
    birth = req.get("birth") or {}
    raw = json.dumps(
        {
            "birth_key": birth_key(birth) if birth.get("datetime") else "",
            "use_date": req.get("use_date"),
            "use_hour": req.get("use_hour"),
            "scene": req.get("scene"),
            "duration_min": req.get("duration_min"),
            "tools": sorted(req.get("available_tools") or []),
            "materials": sorted(req.get("avoid_materials") or []),
            "channel": req.get("channel", "public"),
            "minor": bool(req.get("is_minor", False)),
        },
        sort_keys=True,
        ensure_ascii=False,
    )
    return "p_" + hashlib.sha256(raw.encode("utf-8")).hexdigest()[:12]


def redact_for_store(plan: dict) -> dict:
    stored = json.loads(json.dumps(plan, ensure_ascii=False))
    cal = stored.get("calibration") or {}
    for key in ("clock", "true_solar"):
        if cal.get(key):
            cal[key] = cal[key][:10]
    return stored


def prepare(req: dict) -> dict:
    errors = validate_request(req)
    if errors:
        return {"status": "invalid", "errors": errors}

    if req.get("channel", "public") == "public" and not req.get("consent"):
        return {"status": "refused", "reason": "consent_required", "messages": ["对外服务需先确认个人信息处理告知"], "plan_id": plan_id_for(req)}

    content = Content()
    audience = req.get("audience") or {}
    refuse = [a for a in content.library["avoid"]["audiences"] if audience.get(a["key"])]
    if refuse:
        return {
            "status": "refused",
            "reason": "sensitive_audience",
            "messages": [a["message"] for a in refuse],
            "plan_id": plan_id_for(req),
        }

    birth = req["birth"]
    minor = bool(req.get("is_minor", False))
    calibration = calibrate(
        birth["datetime"],
        birth["timezone"],
        birth.get("longitude"),
        birth.get("day_boundary", "early_zi"),
    )
    use_date = req["use_date"]
    use_year = int(use_date[:4])

    lines = [almanac_line(use_date, birth["timezone"])]
    if not minor:
        lines.append(bazi_line(birth, calibration, use_year))
        lines.append(ziwei_line(birth, calibration, use_date))
        lines.append(zodiac_line(birth, use_date))
        lines.append(yijing_line(birth, use_date, req.get("use_hour"), req["scene"], req.get("question")))
        if req.get("include_natal", True):
            lines.append(natal_line(birth, calibration, use_date))
    else:
        lines[0].warnings.append("未成年人严格模式：不做性格与运势判断，只用当日历法与用香事实")

    if not any(env.status in ("ok", "degraded") for env in lines):
        return {"status": "failed", "reason": "all_lines_failed", "lines": [e.to_dict() for e in lines], "plan_id": plan_id_for(req)}

    iiv = build_iiv(content, lines, req)
    if iiv["scene"]["canonical"] is None:
        return {"status": "invalid", "errors": [iiv["scene"]["note"] or "未知场景"], "plan_id": plan_id_for(req)}
    if minor:
        iiv["traditional_disabled"] = True
    arbitration = arbitrate(iiv, lines)
    plan = compose(content, req, calibration, lines, iiv, arbitration, plan_id_for(req))
    if minor:
        plan["traditional"] = []
        plan["input_summary"]["minor"] = True
    return {"status": "ready", "plan": plan, "lines": lines, "content": content, "calibration": calibration}


def finalize(prepared: dict, req: dict) -> dict:
    plan = prepared["plan"]
    content = prepared["content"]
    lines = prepared["lines"]
    arbitration = plan["arbitration"]
    if req.get("narrate"):
        plan = apply_narrative(plan, narrate(plan, content, client=req.get("_narrate_client")))
    gate = run_gate(plan, content)
    plan["gate"] = gate
    plan["status"] = "delivered" if gate["passed"] else "blocked"
    if plan["status"] == "delivered" and req.get("lang") and req["lang"] != "zh":
        plan = translate_plan(plan, req["lang"])
    plan["audit"] = {
        "trace_id": plan["plan_id"],
        "lines": [{"line": e.line, "status": e.status, "elapsed_ms": e.elapsed_ms} for e in lines],
        "rule_ids": sorted({c.get("rule_id") for c in plan.get("claims", []) if c.get("rule_id")}),
        "gate_hits": gate["hits"],
        "weights_version": arbitration["weights_version"],
        "confidence": arbitration["confidence"],
    }
    return plan


def generate(req: dict) -> dict:
    prepared = prepare(req)
    if prepared.get("status") != "ready":
        return prepared
    return finalize(prepared, req)
