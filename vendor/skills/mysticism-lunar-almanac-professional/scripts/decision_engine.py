#!/usr/bin/env python3
"""P1 事项解析、偏好评分、轨迹与反事实。作者：小浣熊肖恩。

1.2.0 变更：新增事项子类型（subtypes）。婚礼与领证必须分开，9 类事项全部
按四步筛选法拆分；子类型继承父类硬约束与软偏好，可覆盖。
"""
from __future__ import annotations
import copy
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Tuple

# 标准库实现；运行时使用内置镜像，YAML 是面向维护者的规范源。
# 每项：id, name, aliases, hard, soft, [(子类型 id, 子类型名, 子类型别名, 覆盖硬约束, 覆盖软偏好)]
ACTIVITY_SPECS = (
    ("wedding", "婚礼", ("结婚", "婚宴", "领证"), ("venue_available", "key_people_available", "legal_ready"), ("weekend", "avoid_holiday"), (
        ("wedding_registration", "结婚登记", ("领证", "登记结婚", "办结婚证"), ("office_open", "parties_available", "documents_ready"), ("weekday", "morning")),
        ("wedding_ceremony", "婚礼仪式", ("办婚礼", "迎亲", "婚庆"), ("venue_available", "supplier_available", "fire_safety"), ("weekend", "weather")),
    )),
    ("contract_signing", "签约", ("签合同", "合同签署", "签署"), ("parties_available", "legal_review_complete"), ("weekday", "morning"), (
        ("contract_draft", "文本确认", ("条款确认", "定稿"), ("parties_available",), ("weekday",)),
        ("contract_execution", "授权签署", ("正式签署", "盖章"), ("signatories_available", "legal_review_complete"), ("weekday", "morning")),
        ("contract_effective", "付款生效", ("付款", "生效"), ("payment_ready", "compliance_ready"), ("weekday",)),
    )),
    ("opening", "开业", ("开张", "开店", "营业启动"), ("license_ready", "venue_available", "staff_available"), ("weekend", "morning"), (
        ("license_effective", "证照生效", ("执照生效",), ("license_ready", "compliance_ready"), ("weekday",)),
        ("soft_opening", "试营业", ("试业", "预热"), ("license_ready", "staff_available"), ("weekday",)),
        ("grand_opening", "正式营业", ("正式开业",), ("license_ready", "venue_available", "staff_available"), ("weekend", "morning")),
    )),
    ("moving", "搬家", ("乔迁", "入宅", "搬迁"), ("property_access", "movers_available"), ("weekend", "avoid_holiday"), (
        ("moving_transport", "搬运", ("搬东西", "搬运"), ("movers_available", "property_access"), ("weekday",)),
        ("moving_handover", "交接", ("交房", "交接"), ("property_ready", "parties_available"), ("weekday",)),
        ("moving_move_in", "正式入住", ("入住", "入宅"), ("property_ready", "utilities_ready"), ("weekend", "avoid_holiday")),
    )),
    ("travel", "出行", ("旅行", "出差", "启程"), ("transport_available", "traveler_available"), ("weekday", "avoid_holiday"), (
        ("travel_short", "短途出行", ("短途", "当天往返"), ("transport_available",), ("weekday",)),
        ("travel_long", "长途出行", ("长途", "跨城"), ("transport_available", "documents_valid", "traveler_available"), ("weekday",)),
        ("travel_cross_border", "跨境出行", ("出境", "出国"), ("documents_valid", "destination_accessible"), ("weekday",)),
    )),
    ("renovation", "装修开工", ("动工", "开工", "装修"), ("permit_ready", "contractor_available", "site_access"), ("weekday", "morning"), (
        ("renovation_ceremony", "开工仪式", ("奠基", "开工仪式"), ("permit_ready", "site_access"), ("weekend",)),
        ("renovation_work", "实际施工", ("施工", "装修开工"), ("permit_ready", "contractor_available", "site_access"), ("weekday",)),
        ("renovation_hazardous", "高危作业", ("拆改", "拆除"), ("safety_plan_ready", "permit_ready"), ("weekday",)),
    )),
    ("relocation_office", "办公搬迁", ("迁址", "公司搬家", "办公室搬迁"), ("site_ready", "network_ready", "staff_available"), ("weekend", "avoid_holiday"), (
        ("office_handover", "旧址交接", ("交接", "退租"), ("site_ready", "parties_available"), ("weekday",)),
        ("office_activation", "新址启用", ("启用", "入驻"), ("site_ready", "network_ready", "staff_available"), ("weekend",)),
    )),
    ("launch", "产品发布", ("上线", "发布会", "产品上线"), ("release_ready", "support_ready"), ("weekday", "morning"), (
        ("launch_internal", "内部上线", ("内测", "灰度"), ("release_ready",), ("weekday",)),
        ("launch_public", "公开发布", ("正式发布", "发布会"), ("release_ready", "support_ready"), ("weekday", "morning")),
    )),
    ("meeting", "重要会议", ("会议", "路演", "评审会"), ("attendees_available", "venue_available"), ("weekday", "morning"), (
        ("meeting_internal", "内部评审", ("评审", "内部会"), ("attendees_available",), ("weekday", "morning")),
        ("meeting_external", "对外路演", ("路演", "对外会议"), ("attendees_available", "venue_available"), ("weekday", "morning")),
    )),
)

