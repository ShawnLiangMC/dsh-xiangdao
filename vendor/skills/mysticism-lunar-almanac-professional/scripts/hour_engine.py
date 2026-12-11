#!/usr/bin/env python3
"""时辰层：十二时辰映射、黄道吉时与日界双口径。作者：小浣熊肖恩。

1.2.0 新增。时辰建议只作软偏好：不得否决候选，不得劝退用户已定安排。

起例说明：黄黑道十二神按「日干起子时」推定（五鼠遁）。
日干甲己起青龙子时、乙庚起明堂、丙辛起天刑、丁壬起金匮、戊癸起天德，
其后按时辰顺序在十二神循环中推进。黄道六神为青龙、明堂、金匮、天德、
玉堂、司命；黑道六神为天刑、朱雀、白虎、天牢、玄武、勾陈。
口径为通书起例，附精度声明，不宣称秒级或国标认证。
真太阳时校正需由调用方提供校正结果后透传，本模块不做城市经度换算。
"""
from __future__ import annotations
import datetime as dt
from typing import Any, Dict, List, Optional

# 十二时辰顺序（子时起，含跨日 23:00-00:59）。
HOUR_ORDER: tuple[str, ...] = (
    "子", "丑", "寅", "卯", "辰", "巳", "午", "未", "申", "酉", "戌", "亥",
)
HOUR_RANGE_LABEL: Dict[str, str] = {
    "子": "23:00-00:59", "丑": "01:00-02:59", "寅": "03:00-04:59", "卯": "05:00-06:59",
    "辰": "07:00-08:59", "巳": "09:00-10:59", "午": "11:00-12:59", "未": "13:00-14:59",
    "申": "15:00-16:59", "酉": "17:00-18:59", "戌": "19:00-20:59", "亥": "21:00-22:59",
}
# 黄黑道十二神循环顺序。
SPIRIT_CYCLE: tuple[str, ...] = (
    "青龙", "明堂", "天刑", "朱雀", "金匮", "天德", "白虎", "玉堂", "天牢", "玄武", "司命", "勾陈",
)
# 日干起子时神（五鼠遁）。
BASE_SPIRIT_BY_STEM: Dict[str, str] = {
    "甲": "青龙", "己": "青龙",
    "乙": "明堂", "庚": "明堂",
    "丙": "天刑", "辛": "天刑",
    "丁": "金匮", "壬": "金匮",
    "戊": "天德", "癸": "天德",
}
YELLOW_PATH = ("青龙", "明堂", "金匮", "天德", "玉堂", "司命")
BLACK_PATH = ("天刑", "朱雀", "白虎", "天牢", "玄武", "勾陈")
YELLOW_PATH_SET = frozenset(YELLOW_PATH)
CALIBER = "通书起例（日干起子时，五鼠遁）"
PRECISION_NOTE = "时辰吉忌为传统推定，不构成国标认证或秒级精度声明"
DAY_BOUNDARY_NOTE = "日界双口径：民俗口径以 00:00 换日，八字口径以 23:00 换日；日界敏感事项以所用口径显式提示"
USAGE_RULE = "时辰建议只作软偏好：不得否决候选，不得劝退用户已定安排"
SOFT_PREFERENCE = True


def hour_index(hour: int) -> str:
    """24 小时制小时数映射到十二时辰名。23 点与 0 点均归子时。"""
    if not 0 <= hour <= 23:
        raise ValueError("hour 必须在 0 至 23 之间")
    return HOUR_ORDER[(hour + 1) % 24 // 2]


def _stem_of_day(ganzhi_day: Any) -> Optional[str]:
    """从日干支取天干字符。无法解析时返回 None，不猜测。"""
    if not isinstance(ganzhi_day, str) or len(ganzhi_day) < 2:
        return None
    stem = ganzhi_day[0]
    return stem if stem in BASE_SPIRIT_BY_STEM else None


def day_hour_spirits(ganzhi_day: Any) -> Dict[str, str]:
    """按日干推算十二时辰所值黄黑道神。日干不在起例覆盖范围时返回空字典。"""
    stem = _stem_of_day(ganzhi_day)
    if stem is None:
        return {}
    start = SPIRIT_CYCLE.index(BASE_SPIRIT_BY_STEM[stem])
    return {name: SPIRIT_CYCLE[(start + offset) % 12] for offset, name in enumerate(HOUR_ORDER)}


def hour_advice(ganzhi_day: Any) -> Dict[str, Any]:
    """生成时辰建议表。每时辰带传统倾向三档标签，仅作软偏好参考。"""
    spirits = day_hour_spirits(ganzhi_day)
    if not spirits:
        return {
            "status": "unavailable",
            "reason": "日干支无法解析或不在起例覆盖范围，不生成时辰建议",
            "caliber": CALIBER,
        }
    rows: List[Dict[str, Any]] = []
    for name in HOUR_ORDER:
        spirit = spirits[name]
        if spirit in YELLOW_PATH_SET:
            tier, label = "recommended", "黄道吉时（传统偏顺）"
        else:
            tier, label = "cautious", "黑道时（传统偏慎）"
        rows.append({
            "hour": name,
            "range": HOUR_RANGE_LABEL[name],
            "spirit": spirit,
            "tier": tier,
            "tradition_label": label,
            "is_yellow_path": spirit in YELLOW_PATH_SET,
        })
    return {
        "status": "available",
        "caliber": CALIBER,
        "precision_note": PRECISION_NOTE,
        "day_boundary_note": DAY_BOUNDARY_NOTE,
        "usage_rule": USAGE_RULE,
        "soft_preference_only": SOFT_PREFERENCE,
        "hours": rows,
        "yellow_path_hours": [r["hour"] for r in rows if r["is_yellow_path"]],
    }


def hour_window_from_range(start_hour: int, end_hour: int) -> List[str]:
    """给定时段小时数，返回覆盖的时辰名。用于「用户只有某时段有空」场景。"""
    if not (0 <= start_hour <= 23 and 0 <= end_hour <= 23):
        raise ValueError("小时数必须在 0 至 23 之间")
    start_index = (start_hour + 1) % 24 // 2
    end_index = (end_hour + 1) % 24 // 2
    if start_index <= end_index:
        return list(HOUR_ORDER[start_index:end_index + 1])
    return list(HOUR_ORDER[start_index:]) + list(HOUR_ORDER[:end_index + 1])
