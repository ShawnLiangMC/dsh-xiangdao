"""成品香品推荐。

用户不会自己合香，所以这一层不输出配方，而是回答三件事：买哪一款、它由什么组成、买的时候看什么。
名称按「主味香材 + 形态」生成，是品类方向，不是某个品牌的具体产品；
品牌自有香品清单可另接产品库后替换本层的命名与构成。
"""
from __future__ import annotations

BINDERS = {"炼蜜", "榆皮面", "白芨", "甲香"}

FORM_WORD = {
    "线香": "线香",
    "篆香": "篆香",
    "盘香": "盘香",
    "香席隔火熏": "香丸",
    "香囊佩香": "香囊",
    "香牌": "香牌",
    "香膏": "香膏",
}

FORM_HINT = {
    "香席隔火熏": "隔火熏用，买同味香丸或原材；没有隔火器具时可用同味线香替代",
    "篆香": "篆香买香粉或成品篆香，需配香篆与香灰",
    "香囊佩香": "佩香无烟，适合不便明火的空间",
    "香牌": "香牌可随身佩戴，无烟",
    "香膏": "香膏涂抹于腕或耳后，无烟",
    "盘香": "盘香燃烧时间长，适合厅堂",
}

CLASSIC_PAIR = {"沉香": "沉檀", "檀香": "沉檀"}

RULE_SOURCE = "本产品按规则生成"
SPEC_SOURCE = "knowledge/方-香方量化基准与工艺参数卡.md 4.3 成型规格"


def _naming_base(king: str, minister: str | None) -> str:
    if minister and CLASSIC_PAIR.get(king) and CLASSIC_PAIR.get(minister) == CLASSIC_PAIR.get(king):
        return CLASSIC_PAIR[king]
    return king


def _form_word(form: str | None, spec: dict | None) -> str:
    if form == "线香" and spec and spec.get("形态"):
        return str(spec["形态"])
    return FORM_WORD.get(form or "", form or "香品")


def _spec_text(spec: dict | None) -> str:
    if not spec:
        return ""
    parts = [str(spec.get("形态") or "")]
    if spec.get("直径"):
        parts.append(f"直径 {spec['直径']}")
    if spec.get("单支克重"):
        parts.append(f"单支 {spec['单支克重']}")
    if spec.get("燃烧时长"):
        parts.append(f"燃烧 {spec['燃烧时长']}")
    if spec.get("适用场景"):
        parts.append(f"适用{spec['适用场景']}")
    return "，".join(p for p in parts if p)


def _spec_brief(spec: dict | None) -> str:
    if not spec:
        return ""
    parts = []
    if spec.get("直径"):
        parts.append(f"直径 {spec['直径']}")
    if spec.get("单支克重"):
        parts.append(f"单支 {spec['单支克重']}")
    if spec.get("燃烧时长"):
        parts.append(f"燃烧 {spec['燃烧时长']}")
    return "，".join(parts)


def _ratio_text(material: dict) -> str:
    ratio = material.get("ratio") or []
    if len(ratio) == 2:
        return f"{int(ratio[0] * 100)}%—{int(ratio[1] * 100)}%"
    return ""


def _restricted_tips(content) -> list:
    tips = []
    for row in content.restricted:
        name = str(row.get("香材", ""))
        if "麝香（天然）" in name:
            tips.append({
                "text": "不要买含天然麝香的成品：天然麝香受 CITES 管制，香品无合法路径；古方里的麝香在现代成品中以排草或人工麝香替代。",
                "level": "L1",
                "source": row.get("_source", ""),
            })
        elif "龙脑（天然冰片）" in name:
            tips.append({
                "text": "天然龙脑涉保护物种，选合成冰片并要求配料表标注「合成」。",
                "level": "L1",
                "source": row.get("_source", ""),
            })
    return tips


def build_products(content, picks: list, form: str | None, spec: dict | None, summary_text: str, canonical_scene: str) -> dict:
    roles = {m.get("role"): m for m in picks}
    king = roles.get("君")
    if not king:
        return {"available": False, "reason": "本轮未选出主味香材，暂不给香品推荐", "primary": None, "alternative": None, "buy": [], "note": ""}

    king_name = king["name"] if king["name"] not in BINDERS else next((m["name"] for m in picks if m["name"] not in BINDERS), king["name"])
    minister = roles.get("臣")
    minister_name = minister["name"] if minister and minister["name"] not in BINDERS else None
    word = _form_word(form, spec)
    spec_text = _spec_text(spec)

    primary = {
        "name": f"{_naming_base(king_name, minister_name)}{word}",
        "composition": "、".join(f"{m['name']}（{m['role']}）" for m in picks),
        "composition_list": [{"role": m["role"], "name": m["name"], "ratio": _ratio_text(m)} for m in picks],
        "form": form,
        "spec_text": spec_text,
        "why": f"{summary_text}场景为{canonical_scene}，{form}是该场景的首选形态。",
        "level": "L3",
        "source": RULE_SOURCE,
    }

    alternative = None
    if minister_name:
        alternative = {
            "name": f"{minister_name}{word}",
            "composition": f"以{minister_name}为主味，{king_name}可作辅味或省略",
            "why": "主调换成臣位香材，适合买不到主推或想换主调时",
            "level": "L3",
            "source": RULE_SOURCE,
        }
    else:
        fallback = (content.rules.get("form_fallback", {}).get("map", {}) or {}).get(form or "", [])
        if fallback:
            alt_form = fallback[0]
            alternative = {
                "name": f"{king_name}{FORM_WORD.get(alt_form, alt_form)}",
                "composition": f"主味仍是{king_name}，形态换成{alt_form}",
                "why": "器具或空间不便时的形态备选",
                "level": "L3",
                "source": RULE_SOURCE,
            }

    buy = []
    order = [n for n in (king_name, minister_name) if n]
    if order:
        buy.append({
            "text": f"配料表前两位应是{'、'.join(order)}：配料表按含量降序排列，前两位就是主味与辅味。",
            "level": "L2",
            "source": "行业通说（配料表按含量降序）",
        })
    hint = FORM_HINT.get(form or "", "")
    if spec_text:
        buy.append({
            "text": f"形态规格按{spec.get('形态')}来挑：{_spec_brief(spec)}；{hint or '按场景选形态'}。",
            "level": "L2",
            "source": (spec or {}).get("_source") or SPEC_SOURCE,
        })
    elif hint:
        buy.append({
            "text": f"形态选{form}：{hint}。",
            "level": "L2",
            "source": "行业通说",
        })
    buy.extend(_restricted_tips(content))

    note = "以上是按主味与形态给出的品类方向，不是某个品牌的具体产品；买的时候按选购要点核对配料表。"
    return {"available": True, "primary": primary, "alternative": alternative, "buy": buy, "note": note}


def recommend(content, plan: dict) -> dict:
    form_block = plan.get("form") or {}
    return build_products(
        content,
        plan.get("materials") or [],
        form_block.get("name"),
        form_block.get("spec"),
        (plan.get("summary") or {}).get("text", ""),
        (plan.get("input_summary") or {}).get("canonical_scene", ""),
    )
