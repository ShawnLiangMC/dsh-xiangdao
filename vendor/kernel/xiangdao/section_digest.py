"""各节的通俗解读：像黄历的「今日解读」一样，给每一节一个普通人能看懂的说明。

解读要做三件事：把专业结论翻译成人话、贴近用户本人、给出今天可以照做的动作。
术语解释来自 content/plain_terms.json，免责句来自各技能包红线；数值与结论仍以依据行为准。
"""
from __future__ import annotations

import json
import re
from pathlib import Path

CONTENT = Path(__file__).resolve().parent.parent / "content"
TERM_SOURCE = "content/plain_terms.json 术语通俗解释"
RULE_SOURCE = "本产品按判级与结构给行动建议"

BAZI_DISCLAIMER = "八字是传统文化解释工具，不证明预测效力；不用于医疗、投资、法律、招聘、信贷、保险、教育分流等高影响决定。"
ZIWEI_DISCLAIMER = "紫微斗数属传统文化研究工具，仅供自我认知与学习参考，不构成医疗、法律、投资、婚姻或其他专业建议。"
ZODIAC_DISCLAIMER = "以上为占星娱乐性质的倾向解读，不构成医疗、投资、法律或人生决策建议。"
INCENSE_DISCLAIMER = "香品推荐是传统文化与生活方式参考，不构成医疗建议；身体不适请就医。"

ELEMENT_IMAGE = {"木": "大树", "火": "火苗", "土": "大地", "金": "金属", "水": "水"}
DIMENSION_ASPECT = {"overall": "整体节奏", "love": "关系沟通", "career": "工作推进", "wealth": "收支安排", "health": "身体作息"}
PHASE_PACE = {
    "新月": "适合开始，不急着求结果",
    "蛾眉月": "刚起势，适合小步推进",
    "上弦月": "推进到一半，适合坚持",
    "盈凸月": "接近圆满，适合把收尾准备好",
    "满月": "事情容易到顶，先看清全貌再动",
    "亏凸月": "开始回落，适合整理",
    "下弦月": "适合收尾和放下",
    "残月": "适合休整，不宜开新局",
}
TERM_ALIAS = {"真太阳时校正": "真太阳时", "用香日月相": "月相", "今日五维度": None}

_cache: dict = {}


def _terms() -> dict:
    if "terms" not in _cache:
        path = CONTENT / "plain_terms.json"
        _cache["terms"] = json.loads(path.read_text(encoding="utf-8")).get("terms", {}) if path.is_file() else {}
    return _cache["terms"]


def _gloss(name):
    key = TERM_ALIAS.get(name, name)
    return _terms().get(key) if key else None


def _map(items):
    return {i.get("label"): i.get("value") for i in items or []}


def _block(label, lead="", lines=None, text="", level="L2", source=TERM_SOURCE):
    block = {"label": label, "level": level, "source": source}
    if lead:
        block["lead"] = lead
    if text:
        block["text"] = text
    if lines:
        block["lines"] = [line for line in lines if line]
    return block


def _term_lines(data, names, limit=3):
    lines = []
    for name in names:
        value = data.get(name)
        if not value:
            continue
        note = _gloss(name)
        text = str(value)
        prefix = "" if text.startswith(name) else f"{name}："
        lines.append(prefix + text + (f"。{note}" if note else ""))
        if len(lines) >= limit:
            break
    return lines


def _element_of(text):
    match = re.search(r"[（(]([木火土金水])", str(text or ""))
    return match.group(1) if match else ""


