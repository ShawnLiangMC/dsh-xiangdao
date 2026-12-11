"""扩展能力层：把注册表里待接入的八项能力补齐。

每项都用包内资产或脚本实现，不依赖模型。模型接入后可在这些结构化产出之上做润色。
所有文件产出写到本项目 outputs/ 目录，不写技能包。
"""
from __future__ import annotations

import json
import re
import tempfile
from datetime import date
from pathlib import Path

from .core import Content, run_json, run_python_snippet, skill

OUT_DIR = Path(__file__).resolve().parent.parent / "outputs"
PUSH_CHANNELS = {
    "telegram": {"direct": True, "env": "TELEGRAM_BOT_TOKEN"},
    "feishu": {"direct": True, "env": "FEISHU_WEBHOOK"},
    "slack": {"direct": True, "env": "SLACK_WEBHOOK"},
    "discord": {"direct": True, "env": "DISCORD_WEBHOOK"},
    "wecom": {"direct": True, "env": "WECOM_WEBHOOK"},
    "wechat_official": {"direct": False, "env": None},
    "weibo": {"direct": False, "env": None},
}
COUNTRIES = {"巴西": "巴西", "墨西哥": "墨西哥", "欧盟": "欧盟", "西班牙": "西班牙", "阿联酋": "阿联酋"}
FORMS = ["线香", "盘香", "香丸", "香饼", "香篆", "香牌", "香囊", "香膏", "吊坠"]


def _out(name: str) -> Path:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    return OUT_DIR / name


def parse_formula(text: str):
    items = []
    for m in re.finditer(r"([\u4e00-\u9fa5]{2,6}(?:（[^）]{1,8}）)?)\s*(\d+(?:\.\d+)?)\s*%?", text):
        name, value = m.group(1), float(m.group(2))
        if value <= 0:
            continue
        items.append((name, value / 100 if value > 1 else value))
    return items


def formula_review(text: str, content: Content):
    items = parse_formula(text)
    if not items:
        return {"ok": False, "body": "没解析出组成与配比。请写成「沉香30 檀香20 桂花15 排草5」这种形式。"}
    known, unknown, restricted = [], [], []
    for name, ratio in items:
        material = content.material(name)
        if material:
            known.append((name, ratio, material))
        elif any(name in row.get("香材", "") for row in content.restricted):
            restricted.append((name, ratio))
        else:
            unknown.append((name, ratio))
    lines = [f"共解析 {len(items)} 味，合计 {sum(r for _, r in items) * 100:.0f}%"]
    if unknown:
        lines.append("库内无据的香材：" + "、".join(f"{n}{r * 100:.0f}%" for n, r in unknown) + "（不参与评审，需先补档案）")
    if restricted:
        lines.append("受管制香材：" + "、".join(f"{n}{r * 100:.0f}%" for n, r in restricted))
    intervals = {t["role"]: t["ratio"] for t in content.rules["role_targets"]["roles"]}
    role_hit = {role: [] for role in intervals}
    for name, ratio, material in known:
        for role in material["roles"]:
            role_hit[role].append((name, ratio))
    r1 = []
    for role, hits in role_hit.items():
        if not hits:
            r1.append(f"缺{role}位")
        else:
            lo, hi = intervals[role]
            for name, ratio in hits:
                if not (lo - 0.001 <= ratio <= hi + 0.001):
                    r1.append(f"{name}作为{role}占比 {ratio * 100:.0f}% 落在区间 {lo * 100:.0f}%—{hi * 100:.0f}% 外")
    lines.append("R1 角色完整性：" + ("通过" if not r1 else "不通过，" + "；".join(r1)))
    r2 = []
    for name, ratio, material in known:
        if ratio > 0.5 and "辛" in material["tastes"]:
            r2.append(f"{name}单味超 50% 且辛烈")
        if "相畏" in material["taboo"] or "相反" in material["taboo"]:
            r2.append(f"{name}有相畏提示：{material['taboo']}")
    lines.append("R2 性味冲突：" + ("通过" if not r2 else "注意，" + "；".join(r2)))
    total = sum(r for _, r, _ in known)
    lines.append(f"R3 浓度梯度：库内香材合计 {total * 100:.0f}%，需按场景浓度表核对；本工具未指定场景时只提示不判定")
    binders = [n for n, _, m in known if "使" in m["roles"]]
    lines.append("R4 燃烧适配：" + ("通过，有 " + "、".join(binders) if binders else "不通过，缺管烟与定形件（甲香、榆皮面、白芨、炼蜜一类）"))
    form = next((f for f in FORMS if f in text), None)
    lines.append("R5 场景匹配：" + (f"形态 {form}，需与场景浓度表的形态列核对" if form else "未指定形态，无法判定"))
    efficacy = [w for w in content.rules["gate_words"]["efficacy"] if w in text]
    r6 = []
    if restricted:
        r6.append("含受管制香材")
    if efficacy:
        r6.append("文本含疗效词 " + "、".join(efficacy[:3]))
    lines.append("R6 合规与伦理：" + ("通过" if not r6 else "不通过，" + "；".join(r6)))
    lines.append("逐条给结论，不合并；本工具只做规则评审，不出鉴定结论，不作疗效判断。")
    return {"ok": True, "body": "\n".join(lines)}


