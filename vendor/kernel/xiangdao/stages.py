"""渐进式阶段引擎：一次只推进一节，每节都带通俗解释、术语卡与下一步需要什么。

阶段顺序固定，每一节只跑当前信息能支撑的线索，不提前跑全部。
每一节的提示词都遵守同一套验收标准：结论先行、说人话、术语有解释、下一步可执行。
"""
from __future__ import annotations

import json
from datetime import date

from .adapters import almanac_line, bazi_line, natal_line, yijing_line, ziwei_line, zodiac_line
from .core import Content, calibrate, content_dir
from .pipeline import finalize, prepare
from .readings import almanac_reading, bazi_reading, yijing_reading, ziwei_reading, zodiac_reading, _wuxing_counts
from .section_digest import incense_digest, ziwei_digest
from .visuals import gua_hexagram, shichen_scale, wuxing_bars, ziwei_chart

STAGES = [
    {"id": "consent", "title": "同意", "needs": ["consent"], "optional": False},
    {"id": "today", "title": "今天", "needs": ["use_date"], "optional": False},
    {"id": "you", "title": "你", "needs": ["birth_datetime"], "optional": False},
    {"id": "hour", "title": "时辰", "needs": ["birth_time"], "optional": True},
    {"id": "chart", "title": "命盘", "needs": ["gender", "birth_place"], "optional": True},
    {"id": "question", "title": "所问", "needs": ["question"], "optional": False},
    {"id": "incense", "title": "用香", "needs": ["scene"], "optional": False},
]

ASKS = {
    "consent": ("先说清楚数据怎么处理。出生日期时间、时区、经纬度、性别只在本次会话内使用，不落盘、不入日志，你可以随时让我删除。确认后回复「同意」，我就开始。", ["同意"]),
    "today": ("我们从今天开始。你想哪天用香？", ["今天", "明天", "2026-12-20"]),
    "you": ("接下来想知道你是谁。给我出生日期就行，时间记不准也没关系。", ["1993-05-03", "1993年5月3日"]),
    "hour": ("日期有了。还记得出生时间吗？有时间才能排八字四柱。", ["11:55", "巳时", "跳过"]),
    "chart": ("八字排好了。紫微斗数和本命盘还需要性别与出生地。", ["女，宁波", "男，澳门", "跳过"]),
    "question": ("命盘看完了。你今天最想弄明白的是哪件事？我会为这件事起一卦。", ["今天用香怎么安排", "下午的会顺不顺"]),
    "incense": ("最后一步。你打算在什么场合用香，手边有哪些器具？", ["静坐，有香炉和隔火片", "阅读，只有线香"]),
}

_terms_cache = None


def plain_terms():
    global _terms_cache
    if _terms_cache is None:
        data = json.loads((content_dir() / "plain_terms.json").read_text(encoding="utf-8"))
        _terms_cache = data.get("terms", {})
    return _terms_cache


def stage_ready(stage: dict, slots: dict) -> bool:
    skipped = set(slots.get("skipped_stages") or [])
    if stage["id"] in skipped:
        return True
    if stage["id"] == "consent":
        return bool(slots.get("consent"))
    if stage["id"] == "today":
        return bool(slots.get("use_date"))
    if stage["id"] == "you":
        return bool(slots.get("birth_datetime"))
    if stage["id"] == "hour":
        return slots.get("time_precision") not in (None, "unknown")
    if stage["id"] == "chart":
        return bool(slots.get("gender")) and bool(slots.get("birth_place") or slots.get("longitude"))
    if stage["id"] == "question":
        return bool(slots.get("question") or slots.get("intent"))
    if stage["id"] == "incense":
        return bool(slots.get("scene"))
    return False


def stage_status(slots: dict):
    out = []
    skipped = set(slots.get("skipped_stages") or [])
    for stage in STAGES:
        out.append({
            "id": stage["id"],
            "title": stage["title"],
            "done": stage_ready(stage, slots),
            "skipped": stage["id"] in skipped,
            "optional": stage["optional"],
        })
    return out


def current_stage(slots: dict):
    for stage in STAGES:
        if not stage_ready(stage, slots):
            return stage
    return None


def ask_for(stage: dict):
    prompt, examples = ASKS[stage["id"]]
    return {"title": f"下一步：{stage['title']}", "prompt": prompt, "examples": examples, "optional": stage["optional"]}


def _birth_from_slots(slots: dict):
    if not slots.get("birth_datetime"):
        return None
    return {
        "datetime": slots["birth_datetime"],
        "timezone": slots.get("timezone") or "Asia/Shanghai",
        "longitude": slots.get("longitude"),
        "latitude": slots.get("latitude"),
        "gender": slots.get("gender"),
        "time_precision": slots.get("time_precision") or "minute",
        "day_boundary": slots.get("day_boundary") or "early_zi",
        "calendar": "solar",
    }


