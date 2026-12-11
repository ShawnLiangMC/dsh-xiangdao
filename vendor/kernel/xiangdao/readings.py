"""解读层：把六条线索的完整结果整理成面向用户的解读条目。

这一层只做结构化整理与规则文案，不新增事实。每条都带来源与断言等级。
模型接入后可在条目之上做叙述，不改条目本身。
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from .core import skill
from .answer import yijing_answer
from .digest import almanac_digest
from .section_digest import bazi_digest, ziwei_digest, zodiac_digest

ELEMENTS = ("木", "火", "土", "金", "水")
ROUTE_MODE_CN = {"auto": "自动路由", "named": "点名指定", "forced_compare": "强制对照"}
DOMAIN_CN = {
    "single_verdict": "单一成败判定", "time_window": "时间窗口", "trend_deal": "趋势与买卖",
    "daily_fortune": "日常顺逆", "deliberation": "义理决策", "bazi": "八字命理",
    "philosophical": "哲思反思", "clarify": "待澄清",
}
CAST_CN = {"coin": "铜钱起卦", "number": "报数起卦", "time": "时间起卦", "report": "报数起卦", "none": "不起卦"}
MODULE_CN = {"gua": "铜钱起卦", "liuyao": "六爻纳甲", "meihua": "梅花易数", "xiaoliuren": "小六壬", "yi": "卦辞义理", "cyber": "大衍之数"}
DIMENSION_CN = {"overall": "综合", "love": "感情", "career": "事业", "wealth": "财运", "health": "健康"}
TIER_CN = {"low": "偏低", "mid": "中等", "high": "偏高"}
PLANET_CN = {
    "sun": "太阳", "moon": "月亮", "mercury": "水星", "venus": "金星", "mars": "火星",
    "jupiter": "木星", "saturn": "土星", "uranus": "天王星", "neptune": "海王星", "pluto": "冥王星",
}
ZI_POLICY_CN = {
    "early_zi": "早子时（当日早子，日期不进位）",
    "late_zi_split": "晚子分离（日柱不变）",
    "true_solar_zi": "真太阳时定子",
}
MOON_PHASE_CN = {
    "new_moon": "新月", "waxing_crescent_moon": "蛾眉月", "first_quarter_moon": "上弦月", "first_quarter": "上弦月",
    "waxing_gibbous_moon": "盈凸月", "waxing_gibbous": "盈凸月", "full_moon": "满月",
    "waning_gibbous_moon": "亏凸月", "waning_gibbous": "亏凸月", "last_quarter_moon": "下弦月", "last_quarter": "下弦月",
    "waning_crescent_moon": "残月", "waning_crescent": "残月",
}
PERIOD_CN = {"daily": "今日", "weekly": "本周", "monthly": "本月", "yearly": "本年", "year": "本年"}
_mansion_cache = {}
_sign_cache = {}


def sign_cn(key):
    if not key:
        return "未取"
    if not _sign_cache:
        data = json.loads((skill("zodiac") / "knowledge" / "zodiac-elements.json").read_text(encoding="utf-8"))
        _sign_cache.update({s.get("key"): s.get("cn") for s in data.get("signs", {}).get("items", [])})
    return _sign_cache.get(key, key)


def star_names(stars):
    out = []
    for star in stars or []:
        if isinstance(star, dict):
            out.append(star.get("name") or "")
        else:
            out.append(str(star))
    return [name for name in out if name]


def display(value):
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, dict):
        for key in ("name", "label", "text", "value", "cn", "title", "desc"):
            if key in value:
                return display(value[key])
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, (list, tuple)):
        return "、".join(display(v) for v in value)
    return str(value)


def _paren_depth(text):
    depth = peak = 0
    for ch in str(text):
        if ch in "（(":
            depth += 1
            peak = max(peak, depth)
        elif ch in "）)":
            depth = max(0, depth - 1)
    return peak


def _flatten_parens(text):
    out = []
    depth = 0
    for ch in str(text):
        if ch in "（(":
            depth += 1
            out.append("：" if depth == 1 else "、")
        elif ch in "）)":
            depth = max(0, depth - 1)
        else:
            out.append(ch)
    return "".join(out).replace("：、", "：").replace("、、", "、").strip("、： ")


def _flat_confidence(confidence):
    label = str(confidence.get("label") or "")
    basis = str(confidence.get("basis") or "")
    level = re.split(r"[（(]", label, 1)[0].strip()
    notes = [n.strip() for n in re.findall(r"[（(]([^（）()]*)[）)]", label) if n.strip()]
    parts = [level] if level else []
    for note in notes:
        if note not in basis:
            parts.append(note)
    if basis:
        parts.append(_flatten_parens(basis))
    return "｜".join(parts)


def item(label, value, level, source, note=""):
    text = display(value)
    if _paren_depth(text) >= 2:
        text = _flatten_parens(text)
    return {"label": label, "value": text, "level": level, "source": source, "note": display(note)}


def _wuxing_counts(chart):
    counts = {e: 0 for e in ELEMENTS}
    details = chart.get("pillar_details") or {}
    for key in ("year", "month", "day", "hour"):
        pillar = details.get(key) or {}
        for field in ("stem_element", "branch_element"):
            el = pillar.get(field)
            if el in counts:
                counts[el] += 1
        for hidden in pillar.get("hidden_stems") or []:
            el = hidden.get("element")
            if el in counts:
                counts[el] += 1
    return counts


def load_mansion_profile(name):
    if not name:
        return None
    if name in _mansion_cache:
        return _mansion_cache[name]
    folder = skill("zodiac") / "knowledge" / "mansions"
    for path in sorted(folder.glob("*.md")):
        text = path.read_text(encoding="utf-8")
        head = text.splitlines()[0] if text else ""
        if f"# {name}宿" not in head:
            continue
        profile = {}
        section = ""
        for line in text.splitlines():
            if line.startswith("## "):
                section = line[3:].strip()
            m = re.match(r"^-\s*\*\*(.+?)\*\*[：:]\s*(.+)$", line)
            if m and section.startswith("6"):
                profile[m.group(1)] = m.group(2)
        _mansion_cache[name] = profile or None
        return _mansion_cache[name]
    _mansion_cache[name] = None
    return None


def bazi_reading(env, use_year):
    if not env or env.status not in ("ok", "degraded"):
        return {"key": "bazi", "title": "八字", "available": False, "reason": (env.warnings[0] if env and env.warnings else "本线不可用"), "items": []}
    chart = env.payload.get("chart") or {}
    derived = env.payload.get("derived") or {}
    annual = env.payload.get("annual") or {}
    items = []
    pillars = chart.get("pillars") or {}
    labels = {"year": "年", "month": "月", "day": "日", "hour": "时"}
    items.append(item("四柱", " ".join(f"{labels.get(k, k)}{v}" for k, v in pillars.items()), "L1", "scripts/canonical_engine.py pillars"))
    dm = derived.get("day_master") or {}
    items.append(item("日主", f"{dm.get('stem')}（{dm.get('element')}，{dm.get('polarity')}）", "L1", "scripts/derive_facts.py day_master"))
    strength = derived.get("strength_assessment") or {}
    if strength.get("strength"):
        score = strength.get("score") or {}
        items.append(item("日主强弱", f"{strength.get('strength')}（同党 {score.get('same')}，异党 {score.get('oppose')}，差 {score.get('diff')}）", "L2", "scripts/strength_analysis.py", strength.get("method_note", "")))
    counts = _wuxing_counts(chart)
    items.append(item("五行分布", " ".join(f"{e}{counts[e]}" for e in ELEMENTS), "L2", "编排层按干支与藏干统计"))
    gods = derived.get("stem_ten_gods") or {}
    if gods:
        items.append(item("十神", " ".join(f"{labels.get(k, k)}{v}" for k, v in gods.items()), "L1", "scripts/derive_facts.py stem_ten_gods"))
    details = chart.get("pillar_details") or {}
    hidden = []
    for key, label in (("year", "年"), ("month", "月"), ("day", "日"), ("hour", "时")):
        pillar = details.get(key) or {}
        stems = "、".join(f"{h.get('stem')}{h.get('ten_god')}" for h in pillar.get("hidden_stems") or [])
        if stems:
            hidden.append(f"{label}藏{stems}")
    if hidden:
        items.append(item("藏干", "；".join(hidden), "L1", "scripts/canonical_engine.py pillar_details"))
    voids = [f"{label}{(details.get(key) or {}).get('xun_void')}" for key, label in (("year", "年"), ("month", "月"), ("day", "日"), ("hour", "时")) if (details.get(key) or {}).get("xun_void")]
    if voids:
        items.append(item("旬空", "；".join(voids), "L1", "scripts/canonical_engine.py xun_void"))
    relations = derived.get("branch_relations") or []
    if relations:
        items.append(item("干支关系", "；".join(f"{r.get('type')}{r.get('branches')}" for r in relations), "L1", "scripts/derive_facts.py branch_relations"))
    cycles = chart.get("luck_cycles") or []
    if cycles:
        current = next((c for c in cycles if c.get("start_year", 0) <= use_year <= c.get("end_year", 0)), None)
        text = f"当前 {current.get('gan_zhi')}（{current.get('start_year')} 至 {current.get('end_year')}）" if current else "未匹配到当前大运"
        items.append(item("大运", text + "；全部 " + "、".join(c.get("gan_zhi", "") for c in cycles[:8]), "L1", "scripts/canonical_engine.py luck_cycles"))
    facts = annual.get("annual_facts") or []
    if facts:
        items.append(item("流年", "；".join(f"{f.get('year')}{f.get('gan_zhi')}（{f.get('stem_ten_god')}）" for f in facts), "L1", "scripts/luck_cycle_engine.py annual_facts"))
    options = chart.get("calculation_options") or {}
    if options.get("total_correction_minutes") is not None:
        items.append(item("真太阳时校正", f"经度 {options.get('longitude_correction_minutes')} 分，均时差 {options.get('equation_of_time_minutes')} 分，合计 {options.get('total_correction_minutes')} 分", "L1", "scripts/canonical_engine.py calculation_options"))
    terms = chart.get("solar_terms") or {}
    if terms:
        items.append(item("节气", f"当前 {terms.get('current_jie') or '未取'}，下一节 {terms.get('next_jie') or '未取'}", "L1", "scripts/canonical_engine.py solar_terms"))
    return {"key": "bazi", "title": "八字", "available": True, "items": items, "warnings": env.warnings, "digest": bazi_digest(items)}


def ziwei_reading(env, use_year):
    if not env or env.status not in ("ok", "degraded"):
        reason = (env.warnings[0] if env and env.warnings else "本线不可用")
        return {"key": "ziwei", "title": "紫微斗数", "available": False, "reason": reason, "items": []}
    chart = env.payload.get("chart") or {}
    analysis = env.payload.get("analysis") or {}
    confidence = env.payload.get("confidence") or {}
    items = []
    soul = chart.get("soul_palace") or {}
    body = chart.get("body_palace") or {}
    items.append(item("命宫", f"{soul.get('name')}（{soul.get('earthly_branch')}），主星 {'、'.join(star_names(soul.get('major_stars'))) or '无'}", "L1", "lib/chart.js soul_palace"))
    body_stars = star_names(body.get("major_stars")) or ([display(body.get("body"))] if body.get("body") else [])
    items.append(item("身宫", f"{body.get('earthly_branch')}，主星 {'、'.join(body_stars) or '无'}", "L1", "lib/chart.js body_palace"))
    if chart.get("five_elements_class"):
        items.append(item("五行局", chart["five_elements_class"], "L1", "lib/chart.js five_elements_class"))
    palaces = chart.get("palaces") or []
    if palaces:
        text = "；".join(f"{p.get('name')}{p.get('earthly_branch')}{'、'.join(star_names(p.get('major_stars'))) or '空'}" for p in palaces)
        items.append(item("十二宫", text, "L1", "lib/chart.js palaces"))
    mutagens = []
    for palace in palaces:
        for star in palace.get("major_stars") or []:
            if isinstance(star, dict) and star.get("mutagen"):
                mutagens.append(f"{palace.get('name')}{star.get('name')}化{star.get('mutagen')}")
    if mutagens:
        items.append(item("生年四化", "；".join(mutagens), "L1", "lib/chart.js major_stars.mutagen"))
    decadal = next((f for f in env.facts if f["field"] == "derived.current_decadal"), None)
    if decadal and decadal["value"]:
        value = decadal["value"]
        items.append(item("当前大限", f"{value.get('palace')}，虚岁 {value.get('range')[0]} 至 {value.get('range')[1]}", "L2", "编排层按 decadal.range 匹配"))
    yearly = next((f for f in env.facts if f["field"] == "derived.yearly_palace"), None)
    if yearly and yearly["value"]:
        items.append(item(f"{use_year} 流年命宫", yearly["value"].get("palace"), "L2", "编排层按 palace.yearly 匹配"))
    chain = analysis.get("feihua_chain") or {}
    if chain and not chain.get("error"):
        items.append(item("飞化链", f"来因宫 {chain.get('focus_palace')}，链路 {chain.get('focus_count')} 条", "L2", "lib/analyze.py feihua_chain"))
    if confidence:
        items.append(item("置信度", _flat_confidence(confidence), "L2", "lib/confidence.py"))
    calib = chart.get("calibration") or {}
    policy = calib.get("time_policy") or {}
    rule = ZI_POLICY_CN.get(policy.get("rule"), policy.get("rule") or "未取")
    items.append(item("口径", f"子时口径 {rule}，时辰来源为编排层统一真太阳时", "L1", "lib/chart.js calibration"))
    return {"key": "ziwei", "title": "紫微斗数", "available": True, "items": items, "warnings": env.warnings, "digest": ziwei_digest(items)}


def almanac_reading(env):
    if not env or env.status not in ("ok", "degraded"):
        return {"key": "almanac", "title": "黄历", "available": False, "reason": "本线不可用", "items": []}
    evidence = env.payload.get("evidence") or {}
    fields = ((evidence.get("rich_fields") or {}).get("fields")) or {}
    items = []
    ganzhi = evidence.get("ganzhi") or {}
    lunar = evidence.get("lunar") or {}
    items.append(item("干支", f"年 {ganzhi.get('year')} 月 {ganzhi.get('month')} 日 {ganzhi.get('day')}", "L1", "内嵌历法内核"))
    items.append(item("农历", f"{lunar.get('yearCn')}年{lunar.get('monthCn')}月{lunar.get('dayCn')}", "L1", "内嵌历法内核"))
    terms = evidence.get("solar_terms") or {}
    items.append(item("节气", f"当前 {terms.get('current') or '未取'}，下一节 {terms.get('nextName')}（{terms.get('nextDate')}）", "L1", "内嵌历法内核"))

    def values(key):
        field = fields.get(key) or {}
        return field.get("items") or field.get("value") or field.get("name")

    for label, key in (("宜", "yi"), ("忌", "ji"), ("吉神", "jiShen"), ("凶煞", "xiongSha")):
        value = values(key)
        if value:
            items.append(item(label, "、".join(str(v) for v in value) if isinstance(value, list) else str(value), "L2", "建除通书简化口径"))
    chong = fields.get("chongSha") or {}
    if chong:
        items.append(item("冲煞", f"冲{chong.get('shengXiao')}，煞{chong.get('sha')}", "L2", "建除通书简化口径"))
    pengzu = fields.get("pengZu") or {}
    if pengzu:
        items.append(item("彭祖百忌", f"{pengzu.get('gan')} {pengzu.get('zhi')}", "L2", "建除通书简化口径"))
    for label, key in (("胎神", "taiShen"), ("值神", "tianShen"), ("黄黑道", "tianShenType"), ("建除十二神", "zhiXing"), ("纳音", "naYin"), ("月相", "yueXiang")):
        value = values(key)
        if value:
            items.append(item(label, str(value), "L2", "建除通书简化口径"))
    xiu = fields.get("xiu") or {}
    if xiu:
        items.append(item("二十八宿", f"{xiu.get('name')}（{xiu.get('luck')}，{xiu.get('animal')}）", "L2", "建除通书简化口径"))
    positions = fields.get("positions") or {}
    direction_labels = {"xi": "喜神", "fu": "福神", "cai": "财神", "yangGui": "阳贵", "yinGui": "阴贵"}
    parts = []
    for key, label in direction_labels.items():
        value = positions.get(key)
        if isinstance(value, dict):
            value = value.get("value")
        if value:
            parts.append(f"{label}{value}")
    if parts:
        items.append(item("吉神方位", "、".join(parts), "L2", "建除通书简化口径"))
    advice = evidence.get("hour_advice") or {}
    hours = [h for h in advice.get("hours", []) if h.get("tier") == "recommended"]
    if hours:
        items.append(item("时辰建议", "、".join(f"{h.get('hour')}时（{h.get('range')}）" for h in hours), "L2", "通书起例，仅作软偏好"))
    return {
        "key": "almanac",
        "title": "黄历",
        "available": True,
        "items": items,
        "warnings": env.warnings,
        "digest": almanac_digest(evidence, evidence.get("date")),
    }


def yijing_reading(env):
    if not env or env.status not in ("ok", "degraded"):
        return {"key": "yijing", "title": "易经", "available": False, "reason": (env.error or {}).get("message", "本线不可用") if env else "本线不可用", "items": []}
    payload = env.payload or {}
    results = payload.get("results") or {}
    items = []
    if payload.get("question"):
        items.append(item("占问", payload["question"], "L2", "编排层按用户问题构造"))
    gua = results.get("gua") or {}
    if gua:
        items.append(item("本卦", f"{gua.get('gua_full_name')}", "L2", "scripts/gua_qi_gua.py"))
        items.append(item("变卦", f"{gua.get('bian_gua_full_name')}", "L2", "scripts/gua_qi_gua.py"))
        items.append(item("互卦", f"{gua.get('hu_gua_full_name')}", "L2", "scripts/gua_qi_gua.py"))
        moving = gua.get("changing_positions")
        if moving:
            items.append(item("动爻", "、".join(str(m) for m in moving), "L2", "scripts/gua_qi_gua.py changing_positions"))
        texts = gua.get("selected_texts") or {}
        if texts.get("basis"):
            picks = []
            for b in texts["basis"][:3]:
                if isinstance(b, dict):
                    picks.append(f"{b.get('source')}：{b.get('text')}")
                else:
                    picks.append(str(b))
            items.append(item("取辞", "；".join(picks), "L2", "变爻取辞"))
    liuyao = results.get("liuyao") or {}
    if liuyao:
        items.append(item("卦宫", f"{liuyao.get('palace')}（五行{liuyao.get('palace_wuxing')}）", "L2", "scripts/liuyao_cast_liuyao.py"))
        items.append(item("日柱与旬空", f"{liuyao.get('day_ganzhi')}，旬空{liuyao.get('xunkong')}", "L2", "scripts/liuyao_cast_liuyao.py"))
    meihua = results.get("meihua") or {}
    if meihua:
        ti_yong = meihua.get("ti_yong") or {}
        items.append(item("体用", f"体{ti_yong.get('ti_name')}（{ti_yong.get('ti_wuxing')}）用{ti_yong.get('yong_name')}（{ti_yong.get('yong_wuxing')}）", "L2", "scripts/meihua_meihua.py"))
        relation = meihua.get("relation") or {}
        ben = relation.get("ben") or {}
        if ben:
            items.append(item("体用判级", f"{ben.get('relation')}（{ben.get('level')}）", "L2", "scripts/meihua_meihua.py relation"))
    xlr = results.get("xiaoliuren") or {}
    if xlr:
        palaces = xlr.get("palaces") or []
        items.append(item("小六壬三宫", "、".join(f"{p.get('gong')}（{p.get('jixiong')}）" for p in palaces), "L2", "scripts/xiaoliuren_xiaoliuren.py"))
    route = payload.get("route") or {}
    if route:
        mode = ROUTE_MODE_CN.get(route.get("mode"), route.get("mode"))
        domain = DOMAIN_CN.get(route.get("domain"), route.get("domain"))
        cast = CAST_CN.get(route.get("cast_method"), route.get("cast_method"))
        modules = "、".join(MODULE_CN.get(m, m) for m in route.get("modules") or []) or "无"
        primary = MODULE_CN.get(route.get("primary"), route.get("primary"))
        items.append(item("起卦路由", f"{mode}；事项属「{domain}」；{cast}；主判 {primary}；参与流派 {modules}", "L2", "scripts/divine.py --dry-run route"))
    if payload.get("clarify_question"):
        return {"key": "yijing", "title": "易经", "available": False, "reason": payload["clarify_question"], "items": items, "clarify": True}
    return {
        "key": "yijing",
        "title": "易经",
        "available": True,
        "items": items,
        "warnings": env.warnings,
        "digest": yijing_answer(payload, payload.get("question")),
    }


def zodiac_reading(env, natal_env):
    if not env or env.status not in ("ok", "degraded"):
        return {"key": "zodiac", "title": "星座与星宿", "available": False, "reason": "本线不可用", "items": []}
    payload = env.payload or {}
    items = []
    sign = payload.get("sign") or {}
    animal = payload.get("animal") or {}
    if sign:
        ruler = PLANET_CN.get(sign.get("ruler"), sign.get("ruler"))
        items.append(item("星座", f"{sign.get('cn')}（{sign.get('elementCn')}象，{sign.get('modalityCn')}，守护星{ruler}）", "L1", "knowledge/zodiac-elements.json signs"))
    if animal:
        items.append(item("生肖", f"{animal.get('animal')}（地支{animal.get('branch')}，五行{animal.get('element')}，方位{animal.get('direction')}）", "L1", "knowledge/zodiac-elements.json chineseElements"))
    mansion_obj = payload.get("mansion")
    mansion = mansion_obj.get("mansion") if isinstance(mansion_obj, dict) else mansion_obj
    four_symbols = mansion_obj.get("fourSymbols") if isinstance(mansion_obj, dict) else payload.get("fourSymbols")
    if mansion:
        items.append(item("本命宿", f"{mansion}（{four_symbols}，七曜{payload.get('luminary')}）", "L1", "engine/scripts/mansion_compat.py"))
        profile = load_mansion_profile(mansion)
        if profile:
            items.append(item("宿曜性格与意象", "；".join(f"{k}：{v}" for k, v in profile.items()), "L3", "knowledge/mansions 档案第六节，上游未标出处"))
    fortune = payload.get("fortune") or {}
    if fortune:
        dims = fortune.get("dimensions") or []
        parts = "、".join(f"{DIMENSION_CN.get(d.get('key'), d.get('key'))} {d.get('score')}" for d in dims)
        tier = TIER_CN.get(fortune.get("tier"), fortune.get("tier"))
        items.append(item("今日五维度", f"{parts}（合计 {fortune.get('scoreTotal')}，档位 {tier}）", "L2", "engine/scripts/fortune_engine.py"))
        guide = fortune.get("luckyGuide") or {}
        if guide:
            items.append(item("幸运指南", f"色 {display(guide.get('colors'))}，数 {display(guide.get('numbers'))}，时段 {display(guide.get('timeWindow'))}，方位 {display(guide.get('direction'))}", "L2", "engine/scripts/fortune_engine.py luckyGuide"))
    if natal_env and natal_env.status in ("ok", "degraded"):
        npayload = natal_env.payload or {}
        stars = {s.get("star"): s for s in npayload.get("stars") or []}
        items.append(item("本命盘", f"上升{sign_cn(npayload.get('ascendant'))}，太阳{sign_cn((stars.get('sun') or {}).get('sign'))}，月亮{sign_cn((stars.get('moon') or {}).get('sign'))}", "L1", "engine/astro/horoscope.mjs"))
        retro = [PLANET_CN.get(r.get("star"), r.get("star")) for r in npayload.get("retrograde") or []]
        if retro:
            items.append(item("逆行", "、".join(retro), "L1", "engine/astro/horoscope.mjs retrogradeStars"))
        phase = npayload.get("moon_phase") or {}
        if phase:
            phase_text = MOON_PHASE_CN.get(phase.get("phaseText"), phase.get("phaseText") or "未取")
            items.append(item("用香日月相", f"{phase_text}（农历日 {phase.get('lunarDay')}）", "L1", "engine/astro/moon-phase.mjs"))
    else:
        if natal_env is None:
            reason = "这一步只看星座、生肖与本命宿，本命盘放在下一步「命盘」里一起看"
        else:
            reason = "暂时排不了：" + (natal_env.warnings[0] if natal_env.warnings else "未提供经纬度或分钟级时间")
        items.append(item("本命盘", reason, "L2", "编排层"))
    return {"key": "zodiac", "title": "星座与星宿", "available": True, "items": items, "warnings": env.warnings, "digest": zodiac_digest(items, payload)}


def build_readings(lines, use_year):
    by_line = {env.line: env for env in lines}
    return [
        bazi_reading(by_line.get("bazi"), use_year),
        ziwei_reading(by_line.get("ziwei"), use_year),
        almanac_reading(by_line.get("almanac")),
        yijing_reading(by_line.get("yijing")),
        zodiac_reading(by_line.get("zodiac"), by_line.get("natal")),
    ]