ACTIVITIES = tuple(
    (spec[0], spec[1], spec[2], spec[3], spec[4]) for spec in ACTIVITY_SPECS
)


@lru_cache(maxsize=1)
def activity_index() -> Dict[str, Dict[str, Any]]:
    index: Dict[str, Dict[str, Any]] = {}
    for spec in ACTIVITY_SPECS:
        activity_id, name, aliases, hard, soft, subtypes = spec
        subtype_items = [
            {
                "id": sub_id,
                "name": sub_name,
                "aliases": list(sub_aliases),
                "hard_constraints": list(sub_hard),
                "soft_preferences": list(sub_soft),
                "parent_id": activity_id,
            }
            for sub_id, sub_name, sub_aliases, sub_hard, sub_soft in subtypes
        ]
        item = {
            "id": activity_id,
            "name": name,
            "aliases": list(aliases),
            "required_inputs": ["date_range"],
            "hard_constraints": list(hard),
            "soft_preferences": list(soft),
            "subtypes": subtype_items,
        }
        for key in (activity_id, name, *aliases):
            index[key.casefold()] = item
        # 子类型名与别名可直接命中，解析结果带 subtype 标记。
        for sub in subtype_items:
            sub_entry = dict(item)
            sub_entry["id"] = sub["id"]
            sub_entry["name"] = sub["name"]
            sub_entry["aliases"] = list(sub["aliases"])
            sub_entry["hard_constraints"] = list(sub["hard_constraints"])
            sub_entry["soft_preferences"] = list(sub["soft_preferences"])
            sub_entry["parent_id"] = activity_id
            sub_entry["parent_name"] = name
            for key in (sub["id"], sub["name"], *sub["aliases"]):
                # 子类型别名不覆盖父类同名键（如「领证」既在父类也在子类，父类优先）。
                if key.casefold() not in index:
                    index[key.casefold()] = sub_entry
    return index


def resolve_subtype(activity: Dict[str, Any], subtype_hint: str | None) -> Dict[str, Any] | None:
    """按名称或 ID 解析子类型；未指定或无法解析时返回 None，不猜测。"""
    if not subtype_hint:
        return None
    hint = subtype_hint.strip().casefold()
    for sub in activity.get("subtypes", []):
        keys = [sub["id"], sub["name"], *sub["aliases"]]
        if hint in [k.casefold() for k in keys]:
            return sub
    return None


def parse_matters(values: List[str]) -> Tuple[List[Dict[str, Any]], List[str]]:
    parsed, unknown, seen = [], [], set()
    index = activity_index()
    for raw in values:
        item = index.get(raw.strip().casefold())
        if not item:
            unknown.append(raw)
        elif item["id"] not in seen:
            parsed.append(copy.deepcopy(item)); seen.add(item["id"])
    return parsed, unknown

