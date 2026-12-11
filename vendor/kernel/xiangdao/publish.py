"""平台改写器：把方案文本改成可外发的物料文案。

产品内输出完整呈现命理与民俗术语；本模块只服务对外物料，按渠道词表改写或删除。
无法改写的词一律阻断外发，交人工处理。
"""
from __future__ import annotations

CHANNEL_CATEGORIES = {
    "douyin": ["封建迷信", "医疗功效", "极限绝对化", "诱导营销", "导流"],
    "xiaohongshu": ["封建迷信", "医疗功效", "极限绝对化", "权威虚假背书", "诱导营销", "导流"],
    "wechat": ["医疗功效", "极限绝对化"],
    "generic": ["封建迷信", "医疗功效", "极限绝对化", "权威虚假背书", "诱导营销", "导流"],
}
BLOCK_CATEGORIES = {"导流"}


def _split_terms(value: str):
    return [t.strip() for t in str(value).replace("、", ",").replace("，", ",").split(",") if t.strip()]


def build_rules(content):
    replacement = {}
    for row in content.extracted.get("live_banned", []):
        term = (row.get("禁用") or "").strip()
        alt = (row.get("替代") or "").strip()
        if term and alt:
            replacement[term] = alt
    categorized = {}
    for row in content.extracted.get("platform_banned", []):
        category = (row.get("类别") or "").strip()
        for term in _split_terms(row.get("禁用", "")):
            categorized.setdefault(term, category)
    allow_forbid = content.extracted.get("platform_allow_forbid", [])
    for row in allow_forbid:
        allowed = _split_terms(row.get("可用（传统祝福寓意）", ""))
        for term in _split_terms(row.get("违规（玄学功效承诺）", "")):
            categorized.setdefault(term, "封建迷信")
            if allowed and term not in replacement:
                replacement[term] = allowed[0]
    return {"replacement": replacement, "categorized": categorized, "allow_forbid": allow_forbid}


def plan_to_text(plan: dict) -> str:
    parts = [plan["summary"]["text"]]
    parts.append("品种：" + "；".join(f"{m['role']}位{m['name']}" for m in plan["materials"]))
    parts.append(f"方式：{plan['form']['name']}")
    parts.append("器具：" + "、".join(t["name"] for t in plan["tools"] if t["necessity"] == "required"))
    parts.append("流程：" + "；".join(f"{s['seq']}.{s['name']}" for s in plan["flow"]["steps"]))
    if plan.get("traditional"):
        parts.append("传统文化解读：" + "；".join(t["text"] for t in plan["traditional"]))
    parts.extend(plan.get("disclaimers", []))
    return "\n".join(parts)


def publish_text(text: str, channel: str, content) -> dict:
    rules = build_rules(content)
    categories = CHANNEL_CATEGORIES.get(channel, CHANNEL_CATEGORIES["generic"])
    replacement = rules["replacement"]
    categorized = rules["categorized"]
    replacements, removed, blocked = [], [], []
    out = text
    for term, category in sorted(categorized.items(), key=lambda kv: -len(kv[0])):
        if category not in categories or term not in out:
            continue
        if category in BLOCK_CATEGORIES:
            blocked.append({"term": term, "category": category, "reason": "导流类词无合规替代，需人工处理"})
            continue
        if term in replacement:
            out = out.replace(term, replacement[term])
            replacements.append({"term": term, "replacement": replacement[term], "category": category})
        else:
            out = out.replace(term, "")
            removed.append({"term": term, "category": category})
    for term, alt in sorted(replacement.items(), key=lambda kv: -len(kv[0])):
        if term in out:
            out = out.replace(term, alt)
            replacements.append({"term": term, "replacement": alt, "category": "直播禁用词表"})
    for category, terms in content.rules["gate_words"].items():
        for term in terms:
            if term and term in out:
                blocked.append({"term": term, "category": category, "reason": "闸门禁用词，改写器不负责绕过"})
    status = "blocked" if blocked else "ok"
    return {
        "status": status,
        "channel": channel,
        "text": out,
        "replacements": replacements,
        "removed": removed,
        "blocked_terms": blocked,
        "note": "改写只服务对外物料；产品内输出完整呈现命理与民俗术语",
    }
