"""融合层：香意七维、五步仲裁、香材与形态选择、方案编排。

融合发生在这一层：六条线索先映射到统一维度，再由表驱动规则与确定性算法落到香材、剂型、器具、流程。
模型不参与本层，方案由规则与算法生成，保证同输入同输出。
"""
from __future__ import annotations

import json
from datetime import datetime

from .core import Content, fact, skill

ELEMENTS = ("木", "火", "土", "金", "水")
THERMAL_STEPS = ("寒", "凉", "平", "温", "热")
INTENSITY_STEPS = ("清透", "平和", "醇厚")
PACE_VALUES = ("缓", "平", "急")

SEASON_THERMAL = {"春": "平", "夏": "凉", "秋": "平", "冬": "温"}
SEASON_BY_MONTH = {3: "春", 4: "春", 5: "春", 6: "夏", 7: "夏", 8: "夏", 9: "秋", 10: "秋", 11: "秋", 12: "冬", 1: "冬", 2: "冬"}
INTENSITY_BY_TEXT = {
    "高浓度、重层次": "醇厚",
    "中等浓度、清透": "平和",
    "低浓度、温润": "清透",
    "中等偏高": "醇厚",
    "低浓度、靠体温挥发": "清透",
    "依收礼场景定": "平和",
}
ZHIXING_PACE = {"破": "缓", "危": "缓", "闭": "缓"}
MEIHUA_PACE = {"用生体": "平", "比和": "平", "体克用": "急", "用克体": "缓", "体生用": "缓"}
TIER_PACE = {"low": "缓", "mid": "平", "high": "急"}
MOON_PACE = {"new_moon": "缓", "last_quarter": "缓", "full_moon": "平", "first_quarter": "平"}
WUXING_THERMAL_SHIFT = {"木": 1, "火": 1, "土": 0, "金": -1, "水": -1}
CONTROLLING = {"木": "土", "土": "水", "水": "火", "火": "金", "金": "木"}


def load_elements():
    path = skill("zodiac") / "knowledge" / "zodiac-elements.json"
    return json.loads(path.read_text(encoding="utf-8"))


def stem_element(elements, ganzhi: str):
    if not ganzhi:
        return None
    stem = ganzhi[0]
    for row in elements.get("ganzhi", {}).get("heavenlyStems", {}).get("items", []):
        if row.get("stem") == stem:
            return row.get("element")
    return None


def branch_element(elements, ganzhi: str):
    if not ganzhi or len(ganzhi) < 2:
        return None
    branch = ganzhi[1]
    for row in elements.get("chineseElements", {}).get("items", []):
        if row.get("branch") == branch:
            return row.get("element")
    return None


def line_map(lines):
    return {env.line: env for env in lines}


