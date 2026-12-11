"""能力注册表与路由：六个技能的全部能力清单，按用户输入匹配并调用。

注册表覆盖六个技能对外声明的全部能力，每条标 status：ready 已接入、partial 部分接入、pending 待接入。
未接入的能力不假装可用，回复里说明缺什么。
"""
from __future__ import annotations

import json
import re
from datetime import date

from . import extended
from .adapters import bazi_line
from .core import Content, calibrate, run_json, run_node_json, run_python_snippet, skill

REGISTRY = [
    {"id": "scent.fact_check", "skill": "闻香识中国", "name": "香文化事实核查", "triggers": ["是不是真的", "对不对", "能不能说", "这个说法", "误说"], "needs": [], "status": "ready"},
    {"id": "scent.formula_review", "skill": "闻香识中国", "name": "香方六项评审", "triggers": ["香方", "方子", "配比", "评审"], "needs": ["组成与配比"], "status": "ready"},
    {"id": "scent.content", "skill": "闻香识中国", "name": "香文化内容与文案", "triggers": ["写一篇", "文案", "话术", "详情页"], "needs": ["模型服务"], "status": "ready"},
    {"id": "scent.export_compliance", "skill": "闻香识中国", "name": "出海合规清单", "triggers": ["出口", "出海", "海关", "目的国"], "needs": ["目的国"], "status": "ready"},
    {"id": "scent.course", "skill": "闻香识中国", "name": "香道课程开发", "triggers": ["课程", "大纲", "讲义", "研学方案"], "needs": ["课时与对象"], "status": "ready"},

    {"id": "zodiac.fortune_period", "skill": "生肖星座", "name": "周期运势（周月年）", "triggers": ["本周", "本月", "今年", "流年", "周运势", "月运势"], "needs": ["星座或生日"], "status": "ready"},
    {"id": "zodiac.all_signs", "skill": "生肖星座", "name": "十二星座日报", "triggers": ["十二星座", "全部星座", "星座日报"], "needs": [], "status": "ready"},
    {"id": "zodiac.mansion_synastry", "skill": "生肖星座", "name": "星宿合盘", "triggers": ["合盘", "星宿配对", "宿合不合"], "needs": ["双方生日"], "status": "ready"},
    {"id": "zodiac.glossary", "skill": "生肖星座", "name": "占星术语释义", "triggers": ["什么是", "什么叫", "术语", "宫主星", "相位", "逆行是什么"], "needs": [], "status": "ready"},
    {"id": "zodiac.natal", "skill": "生肖星座", "name": "本命盘与行运", "triggers": ["本命盘", "星盘", "上升星座", "宫位"], "needs": ["出生时间与经纬度"], "status": "ready"},
    {"id": "zodiac.push", "skill": "生肖星座", "name": "每日定时推送", "triggers": ["推送", "每天发我", "定时"], "needs": ["渠道凭证"], "status": "ready"},
    {"id": "zodiac.delivery", "skill": "生肖星座", "name": "运势分享卡与 Excel", "triggers": ["运势图", "分享卡", "导出excel"], "needs": ["渲染依赖"], "status": "ready"},

    {"id": "yijing.divine", "skill": "易经起卦", "name": "起卦与六段式解读", "triggers": ["起卦", "占一卦", "算一卦", "问卦", "占卜"], "needs": ["具体事项"], "status": "ready"},
    {"id": "yijing.liuyao", "skill": "易经起卦", "name": "京房纳甲六爻深断", "triggers": ["六爻", "纳甲", "用神", "应期"], "needs": ["具体事项"], "status": "ready"},
    {"id": "yijing.meihua", "skill": "易经起卦", "name": "梅花易数体用判级", "triggers": ["梅花", "体用"], "needs": ["具体事项"], "status": "ready"},
    {"id": "yijing.xiaoliuren", "skill": "易经起卦", "name": "小六壬速断", "triggers": ["小六壬", "大安", "留连", "速喜", "赤口"], "needs": [], "status": "ready"},
    {"id": "yijing.form", "skill": "易经起卦", "name": "卦象图与分享卡交付", "triggers": ["卦象图", "卦报告", "分享卡"], "needs": ["输出路径"], "status": "ready"},

    {"id": "bazi.quick_chart", "skill": "八字", "name": "快速排盘与五行", "triggers": ["排盘", "八字", "四柱", "五行"], "needs": ["出生时间"], "status": "ready"},
    {"id": "bazi.hour_candidates", "skill": "八字", "name": "时辰候选比较", "triggers": ["时辰不确定", "哪个时辰", "候选时辰", "记不清几点"], "needs": ["出生日期"], "status": "ready"},
    {"id": "bazi.luck_range", "skill": "八字", "name": "岁运主题分析", "triggers": ["大运", "流年", "这几年", "岁运"], "needs": ["出生时间"], "status": "ready"},
    {"id": "bazi.naming", "skill": "八字", "name": "八字起名比较", "triggers": ["起名", "改名", "名字"], "needs": ["候选名与用字数据"], "status": "ready"},
    {"id": "bazi.full_report", "skill": "八字", "name": "完整文化解读", "triggers": ["完整报告", "详细解读", "全面分析"], "needs": ["模型服务"], "status": "ready"},

    {"id": "ziwei.chart", "skill": "紫微斗数", "name": "排盘与命格", "triggers": ["紫微", "命盘", "排盘", "命格"], "needs": ["出生时间与性别"], "status": "ready"},
    {"id": "ziwei.palace", "skill": "紫微斗数", "name": "指定宫位解读", "triggers": ["事业宫", "财帛宫", "夫妻宫", "命宫", "福德宫", "官禄宫"], "needs": ["出生时间与性别"], "status": "ready"},
    {"id": "ziwei.feihua", "skill": "紫微斗数", "name": "飞星专项", "triggers": ["飞星", "四化", "来因宫"], "needs": ["出生时间与性别"], "status": "ready"},
    {"id": "ziwei.luck", "skill": "紫微斗数", "name": "大限与流年", "triggers": ["大限", "流年", "今年运势"], "needs": ["出生时间与性别"], "status": "ready"},

    {"id": "almanac.daily", "skill": "黄历择吉", "name": "黄历日查", "triggers": ["今天", "黄历", "宜忌", "这一天"], "needs": [], "status": "ready"},
    {"id": "almanac.date_selection", "skill": "黄历择吉", "name": "九类事项择日", "triggers": ["择日", "选日子", "哪天适合", "挑日子", "签约", "开业", "搬家", "出行", "婚礼", "装修", "发布", "会议"], "needs": ["日期范围与事项"], "status": "ready"},
    {"id": "almanac.glossary", "skill": "黄历择吉", "name": "黄历术语解读", "triggers": ["建除", "值神", "冲煞", "胎神", "彭祖", "黄黑道"], "needs": [], "status": "ready"},
    {"id": "almanac.export", "skill": "黄历择吉", "name": "候选导出 CSV 与 ICS", "triggers": ["导出", "日历", "ics", "csv"], "needs": ["择日结果"], "status": "ready"},
]