def _terms_for(section: dict, extra=()):
    terms = plain_terms()
    labels = [item["label"] for item in section.get("items", [])]
    wanted = list(dict.fromkeys(list(extra) + labels))
    out = []
    seen = set()
    for label in wanted:
        for key, value in terms.items():
            if key in label or label in key:
                if key not in seen:
                    seen.add(key)
                    out.append({"term": key, "plain": value})
                break
    return out[:8]


def _wrap(section: dict, stage_id: str, headline: str, plain: str, next_stage, extra_terms=(), image=None, chart=None):
    return {
        "key": section.get("key"),
        "title": section.get("title"),
        "stage": stage_id,
        "available": section.get("available", True),
        "reason": section.get("reason"),
        "headline": headline,
        "plain": plain,
        "items": section.get("items", []),
        "digest": section.get("digest", []),
        "warnings": section.get("warnings", []),
        "terms": _terms_for(section, extra_terms),
        "image": image,
        "chart": chart,
        "next": ask_for(next_stage) if next_stage else None,
    }


def run_stage(stage_id: str, slots: dict, content: Content):
    use_date = slots.get("use_date") or date.today().isoformat()
    use_year = int(use_date[:4])
    birth = _birth_from_slots(slots)
    calibration = None
    if birth:
        calibration = calibrate(birth["datetime"], birth["timezone"], birth.get("longitude"), birth["day_boundary"])
    next_stage = next((s for s in STAGES if s["id"] != stage_id and not stage_ready(s, slots)), None)

    if stage_id == "today":
        env = almanac_line(use_date, (birth or {}).get("timezone") or "Asia/Shanghai")
        section = almanac_reading(env)
        items = {i["label"]: i["value"] for i in section.get("items", [])}
        headline = f"{use_date}，{items.get('干支', '')}，宜 {items.get('宜', '未取')}；忌 {items.get('忌', '未取')}"
        plain = "这一节看的是当天的老黄历。宜和忌是古人总结的日常参考，不是命令。值神和建除用来说明这一天的节奏偏顺还是偏缓，时辰那一栏是当天传统上比较顺的时间段。"
        advice = ((env.payload.get("evidence") or {}).get("hour_advice") or {}).get("hours") or []
        names = [h.get("hour") for h in advice]
        good = [h.get("hour") for h in advice if h.get("tier") == "recommended"]
        chart = shichen_scale(names, good) if names else None
        return _wrap(section, stage_id, headline, plain, next_stage, ("宜", "忌", "值神", "建除十二神", "时辰"), image="/assets/stage-today.png", chart=chart)

    if stage_id == "you":
        if not birth:
            return None
        env = zodiac_line(birth, use_date)
        section = zodiac_reading(env, None)
        items = {i["label"]: i["value"] for i in section.get("items", [])}
        headline = f"{items.get('星座', '')}；{items.get('生肖', '')}；本命宿 {items.get('本命宿', '')}"
        plain = "这一节只用到你的出生日期。星座、生肖和本命宿是三套并行的传统标签，它们描述的是古人对先天禀赋的想象，不是性格定论。往下走会用到出生时间。"
        return _wrap(section, stage_id, headline, plain, next_stage, ("本命宿", "七曜"), image="/assets/stage-you.png")

    if stage_id == "hour":
        if not birth or not calibration:
            return None
        env = bazi_line(birth, calibration, use_year)
        section = bazi_reading(env, use_year)
        items = {i["label"]: i["value"] for i in section.get("items", [])}
        headline = f"四柱 {items.get('四柱', '')}；日主 {items.get('日主', '')}；{items.get('日主强弱', '')}"
        plain = "八字把出生时间排成四柱八个字，日主代表你自己。强弱是说这类人的底气够不够，不是好坏。往下会用性别和出生地排紫微命盘与本命盘。"
        counts = _wuxing_counts(env.payload.get("chart") or {})
        return _wrap(section, stage_id, headline, plain, next_stage, ("日主", "日主强弱", "十神", "大运"), chart=wuxing_bars(counts))

    if stage_id == "chart":
        if not birth or not calibration:
            return None
        ziwei_env = ziwei_line(birth, calibration, use_date)
        natal_env = natal_line(birth, calibration, use_date)
        ziwei_section = ziwei_reading(ziwei_env, use_year)
        natal_section = zodiac_reading(zodiac_line(birth, use_date), natal_env)
        items = {i["label"]: i["value"] for i in ziwei_section.get("items", [])}
        natal_items = {i["label"]: i["value"] for i in natal_section.get("items", [])}
        headline = f"命宫 {items.get('命宫', '')}；{items.get('五行局', '')}；本命盘 {natal_items.get('本命盘', '不可用')}"
        plain = "紫微斗数把命盘分成十二宫，命宫代表自己。命盘反映的是倾向与可能性，不是既定结局。本命盘用的是西方占星的算法，看上升、太阳、月亮落在哪里。"
        merged = {
            "key": "ziwei",
            "title": "紫微斗数与本命盘",
            "available": ziwei_section.get("available", True) or natal_section.get("available", True),
            "items": ziwei_section.get("items", []) + [i for i in natal_section.get("items", []) if i["label"] in ("本命盘", "逆行", "用香日月相")],
            "warnings": (ziwei_section.get("warnings") or []) + (natal_section.get("warnings") or []),
            "digest": ziwei_digest(ziwei_section.get("items", []) + [i for i in natal_section.get("items", []) if i["label"] in ("本命盘", "逆行", "用香日月相")]),
        }
        palaces = (ziwei_env.payload.get("chart") or {}).get("palaces") or []
        chart = ziwei_chart(palaces) if palaces else None
        return _wrap(merged, stage_id, headline, plain, next_stage, ("命宫", "身宫", "生年四化", "大限", "上升", "月相"), chart=chart)

    if stage_id == "question":
        if not birth:
            return None
        env = yijing_line(birth, use_date, slots.get("use_hour"), slots.get("scene") or "静坐", slots.get("question"))
        section = yijing_reading(env)
        items = {i["label"]: i["value"] for i in section.get("items", [])}
        headline = f"本卦 {items.get('本卦', '')}；变卦 {items.get('变卦', '')}；动爻 {items.get('动爻', '无')}"
        plain = "先回答你问的这件事：卦象给的是倾向和视角，不替你做决定。本卦看现状，变卦看可能的走向，动爻是变化发生的地方。看完这一节，我再按今天的气场给你推荐香品。"
        gua = (env.payload.get("results") or {}).get("gua") or {}
        bits = "".join(str(b) for b in (gua.get("binary_sequence") or []))
        chart = gua_hexagram(bits, gua.get("changing_positions") or []) if bits else None
        return _wrap(section, stage_id, headline, plain, next_stage, ("本卦", "变卦", "动爻", "体用"), chart=chart)

    if stage_id == "incense":
        from .dialogue import to_request
        req = to_request(slots)
        prepared = prepare(req)
        if prepared.get("status") != "ready":
            return {"key": "incense", "title": "用香方案", "stage": stage_id, "available": False, "reason": prepared.get("reason") or prepared.get("status"), "headline": "", "plain": "", "items": [], "terms": [], "next": None, "plan": None}
        plan = finalize(prepared, req)
        products = plan.get("products") or {}
        primary = products.get("primary") or {}
        materials = "；".join(f"{m['role']}位{m['name']}" for m in plan.get("materials", []))
        headline = f"主推 {primary['name']}；构成 {materials}" if primary else f"{plan['form']['name']}；{materials}"
        plain = "这一节直接告诉你买哪一款香：叫什么、由哪几味组成、什么形态规格，买的时候看配料表哪几位。君臣佐使是配伍的四个角色，君定主调，臣补厚度，佐压偏性，使管烟定形。流程里的每一步都写了时长和判断标准。"
        product_items = []
        if primary:
            value = f"{primary['name']}｜构成：{primary['composition']}"
            if primary.get("spec_text"):
                value += f"｜规格：{primary['spec_text']}"
            product_items.append({"label": "主推香品", "value": value, "level": primary["level"], "source": primary["source"]})
            alt = products.get("alternative")
            if alt:
                product_items.append({"label": "备选香品", "value": f"{alt['name']}｜构成：{alt['composition']}｜{alt['why']}", "level": alt["level"], "source": alt["source"]})
            for index, tip in enumerate(products.get("buy", []), 1):
                product_items.append({"label": f"选购要点{index}", "value": tip["text"], "level": tip["level"], "source": tip["source"]})
            if products.get("note"):
                product_items.append({"label": "说明", "value": products["note"], "level": "L3", "source": "本产品按规则生成"})
        section = {
            "key": "incense",
            "title": "用香方案",
            "available": plan.get("status") == "delivered",
            "items": product_items
            + [{"label": "今日香意", "value": plan["summary"]["text"], "level": "L3", "source": "规则与算法生成"}]
            + [{"label": f"构成·{m['role']}位", "value": f"{m['name']}（常见占比 {int(m['ratio'][0] * 100)}%—{int(m['ratio'][1] * 100)}%）", "level": "L1", "source": m["source"]} for m in plan.get("materials", [])]
            + [{"label": "方式", "value": plan["form"]["name"], "level": "L2", "source": plan["form"]["source"]}]
            + [{"label": f"流程{ s['seq']}", "value": f"{s['name']}（{s['duration_min']} 分钟）{s['action']}", "level": s["level"], "source": s["source"]} for s in plan.get("flow", {}).get("steps", [])]
            + [{"label": "安全", "value": s["message"], "level": s.get("level", "L1"), "source": s.get("source", "")} for s in plan.get("safety", [])],
            "warnings": [],
        }
        section["digest"] = incense_digest(plan)
        wrapped = _wrap(section, stage_id, headline, plain, next_stage, ("君臣佐使", "常用占比", "隔火熏", "线香"), image="/assets/stage-incense.png")
        wrapped["plan"] = plan
        return wrapped

    return None