def build_iiv(content: Content, lines, request: dict) -> dict:
    elements = load_elements()
    lm = line_map(lines)
    wx = content.library["wuxing"]
    contributions = []

    def add(layer, label, element, weight, level, source):
        if element in ELEMENTS and weight > 0:
            contributions.append({"layer": layer, "label": label, "element": element, "weight": weight, "level": level, "source": source})

    bazi = lm.get("bazi")
    if bazi and bazi.status in ("ok", "degraded"):
        payload = bazi.payload
        dm = (payload.get("derived") or {}).get("day_master") or {}
        month_branch = ((payload.get("chart") or {}).get("pillar_details") or {}).get("month", {}).get("branch_element")
        add("base", "八字日主", dm.get("element"), 0.40 * 0.7, "L1", "scripts/derive_facts.py day_master")
        add("base", "八字月支", month_branch, 0.40 * 0.3, "L1", "scripts/canonical_engine.py pillar_details.month")

    ziwei = lm.get("ziwei")
    if ziwei and ziwei.status in ("ok", "degraded"):
        cls = (ziwei.payload.get("chart") or {}).get("five_elements_class") or ""
        add("base", "紫微五行局", cls[:1] if cls[:1] in ELEMENTS else None, 0.25, "L1", "lib/chart.js five_elements_class")

    zodiac = lm.get("zodiac")
    if zodiac and zodiac.status in ("ok", "degraded"):
        payload = zodiac.payload
        add("base", "生肖地支五行", (payload.get("animal") or {}).get("element"), 0.10, "L1", "knowledge/zodiac-elements.json chineseElements")
        lum = payload.get("luminary")
        add("base", "本命宿七曜", wx["luminary"].get(lum), 0.10, wx["levels"]["luminary"], wx["sources"]["luminary"])
        sign_el = (payload.get("sign") or {}).get("element")
        natal_env = lm.get("natal")
        natal_ok = natal_env is not None and natal_env.status in ("ok", "degraded")
        add("base", "星座元素", wx["western_element"].get(sign_el), 0.05 if natal_ok else 0.15, wx["levels"]["western_element"], wx["sources"]["western_element"])
        if natal_ok:
            sign_element = {s.get("key"): s.get("element") for s in elements.get("signs", {}).get("items", [])}
            asc = natal_env.payload.get("ascendant")
            add("base", "上升星座元素", wx["western_element"].get(sign_element.get(asc)), 0.10, wx["levels"]["western_element"], wx["sources"]["western_element"])

    almanac = lm.get("almanac")
    day_element = None
    xiu_element = None
    if almanac and almanac.status in ("ok", "degraded"):
        evidence = almanac.payload.get("evidence") or {}
        ganzhi_day = (evidence.get("ganzhi") or {}).get("day")
        day_element = stem_element(elements, ganzhi_day)
        add("day", "当日天干", day_element, 0.45 * 0.7, "L1", "内嵌历法内核 ganzhi.day")
        add("day", "当日地支", branch_element(elements, ganzhi_day), 0.45 * 0.3, "L1", "knowledge/zodiac-elements.json chineseElements")
        xiu_name = ((evidence.get("rich_fields") or {}).get("fields") or {}).get("xiu", {}).get("value") or ((evidence.get("rich_fields") or {}).get("fields") or {}).get("xiu", {}).get("name")
        lum_map = {}
        for lum, names in (elements.get("mansionXingQin", {}).get("byLuminary") or {}).items():
            for full in names:
                lum_map[full[0]] = lum
        xiu_element = wx["luminary"].get(lum_map.get(xiu_name))
        add("day", "当日宿七曜", xiu_element, 0.25, wx["levels"]["luminary"], wx["sources"]["luminary"])

    yijing = lm.get("yijing")
    if yijing and yijing.status in ("ok", "degraded"):
        results = yijing.payload.get("results") or {}
        ly = results.get("liuyao") or {}
        mh = results.get("meihua") or {}
        add("context", "六爻卦宫五行", ly.get("palace_wuxing"), 0.55 * 0.5, "L2", "scripts/liuyao_cast_liuyao.py palace_wuxing")
        ti_yong = mh.get("ti_yong") or {}
        add("context", "梅花体卦五行", ti_yong.get("ti_wuxing"), 0.55 * 0.25, "L2", "scripts/meihua_meihua.py ti_yong.ti_wuxing")
        add("context", "梅花用卦五行", ti_yong.get("yong_wuxing"), 0.55 * 0.25, "L2", "scripts/meihua_meihua.py ti_yong.yong_wuxing")

    layer_weights = {"base": 0.5, "day": 0.3, "context": 0.2}
    layer_sums = {k: {e: 0.0 for e in ELEMENTS} for k in layer_weights}
    for c in contributions:
        layer_sums[c["layer"]][c["element"]] += c["weight"]
    totals = {e: 0.0 for e in ELEMENTS}
    for layer, weight in layer_weights.items():
        s = sum(layer_sums[layer].values())
        if s <= 0:
            continue
        for e in ELEMENTS:
            totals[e] += weight * layer_sums[layer][e] / s
    scale = 100.0 / sum(totals.values()) if sum(totals.values()) > 0 else 0
    wuxing = {e: round(totals[e] * scale, 1) for e in ELEMENTS}
    dominant = max(wuxing, key=lambda e: wuxing[e]) if scale else None

    use_date = request["use_date"]
    season = SEASON_BY_MONTH[int(use_date[5:7])]
    season_row = content.season_row(season)
    thermal_target = SEASON_THERMAL[season]
    thermal_sources = [{"label": "季节框架", "value": thermal_target, "level": "L2", "source": "knowledge/市-竞品归因节气器物.md 5.3"}]
    if dominant:
        shift = WUXING_THERMAL_SHIFT[dominant]
        if shift:
            idx = THERMAL_STEPS.index(thermal_target) + shift
            idx = max(0, min(len(THERMAL_STEPS) - 1, idx))
            thermal_sources.append({"label": "五行主导取向", "value": THERMAL_STEPS[idx], "level": "L3", "source": "本产品自建，待校准"})
    final_thermal = thermal_sources[-1]["value"] if len(thermal_sources) > 1 else thermal_target

    scene_input = request["scene"]
    canonical, scene_note = content.canonical_scene(scene_input)
    scene_row = content.scene_row(canonical) if canonical else None
    intensity = INTENSITY_BY_TEXT.get((scene_row or {}).get("浓度取向"), "平和")
    intensity_sources = [{"label": "场景浓度表", "value": intensity, "level": "L2", "source": "knowledge/方-香方量化基准与工艺参数卡.md 三、场景浓度基准"}]
    if almanac and almanac.status in ("ok", "degraded"):
        ts = (((almanac.payload.get("evidence") or {}).get("rich_fields") or {}).get("fields") or {}).get("tianShenType") or {}
        label = ts.get("value") if isinstance(ts, dict) else ts
        if isinstance(label, str) and "黑道" in label:
            idx = max(0, INTENSITY_STEPS.index(intensity) - 1)
            intensity_sources.append({"label": "值神黑道降档", "value": INTENSITY_STEPS[idx], "level": "L3", "source": "本产品自建，待校准"})
            intensity = INTENSITY_STEPS[idx]

    pace_votes = {}
    pace_sources = []
    if almanac and almanac.status in ("ok", "degraded"):
        zx = (((almanac.payload.get("evidence") or {}).get("rich_fields") or {}).get("fields") or {}).get("zhiXing") or {}
        zx_value = zx.get("value") if isinstance(zx, dict) else zx
        if zx_value:
            pace = ZHIXING_PACE.get(zx_value, "平")
            pace_votes[pace] = pace_votes.get(pace, 0) + 0.30
            pace_sources.append({"label": "建除十二神", "value": pace, "level": "L3", "source": "本产品自建映射，待校准"})
    if yijing and yijing.status in ("ok", "degraded"):
        rel = ((yijing.payload.get("results") or {}).get("meihua") or {}).get("relation") or {}
        level_text = (rel.get("ben") or {}).get("level") or ""
        pace = next((v for k, v in MEIHUA_PACE.items() if k in level_text), "平")
        pace_votes[pace] = pace_votes.get(pace, 0) + 0.55
        pace_sources.append({"label": "梅花体用判级", "value": pace, "level": "L3", "source": "本产品自建映射，待校准"})
    natal_for_pace = lm.get("natal")
    if natal_for_pace is not None and natal_for_pace.status in ("ok", "degraded"):
        phase = (natal_for_pace.payload.get("moon_phase") or {}).get("phaseText")
        if phase:
            pace = MOON_PACE.get(phase, "平")
            pace_votes[pace] = pace_votes.get(pace, 0) + 0.25
            pace_sources.append({"label": "月相", "value": pace, "level": "L3", "source": "本产品自建映射，待校准"})
    if zodiac and zodiac.status in ("ok", "degraded"):
        tier = ((zodiac.payload.get("fortune") or {}).get("tier"))
        if tier:
            pace = TIER_PACE.get(tier, "平")
            pace_votes[pace] = pace_votes.get(pace, 0) + 0.45
            pace_sources.append({"label": "星座当日档位", "value": pace, "level": "L3", "source": "本产品自建映射，待校准"})
    pace = max(pace_votes, key=lambda k: pace_votes[k]) if pace_votes else "平"

    hours = []
    hour_policy = "只作软偏好"
    if almanac and almanac.status in ("ok", "degraded"):
        ha = (almanac.payload.get("evidence") or {}).get("hour_advice") or {}
        hour_policy = ha.get("usage_rule", hour_policy)
        for row in ha.get("hours", []):
            if row.get("tier") == "recommended":
                hours.append({"hour": row.get("hour"), "range": row.get("range"), "spirit": row.get("spirit")})

    avoid_materials = [a for a in content.library["avoid"]["materials"] if a["action"] in ("block", "warn")]
    audience_hits = [a for a in content.library["avoid"]["audiences"] if request.get("audience", {}).get(a["key"])]

    return {
        "wuxing": wuxing,
        "wuxing_dominant": dominant,
        "wuxing_contributions": contributions,
        "wuxing_layer_weights": layer_weights,
        "thermal": {"target": final_thermal, "sources": thermal_sources},
        "intensity": {"value": intensity, "sources": intensity_sources},
        "pace": {"value": pace, "sources": pace_sources},
        "scene": {"input": scene_input, "canonical": canonical, "note": scene_note, "row": scene_row},
        "season": {"value": season, "row": season_row},
        "hour": {"advice": hours, "policy": hour_policy},
        "avoid": {"materials": avoid_materials, "audiences": audience_hits, "user": request.get("avoid_materials", [])},
        "day_element": day_element,
        "xiu_element": xiu_element,
    }