def bazi_digest(items):
    data = _map(items)
    blocks = []
    day_master = str(data.get("日主") or "")
    element = _element_of(day_master)
    if day_master:
        text = f"日主是{day_master}，这是八字里代表你自己的那个字。"
        if element:
            text += f"传统上把{element}属性比作{ELEMENT_IMAGE.get(element, '这一类')}。"
        blocks.append(_block("你的日主", text=text))

    strength = str(data.get("日主强弱") or "")
    level = strength.split("（")[0].strip() if strength else ""
    counts = str(data.get("五行分布") or "")
    parsed = {m.group(1): int(m.group(2)) for m in re.finditer(r"([木火土金水])(\d+)", counts)}
    lines = []
    if strength:
        hint = {"偏弱": "意思是成长需要的养分相对少一些，容易累，宜稳不宜猛。", "偏强": "底气足一些，适合主动推进，但别硬碰硬。", "中和": "强弱比较均衡，按自己的节奏来就好。"}.get(level, "")
        lines.append(f"日主强弱：{strength}。{hint}")
    low = ""
    if parsed:
        top = max(parsed, key=parsed.get)
        low = min(parsed, key=parsed.get)
        lines.append(f"五行分布：{counts}。最多的是{top}，最少的是{low}；传统上会想补一点{low}，用香那一节会落到具体香材。")
    if lines:
        blocks.append(_block("你的底气与结构", lines=lines))

    actions = []
    if level == "偏弱":
        actions.append("今天别硬扛：把事情拆小，先做能掌控的部分。")
    elif level == "偏强":
        actions.append("今天可以主动推进想做的事，但给意外留余地。")
    elif level == "中和":
        actions.append("今天按自己的节奏来，不用刻意加速或放慢。")
    if low:
        actions.append(f"想图个平衡，生活里可以多一点{low}属性的东西；这只是传统说法，不影响健康。")
    if data.get("流年"):
        actions.append(f"今年是{data['流年']}，传统上用来看这一年和命盘的关系，只作参考，别当结果。")
    if actions:
        blocks.append(_block("今天可以怎么做", lines=actions, level="L3", source=RULE_SOURCE))

    relation = _term_lines(data, ("十神", "藏干", "旬空", "干支关系"))
    if relation:
        blocks.append(_block("这些名词怎么读", lines=relation))
    blocks.append(_block("说明", text=BAZI_DISCLAIMER, level="L1", source="八字技能红线第 1、8 条"))
    return blocks


def ziwei_digest(items):
    data = _map(items)
    blocks = []
    core = _term_lines(data, ("命宫", "身宫", "五行局"))
    if core:
        core.append("命宫是传统上描述你底色的位置，身宫是后天着力点；它们说的是倾向，不是定论。")
        blocks.append(_block("命盘在说什么", lines=core))
    stage = _term_lines(data, ("生年四化", "大限", "飞化链"))
    if stage:
        stage.append("这些是阶段标签，不是事件预告。")
        blocks.append(_block("现在这段时期", lines=stage))
    natal = _term_lines(data, ("本命盘", "逆行", "用香日月相"))
    if natal:
        blocks.append(_block("本命盘与月相", lines=natal))

    actions = []
    phase_text = str(data.get("用香日月相") or "")
    phase = phase_text.split("（")[0].strip()
    if phase and PHASE_PACE.get(phase):
        actions.append(f"今天{phase}：{PHASE_PACE[phase]}。")
    confidence = str(data.get("置信度") or "")
    if "低" in confidence:
        actions.append("置信度低说明存在流派分歧或时辰精度不足：今天别把命盘结论当定论，重要决定结合现实条件。")
    else:
        actions.append("命盘反映的是倾向与可能性，不是既定结局；重要决定还是要看现实条件。")
    blocks.append(_block("今天可以怎么做", lines=actions, level="L3", source=RULE_SOURCE))

    calib = [f"{name}：{data[name]}" for name in ("口径", "置信度") if data.get(name)]
    if calib:
        blocks.append(_block("口径与把握", lines=calib, source="lib/chart.js calibration 与 lib/confidence.py"))
    blocks.append(_block("说明", text=ZIWEI_DISCLAIMER, level="L1", source="紫微技能边界与免责"))
    return blocks


