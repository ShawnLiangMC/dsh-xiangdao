"""黄历依据的通俗解读：把通书字段翻译成普通人能看懂的几句话。

只做展示，不做决策。术语解释来自技能包术语白话库（状态 pending_review），
宜忌归类为本产品整理，两者都不改变依据本身。
"""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

CONTENT = Path(__file__).resolve().parent.parent / "content"
CATEGORY_ORDER = (
    "安顿住处", "动土修造", "敬神祈愿", "婚嫁礼俗", "丧仪",
    "社交出行", "商业财务", "劳作生产", "日常修饰", "医疗", "其他",
)
MEDICAL_TERMS = {"治病", "求医", "针灸", "服药", "疗病"}
HORROR_WORDS = ("血光", "诸事不宜", "灾祸", "必有", "注定")
LEVEL_WORDS = ("大凶",)
MAX_LINES = 6
PLAIN_SOURCE = "建除通书简化口径；归类为本产品整理"
GLOSSARY_SOURCE = "建除通书简化口径；术语解释来自技能包术语白话库（pending_review，只作展示）"

_cache: dict = {}


def _load(name: str, key: str) -> dict:
    if key not in _cache:
        path = CONTENT / name
        _cache[key] = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    return _cache[key]


def _alias_table() -> dict:
    if "alias" not in _cache:
        table = {}
        for row in _load("almanac_glossary.json", "glossary").get("terms", []):
            for name in [row.get("term")] + list(row.get("aliases") or []):
                if name:
                    table.setdefault(str(name), row)
        _cache["alias"] = table
    return _cache["alias"]


def gloss(name):
    row = _alias_table().get(str(name))
    return (row or {}).get("modern_reading")


def plain() -> dict:
    return _load("almanac_plain.json", "plain")


def _values(fields: dict, key: str) -> list:
    field = fields.get(key) or {}
    value = field.get("items") or field.get("value") or field.get("name")
    if isinstance(value, list):
        return [str(v).strip() for v in value if str(v).strip()]
    if isinstance(value, str):
        return [v.strip() for v in value.replace("、", ",").split(",") if v.strip()]
    return []


def _scalar(fields: dict, key: str) -> str:
    field = fields.get(key) or {}
    value = field.get("value") or field.get("name") or field.get("items")
    if isinstance(value, list):
        return "、".join(str(v) for v in value)
    return str(value) if value else ""


def _days_between(start, end):
    try:
        return (dt.date.fromisoformat(str(end)) - dt.date.fromisoformat(str(start))).days
    except (TypeError, ValueError):
        return None


def _group(terms: list) -> list:
    mapping = plain().get("category_map") or {}
    groups: dict = {}
    for term in terms:
        groups.setdefault(mapping.get(term, "其他"), []).append(term)
    return [(category, groups[category]) for category in CATEGORY_ORDER if category in groups]


def _lines(terms: list) -> list:
    categories = plain().get("categories") or {}
    lines = []
    for category, items in _group(terms):
        note = categories.get(category, "")
        lines.append(f"{category}（{'、'.join(items)}）" + (f"：{note}" if note else ""))
    return lines


def _block(label: str, lead: str = "", lines=None, text: str = "", level: str = "L2", source: str = PLAIN_SOURCE) -> dict:
    block = {"label": label, "level": level, "source": source}
    if lead:
        block["lead"] = lead
    if text:
        block["text"] = text
    if lines:
        block["lines"] = list(lines)[:MAX_LINES]
        if len(lines) > MAX_LINES:
            block["more"] = len(lines) - MAX_LINES
    return block