def arbitrate(iiv: dict, lines) -> dict:
    divergences = []
    base_dom = None
    base_layer = {}
    for c in iiv["wuxing_contributions"]:
        if c["layer"] == "base":
            base_layer[c["element"]] = base_layer.get(c["element"], 0) + c["weight"]
    if base_layer:
        base_dom = max(base_layer, key=lambda e: base_layer[e])
    day_dom = iiv.get("day_element")
    if base_dom and day_dom and CONTROLLING.get(base_dom) == day_dom:
        divergences.append({
            "type": "wuxing_clash",
            "parties": [f"底色主导{base_dom}", f"当日天干{day_dom}"],
            "resolution": "君材按底色取向，佐使按当日加减；不改变香材安全性判断",
            "level": "L3",
        })
    thermal_sources = iiv["thermal"]["sources"]
    if len(thermal_sources) > 1 and thermal_sources[0]["value"] != thermal_sources[1]["value"]:
        divergences.append({
            "type": "thermal_conflict",
            "parties": [f"季节框架{thermal_sources[0]['value']}", f"五行取向{thermal_sources[1]['value']}"],
            "resolution": "季节框架优先，五行取向只作加减说明",
            "level": "L3",
        })
    intensity_sources = iiv["intensity"]["sources"]
    if len(intensity_sources) > 1 and intensity_sources[0]["value"] != intensity_sources[1]["value"]:
        divergences.append({
            "type": "intensity_conflict",
            "parties": [f"场景浓度{intensity_sources[0]['value']}", f"值神降档{intensity_sources[1]['value']}"],
            "resolution": "场景浓度优先，值神只作降档提示",
            "level": "L3",
        })
    ok_lines = [e.line for e in lines if e.status == "ok"]
    degraded = [e.line for e in lines if e.status == "degraded"]
    if len(ok_lines) >= 4 and not divergences:
        confidence = "high"
    elif len(ok_lines) >= 3:
        confidence = "medium"
    else:
        confidence = "low"
    return {
        "weights_version": "w1.0.0",
        "steps": ["口径对齐", "维度归一", "权重分层", "冲突降级", "不确定性表达"],
        "divergences": divergences,
        "confidence": confidence,
        "lines_ok": ok_lines,
        "lines_degraded": degraded,
    }