MATTER_NAMES = {
    "wedding": "婚礼", "contract_signing": "签约", "opening": "开业", "moving": "搬家", "travel": "出行",
    "renovation": "装修开工", "relocation_office": "办公搬迁", "launch": "产品发布", "meeting": "重要会议",
}
MATTER_KEYWORDS = {
    "wedding": ["婚礼", "结婚", "领证"],
    "contract_signing": ["签约", "签合同", "合同"],
    "opening": ["开业", "开张"],
    "moving": ["搬家", "乔迁", "入宅"],
    "travel": ["出行", "旅行", "出差"],
    "renovation": ["装修", "开工", "动工"],
    "relocation_office": ["办公搬迁", "公司搬家", "迁址"],
    "launch": ["发布", "上线"],
    "meeting": ["会议", "路演", "评审会"],
}
PALACE_ALIASES = {
    "命宫": "命宫", "兄弟": "兄弟", "夫妻": "夫妻", "婚姻": "夫妻", "感情": "夫妻",
    "子女": "子女", "孩子": "子女", "财帛": "财帛", "财运": "财帛", "钱": "财帛",
    "疾厄": "疾厄", "健康": "疾厄", "迁移": "迁移", "出行": "迁移",
    "仆役": "仆役", "朋友": "仆役", "人际": "仆役", "官禄": "官禄", "事业": "官禄", "工作": "官禄",
    "田宅": "田宅", "房产": "田宅", "家宅": "田宅", "福德": "福德", "精神": "福德", "父母": "父母",
}


def match(text: str):
    hits = []
    for cap in REGISTRY:
        if any(word in text for word in cap["triggers"]):
            hits.append(cap)
    return hits


def by_id(cap_id: str):
    return next((c for c in REGISTRY if c["id"] == cap_id), None)


def coverage():
    total = len(REGISTRY)
    ready = sum(1 for c in REGISTRY if c["status"] == "ready")
    partial = sum(1 for c in REGISTRY if c["status"] == "partial")
    pending = sum(1 for c in REGISTRY if c["status"] == "pending")
    return {"total": total, "ready": ready, "partial": partial, "pending": pending}