def almanac_digest(evidence: dict, use_date: str | None = None) -> list:
    if not evidence:
        return []
    fields = ((evidence.get("rich_fields") or {}).get("fields")) or {}
    ganzhi = evidence.get("ganzhi") or {}
    lunar = evidence.get("lunar") or {}
    terms = evidence.get("solar_terms") or {}
    special = plain().get("special") or {}
    today = use_date or evidence.get("date")
    blocks = []

    day_text = ""
    if lunar:
        day_text = f"农历{lunar.get('yearCn')}年{lunar.get('monthCn')}月{lunar.get('dayCn')}"
    if ganzhi.get("day"):
        day_text += f"，干支{ganzhi['day']}日"
    if terms.get("nextName"):
        gap = _days_between(today, terms.get("nextDate"))
        day_text += f"。下一个节气是{terms.get('nextName')}（{terms.get('nextDate')}）"
        if gap is not None and gap >= 0:
            day_text += f"，还有 {gap} 天"
    if day_text:
        blocks.append(_block("今天的日子", text=day_text.rstrip("。") + "。", level="L1", source="内嵌历法内核"))

    yi = _values(fields, "yi")
    if yi:
        lead = "传统上说的宜：宜是倾向提示，不是许可，也不保证结果。"
        if yi == ["无"]:
            blocks.append(_block("适合做什么", lead=lead, text=special.get("无", "")))
        else:
            blocks.append(_block("适合做什么", lead=lead, lines=_lines(yi)))

    ji = _values(fields, "ji")
    if ji:
        lead = "传统上说的忌：忌是提醒，不是禁令，换件事做往往就合适了。"
        notes = [special[t] for t in ji if t in special]
        rest = [t for t in ji if t not in special]
        lines = _lines(rest)
        if any(t in MEDICAL_TERMS for t in ji) and not any(line.startswith("医疗（") for line in lines):
            notes.append("治病类条目只是传统说法，身体不适请随时就医、遵医嘱。")
        blocks.append(_block("不建议做什么", lead=lead + "".join(notes), lines=lines))

    pace = []
    zhi = _scalar(fields, "zhiXing")
    if zhi:
        note = gloss(zhi) or gloss(f"{zhi}日")
        pace.append(f"建除十二神为「{zhi}」" + (f"：{note}" if note else ""))
    tian = _scalar(fields, "tianShen")
    tian_type = _scalar(fields, "tianShenType")
    if tian:
        if tian_type == "黑道":
            pace.append(f"值神「{tian}」属黑道：偏慎，宜做内务整理；本意是今天别硬推，不是倒霉。")
        elif tian_type == "黄道":
            pace.append(f"值神「{tian}」属黄道：偏顺，宜推进对外事务。")
        else:
            note = gloss("值神")
            pace.append(f"值神「{tian}」" + (f"：{note}" if note else ""))
    if pace:
        blocks.append(_block("这一天的节奏", lines=pace, source=GLOSSARY_SOURCE))

    actions = []
    action_map = plain().get("actions") or {}
    yi_categories = [c for c, _ in _group([t for t in yi if t not in special])]
    ji_categories = [c for c, _ in _group([t for t in ji if t not in special])]
    for category in ("安顿住处", "敬神祈愿", "社交出行", "商业财务", "日常修饰", "劳作生产"):
        if category in yi_categories and action_map.get(category):
            actions.append(f"可以做：{action_map[category]}")
            if len(actions) >= 2:
                break
    for category in ("动土修造", "商业财务", "社交出行", "安顿住处", "劳作生产", "日常修饰"):
        if category in ji_categories and action_map.get(category):
            actions.append(f"先放一放：{action_map[category]}")
            break
    if tian_type == "黑道" or zhi in ("危", "破", "闭", "收"):
        actions.append("今天整体偏缓：把手里的事做完收尾，不开新局、不硬推。")
    elif tian_type == "黄道" or zhi in ("开", "成", "满", "建"):
        actions.append("今天整体偏顺：可以推进对外的事，但别临时加码。")
    hours_now = (evidence.get("hour_advice") or {}).get("hours") or []
    good_now = [f"{h.get('hour')}时" for h in hours_now if h.get("tier") == "recommended" and h.get("hour")]
    if good_now:
        actions.append("要谈重要的事，挑" + "、".join(good_now[:3]) + "之一。")
    chong_now = (fields.get("chongSha") or {}).get("shengXiao")
    if chong_now:
        actions.append(f"属{chong_now}的人把大事缓一缓。")
    if actions:
        blocks.append(_block("今天可以怎么做", lines=actions[:5], level="L3", source="本产品按判级与结构给行动建议"))

    chong = fields.get("chongSha") or {}
    clash = []
    if chong.get("shengXiao"):
        note = gloss("冲")
        clash.append(f"冲{chong.get('shengXiao')}（生肖{chong.get('shengXiao')}）" + (f"：{note}" if note else ""))
    if chong.get("sha"):
        note = gloss("煞")
        clash.append(f"煞{chong.get('sha')}" + (f"：{note}" if note else ""))
    if clash:
        blocks.append(_block("冲煞", lines=clash, source=GLOSSARY_SOURCE))

    positions = fields.get("positions") or {}
    labels = {"xi": "喜神", "fu": "福神", "cai": "财神", "yangGui": "阳贵", "yinGui": "阴贵"}
    dirs = []
    for key, label in labels.items():
        value = positions.get(key)
        if isinstance(value, dict):
            value = value.get("value")
        if value:
            dirs.append(f"{label}{value}")
    hours = (evidence.get("hour_advice") or {}).get("hours") or []
    good = [f"{h.get('hour')}时" for h in hours if h.get("tier") == "recommended" and h.get("hour")]
    place = []
    if dirs:
        place.append("吉神方位：" + "、".join(dirs) + "，传统上认为这些方位较顺，只作参考。")
    if good:
        place.append("传统上偏顺的时段：" + "、".join(good) + "；现实安排优先，不因时辰取消已定的事。")
    if place:
        blocks.append(_block("方位与时段", lines=place, source="建除通书简化口径；黄历 hour_advice"))

    sky = []
    yue = _scalar(fields, "yueXiang")
    if yue:
        sky.append(f"月相「{yue}」：按月亮圆缺推算，属历法事实。")
    xiu = fields.get("xiu") or {}
    if xiu.get("name"):
        note = gloss("二十八宿") or "另一套传统归类，与宜忌不同源"
        sky.append(f"二十八宿为{xiu.get('name')}（{xiu.get('luck')}）：{note}。")
    if sky:
        blocks.append(_block("月亮与星宿", lines=sky, source=GLOSSARY_SOURCE))

    blocks.append(_block(
        "说明",
        text="老黄历是古人总结的日常参考，不是命令，也不构成医疗、法律、投资或人生决策建议。",
        level="L1",
        source="黄历技能安全边界",
    ))
    return blocks


def digest_text(blocks: list) -> str:
    parts = []
    for block in blocks or []:
        parts.append(block.get("label", ""))
        parts.append(block.get("lead", ""))
        parts.append(block.get("text", ""))
        parts.extend(block.get("lines", []))
    return " ".join(p for p in parts if p)


def has_horror(text: str, allow_levels: bool = False) -> bool:
    """恐吓措辞检查。大凶在黄历里算恐吓措辞，在易经里是判级档位，可按需放行。"""
    words = HORROR_WORDS if allow_levels else HORROR_WORDS + LEVEL_WORDS
    return any(word in text for word in words)
