"""五个技能包的适配层。每条线索统一返回 LineEnvelope，不改技能输出，不写技能包。

调用纪律：全部只读；八字落临时文件到系统临时目录；紫微不传经度避免二次校正；
星座直调引擎函数不触发用户档案写入；易经直调引擎并显式传种子与日期时辰。
"""
from __future__ import annotations

import hashlib
import json
import tempfile
from datetime import date, datetime
from pathlib import Path

from .core import LineEnvelope, fact, run_json, run_node_json, run_python_snippet, skill

ZHI_BY_HOUR = ["子", "丑", "寅", "卯", "辰", "巳", "午", "未", "申", "酉", "戌", "亥"]
ZHI_HOURS = ["23", "0", "1", "3", "5", "7", "9", "11", "13", "15", "17", "19"]


def hour_to_zhi(hour: int) -> str:
    if hour == 23:
        return "子"
    return ZHI_BY_HOUR[((hour + 1) // 2) % 12]


def birth_key(birth: dict) -> str:
    raw = json.dumps({k: birth.get(k) for k in ("datetime", "calendar", "timezone", "longitude", "gender", "day_boundary")}, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def derive_seed(birth: dict, use_date: str, scene: str, question: str) -> int:
    raw = f"{birth_key(birth)}|{use_date}|{scene}|{question}"
    return int(hashlib.sha256(raw.encode("utf-8")).hexdigest()[:8], 16) % 2147483647


def derive_numbers(seed: int):
    digest = hashlib.sha256(str(seed).encode("utf-8")).digest()
    return [1 + digest[i] % 99 for i in range(3)]


def bazi_line(birth: dict, calibration, use_year: int) -> LineEnvelope:
    env = LineEnvelope(line="bazi", status="ok", engine={"package": "mysticism-bazi-advisor", "entry": "scripts/canonical_engine.py"})
    root = skill("bazi")
    precision = birth.get("time_precision", "minute")
    payload = {
        "task": "quick_chart",
        "calendar": birth.get("calendar", "solar"),
        "is_leap_month": bool(birth.get("is_leap_month", False)),
        "birth_datetime": birth["datetime"],
        "time_precision": precision,
        "timezone": birth["timezone"],
        "gender_for_luck_cycle": birth.get("gender") or "unspecified",
        "day_boundary_sect": birth.get("day_boundary", "early_zi"),
        "solar_time_policy": "apply" if calibration.applied else "do_not_apply",
        "privacy_mode": "anonymous",
        "subject_is_minor": bool(birth.get("is_minor", False)),
        "high_impact_use": False,
    }
    if calibration.longitude is not None:
        payload["birth_place"] = {"longitude": calibration.longitude}
    with tempfile.TemporaryDirectory() as tmp:
        tmpdir = Path(tmp)
        (tmpdir / "in.json").write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        ok, normalized, ms1 = run_json(["scripts/normalize_input.py", tmpdir / "in.json"], cwd=root)
        if not ok:
            env.status, env.error, env.elapsed_ms = "failed", normalized, ms1
            return env
        (tmpdir / "s1.json").write_text(json.dumps(normalized, ensure_ascii=False), encoding="utf-8")
        ok, chart, ms2 = run_json(["scripts/canonical_engine.py", tmpdir / "s1.json"], cwd=root)
        if not ok:
            env.status, env.error, env.elapsed_ms = "failed", chart, ms1 + ms2
            return env
        (tmpdir / "s2.json").write_text(json.dumps(chart, ensure_ascii=False), encoding="utf-8")
        ok, derived, ms3 = run_json(["scripts/derive_facts.py", tmpdir / "s2.json"], cwd=root)
        if not ok:
            env.status, env.error, env.elapsed_ms = "failed", derived, ms1 + ms2 + ms3
            return env
        ok, annual, ms4 = run_json(["scripts/luck_cycle_engine.py", tmpdir / "s2.json", "--from-year", use_year, "--to-year", use_year], cwd=root)
        env.elapsed_ms = ms1 + ms2 + ms3 + ms4
        if not ok:
            env.warnings.append("岁运脚本失败，本线不含流年事实")
            annual = {}
    env.payload = {"chart": chart, "derived": derived, "annual": annual}
    env.caliber = {
        "engine": chart.get("engine"),
        "day_boundary": birth.get("day_boundary", "early_zi"),
        "solar_time_policy": payload["solar_time_policy"],
        "true_solar": chart.get("true_solar_datetime"),
        "calculation_options": chart.get("calculation_options"),
        "precision": chart.get("precision"),
    }
    env.warnings.extend(normalized.get("normalization_warnings", []))
    env.warnings.extend(chart.get("precision", {}).get("warnings", []))
    if not chart.get("luck_cycles"):
        env.warnings.append("性别未提供或为未指定，大运为空")
    if precision in ("unknown", "range"):
        env.status = "degraded"
        env.warnings.append("时辰未知，只作三柱或候选分析")
    dm = derived.get("day_master", {})
    strength = derived.get("strength_assessment", {})
    env.facts.append(fact("derived.day_master", dm, "L1", "scripts/derive_facts.py"))
    env.facts.append(fact("derived.strength_assessment.strength", strength.get("strength"), "L2", "scripts/strength_analysis.py"))
    env.facts.append(fact("derived.strength_assessment.score", strength.get("score"), "L2", "scripts/strength_analysis.py"))
    env.facts.append(fact("chart.pillars", chart.get("pillars"), "L1", "scripts/canonical_engine.py"))
    env.facts.append(fact("chart.solar_terms", chart.get("solar_terms"), "L1", "scripts/canonical_engine.py"))
    if annual.get("annual_facts"):
        env.facts.append(fact("annual.annual_facts", annual["annual_facts"], "L1", "scripts/luck_cycle_engine.py"))
    env.traditional.append({"note": "喜用神不落字段，本产品不推断喜用", "level": "L3", "source": "八字包未计算喜用"})
    return env


def ziwei_line(birth: dict, calibration, use_date: str) -> LineEnvelope:
    env = LineEnvelope(line="ziwei", status="ok", engine={"package": "ziwei-doushu", "entry": "lib/pipeline.py run"})
    gender = birth.get("gender")
    if gender not in ("男", "女"):
        env.status = "unavailable"
        env.warnings.append("紫微斗数需要性别为男或女，本线不调用")
        return env
    if birth.get("calendar", "solar") != "solar":
        env.status = "unavailable"
        env.warnings.append("紫微斗数只支持公历，本线不调用")
        return env
    root = skill("ziwei")
    moment = datetime.fromisoformat(calibration.true_solar)
    policy = "late_zi_split" if (birth.get("day_boundary") == "late_zi" and moment.hour == 23) else "early_zi"
    payload = {"birth_time": moment.strftime("%Y-%m-%dT%H:%M:%S"), "gender": gender, "time_policy": policy}
    ok, data, ms = run_json(["lib/pipeline.py", "run"], cwd=root, stdin_text=json.dumps(payload, ensure_ascii=False), timeout=12.0)
    env.elapsed_ms = ms
    if not ok or not data.get("success"):
        env.status = "failed"
        env.error = data if isinstance(data, dict) else {"code": "E_ZIWEI", "message": str(data)}
        return env
    chart = data.get("chart") or {}
    analysis = data.get("analysis") or {}
    confidence = data.get("confidence") or {}
    env.payload = {"chart": chart, "analysis": analysis, "confidence": confidence}
    env.caliber = {
        "engine": (chart.get("meta") or {}).get("engine"),
        "engine_version": (chart.get("meta") or {}).get("engine_version"),
        "canonical_chart_version": chart.get("canonical_chart_version"),
        "time_policy": (chart.get("calibration") or {}).get("time_policy"),
        "time_source": "orchestrator_true_solar",
        "note": "时辰由编排层统一真太阳时给出，紫微内置经度模型未启用，因此包内经度为降级值",
    }
    env.warnings.extend(chart.get("warnings", []))
    env.warnings.append("包内经度降级告警来自未传经度，属预期；本线时辰以编排层为准")
    if not analysis:
        env.status = "degraded"
        env.warnings.append("分析层返回空对象，飞化链不可用")
    use_year = int(use_date[:4])
    birth_year = moment.year
    nominal_age = use_year - birth_year + 1
    decadal = None
    yearly_palace = None
    for palace in chart.get("palaces", []):
        rng = (palace.get("decadal") or {}).get("range")
        if rng and rng[0] <= nominal_age <= rng[1]:
            decadal = {"palace": palace.get("name"), "range": rng, "nominal_age": nominal_age}
        if use_year in (palace.get("yearly") or []):
            yearly_palace = {"palace": palace.get("name"), "year": use_year}
    env.facts.append(fact("chart.soul_palace", chart.get("soul_palace"), "L1", "lib/chart.js"))
    env.facts.append(fact("chart.body_palace", chart.get("body_palace"), "L1", "lib/chart.js"))
    env.facts.append(fact("chart.five_elements_class", chart.get("five_elements_class"), "L1", "lib/chart.js"))
    env.facts.append(fact("derived.current_decadal", decadal, "L2", "编排层按 decadal.range 与虚岁匹配"))
    env.facts.append(fact("derived.yearly_palace", yearly_palace, "L2", "编排层按 palace.yearly 匹配"))
    env.traditional.append({"note": "命盘反映倾向与可能性，不构成既定结局", "level": "L2", "source": "紫微包边界声明"})
    if confidence:
        env.traditional.append({"confidence": confidence.get("level"), "basis": confidence.get("basis"), "level": "L2", "source": "lib/confidence.py"})
    return env


def almanac_line(use_date: str, timezone: str) -> LineEnvelope:
    env = LineEnvelope(line="almanac", status="ok", engine={"package": "mysticism-lunar-almanac-professional", "entry": "scripts/almanac_core.py"})
    root = skill("almanac")
    request = {"intent": "daily_query", "date": use_date, "mode": "standard", "timezone": timezone}
    ok, data, ms = run_json(["scripts/almanac_core.py", "--request", json.dumps(request, ensure_ascii=False)], cwd=root)
    env.elapsed_ms = ms
    if not ok or data.get("status") == "error":
        env.status = "failed"
        env.error = data.get("error") if isinstance(data, dict) else {"code": "E_ALMANAC", "message": str(data)}
        return env
    evidence = (data.get("layers") or {}).get("evidence") or {}
    env.payload = {"evidence": evidence, "decision": data.get("decision")}
    env.caliber = {
        "engine_validation": evidence.get("engine_validation"),
        "rich_fields_caliber": (evidence.get("rich_fields") or {}).get("caliber_note"),
        "timezone": evidence.get("timezone"),
    }
    fields = (evidence.get("rich_fields") or {}).get("fields") or {}
    env.facts.append(fact("evidence.ganzhi", evidence.get("ganzhi"), "L1", "内嵌历法内核"))
    env.facts.append(fact("evidence.lunar", evidence.get("lunar"), "L1", "内嵌历法内核"))
    env.facts.append(fact("evidence.solar_terms", evidence.get("solar_terms"), "L1", "内嵌历法内核"))
    env.facts.append(fact("rich_fields.xiu", fields.get("xiu"), "L2", "建除通书简化口径"))
    env.facts.append(fact("rich_fields.zhiXing", fields.get("zhiXing"), "L2", "建除通书简化口径"))
    env.facts.append(fact("rich_fields.tianShenType", fields.get("tianShenType"), "L2", "建除通书简化口径"))
    env.facts.append(fact("rich_fields.positions", fields.get("positions"), "L2", "建除通书简化口径"))
    env.traditional.append({"yi": fields.get("yi"), "ji": fields.get("ji"), "level": "L2", "source": "建除通书简化口径"})
    env.traditional.append({"chongSha": fields.get("chongSha"), "level": "L2", "source": "建除通书简化口径"})
    env.traditional.append({"hour_advice": evidence.get("hour_advice"), "level": "L2", "source": "通书起例（五鼠遁），仅作软偏好"})
    if (evidence.get("engine_validation") or {}).get("status") != "dual_engine":
        env.warnings.append("历法为单内核，未做第二内核交叉校验")
    return env


ZODIAC_SNIPPET = """
import json
from datetime import date
import mansion_compat as mc
r = mc.mansion_from_solar(date({y}, {m}, {d}))
print(json.dumps(r, ensure_ascii=False, default=str))
"""


def zodiac_line(birth: dict, use_date: str) -> LineEnvelope:
    env = LineEnvelope(line="zodiac", status="ok", engine={"package": "mysticism-zodiac-fortune", "entry": "engine/scripts"})
    root = skill("zodiac")
    moment = datetime.fromisoformat(birth["datetime"])
    ok, mansion, ms1 = run_python_snippet(ZODIAC_SNIPPET.format(y=moment.year, m=moment.month, d=moment.day), cwd=root / "engine" / "scripts")
    env.elapsed_ms = ms1
    if not ok:
        env.status = "failed"
        env.error = mansion
        return env
    elements = json.loads((root / "knowledge" / "zodiac-elements.json").read_text(encoding="utf-8"))
    sign_key = mansion.get("sign")
    sign_row = next((s for s in elements.get("signs", {}).get("items", []) if s.get("key") == sign_key), {})
    animal = mansion.get("animal")
    animal_row = next((a for a in elements.get("chineseElements", {}).get("items", []) if a.get("animal") == animal), {})
    luminary_map = {}
    for lum, names in (elements.get("mansionXingQin", {}).get("byLuminary") or {}).items():
        for full in names:
            luminary_map[full[0]] = lum
    mansion_name = mansion.get("mansion")
    luminary = luminary_map.get(mansion_name)
    fortune = {}
    if sign_key:
        ok2, fdata, ms2 = run_json(
            ["engine/scripts/fortune_engine.py", "--date", use_date, "--sign", sign_key, "--period", "daily"]
            + (["--actor", animal] if animal else []),
            cwd=root,
        )
        env.elapsed_ms += ms2
        if ok2:
            fortune = fdata
        else:
            env.warnings.append("运势引擎调用失败，本线不含当日五维度")
    env.payload = {"mansion": mansion, "sign": sign_row, "animal": animal_row, "luminary": luminary, "fortune": fortune}
    env.caliber = {
        "animal_boundary": (mansion.get("animalBoundary") or {}).get("mode"),
        "engine": "mansion_compat 2.0.0 / fortune_engine fortune_card/v2",
        "fortune_timezone": (fortune.get("input") or {}).get("timezone"),
    }
    env.facts.append(fact("mansion.mansion", mansion_name, "L1", "engine/scripts/mansion_compat.py 查表"))
    env.facts.append(fact("mansion.fourSymbols", mansion.get("fourSymbols"), "L1", "engine/scripts/mansion_compat.py"))
    env.facts.append(fact("mansion.luminary", luminary, "L1", "knowledge/zodiac-elements.json mansionXingQin"))
    env.facts.append(fact("animal.element", animal_row.get("element"), "L1", "knowledge/zodiac-elements.json chineseElements"))
    env.facts.append(fact("sign.element", sign_row.get("elementCn"), "L1", "knowledge/zodiac-elements.json signs"))
    env.facts.append(fact("sign.modality", sign_row.get("modalityCn"), "L1", "knowledge/zodiac-elements.json signs"))
    if fortune:
        env.facts.append(fact("fortune.scoreTotal", fortune.get("scoreTotal"), "L2", "engine/scripts/fortune_engine.py"))
        env.facts.append(fact("fortune.tier", fortune.get("tier"), "L2", "engine/scripts/fortune_engine.py"))
        env.traditional.append({"dimensions": fortune.get("dimensions"), "luckyGuide": fortune.get("luckyGuide"), "level": "L2", "source": "确定性运势引擎"})
    if len(mansion.get("signCandidates") or []) > 1:
        env.status = "degraded"
        env.warnings.append("生日落在星座交界，需用户确认")
    if (mansion.get("animalBoundary") or {}).get("needConfirm"):
        env.status = "degraded"
        env.warnings.append("生肖分界需用户确认")
    if (mansion.get("lunar") or {}).get("isLeapMonth"):
        env.warnings.append("农历生日落在闰月，星宿按本月初一顺推")
    return env


CLARIFY_WORDS = ("这卦", "摇一卦看看", "起一卦看看", "算一卦看看", "帮我起一卦")
DAILY_MARKERS = ("今天", "今日", "明天", "后天", "上午", "下午", "晚上", "今晚", "这两天", "最近", "近期", "现在")
DAILY_MATTERS = ("会议", "开会", "见面", "出门", "谈判", "谈", "聊", "办事", "赶路", "约", "聚", "取", "送", "修", "搬", "装")


def _daily_fallback(question: str) -> bool:
    text = question or ""
    if any(word in text for word in CLARIFY_WORDS):
        return False
    return any(word in text for word in DAILY_MARKERS) or any(word in text for word in DAILY_MATTERS)


def yijing_line(birth: dict, use_date: str, use_hour: int | None, scene: str, question: str | None = None) -> LineEnvelope:
    env = LineEnvelope(line="yijing", status="ok", engine={"package": "mysticism-yijing-divination", "entry": "scripts/*_*.py 直调"})
    root = skill("yijing")
    user_question = (question or "").strip()
    question = user_question or f"今日{scene}用香取舍"
    # 用户自己问了事，卦就只由「出生 + 日期 + 所问」决定，不受之后才补上的场景影响，
    # 否则同一件事在卡片和报告里会起出两卦。
    seed = derive_seed(birth, use_date, "" if user_question else scene, question)
    numbers = derive_numbers(seed)
    hour = use_hour if use_hour is not None else 12
    if use_hour is None:
        env.warnings.append("未提供用香时辰，小六壬活六神按午时取")
    zhi = hour_to_zhi(hour)
    results = {}
    divine = {}
    if question:
        ok_d, divine_data, ms_d = run_json(["scripts/divine.py", question, "--dry-run", "--json"], cwd=root)
        env.elapsed_ms += ms_d
        if ok_d:
            divine = divine_data
            route = divine.get("route") or {}
            if route.get("domain") == "clarify" or route.get("clarify_question"):
                if _daily_fallback(question):
                    divine["route"] = {
                        "mode": "auto",
                        "domain": "daily_fortune",
                        "cast_method": "number",
                        "modules": ["xiaoliuren"],
                        "primary": "xiaoliuren",
                        "arbitration_required": True,
                        "speed_layer": True,
                        "receipt": "本次路由：技能包未匹配到具体分域，按日常顺逆起小六壬速断",
                        "clarify_question": "",
                        "unmatched_reason": route.get("unmatched_reason", ""),
                    }
                    divine["clarify_question"] = ""
                    env.caliber["route_fallback"] = "daily_fortune"
                    env.warnings.append("技能包路由未匹配到具体分域，按日常顺逆起小六壬速断，仅作参考")
                else:
                    env.status = "degraded"
                    env.warnings.append("占问事项不够具体，易经需要澄清")
            env.caliber["route"] = divine.get("route")
        else:
            env.warnings.append("单一入口路由不可用，起卦与排盘改用直调引擎")
    ok, gua, ms1 = run_json(["scripts/gua_qi_gua.py", "--json", "--seed", seed, question], cwd=root)
    env.elapsed_ms += ms1
    if ok:
        results["gua"] = gua.get("result")
    else:
        env.warnings.append("铜钱起卦失败")
    ok, liuyao, ms2 = run_json(["scripts/liuyao_cast_liuyao.py", "--json", "--seed", seed, "--day", use_date, "--question", question], cwd=root)
    env.elapsed_ms += ms2
    if ok:
        results["liuyao"] = liuyao.get("result")
    else:
        env.warnings.append("六爻装卦失败")
    ok, meihua, ms3 = run_json(
        ["scripts/meihua_meihua.py", "num", numbers[0], numbers[1], numbers[2], "--json", "--solar", use_date, "--hour", hour, "--question", question],
        cwd=root,
    )
    env.elapsed_ms += ms3
    if ok:
        results["meihua"] = meihua.get("result")
    else:
        env.warnings.append("梅花排盘失败")
    ok, xlr, ms4 = run_json(
        ["scripts/xiaoliuren_xiaoliuren.py", "num", numbers[0], numbers[1], numbers[2], "--json", "--live-hour", zhi, "--question", question],
        cwd=root,
    )
    env.elapsed_ms += ms4
    if ok:
        results["xiaoliuren"] = xlr.get("result")
    else:
        env.warnings.append("小六壬排盘失败")
    if not results:
        env.status = "failed"
        env.error = {"code": "E_YIJING", "message": "四个引擎全部失败"}
        return env
    env.payload = {
        "question": question,
        "seed": seed,
        "numbers": numbers,
        "results": results,
        "clarify_question": divine.get("clarify_question") or (divine.get("route") or {}).get("clarify_question"),
        "route": divine.get("route"),
        "route_fallback": env.caliber.get("route_fallback"),
    }
    env.caliber = {
        "seed": seed,
        "numbers": numbers,
        "use_date": use_date,
        "use_hour": hour,
        "live_hour": zhi,
        "note": "直调四引擎用固定种子与报数，同输入同卦；单一入口只取路由决策（--dry-run），起卦与排盘不经它",
    }
    g = results.get("gua") or {}
    if g:
        env.facts.append(fact("gua.gua_name", g.get("gua_name"), "L2", "scripts/gua_qi_gua.py"))
        env.facts.append(fact("gua.bian_gua_name", g.get("bian_gua_name"), "L2", "scripts/gua_qi_gua.py"))
        env.facts.append(fact("gua.changing_positions", g.get("changing_positions"), "L2", "scripts/gua_qi_gua.py"))
        env.traditional.append({"selected_texts": g.get("selected_texts"), "level": "L2", "source": "变爻取辞"})
    ly = results.get("liuyao") or {}
    if ly:
        env.facts.append(fact("liuyao.palace_wuxing", ly.get("palace_wuxing"), "L2", "scripts/liuyao_cast_liuyao.py"))
        env.facts.append(fact("liuyao.day_ganzhi", ly.get("day_ganzhi"), "L2", "scripts/liuyao_cast_liuyao.py"))
    mh = results.get("meihua") or {}
    if mh:
        env.facts.append(fact("meihua.ti_yong", mh.get("ti_yong"), "L2", "scripts/meihua_meihua.py"))
        env.facts.append(fact("meihua.relation", mh.get("relation"), "L2", "scripts/meihua_meihua.py"))
    xl = results.get("xiaoliuren") or {}
    if xl:
        env.facts.append(fact("xiaoliuren.palaces", xl.get("palaces"), "L2", "scripts/xiaoliuren_xiaoliuren.py"))
    return env


SIGN_ORDER = ("aries", "taurus", "gemini", "cancer", "leo", "virgo", "libra", "scorpio", "sagittarius", "capricorn", "aquarius", "pisces")


def sign_from_degree(deg):
    return SIGN_ORDER[int(deg // 30) % 12]


def natal_line(birth: dict, calibration, use_date: str) -> LineEnvelope:
    env = LineEnvelope(line="natal", status="ok", engine={"package": "mysticism-zodiac-fortune", "entry": "engine/astro/horoscope.mjs"})
    lon, lat = birth.get("longitude"), birth.get("latitude")
    if lon is None or lat is None:
        env.status = "unavailable"
        env.warnings.append("本命盘需要出生地经纬度，本线不调用")
        return env
    if birth.get("time_precision", "minute") in ("unknown", "range"):
        env.status = "unavailable"
        env.warnings.append("本命盘需要精确到分钟的出生时间，本线不调用")
        return env
    root = skill("zodiac")
    moment = datetime.fromisoformat(calibration.true_solar)
    ok, data, ms = run_node_json(
        ["engine/astro/horoscope.mjs", "--birthDate", moment.strftime("%Y-%m-%dT%H:%M:%S"), "--longitude", lon, "--latitude", lat],
        cwd=root,
    )
    env.elapsed_ms = ms
    if not ok:
        env.status = "failed"
        env.error = data
        return env
    ok2, moon, ms2 = run_node_json(["engine/astro/moon-phase.mjs", "--date", use_date], cwd=root)
    env.elapsed_ms += ms2
    stars = {s.get("star"): s for s in data.get("stars", [])}
    cusps = (data.get("chartData") or {}).get("cusps") or []
    ascendant = sign_from_degree(cusps[0]) if cusps else None
    env.payload = {
        "stars": data.get("stars"),
        "cusps": cusps,
        "retrograde": data.get("retrogradeStars"),
        "ascendant": ascendant,
        "moon_phase": moon if ok2 else None,
    }
    env.caliber = {
        "engine": "circular-natal-horoscope-js (Moshier ephemeris)",
        "time_source": "orchestrator_true_solar",
        "note": "脚本不做时区转换，输入为编排层统一真太阳时",
    }
    env.facts.append(fact("natal.ascendant", ascendant, "L1", "engine/astro/horoscope.mjs cusps[0]"))
    env.facts.append(fact("natal.sun_sign", (stars.get("sun") or {}).get("sign"), "L1", "engine/astro/horoscope.mjs stars"))
    env.facts.append(fact("natal.moon_sign", (stars.get("moon") or {}).get("sign"), "L1", "engine/astro/horoscope.mjs stars"))
    if ok2:
        env.facts.append(fact("natal.moon_phase", moon.get("phaseText"), "L1", "engine/astro/moon-phase.mjs"))
    env.traditional.append({"label": "逆行", "stars": data.get("retrogradeStars"), "level": "L2", "source": "engine/astro/horoscope.mjs"})
    return env