def select_form(content: Content, iiv: dict, request: dict):
    rules = content.rules
    canonical = iiv["scene"]["canonical"]
    candidates = rules["scene_form"]["map"].get(canonical, [])
    available = set(request.get("available_tools") or [])
    declared = bool(available)

    def missing_for(form):
        if not declared:
            return []
        return [t["name"] for t in content.required_tools_for_form(form) if not content.tool_satisfied(t, available)]

    for form in candidates:
        if not missing_for(form):
            note = "未声明可用器具，按场景首选形态给方案，器具标为需补" if not declared else None
            return form, [], note
    blocked = [f"{form} 缺 {'、'.join(missing_for(form))}" for form in candidates if missing_for(form)]
    for form in rules["form_fallback"]["map"].get(candidates[0], []) if candidates else []:
        if not missing_for(form):
            return form, [], f"首选形态器具不可得（{'；'.join(blocked)}），降级为 {form}"
    return (candidates[0] if candidates else None), [], f"候选形态器具均不可得（{'；'.join(blocked)}），仍按首选形态给方案并标注需补"


def select_spec(content: Content, form: str, duration_min: int | None):
    specs = {row["形态"]: row for row in content.spec_rows()}
    if form != "线香":
        return None
    if duration_min is None:
        return specs.get("标准线香")
    if duration_min <= 30:
        return specs.get("细线香")
    if duration_min <= 60:
        return specs.get("标准线香")
    return specs.get("粗线香")