ZODIAC_BRANCHES = {
    "鼠": "子", "牛": "丑", "虎": "寅", "兔": "卯", "龙": "辰", "蛇": "巳",
    "马": "午", "羊": "未", "猴": "申", "鸡": "酉", "狗": "戌", "猪": "亥",
}
# 地支六冲：子午、丑未、寅申、卯酉、辰戌、巳亥。
BRANCH_CLASH = {
    "子": "午", "午": "子", "丑": "未", "未": "丑", "寅": "申", "申": "寅",
    "卯": "酉", "酉": "卯", "辰": "戌", "戌": "辰", "巳": "亥", "亥": "巳",
}
ZODIAC_ROUGH_SCAN_NOTE = "生肖仅做「避开明显相冲」粗筛，不宣称能算出最优日；不收集出生年月日时"
ZODIAC_FUZZY_BOUNDARY = "八字喜用神属进阶流派，本技能如实说明存在但不下结论"


def zodiac_branch(zodiac: str) -> str | None:
    """生肖名映射地支；无法识别时返回 None，不猜测。"""
    if not isinstance(zodiac, str):
        return None
    return ZODIAC_BRANCHES.get(zodiac.strip())


def day_branch_of(ganzhi_day: str) -> str | None:
    if not isinstance(ganzhi_day, str) or len(ganzhi_day) < 2:
        return None
    branch = ganzhi_day[-1]
    return branch if branch in BRANCH_CLASH else None


def zodiac_clash(zodiac: str, ganzhi_day: str) -> Dict[str, Any]:
    """判断某生肖是否与当日相冲。相冲属民俗粗筛，呈现为「缓一缓」而非禁令。"""
    branch = zodiac_branch(zodiac)
    day_branch = day_branch_of(ganzhi_day)
    if branch is None or day_branch is None:
        return {
            "status": "unavailable",
            "reason": "生肖或日干支无法解析，不执行冲煞粗筛",
            "note": ZODIAC_ROUGH_SCAN_NOTE,
        }
    clashes = BRANCH_CLASH[branch] == day_branch
    return {
        "status": "available",
        "zodiac": zodiac,
        "zodiac_branch": branch,
        "day_branch": day_branch,
        "clashes": clashes,
        "tradition_label": "相冲（传统建议大事缓一缓）" if clashes else "不相冲",
        "enforcement": "soft_preference_only" if clashes else "no_effect",
        "note": ZODIAC_ROUGH_SCAN_NOTE,
        "boundary": ZODIAC_FUZZY_BOUNDARY,
    }


def score_preferences(day: Any, preferences: List[Dict[str, Any]]) -> Tuple[int, List[Dict[str, Any]]]:
    score, trace = 50, []
    for pref in preferences:
        kind = pref.get("type")
        weight = pref.get("weight", 10)
        if not isinstance(weight, int) or weight < -50 or weight > 50:
            weight = 10
        matched = (kind == "weekend" and day.isoweekday() >= 6) or (kind == "weekday" and day.isoweekday() <= 5) or (kind == "prefer_dates" and day.isoformat() in pref.get("values", [])) or (kind == "prefer_weekdays" and day.isoweekday() in pref.get("values", [])) or (kind == "morning")
        delta = weight if matched else 0
        score += delta
        trace.append({"preference": kind, "matched": matched, "delta": delta})
    return max(0, min(100, score)), trace

def recommendation(score: int) -> str:
    if score >= 80: return "highly_recommended"
    if score >= 60: return "recommended"
    if score >= 40: return "acceptable"
    return "not_recommended"

def minimal_counterfactual(reasons: List[str], constraints: List[Dict[str, Any]]) -> Dict[str, Any]:
    if not reasons:
        return {"changes": [], "explanation": "候选未被淘汰"}
    return {"changes": [{"op": "remove", "path": f"/hard_constraints/{i}"} for i in range(min(len(reasons), len(constraints)))], "explanation": "最少移除对应失败硬约束后可重新评估；不代表现实条件已满足"}

def ontology_source() -> str:
    return Path("knowledge/activities.yaml").as_posix()
