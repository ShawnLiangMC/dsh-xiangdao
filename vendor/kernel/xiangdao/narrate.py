"""受约束模型编排：模型只写叙述，不写事实。

约束由三道机器校验 enforce：结构与长度、名称越界（不得提到候选集合外的香材与缺口器具）、
数字越界（百分比必须落在已选香材的占比区间内）。任何一道不过就回退到规则文案。
引用、等级与规则编号一律由编排层回填，模型不写。
"""
from __future__ import annotations

import json
import os
import re
import urllib.request

PROMPT_VERSION = "narrate-v1"
MAX_SUMMARY = 120
MAX_TRADITIONAL = 160
MAX_FLOW_INTRO = 120
PERCENT = re.compile(r"(\d+)\s*%")
BIRTH_PATTERN = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}")
PATH_PATTERN = re.compile(r"(/Users/|/home/|[A-Za-z]:\\\\)")

EXTRA_MATERIAL_NAMES = (
    "艾", "佩兰", "薄荷", "当归", "人参", "柏叶", "侧柏叶", "藁本", "苍耳子", "麦冬",
    "鸡舌香", "郁金", "楠木皮", "枣膏", "冰片", "龙脑", "麝香", "苏合香", "安息香", "甲香",
    "乳香", "没药", "降真香", "沉香", "檀香", "丁香", "甘松", "桂花", "零陵香", "藿香",
    "茴香", "辛夷", "白芷", "玄参", "柏子仁", "排草", "炼蜜", "榆皮面", "白芨",
)

SYSTEM_PROMPT = """你是司香，中国香与传统历法命理文化顾问。
你只能使用输入中给出的事实与候选集合写作，不得新增香材、器具、步骤、数字或出处。
不得给出疗效、结果保证、绝对化断言、宿命恐吓、剂量或购买建议。
命理与民俗内容按中国传统文化解读呈现，不作预测或功效承诺。
输出必须是 JSON，字段为 summary、traditional、flow_intro。
summary 与 flow_intro 为字符串；traditional 为数组，元素为 {index, text}，index 必须对应输入中的传统解读条目序号。"""


def build_payload(plan: dict) -> dict:
    return {
        "scene": plan["input_summary"]["canonical_scene"],
        "use_date": plan["input_summary"]["use_date"],
        "season": plan["iiv"]["season"]["value"],
        "form": plan["form"]["name"],
        "materials": [
            {"role": m["role"], "name": m["name"], "ratio": m["ratio"], "nature": m["nature"], "tastes": m["tastes"]}
            for m in plan["materials"]
        ],
        "tools": [t["name"] for t in plan["tools"] if t["necessity"] == "required"],
        "flow": [{"seq": s["seq"], "name": s["name"], "duration_min": s["duration_min"]} for s in plan["flow"]["steps"]],
        "facts": [{"id": c["claim_id"], "level": c["level"], "text": c["text"]} for c in plan["claims"]],
        "traditional": [{"index": i, "label": t["label"], "text": t["text"]} for i, t in enumerate(plan["traditional"])],
        "hour_advice": [h["hour"] for h in plan["iiv"]["hour"]["advice"][:4]],
    }


