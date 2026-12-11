#!/usr/bin/env python3
"""P1 三档渲染器。作者：小浣熊肖恩。"""
from __future__ import annotations
from typing import Any, Dict

def render(result: Dict[str, Any], mode: str) -> Dict[str, Any]:
    layers = result["layers"]
    decision = result.get("decision", {})
    if mode == "quick":
        layers["summary"]["recommendation"] = decision.get("top_recommendation")
        layers["guidance"]["rendering"] = "quick"
        decision.pop("trace", None)
    elif mode == "standard":
        layers["guidance"]["rendering"] = "standard"
    else:
        layers["guidance"]["rendering"] = "professional"
        result.setdefault("audit", {})["decision_trace_available"] = bool(decision.get("trace"))
    return result