def zodiac_digest(items, payload):
    from .readings import DIMENSION_CN, TIER_CN

    data = _map(items)
    blocks = []
    tags = [f"{name}：{data[name]}" for name in ("星座", "生肖", "本命宿") if data.get(name)]
    if tags:
        tags.append("这三套是并行的传统标签，描述古人对先天禀赋的想象，不是性格定论，别用它给自己设限。")
        blocks.append(_block("传统上怎么描述你", lines=tags, source="knowledge/zodiac-elements.json 与 engine/scripts/mansion_compat.py"))

    fortune = (payload or {}).get("fortune") or {}
    dims = fortune.get("dimensions") or []
    if dims:
        ranked = sorted(dims, key=lambda d: d.get("score") or 0, reverse=True)
        top, low = ranked[0], ranked[-1]
        tier = TIER_CN.get(fortune.get("tier"), fortune.get("tier"))
        top_name = DIMENSION_CN.get(top.get("key"), top.get("key"))
        low_name = DIMENSION_CN.get(low.get("key"), low.get("key"))
        top_aspect = DIMENSION_ASPECT.get(top.get("key"), top_name)
        low_aspect = DIMENSION_ASPECT.get(low.get("key"), low_name)
        blocks.append(_block(
            "今天你的状态",
            lines=[
                f"今天{top_name}最足（{top.get('score')}），{low_name}最弱（{low.get('score')}）；合计 {fortune.get('scoreTotal')}，档位 {tier}。",
                f"要紧的事可以放在{top_aspect}上；{low_aspect}先放一放，别硬撑。",
                "五维度是引擎算出的倾向分，不是吉凶定论，也不决定你今天必须做什么。",
            ],
            source="engine/scripts/fortune_engine.py",
        ))
    if data.get("幸运指南"):
        blocks.append(_block(
            "今天可以借力的",
            lines=[f"{data['幸运指南']}。", "想图个顺，可以把其中偏顺的时段留给你最在意的那件事；方位只是民俗参考。"],
            source="engine/scripts/fortune_engine.py luckyGuide",
        ))
    blocks.append(_block("说明", text=ZODIAC_DISCLAIMER, level="L1", source="星座技能固定声明"))
    return blocks


def incense_digest(plan):
    products = plan.get("products") or {}
    primary = products.get("primary") or {}
    blocks = []
    lines = []
    summary = (plan.get("summary") or {}).get("text")
    if summary:
        lines.append(f"今日香意：{summary}")
    if primary.get("name"):
        lines.append(f"主推{primary['name']}，构成是{primary.get('composition')}，用在{primary.get('form')}。")
    if lines:
        blocks.append(_block("为什么是这款香", lines=lines, source="本产品按规则生成"))

    steps = (plan.get("flow") or {}).get("steps") or []
    start = []
    if steps:
        first = steps[0]
        start.append(f"从「{first.get('name')}」开始：{first.get('action')}（约 {first.get('duration_min')} 分钟）")
    hours = ((plan.get("iiv") or {}).get("hour") or {}).get("advice") or []
    good = [f"{h.get('hour')}时" for h in hours[:3] if h.get("hour")]
    if good:
        start.append("点香可以挑传统上偏顺的时段：" + "、".join(good) + "；不方便就按你的时间来。")
    start.append("点一支就够，别过量；香气是背景，不是主角。")
    blocks.append(_block("今天怎么开始", lines=start, level="L3", source=RULE_SOURCE))

    if steps:
        blocks.append(_block(
            "完整流程",
            lines=[f"{step.get('seq')}. {step.get('name')}（{step.get('duration_min')} 分钟）" for step in steps[:6]],
            source=(plan.get("flow") or {}).get("source") or "流程库",
        ))
    safety = [s.get("message") for s in plan.get("safety") or [] if s.get("message")]
    if safety:
        blocks.append(_block("注意", lines=safety[:4], source="安全边界与香材禁忌"))
    blocks.append(_block("说明", text=INCENSE_DISCLAIMER, level="L1", source="香道技能红线"))
    return blocks