def _dates_from_text(text: str):
    today = date.today()
    m = re.search(r"(\d{4})-(\d{1,2})-(\d{1,2})\s*到\s*(\d{4})-(\d{1,2})-(\d{1,2})", text)
    if m:
        return f"{int(m.group(1)):04d}-{int(m.group(2)):02d}-{int(m.group(3)):02d}", f"{int(m.group(4)):04d}-{int(m.group(5)):02d}-{int(m.group(6)):02d}"
    if "下周" in text:
        start = today.toordinal() + 1
        return date.fromordinal(start).isoformat(), date.fromordinal(start + 6).isoformat()
    if "本月" in text:
        return today.replace(day=1).isoformat(), today.replace(day=28).isoformat()
    return today.isoformat(), date.fromordinal(today.toordinal() + 13).isoformat()


def invoke_almanac_selection(text: str):
    matters = [mid for mid, words in MATTER_KEYWORDS.items() if any(w in text for w in words)]
    start, end = _dates_from_text(text)
    request = {"intent": "date_selection", "date_range": {"start": start, "end": end}, "mode": "standard", "timezone": "Asia/Shanghai"}
    if matters:
        request["matters"] = matters
    ok, data, _ = run_json(["scripts/almanac_core.py", "--request", json.dumps(request, ensure_ascii=False)], cwd=skill("almanac"))
    if not ok:
        return {"ok": False, "body": "择日调用失败：" + str(data.get("message", ""))[:120]}
    ranking = (data.get("decision") or {}).get("ranking") or []
    names = [MATTER_NAMES.get(m, m) for m in matters]
    lines = [f"事项 {'、'.join(names) if names else '未指定（按全部事项）'}，区间 {start} 至 {end}"]
    for row in ranking[:5]:
        lines.append(f"{row.get('rank')}. {row.get('date')}　{row.get('recommendation')}　分 {row.get('score')}")
    rejected = (data.get("layers") or {}).get("constraints", {}).get("rejected") or []
    if rejected:
        lines.append(f"淘汰 {len(rejected)} 天，原因示例：" + "；".join(f"{r.get('date')}{'、'.join(r.get('reasons') or [])}" for r in rejected[:3]))
    lines.append("四档只表示当前输入下的偏好匹配度，不代表传统吉凶或现实结果。")
    return {"ok": True, "body": "\n".join(lines), "ranking": ranking[:5], "status": data.get("status")}


def invoke_zodiac_period(text: str, slots: dict):
    period = "daily"
    for word, value in (("本周", "weekly"), ("周运势", "weekly"), ("本月", "monthly"), ("月运势", "monthly"), ("今年", "yearly"), ("流年", "yearly")):
        if word in text:
            period = value
            break
    root = skill("zodiac")
    snippet = """
import json, sys
from datetime import date
import mansion_compat as mc
import lunar as ln
r = mc.mansion_from_solar(date({y}, {m}, {d}))
print(json.dumps({{"sign": r.get("sign"), "animal": r.get("animal")}}, ensure_ascii=False))
"""
    birth = slots.get("birth_datetime")
    if birth:
        parts = [int(x) for x in birth[:10].split("-")]
        ok, ident, _ = run_python_snippet(snippet.format(y=parts[0], m=parts[1], d=parts[2]), cwd=root / "engine" / "scripts")
        sign = ident.get("sign") if ok else None
        animal = ident.get("animal") if ok else None
    else:
        sign, animal = None, None
    if not sign:
        return {"ok": False, "body": "周期运势需要先知道你的星座或生日。"}
    args = ["engine/scripts/fortune_engine.py", "--date", date.today().isoformat(), "--sign", sign, "--period", period]
    if animal:
        args += ["--actor", animal]
    ok, data, _ = run_json(args, cwd=root)
    if not ok:
        return {"ok": False, "body": "运势引擎调用失败"}
    from .readings import DIMENSION_CN, PERIOD_CN, TIER_CN, display, sign_cn

    dims = data.get("dimensions") or []
    tier = TIER_CN.get(data.get("tier"), data.get("tier"))
    body = [f"{sign_cn(sign)} {PERIOD_CN.get(period, period)}运势，合计 {data.get('scoreTotal')}，档位 {tier}"]
    body += [f"{DIMENSION_CN.get(d.get('key'), d.get('key'))} {d.get('score')}：{str(d.get('text'))[:60]}" for d in dims]
    guide = data.get("luckyGuide") or {}
    if guide:
        body.append(f"幸运色 {display(guide.get('colors'))}，数字 {display(guide.get('numbers'))}，时段 {display(guide.get('timeWindow'))}")
    return {"ok": True, "body": "\n".join(body)}


