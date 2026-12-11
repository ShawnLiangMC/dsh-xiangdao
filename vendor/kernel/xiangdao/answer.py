"""对用户所问之事的回答与解读。

用户问的不一定是香事。这一层先用卦象回答问题本身：倾向、依据、可执行建议、免责，
再由后面的用香一节给香事推荐。规则来自易经技能包的小六壬六步解卦法与主判参考分层纪律：
主判层定方向，参考层只修正幅度、不翻盘；判级只写档位；偏凶必给应对；应期只给区间。
"""
from __future__ import annotations

GONG_INFO = {
    "大安": ("大吉", "平安，事业顺利，家庭和睦，无忧无虑"),
    "留连": ("中吉", "拖延，徘徊，犹豫不决，事情有波折但终成"),
    "速喜": ("吉", "事情快速顺利解决，有喜事临门"),
    "赤口": ("凶", "口舌是非，争执纠纷，短期矛盾"),
    "小吉": ("小吉", "小有顺利，事情虽小但顺利完成"),
    "空亡": ("大凶", "虚无，难成，阻碍多，事情难以达成"),
}

TIYONG_INFO = {
    "比和": "平稳，可按原计划推进",
    "用生体": "外助明显，利于推进",
    "体生用": "有所付出，外部耗用较多",
    "体克用": "能掌控，但需费力气",
    "用克体": "外部阻力较大，宜放缓、备选方案",
}

ADVICE = {
    "大吉": ["按计划推进，重点放在沟通确认", "把要沟通的事提前对齐"],
    "吉": ["按计划推进，留出缓冲时间", "把要沟通的事提前对齐"],
    "中吉": ["事情多半能成，但过程有波折，别急着下结论", "把容易反复的点提前确认"],
    "小吉": ["把范围收小，先完成最关键的一步", "不用要求一次到位"],
    "平": ["按部就班，不宜临时加码", "把决定留到信息更全时"],
    "小凶": ["把关键决策往后挪一挪，先做准备", "准备一个备选方案"],
    "凶": ["把容易争执的点提前对齐，避免临场争辩", "关键结论不要当场拍板，会后再确认", "准备一个备选方案，外部阻力大时启用"],
    "大凶": ["今天先不推进关键决定，把材料和信息备齐", "把事情拆小，先做能掌控的部分", "准备一个备选方案"],
}

QUESTION_HINTS = (
    (("会议", "开会", "会", "谈判", "面试", "汇报", "提案"), "把议程和关键结论提前对齐，避免临场发散"),
    (("合作", "签约", "合同", "交易", "订单"), "把条款逐条过一遍，口头承诺落到书面"),
    (("出行", "旅行", "出差", "搬家", "远行"), "留出缓冲时间，行程别排满"),
    (("考试", "投标", "评审"), "把准备好的部分先稳住，不临时换打法"),
)

TIME_WORDS = ("何时", "什么时候", "多久", "哪天", "几时")
DISCLAIMER = "卦象仅供文化参考，不替你做决定；医疗、法律、财务、婚姻重大决策请咨询专业人士。"
SOURCE_XIAOLIUREN = "references/xiaoliuren-liugong-jiejue.md 一、六宫基本属性与八、体用关系"
SOURCE_MEIHUA = "scripts/meihua_meihua.py relation"
SOURCE_RULE = "本产品按判级档位给通用建议"


def _block(label, lead="", lines=None, text="", level="L2", source=""):
    block = {"label": label, "level": level, "source": source}
    if lead:
        block["lead"] = lead
    if text:
        block["text"] = text
    if lines:
        block["lines"] = list(lines)
    return block