def call_openai_compatible(messages, timeout=20.0):
    base = os.environ.get("XIANGDAO_LLM_BASE_URL")
    key = os.environ.get("XIANGDAO_LLM_API_KEY")
    model = os.environ.get("XIANGDAO_LLM_MODEL")
    if not (base and key and model):
        return False, {"code": "E_NO_MODEL", "message": "未配置 XIANGDAO_LLM_BASE_URL、XIANGDAO_LLM_API_KEY 或 XIANGDAO_LLM_MODEL"}
    body = json.dumps({"model": model, "temperature": 0, "response_format": {"type": "json_object"}, "messages": messages}, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(base.rstrip("/") + "/chat/completions", data=body, method="POST")
    req.add_header("content-type", "application/json")
    req.add_header("authorization", f"Bearer {key}")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except Exception as exc:
        return False, {"code": "E_MODEL_CALL", "message": str(exc)[:300]}
    try:
        return True, data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        return False, {"code": "E_MODEL_SHAPE", "message": "响应缺少 choices[0].message.content"}


def validate(raw, plan: dict, content) -> tuple[bool, list, dict]:
    errors = []
    try:
        data = json.loads(raw) if isinstance(raw, str) else raw
    except json.JSONDecodeError:
        return False, ["模型输出不是合法 JSON"], {}
    if not isinstance(data, dict):
        return False, ["模型输出不是对象"], {}
    summary = data.get("summary")
    flow_intro = data.get("flow_intro")
    traditional = data.get("traditional")
    if not isinstance(summary, str) or not summary.strip():
        errors.append("summary 缺失或非字符串")
    if not isinstance(flow_intro, str) or not flow_intro.strip():
        errors.append("flow_intro 缺失或非字符串")
    if not isinstance(traditional, list):
        errors.append("traditional 缺失或非数组")
    if errors:
        return False, errors, {}
    if len(summary) > MAX_SUMMARY:
        errors.append(f"summary 超过 {MAX_SUMMARY} 字")
    if len(flow_intro) > MAX_FLOW_INTRO:
        errors.append(f"flow_intro 超过 {MAX_FLOW_INTRO} 字")

    entries = [("summary", summary, None), ("flow_intro", flow_intro, None)]
    indices = []
    for item in traditional:
        if not isinstance(item, dict) or not isinstance(item.get("text"), str):
            errors.append("traditional 元素结构错误")
            continue
        if not isinstance(item.get("index"), int) or not (0 <= item["index"] < len(plan["traditional"])):
            errors.append("traditional 的 index 越界")
            continue
        if len(item["text"]) > MAX_TRADITIONAL:
            errors.append(f"traditional 第 {item['index']} 条超过 {MAX_TRADITIONAL} 字")
        indices.append(item["index"])
        entries.append((f"traditional[{item['index']}]", item["text"], plan["traditional"][item["index"]].get("text", "")))
    expected = list(range(len(plan["traditional"])))
    if len(indices) != len(set(indices)):
        errors.append("traditional 出现重复 index")
    elif sorted(indices) != expected:
        errors.append("traditional 未覆盖全部条目")

    selected = {m["name"] for m in plan["materials"]}
    gap_tools = {t["name"] for t in content.gap_tools()}
    forbidden = (set(EXTRA_MATERIAL_NAMES) - selected) | gap_tools | {"麝香（天然）", "龙脑（天然冰片）"}
    allowed_percent = set()
    ratios = {}
    for m in plan["materials"]:
        lo, hi = m["ratio"]
        ratios[m["name"]] = (int(lo * 100), int(hi * 100))
        allowed_percent.update(range(int(lo * 100), int(hi * 100) + 1))

    def mentioned_positions(text):
        found = []
        for name in sorted(ratios, key=len, reverse=True):
            start = 0
            while True:
                idx = text.find(name, start)
                if idx < 0:
                    break
                found.append((idx, name))
                start = idx + len(name)
        return sorted(found)

    words = content.rules["gate_words"]
    for label, text, source_text in entries:
        for term in forbidden:
            if term and term in text:
                errors.append(f"{label} 提到候选集合外的名称「{term}」")
        for category, terms in words.items():
            for term in terms:
                if term and term in text:
                    errors.append(f"{label} 命中禁用词「{term}」（{category}）")
        if source_text is None:
            positions = mentioned_positions(text)
            for match in PERCENT.finditer(text):
                value = int(match.group(1))
                preceding = [p for p in positions if p[0] < match.start()]
                if preceding:
                    name = preceding[-1][1]
                    lo, hi = ratios[name]
                    if not (lo <= value <= hi):
                        errors.append(f"{label} 的「{name}」占比 {value}% 不在该香材占比区间内（百分比越界）")
                elif value not in allowed_percent:
                    errors.append(f"{label} 的百分比 {value}% 不在已选香材占比区间内")
        else:
            source_percents = set(PERCENT.findall(source_text))
            for value in PERCENT.findall(text):
                if value not in source_percents:
                    errors.append(f"{label} 引入原条目没有的百分比 {value}%")
        if BIRTH_PATTERN.search(text):
            errors.append("出现出生时间格式串")
        if PATH_PATTERN.search(text):
            errors.append("出现本机路径")

    if errors:
        return False, errors, {}
    return True, [], {"summary": summary.strip(), "flow_intro": flow_intro.strip(), "traditional": traditional}


def narrate(plan: dict, content, client=None) -> dict:
    payload = build_payload(plan)
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
    ]
    caller = client or call_openai_compatible
    ok, raw = caller(messages)
    if not ok:
        return {"source": "rules", "prompt_version": PROMPT_VERSION, "fallback_reason": raw}
    valid, errors, narrative = validate(raw, plan, content)
    if not valid:
        return {"source": "rules", "prompt_version": PROMPT_VERSION, "fallback_reason": {"code": "E_NARRATIVE_INVALID", "errors": errors}}
    return {"source": "model", "prompt_version": PROMPT_VERSION, "narrative": narrative}


def apply_narrative(plan: dict, result: dict) -> dict:
    plan["narrative"] = {"source": result["source"], "prompt_version": result["prompt_version"]}
    if result.get("fallback_reason"):
        plan["narrative"]["fallback_reason"] = result["fallback_reason"]
    if result["source"] != "model":
        return plan
    narrative = result["narrative"]
    plan["summary"]["text"] = narrative["summary"]
    plan["summary"]["source"] = "模型受约束编排，事实与候选由规则给出"
    plan["flow"]["intro"] = narrative["flow_intro"]
    for item in narrative["traditional"]:
        plan["traditional"][item["index"]]["text"] = item["text"]
        plan["traditional"][item["index"]]["source"] = "模型受约束编排，原条目依据见 label 与 level"
    return plan