def invoke_mansion_synastry(text: str, slots: dict):
    dates = re.findall(r"(\d{4})-(\d{1,2})-(\d{1,2})", text)
    if len(dates) < 2 and slots.get("birth_datetime"):
        parts = slots["birth_datetime"][:10].split("-")
        dates = [tuple(parts)] + dates
    if len(dates) < 2:
        return {"ok": False, "body": "星宿合盘需要两个人的公历生日，例如「1993-05-03 和 1990-06-15 合不合」。"}
    root = skill("zodiac") / "engine" / "scripts"
    snippet = """
import json
from datetime import date
import mansion_compat as mc
a = mc.mansion_from_solar(date({y1}, {m1}, {d1})).get("mansion")
b = mc.mansion_from_solar(date({y2}, {m2}, {d2})).get("mansion")
r = mc.classify(a, b)
print(json.dumps(r, ensure_ascii=False, default=str))
"""
    ok, data, _ = run_python_snippet(
        snippet.format(
            y1=int(dates[0][0]), m1=int(dates[0][1]), d1=int(dates[0][2]),
            y2=int(dates[1][0]), m2=int(dates[1][1]), d2=int(dates[1][2]),
        ),
        cwd=root,
    )
    if not ok:
        return {"ok": False, "body": "星宿合盘调用失败"}
    body = [f"{data.get('host')} 与 {data.get('guest')}：{data.get('type')}（{data.get('distance')}）", f"角色 {data.get('hostRole')} / {data.get('guestRole')}，指数 {data.get('compatibilityIndex')}"]
    if data.get("keywords"):
        body.append("关键词：" + "、".join(str(k) for k in data["keywords"]))
    body.append("星宿关系为传统文献与矩阵查表结果，不构成关系决策建议。")
    return {"ok": True, "body": "\n".join(body)}


def invoke_bazi_candidates(slots: dict):
    birth = slots.get("birth_datetime")
    if not birth:
        return {"ok": False, "body": "时辰候选比较需要先给出生日期。"}
    payload = {
        "task": "hour_compare",
        "calendar": "solar",
        "birth_datetime": birth,
        "time_precision": "unknown",
        "timezone": slots.get("timezone") or "Asia/Shanghai",
        "gender_for_luck_cycle": slots.get("gender") or "unspecified",
        "day_boundary_sect": "early_zi",
        "solar_time_policy": "do_not_apply",
        "privacy_mode": "anonymous",
    }
    import tempfile
    from pathlib import Path
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "in.json"
        path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        ok, data, _ = run_json(["scripts/candidate_charts.py", path], cwd=skill("bazi"))
    if not ok:
        return {"ok": False, "body": "候选命盘调用失败：" + str(data.get("message", ""))[:120]}
    candidates = data.get("candidates") or data.get("charts") or []
    lines = [f"共 {len(candidates)} 个时辰候选"]
    for item in candidates[:12]:
        if isinstance(item, dict):
            lines.append(f"{item.get('hour') or item.get('label')}：{item.get('pillars') or item.get('day_master') or ''}")
    return {"ok": True, "body": "\n".join(lines)[:1200]}


def invoke_ziwei_palace(text: str, slots: dict):
    palace = next((name for word, name in PALACE_ALIASES.items() if word in text), None)
    if not palace:
        return {"ok": False, "body": "没识别出要看哪个宫位。"}
    if not slots.get("birth_datetime") or slots.get("gender") not in ("男", "女"):
        return {"ok": False, "body": f"看{palace}需要出生时间与性别。"}
    from .adapters import ziwei_line
    calibration = calibrate(slots["birth_datetime"], slots.get("timezone") or "Asia/Shanghai", slots.get("longitude"), slots.get("day_boundary") or "early_zi")
    env = ziwei_line({"datetime": slots["birth_datetime"], "timezone": slots.get("timezone"), "gender": slots.get("gender"), "calendar": "solar", "time_precision": slots.get("time_precision") or "minute", "day_boundary": slots.get("day_boundary") or "early_zi"}, calibration, slots.get("use_date") or date.today().isoformat())
    if env.status not in ("ok", "degraded"):
        return {"ok": False, "body": "紫微排盘不可用：" + "；".join(env.warnings[:2])}
    chart = env.payload.get("chart") or {}
    target = next((p for p in chart.get("palaces", []) if p.get("name") == palace), None)
    if not target:
        return {"ok": False, "body": f"命盘里没有{palace}。"}
    stars = []
    for star in target.get("major_stars") or []:
        name = star.get("name") if isinstance(star, dict) else str(star)
        mutagen = star.get("mutagen") if isinstance(star, dict) else None
        stars.append(f"{name}{'化' + mutagen if mutagen else ''}")
    minors = [s.get("name") if isinstance(s, dict) else str(s) for s in target.get("minor_stars") or []]
    body = [f"{palace}（{target.get('earthly_branch')}）", f"主星 {'、'.join(stars) or '空'}，辅星 {'、'.join(minors) or '无'}"]
    decadal = target.get("decadal") or {}
    if decadal.get("range"):
        body.append(f"大限 虚岁 {decadal['range'][0]} 至 {decadal['range'][1]}")
    body.append("命盘反映倾向与可能性，不构成既定结局。")
    return {"ok": True, "body": "\n".join(body)}