def _xiaoliuren(results):
    xlr = results.get("xiaoliuren") or {}
    palaces = xlr.get("palaces") or []
    if not palaces:
        return None
    by_role = {p.get("role"): p for p in palaces}
    ren = by_role.get("人宫") or palaces[-1]
    gong = ren.get("gong")
    level = ren.get("jixiong") or GONG_INFO.get(gong, ("平", ""))[0]
    tiyong = xlr.get("ti_yong") or ""
    tiyong_note = TIYONG_INFO.get(tiyong, "")
    head = f"倾向：{level}（人宫{gong}）"
    if tiyong_note:
        head += f"｜参考：体用「{tiyong}」，{tiyong_note}"
    lines = [head]
    for role, meaning in (("天宫", "天时与外部环境"), ("地宫", "过程与发展"), ("人宫", "结果与事情主体")):
        palace = by_role.get(role)
        if not palace:
            continue
        name = palace.get("gong")
        rank = palace.get("jixiong") or ""
        note = GONG_INFO.get(name, ("", ""))[1]
        line = f"{role}（{meaning}）{name}" + (f"·{rank}" if rank else "")
        lines.append(line + (f"：{note}" if note else ""))
    if tiyong_note:
        lines.append(f"综合：主判层判为{level}；参考层「{tiyong}」{tiyong_note}，只修正幅度，不翻盘。")
    cautions = []
    for palace in palaces:
        if palace.get("role") != "人宫" and palace.get("jixiong") in ("凶", "大凶"):
            cautions.append(f"{palace.get('role')}落{palace.get('gong')}，偏凶：这一环容易出岔子，提前确认、留个备选。")
    return level, lines, cautions


def _meihua(results):
    meihua = results.get("meihua") or {}
    relation = meihua.get("relation") or {}
    ben = relation.get("ben") or {}
    if not ben:
        return None
    level = ben.get("level") or "平"
    lines = [f"倾向：{level}（体用{ben.get('relation')}：{ben.get('meaning')}）"]
    bian = relation.get("bian") or {}
    if bian:
        lines.append(f"变卦参考：{bian.get('relation')}·{bian.get('level')}：{bian.get('meaning')}")
    return level, lines, []


def _fallback(results):
    got = _meihua(results)
    level, lines = got if got else ("平", [])
    gua = results.get("gua") or {}
    for entry in ((gua.get("selected_texts") or {}).get("basis") or [])[:2]:
        if isinstance(entry, dict):
            lines.append(f"取辞：{entry.get('source')}：{entry.get('text')}")
    lines.insert(0, "说明：主判层未展开，以下按参考层给倾向，不确定度偏高")
    if not got:
        lines.insert(1, "倾向：平")
    return level, lines, []


def yijing_answer(payload, question):
    if not payload:
        return []
    results = payload.get("results") or {}
    route = payload.get("route") or {}
    primary = route.get("primary")
    if primary in ("cyber", "bazi"):
        return []
    if primary == "xiaoliuren":
        got = _xiaoliuren(results)
        source = SOURCE_XIAOLIUREN
    elif primary == "meihua":
        got = _meihua(results)
        source = SOURCE_MEIHUA
    else:
        got = _fallback(results)
        source = SOURCE_MEIHUA
    if not got:
        return []
    level, lines, cautions = got
    if payload.get("route_fallback"):
        lines = list(lines) + ["说明：技能包路由未匹配到具体分域，这一卦按日常顺逆（小六壬速断）起，仅作参考。"]

    blocks = [_block("先回答你的问题", lead=f"你问的是：{question}", lines=lines, source=source)]

    advice = []
    for words, hint in QUESTION_HINTS:
        if question and any(word in question for word in words):
            advice.append(f"结合你问的事：{hint}")
            break
    advice.extend(ADVICE.get(level, ADVICE["平"]))
    advice.extend(cautions)
    yingqi = (results.get("meihua") or {}).get("yingqi") or {}
    if question and any(word in question for word in TIME_WORDS) and yingqi.get("moving_line"):
        advice.append(f"应期：按卦数法提示的节奏在近期（动爻数 {yingqi.get('moving_line')}），只给区间；应期只是概率倾向，非确定日期。")
    blocks.append(_block("可以怎么做", lines=advice, level="L3", source=SOURCE_RULE))
    blocks.append(_block("说明", text=DISCLAIMER, level="L1", source="SKILL.md 红线第 6 条与收尾纪律"))
    return blocks


def answer_text(blocks):
    parts = []
    for block in blocks or []:
        parts.append(block.get("label", ""))
        parts.append(block.get("lead", ""))
        parts.append(block.get("text", ""))
        parts.extend(block.get("lines", []))
    return " ".join(p for p in parts if p)