def select_materials(content: Content, iiv: dict):
    rules = content.rules
    thermal_target = iiv["thermal"]["target"]
    allowed = rules["thermal_filter"]["map"].get(thermal_target, ["平"])
    season_row = iiv["season"]["row"] or {}
    season_names = [n.strip() for n in (season_row.get("可用香材") or "").replace("、", ",").split(",") if n.strip()]
    blocked = {a["name"] for a in iiv["avoid"]["materials"] if a["action"] == "block"}
    blocked |= set(iiv["avoid"]["user"])
    warn = {a["name"]: a["message"] for a in iiv["avoid"]["materials"] if a["action"] == "warn"}
    pool = [m for m in content.materials if m["name"] not in blocked]

    role_rows = {row["角色"]: row for row in content.extracted.get("role_ratio", [])}

    def overlaps(ratio, interval):
        if not ratio:
            return False
        return not (ratio[1] < interval[0] or ratio[0] > interval[1])

    nature_map = content.library["wuxing"]["nature"]

    def score(m, interval):
        s = 0.0
        nature = nature_map.get(m["nature"], m["nature"])
        if nature in allowed:
            s += 3 - allowed.index(nature)
        if m["name"] in season_names:
            s += 2
        if overlaps(m["ratio"], interval):
            s += 2
        if m["roles"]:
            s += 1
        return s

    picks = []
    used = set()
    missing_roles = []
    for target in rules["role_targets"]["roles"]:
        role = target["role"]
        candidates = [m for m in pool if role in m["roles"] and m["name"] not in used]
        if not candidates:
            missing_roles.append(role)
            continue
        def fit(m):
            if not m["ratio"]:
                return 0.0
            return min(m["ratio"][1], target["ratio"][1]) - max(m["ratio"][0], target["ratio"][0])

        candidates.sort(key=lambda m: (-score(m, target["ratio"]), -fit(m), m["name"]))
        for m in candidates[: target["count"]]:
            used.add(m["name"])
            ratio_note = None
            if m["ratio"] and not overlaps(m["ratio"], target["ratio"]):
                signal = (role_rows.get(role) or {}).get("偏离信号", "")
                ratio_note = f"该香材常用占比与{role}位区间不重叠，{signal}"
            elif m["ratio"] and m["ratio"][1] == target["ratio"][0]:
                ratio_note = f"该香材常用占比上限仅达{role}位区间下限，注意主调清晰度"
            picks.append({
                "role": role,
                "name": m["name"],
                "ratio": m["ratio"] or target["ratio"],
                "role_interval": target["ratio"],
                "ratio_note": ratio_note,
                "nature": m["nature"],
                "tastes": m["tastes"],
                "meridians": m["meridians"],
                "role_text": m["role_text"],
                "taboo": m["taboo"],
                "substitutes": m["substitutes"],
                "level": "L1",
                "source": m["source"],
                "warn": warn.get(m["name"]),
            })
    return picks, missing_roles, blocked, season_names