def invoke_fact_check(text: str):
    path = skill("scent") / "evals" / "false-claims.md"
    content = path.read_text(encoding="utf-8")
    rows = []
    section = ""
    for line in content.splitlines():
        if line.startswith("## "):
            section = line[3:].strip()
        if line.startswith("|") and re.search(r"\|\s*\d+\s*\|", line):
            rows.append((section, line))
    keywords = [w for w in re.findall(r"[\u4e00-\u9fa5]{2,6}", text) if w not in ("是不是", "真的", "这个", "说法", "能不能")]
    hits = []
    for section, line in rows:
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) >= 4 and any(any(k in cell for k in keywords[:4]) for cell in cells[1:3]):
            hits.append(f"【{section}】{cells[1]}　→　{cells[2]}（依据：{cells[3]}）")
    if not hits:
        return {"ok": True, "body": "误说清单里没有匹配到这条说法。清单共 39 条，可换个关键词再问。"}
    return {"ok": True, "body": "\n".join(hits[:5])}


def invoke_glossary(text: str):
    terms = re.findall(r"[\u4e00-\u9fa5]{2,6}", text)
    out = []
    for path in (skill("zodiac") / "knowledge" / "glossary.md", skill("almanac") / "knowledge" / "glossary.yaml"):
        if not path.exists():
            continue
        body = path.read_text(encoding="utf-8")
        for term in terms:
            for line in body.splitlines():
                if term in line and len(line) < 300:
                    out.append(line.strip())
                    break
    if not out:
        return {"ok": True, "body": "术语表里没找到这个词，可换个说法。"}
    return {"ok": True, "body": "\n".join(out[:5])}


def route(text: str, slots: dict):
    replies = []
    for cap in match(text):
        if cap["status"] == "pending":
            replies.append({"kind": "capability", "key": cap["id"], "title": f"{cap['skill']}｜{cap['name']}", "body": f"这项能力还没接入，需要{'、'.join(cap['needs'])}。"})
            continue
        if cap["status"] == "partial":
            replies.append({"kind": "capability", "key": cap["id"], "title": f"{cap['skill']}｜{cap['name']}", "body": f"已接入结构化部分，完整解读需要{'、'.join(cap['needs'])}。"})
            continue
        if cap["id"] == "almanac.date_selection":
            result = invoke_almanac_selection(text)
        elif cap["id"] == "zodiac.fortune_period":
            result = invoke_zodiac_period(text, slots)
        elif cap["id"] == "zodiac.mansion_synastry":
            result = invoke_mansion_synastry(text, slots)
        elif cap["id"] == "bazi.hour_candidates":
            result = invoke_bazi_candidates(slots)
        elif cap["id"] == "ziwei.palace":
            result = invoke_ziwei_palace(text, slots)
        elif cap["id"] == "scent.fact_check":
            result = invoke_fact_check(text)
        elif cap["id"] in ("zodiac.glossary", "almanac.glossary"):
            result = invoke_glossary(text)
        elif cap["id"] == "scent.formula_review":
            result = extended.formula_review(text, Content())
        elif cap["id"] == "scent.content":
            result = extended.content_draft(text, Content())
        elif cap["id"] == "scent.export_compliance":
            result = extended.export_compliance(text)
        elif cap["id"] == "scent.course":
            result = extended.course_design(text, Content())
        elif cap["id"] == "zodiac.push":
            result = extended.push_compose(text, slots)
        elif cap["id"] == "zodiac.delivery":
            result = extended.zodiac_delivery(text, slots)
        elif cap["id"] == "yijing.form":
            result = extended.yijing_form(text, slots.get("question"))
        elif cap["id"] == "bazi.naming":
            result = extended.naming_compare(text, slots)
        elif cap["id"] == "bazi.full_report":
            result = extended.bazi_full_report(slots)
        else:
            continue
        replies.append({"kind": "capability", "key": cap["id"], "title": f"{cap['skill']}｜{cap['name']}", "body": result["body"]})
    return replies