def content_draft(text: str, content: Content):
    name = next((m["name"] for m in content.materials if m["name"] in text), None)
    if not name:
        return {"ok": False, "body": "没识别出要写哪味香材。请说「写一篇沉香的科普」这种形式。"}
    material = content.material(name)
    kind = "科普"
    for word, label in (("文案", "产品文案"), ("直播", "直播话术"), ("话术", "直播话术"), ("详情", "产品文案")):
        if word in text:
            kind = label
            break
    lines = [f"【{kind}骨架】{name}"]
    lines.append(f"性味归经：{material['tastes']}，{material['nature']}；归 {'、'.join(material['meridians']) or '未载'}")
    lines.append(f"香方角色：{material['role_text']}；常用占比 {int(material['ratio'][0] * 100)}%—{int(material['ratio'][1] * 100)}%" if material["ratio"] else f"香方角色：{material['role_text']}")
    lines.append(f"禁忌与边界：{material['taboo'] or '未载'}")
    lines.append(f"同类替代：{material['substitutes'] or '未载'}")
    lines.append(f"来源：{material['source']}　等级 {material['level']}")
    if kind == "产品文案":
        lines.append("合规句式：香材＋形态＋场景氛围描述＋原料溯源与质检举证。例：「海南沉香线香，书房静坐时点一支，原料与成品检测报告可查。」")
    if kind == "直播话术":
        lines.append("口播八要素：香材、产区、感官、场景、工艺、举证、价格、时限。禁说身体功效与玄学加持。")
    lines.append("成稿需模型润色；本工具给的是事实骨架与合规边界，不出终稿。")
    return {"ok": True, "body": "\n".join(lines)}


def export_compliance(text: str):
    country = next((v for k, v in COUNTRIES.items() if k in text), None)
    if not country:
        return {"ok": False, "body": "没识别出目的国。可选巴西、墨西哥、欧盟、西班牙、阿联酋。"}
    path = skill("scent") / "knowledge" / "市-目的国法规五地.md"
    body = path.read_text(encoding="utf-8")
    section = []
    capture = False
    for line in body.splitlines():
        if line.startswith("## "):
            capture = country in line
        if capture:
            section.append(line)
    lines = [f"目的国 {country}"]
    if section:
        lines.append("\n".join(section)[:1400])
    else:
        lines.append("知识文件里没有该国的独立小节，需人工补。")
    checklist = (skill("scent") / "templates" / "export-checklist.md").read_text(encoding="utf-8")
    items = [l.strip() for l in checklist.splitlines() if l.startswith("| ") and re.search(r"\|\s*\d+\s*\|", l)]
    if items:
        lines.append("出口清单检查项：" + "；".join(" ".join(c.strip() for c in i.strip("|").split("|")[:3]) for i in items[:8]))
    lines.append("管制提示：天然麝香受 CITES 管制，香品无合法路径；沉香出口须 CITES 证明；甲香为动物源，阿联酋须做清真评估。")
    lines.append("以上为知识库整理，不构成法律意见，出口申报须人工签字。")
    return {"ok": True, "body": "\n".join(lines)}