def material_wuxing_note(content: Content, material: dict):
    wx = content.library["wuxing"]
    rule = wx["material_rule"]
    counts = {}
    for taste in material["tastes"]:
        el = wx["taste"].get(taste)
        if el:
            counts[el] = counts.get(el, 0) + rule["taste_weight"]
    for meridian in material["meridians"]:
        el = wx["meridian"].get(meridian)
        if el:
            counts[el] = counts.get(el, 0) + rule["meridian_weight"] / max(1, len(material["meridians"]))
    if not counts:
        return None
    total = sum(counts.values())
    raw = {el: value / total * 100 for el, value in counts.items()}
    percent = {el: int(value) for el, value in raw.items()}
    remainder = 100 - sum(percent.values())
    for el in sorted(raw, key=lambda k: -(raw[k] - percent[k]))[:remainder]:
        percent[el] += 1
    ranked = sorted(percent.items(), key=lambda kv: -kv[1])
    return {
        "material": material["name"],
        "tendency": [{"element": el, "percent": value} for el, value in ranked],
        "level": rule["level"],
        "note": rule["note"],
    }


def compose(content: Content, request: dict, calibration, lines, iiv: dict, arbitration: dict, plan_id: str) -> dict:
    rules = content.rules
    form, _, form_note = select_form(content, iiv, request)
    duration = request.get("duration_min")
    spec = select_spec(content, form, duration)
    picks, missing_roles, blocked, season_names = select_materials(content, iiv)
    pace_factor = rules["pace_adjust"]["map"].get(iiv["pace"]["value"], 1.0)
    flow = content.flow(form) if form else None
    steps = []
    if flow:
        for step in flow["steps"]:
            steps.append({
                "seq": step["seq"],
                "name": step["name"],
                "action": step["action"],
                "duration_min": round(step["duration_min"] * pace_factor),
                "check": step["check"],
                "fail_signal": step["fail_signal"],
                "level": flow["level"],
                "source": flow["source"],
            })
    tools = []
    available = set(request.get("available_tools") or [])
    required_ids = {t["id"] for t in content.required_tools_for_form(form)} if form else set()
    for t in content.tools_for_form(form) if form else []:
        tools.append({
            "id": t["id"],
            "name": t["name"],
            "use": t["use"],
            "necessity": "required" if t["id"] in required_ids else "optional",
            "alternatives": t.get("alternatives", []),
            "level": t["level"],
            "source": t["source"],
            "need_to_supply": bool(available) and not content.tool_satisfied(t, available),
        })
    gap_tools = [t["name"] for t in content.gap_tools() if form and form in t.get("forms", [])]

    claims = []
    for p in picks:
        claims.append({
            "claim_id": f"c-mat-{p['name']}",
            "layer": "fact",
            "level": p["level"],
            "source": p["source"],
            "rule_id": "ALG-MAT-001",
            "confidence": "high",
            "text": f"{p['role']}位取{p['name']}，常用占比 {int(p['ratio'][0] * 100)}% 至 {int(p['ratio'][1] * 100)}%，性味为{'、'.join(p['tastes']) or '未载'}，{p['nature'] or '寒热未载'}。",
        })
    if spec:
        claims.append({
            "claim_id": "c-spec",
            "layer": "fact",
            "level": "L2",
            "source": "knowledge/方-香方量化基准与工艺参数卡.md 4.3 成型规格",
            "rule_id": "R-SPEC-001",
            "confidence": "high",
            "text": f"{spec['形态']}直径 {spec['直径']}，单支 {spec['单支克重']}，燃烧 {spec['燃烧时长']}，适用 {spec['适用场景']}。",
        })
    scene_row = iiv["scene"]["row"] or {}
    if scene_row:
        claims.append({
            "claim_id": "c-scene",
            "layer": "fact",
            "level": "L2",
            "source": "knowledge/方-香方量化基准与工艺参数卡.md 三、场景浓度基准",
            "rule_id": "R-SCENE-001",
            "confidence": "high",
            "text": f"{iiv['scene']['canonical']}场景的浓度取向为{scene_row.get('浓度取向')}，烟量要求{scene_row.get('烟量要求')}，留香预期{scene_row.get('留香预期')}，{scene_row.get('禁忌')}。",
        })
    season_row = iiv["season"]["row"] or {}
    if season_row:
        claims.append({
            "claim_id": "c-season",
            "layer": "fact",
            "level": "L2",
            "source": "knowledge/市-竞品归因节气器物.md 5.3 已可确认的框架",
            "rule_id": "R-SEASON-001",
            "confidence": "high",
            "text": f"{iiv['season']['value']}季气机特征为{season_row.get('气机特征')}，用香取向{season_row.get('用香取向')}，可用香材{season_row.get('可用香材')}。",
        })

    traditional = []
    dominant = iiv["wuxing_dominant"]
    if dominant:
        traditional.append({
            "label": "五行取向",
            "text": rules["wuxing_notes"]["map"][dominant],
            "level": rules["wuxing_notes"]["level"],
            "source": rules["wuxing_notes"]["source"],
        })
    for p in picks:
        note = material_wuxing_note(content, p)
        if note:
            traditional.append({"label": "香材五行倾向", "text": f"{p['name']}的五行倾向为" + "、".join(f"{t['element']}{t['percent']}%" for t in note["tendency"]) + "，由五味与归经推导。", "level": note["level"], "source": note["note"]})
    natal_env = next((e for e in lines if e.line == "natal"), None)
    if natal_env is not None and natal_env.status in ("ok", "degraded"):
        sign_cn = {s.get("key"): s.get("cn") for s in load_elements().get("signs", {}).get("items", [])}
        payload = natal_env.payload
        stars = {s.get("star"): s for s in payload.get("stars", [])}
        parts = [
            f"上升在{sign_cn.get(payload.get('ascendant'), '未取')}",
            f"太阳在{sign_cn.get((stars.get('sun') or {}).get('sign'), '未取')}",
            f"月亮在{sign_cn.get((stars.get('moon') or {}).get('sign'), '未取')}",
        ]
        from .readings import PLANET_CN

        retro = [PLANET_CN.get(r.get("star"), r.get("star")) for r in (payload.get("retrograde") or [])]
        if retro:
            parts.append("逆行星为" + "、".join(retro))
        traditional.append({"label": "本命盘", "text": "，".join(parts) + "。", "level": "L2", "source": "engine/astro/horoscope.mjs"})
    for d in arbitration["divergences"]:
        traditional.append({"label": "分歧说明", "text": f"{d['parties'][0]}与{d['parties'][1]}取向不同，{d['resolution']}。", "level": d["level"], "source": "五步仲裁"})
    if iiv["hour"]["advice"]:
        traditional.append({"label": "时辰建议", "text": "当日传统上偏顺的时辰为" + "、".join(f"{h['hour']}时（{h['range']}）" for h in iiv["hour"]["advice"][:4]) + "，仅作软偏好。", "level": "L2", "source": "黄历 hour_advice"})

    safety = []
    pick_names = {p["name"] for p in picks}
    user_avoid = set(iiv["avoid"]["user"])
    for a in iiv["avoid"]["materials"]:
        relevant = (a["name"] in pick_names) or (a["name"] in user_avoid)
        if relevant:
            safety.append({"type": "material", "name": a["name"], "action": a["action"], "message": a["message"], "level": a["level"], "source": a["source"]})
    safety.append({"type": "regulated", "action": "note", "message": "本方案不使用受保护与管制香材；含麝香的古方一律以排草或人工麝香重构。", "level": "L1", "source": "knowledge/材-香药性味与配伍角色表.md 2.5"})
    for p in picks:
        if p["taboo"]:
            safety.append({"type": "taboo", "name": p["name"], "action": "note", "message": f"{p['name']}：{p['taboo']}（传统说法，不构成医学建议）", "level": "L2", "source": p["source"]})
    safety.append({"type": "general", "action": "note", "message": content.rules["disclaimers"]["safety"], "level": "L1", "source": "references/redlines.md 伦理第 11 条"})

    alternatives = []
    if form and form != "线香":
        alternatives.append({"name": "无线香器具时的备选", "form": "线香", "reason": "线香只需香炉或香筒与香灰，器具门槛最低", "level": "L3"})
    if form == "线香":
        alternatives.append({"name": "无明火时的备选", "form": "香囊佩香", "reason": "佩香无烟，适合不便明火的空间", "level": "L3"})

    summary_parts = []
    if season_row:
        summary_parts.append(f"{iiv['season']['value']}季用香取向{season_row.get('用香取向')}")
    if picks:
        summary_parts.append(f"以{picks[0]['name']}为君")
    if form:
        summary_parts.append(f"用香方式取{form}")
    if iiv["hour"]["advice"]:
        summary_parts.append("传统偏顺时辰为" + "、".join(h["hour"] for h in iiv["hour"]["advice"][:3]))
    summary = "，".join(summary_parts) + "。"

    from .products import build_products

    products = build_products(content, picks, form, spec, summary, iiv["scene"]["canonical"])

    return {
        "plan_id": plan_id,
        "status": "draft",
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "input_summary": {
            "scene": request["scene"],
            "canonical_scene": iiv["scene"]["canonical"],
            "use_date": request["use_date"],
            "use_hour": request.get("use_hour"),
            "channel": request.get("channel", "public"),
            "minor": bool(request.get("is_minor", False)),
        },
        "calibration": calibration.to_dict(),
        "lines": [{"line": e.line, "status": e.status, "engine": e.engine, "caliber": e.caliber, "warnings": e.warnings, "facts": e.facts, "traditional": e.traditional, "elapsed_ms": e.elapsed_ms} for e in lines],
        "iiv": {k: v for k, v in iiv.items() if k not in ("wuxing_contributions",)},
        "arbitration": arbitration,
        "materials": picks,
        "missing_roles": missing_roles,
        "blocked_materials": sorted(blocked),
        "form": {"name": form, "note": form_note or ("包内无该形态的规格行，规格标待补" if spec is None else None), "spec": spec, "level": "L2", "source": rules["scene_form"]["source"]},
        "tools": tools,
        "gap_tools": gap_tools,
        "flow": {"name": form, "steps": steps, "level": flow["level"] if flow else None, "source": flow["source"] if flow else None, "pace_factor": pace_factor},
        "summary": {"text": summary, "level": "L3", "source": "本产品按规则与算法生成"},
        "claims": claims,
        "traditional": traditional,
        "alternatives": alternatives,
        "safety": safety,
        "products": products,
        "disclaimers": [rules["disclaimers"]["general"], rules["disclaimers"]["traditional"]],
    }
