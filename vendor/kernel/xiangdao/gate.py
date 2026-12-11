"""表述闸门：补白、断言等级、引用完整性、禁用词、个人数据与路径泄漏。

闸门是唯一出口。命中即阻断，不做改写绕过。
"""
from __future__ import annotations

import re

from .core import Content

PATH_PATTERN = re.compile(r"(/Users/|/home/|[A-Za-z]:\\\\)")
BIRTH_PATTERN = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}")


def collect_text(plan: dict):
    texts = []
    for claim in plan.get("claims", []):
        texts.append(("claim:" + claim.get("claim_id", ""), claim.get("text", "")))
    for item in plan.get("traditional", []):
        texts.append(("traditional:" + item.get("label", ""), item.get("text", "")))
    for item in plan.get("safety", []):
        texts.append(("safety:" + item.get("name", item.get("type", "")), item.get("message", "")))
    for item in plan.get("alternatives", []):
        texts.append(("alternative:" + item.get("name", ""), item.get("reason", "")))
    for step in plan.get("flow", {}).get("steps", []):
        texts.append(("flow:" + str(step.get("seq")), f"{step.get('name', '')} {step.get('action', '')} {step.get('check', '')} {step.get('fail_signal', '')}"))
    for tool in plan.get("tools", []):
        texts.append(("tool:" + tool.get("name", ""), tool.get("use", "")))
    for material in plan.get("materials", []):
        texts.append(("material:" + material.get("name", ""), f"{material.get('role_text', '')} {material.get('taboo', '')}"))
    for text in plan.get("disclaimers", []):
        texts.append(("disclaimer", text))
    if plan.get("summary"):
        texts.append(("summary", plan["summary"].get("text", "")))
    return texts


def run_gate(plan: dict, content: Content) -> dict:
    hits = []
    words = content.rules["gate_words"]

    material_names = {m["name"] for m in content.materials}
    tool_names = {t["name"] for t in content.library["tools"] if t.get("status") == "ok"}
    form = plan.get("form", {}).get("name")
    flow = content.flow(form) if form else None
    step_names = {s["name"] for s in flow["steps"]} if flow else set()

    for material in plan.get("materials", []):
        if material["name"] not in material_names:
            hits.append({"rule": "GB-11", "detail": f"香材 {material['name']} 不在内容库内"})
    for tool in plan.get("tools", []):
        if tool["name"] not in tool_names:
            hits.append({"rule": "GB-11", "detail": f"器具 {tool['name']} 不在内容库内或为缺口项"})
    for step in plan.get("flow", {}).get("steps", []):
        if step["name"] not in step_names:
            hits.append({"rule": "GB-11", "detail": f"流程步骤 {step['name']} 不在流程库内"})

    for claim in plan.get("claims", []):
        if claim.get("layer") == "fact" and claim.get("level") not in ("L0", "L1", "L2"):
            hits.append({"rule": "GB-09", "detail": f"事实层断言 {claim.get('claim_id')} 等级为 {claim.get('level')}"})
        if not claim.get("source") or not claim.get("rule_id"):
            hits.append({"rule": "GB-10", "detail": f"断言 {claim.get('claim_id')} 缺来源或规则编号"})

    for label, text in collect_text(plan):
        for category, terms in words.items():
            for term in terms:
                if term and term in text:
                    rule = {"efficacy": "GB-01", "guarantee": "GB-02", "fatalism": "GB-03", "regulated": "GB-04", "dosage": "GB-05"}[category]
                    hits.append({"rule": rule, "detail": f"{label} 命中禁用词「{term}」"})
        if PATH_PATTERN.search(text):
            hits.append({"rule": "GB-12", "detail": f"{label} 出现本机路径"})
        if BIRTH_PATTERN.search(text):
            hits.append({"rule": "GB-12", "detail": f"{label} 出现出生时间格式串"})

    required = content.rules["disclaimers"]["general"]
    if required not in plan.get("disclaimers", []):
        hits.append({"rule": "GB-13", "detail": "缺少固定免责声明"})

    return {"passed": not hits, "hits": hits}