def course_design(text: str, content: Content):
    m = re.search(r"(\d+)\s*课时", text)
    hours = int(m.group(1)) if m else 4
    level = "入门" if "入门" in text else ("进阶" if "进阶" in text else ("专业" if "专业" in text else "入门"))
    seat = content.extracted.get("seat_flow", [])
    steps = content.extracted.get("nine_steps", [])
    modules = [
        ("认香材", "辨认五种香材，说出各自一种特征", "看外观、闻气味、记名、辨易混"),
        ("点香与描述", "独立点一支线香，用四维描述感受", "备器、控温、观察烟形、四维描述"),
        ("香席体验", "走完香席六环", "、".join(r.get("环节", "") for r in seat) or "备器、理灰、置香、品鉴、记录、收席"),
        ("合香入门", "按方合一个三味香丸，说明君臣佐使", "称量、和粉、调粘合、成型、自评"),
    ]
    per = max(1, hours // len(modules))
    lines = [f"课程对象 {level}，共 {hours} 课时，每模块约 {per} 课时"]
    for index, (name, goal, detail) in enumerate(modules, start=1):
        lines.append(f"模块{index} {name}（{per} 课时）：目标「{goal}」；内容 {detail}")
    if steps:
        lines.append("工艺锚点：" + "、".join(r.get("工序", "") for r in steps))
    lines.append("教具：香炉、香灰、隔火片、香匙、电子秤、模具")
    lines.append("考核：" + ("口述，能说出四维描述中的三项" if level == "入门" else ("成品加评分，按感官评分卡清浊项不低于 3 分" if level == "进阶" else "香方加答辩，六项评审自评通过")))
    lines.append("结课能力未定义不写讲义；本工具给大纲骨架。")
    return {"ok": True, "body": "\n".join(lines)}


def push_compose(text: str, slots: dict):
    channels = [c for c in PUSH_CHANNELS if c in text] or list(PUSH_CHANNELS)
    period = "早间" if "早" in text else ("晚间" if "晚" in text else "今日")
    lines = [f"{period}推送草稿"]
    lines.append("内容模板：今日一句倾向 + 五维度速览 + 幸运指南 + 固定免责句。")
    lines.append("渠道能力：" + "；".join(f"{c}{'可直发' if PUSH_CHANNELS[c]['direct'] else '仅草稿'}" for c in channels))
    ready = [c for c in channels if PUSH_CHANNELS[c]["direct"] and __import__("os").environ.get(PUSH_CHANNELS[c]["env"])]
    lines.append("已配置凭证可直发：" + ("、".join(ready) if ready else "无"))
    lines.append("公众号与微博没有 webhook 入站地址，只生成待发布草稿，不假装能发。")
    lines.append("实际投递需要渠道凭证，凭证只走环境变量，不落盘、不回显。")
    return {"ok": True, "body": "\n".join(lines), "draft": lines[1]}


def resolve_sign(birth_datetime: str):
    parts = birth_datetime[:10].split("-")
    snippet = """
import json
from datetime import date
import mansion_compat as mc
r = mc.mansion_from_solar(date({y}, {m}, {d}))
print(json.dumps({{"sign": r.get("sign")}}, ensure_ascii=False))
"""
    ok, data, _ = run_python_snippet(
        snippet.format(y=int(parts[0]), m=int(parts[1]), d=int(parts[2])),
        cwd=skill("zodiac") / "engine" / "scripts",
    )
    return data.get("sign") if ok else None


def zodiac_delivery(text: str, slots: dict):
    root = skill("zodiac")
    today = date.today().isoformat()
    sign = resolve_sign(slots["birth_datetime"]) if slots.get("birth_datetime") else None
    results = []
    card_args = ["render/scripts/render_card.py", "--date", today, "--out", str(_out(f"fortune-card-{today}.png"))]
    if sign:
        card_args += ["--sign", sign]
    else:
        card_args += ["--all-signs"]
    ok, data, _ = run_json(card_args, cwd=root)
    results.append(f"分享卡：{'已生成 ' + str(_out(f'fortune-card-{today}.png')) if ok else '生成失败 ' + str(data)[:80]}")
    ok2, data2, _ = run_json(["render/scripts/render_xlsx.py", "--date", today, "--out", str(_out(f"fortune-{today}.xlsx"))], cwd=root)
    results.append(f"Excel 五表：{'已生成 ' + str(_out(f'fortune-{today}.xlsx')) if ok2 else '生成失败 ' + str(data2)[:80]}")
    results.append("分享卡为 1080×1920 竖版，纯本地确定性渲染。")
    return {"ok": ok or ok2, "body": "\n".join(results)}


def _run_raw(args, cwd, timeout=30.0):
    import os
    import subprocess
    import sys
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    proc = subprocess.run([sys.executable, *[str(a) for a in args]], cwd=str(cwd), env=env, capture_output=True, text=True, timeout=timeout)
    return proc.returncode, proc.stdout, proc.stderr


def yijing_form(text: str, question: str):
    root = skill("yijing")
    q = question or text
    form = "html" if "分享卡" not in text else "share_card"
    suffix = "html" if form == "html" else "png"
    target = _out(f"yijing-{date.today().isoformat()}.{suffix}")
    rc, out, err = _run_raw(["scripts/divine.py", q, "--seed", "20261210", "--form", form, "--out", str(target)], root)
    if target.exists() and target.stat().st_size > 0:
        return {"ok": True, "body": f"已生成 {form} 交付件：{target}\n可视化形态与文字报告同源，不重新起卦。", "file": str(target)}
    if "澄清" in out or "clarify" in out:
        return {"ok": False, "body": "占问事项不够具体：" + out.strip()[:200]}
    return {"ok": False, "body": "卦象交付失败：" + (err or out)[-200:]}


def naming_compare(text: str, slots: dict):
    m = re.search(r"(?:姓|姓氏)\s*([\u4e00-\u9fa5]{1,2})", text)
    if not m:
        return {"ok": False, "body": "没识别出姓氏。请说「我姓林，帮我比较几个名字」这种形式。"}
    surname = m.group(1)
    elements = sorted(set(re.findall(r"[木火土金水]", text)))
    snippet = """
import inspect, json
import naming_engine as ne
values = {{
    "surname": {surname!r},
    "count": 5,
    "elements": {elements!r},
    "styles": [],
    "style": [],
    "dialect_data": None,
    "frequency_data": None,
    "dialect": None,
    "frequency": None,
}}
params = list(inspect.signature(ne.generate).parameters)
kwargs = {{k: v for k, v in values.items() if k in params}}
print(json.dumps(ne.generate(**kwargs), ensure_ascii=False))
"""
    ok, data, _ = run_python_snippet(snippet.format(surname=surname, elements=elements), cwd=skill("bazi") / "scripts")
    if not ok:
        return {"ok": False, "body": "起名引擎调用失败：" + str(data.get("message", ""))[:200] + "（技能包命令行入口参数顺序有缺陷，此处按函数签名自适应调用）"}
    body = json.dumps(data, ensure_ascii=False)[:900]
    return {"ok": True, "body": f"姓氏 {surname} 的候选比较：\n{body}\n方言与重名率仅在提供合规数据集时核验；五行取用为规则派生，不等同于喜用神。"}


def bazi_full_report(slots: dict):
    from .adapters import bazi_line
    from .core import calibrate
    if not slots.get("birth_datetime"):
        return {"ok": False, "body": "完整文化解读需要出生时间。"}
    birth = {
        "datetime": slots["birth_datetime"],
        "timezone": slots.get("timezone") or "Asia/Shanghai",
        "longitude": slots.get("longitude"),
        "gender": slots.get("gender"),
        "time_precision": slots.get("time_precision") or "minute",
        "day_boundary": slots.get("day_boundary") or "early_zi",
        "calendar": "solar",
    }
    calibration = calibrate(birth["datetime"], birth["timezone"], birth.get("longitude"), birth["day_boundary"])
    env = bazi_line(birth, calibration, date.today().year)
    if env.status not in ("ok", "degraded"):
        return {"ok": False, "body": "排盘不可用：" + "；".join(env.warnings[:2])}
    chart = env.payload.get("chart") or {}
    derived = env.payload.get("derived") or {}
    strength = derived.get("strength_assessment") or {}
    interpretations = []
    if strength.get("strength"):
        interpretations.append({
            "claim_id": "CLM-STRENGTH-001",
            "topic": "日主强弱",
            "layer": "derived_judgment",
            "summary": f"日主{derived.get('day_master', {}).get('stem')}，判为{strength.get('strength')}",
            "rule_ids": [e.get("rule_id") for e in (strength.get("evidence") or [])[:3] if e.get("rule_id")],
            "evidence": [f"{e.get('factor')} {e.get('branch') or ''} {e.get('camp')} 权重 {e.get('weight')}" for e in (strength.get("evidence") or [])[:5]],
            "counterevidence": ["票制加权不等于五行计数，不同流派口径可能不同"],
            "alternative_interpretations": ["月令权重最高，换月令口径结论可能变化"],
            "change_conditions": ["时辰或日界口径变化会改变藏干与月令"],
            "confidence": "medium" if strength.get("confidence") == "medium" else "low",
            "assumptions": ["使用真太阳时与早子口径" if calibration.applied else "未做经度校正"],
            "uncertainties": ["喜用神不落字段，本报告不推断喜用"],
            "action_options": ["把强弱结论当作线索，不当作决策依据"],
        })
    pillars = chart.get("pillars") or {}
    interpretations.append({
        "claim_id": "CLM-PILLARS-001",
        "topic": "四柱结构",
        "layer": "fact",
        "summary": " ".join(f"{k}{v}" for k, v in pillars.items()),
        "rule_ids": ["BAZI.PILLARS.V1"],
        "evidence": [f"pillars={pillars}"],
        "counterevidence": [],
        "alternative_interpretations": [],
        "change_conditions": ["日界口径与真太阳时变化会改变时柱"],
        "confidence": "high",
        "assumptions": [],
        "uncertainties": [],
        "action_options": [],
    })
    report = {
        "report_version": "1.0",
        "view": "standard",
        "chart": chart,
        "interpretations": interpretations,
        "limitations": ["传统文化解释工具，不证明预测效力", "不含寿命、疾病、破产、婚变判断"],
    }
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "report.json"
        path.write_text(json.dumps(report, ensure_ascii=False), encoding="utf-8")
        ok, result, _ = run_json(["scripts/validate_output.py", path], cwd=skill("bazi"))
    labels = {"year": "年", "month": "月", "day": "日", "hour": "时"}
    lines = [f"解读条目 {len(interpretations)} 条，结构校验{'通过' if ok and result.get('ok') else '未通过'}", f"四柱 {' '.join(f'{labels.get(k, k)}{v}' for k, v in pillars.items())}"]
    if strength.get("strength"):
        lines.append(f"日主强弱 {strength.get('strength')}，置信度 {strength.get('confidence')}")
    lines.append("每条解读带证据、反证、替代解释、变化条件与置信度；喜用神不落字段，本报告不推断。")
    lines.append("模型叙述未接入，当前为规则版完整解读。")
    return {"ok": True, "body": "\n".join(lines), "report": report}
