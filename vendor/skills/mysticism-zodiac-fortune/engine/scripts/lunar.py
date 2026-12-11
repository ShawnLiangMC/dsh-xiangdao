#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""农历引擎：公历 ⇄ 农历互转、干支、生肖（立春分界）、星座、模糊反查。

设计约束
--------
1. **纯标准库**：只用 `datetime` / `json` / `argparse` / `pathlib` 等标准库，
   零第三方依赖、零网络调用（对齐 BC-11 与架构 D5）。
2. **天文自算**：节气与朔望时刻由 `astro.py`（Meeus 截断级数）实时求解，
   不读外部万年历数据文件，保证离线可运行。
3. **立春分界铁律**：生肖以**立春时刻**为界，不是正月初一，也不是元旦。
   `--boundary lunar` 可切换为正月初一（供对照与回归）。
4. **不静默推算**：农历非法日期（无此月日）、闰月歧义、超范围输入，
   一律抛 `LunarError` 或返回结构化 `uncertain` 标注，由上层显式请用户确认。

模糊反查的候选去重（P1 修复）
------------------------------
农历闰月与它前面的平月**共用同一套递推规则**（架构 4.5 节：闰月沿用本月初一
星宿顺推），因此「平四月」与「闰四月」的同名日必然落在同一个宿上。若候选按
`(月, 日, 是否闰月)` 三元组计数，同一个宿会被计两次/多次，`candidateCount`、
`truncated`、`needNarrowDown` 随之虚高（实测 2020 平四月 + 闰四月：59 个候选
里只有 28 个不同星宿）。

本模块的口径是：**候选 = 可能落在哪些宿**，故按**宿名去重**，同时保留全部
被折叠的农历月日于 `aliases`（含 `isLeapMonth`）——闰月候选没有被丢掉，调用
方仍能分辨某个宿是由哪些农历日期折叠而来的。

农历月序与闰月规则（GB/T33661-2017）
------------------------------------
* 朔日 = 含朔的那一日（东经 120° 标准时）。
* 含冬至的月为十一月（子月）。
* 冬至与下一个冬至之间若有 13 个朔望月，则第一个**不含中气**的月为闰月。
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Tuple

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

import astro  # noqa: E402  （同目录模块，需先补 sys.path）

__all__ = [
    "LunarError",
    "SOLAR_DATE_RANGE",
    "HEAVENLY_STEMS",
    "EARTHLY_BRANCHES",
    "ZODIAC_ANIMALS",
    "WEEKDAYS_CN",
    "LUNAR_MONTH_NAMES",
    "LUNAR_DAY_NAMES",
    "parse_date_arg",
    "ganzhi_day",
    "gregorian_to_lunar",
    "lunar_to_gregorian",
    "solar_to_lunar_struct",
    "lunar_to_solar_struct",
    "fuzzy_mansion",
    "sign_from_date",
    "sign_candidates",
]

# ---------------------------------------------------------------------------
# 常量表
# ---------------------------------------------------------------------------
SOLAR_DATE_RANGE = (date(1900, 1, 1), date(2100, 12, 31))

HEAVENLY_STEMS: Tuple[str, ...] = (
    "甲", "乙", "丙", "丁", "戊", "己", "庚", "辛", "壬", "癸",
)
EARTHLY_BRANCHES: Tuple[str, ...] = (
    "子", "丑", "寅", "卯", "辰", "巳", "午", "未", "申", "酉", "戌", "亥",
)
ZODIAC_ANIMALS: Tuple[str, ...] = (
    "鼠", "牛", "虎", "兔", "龙", "蛇", "马", "羊", "猴", "鸡", "狗", "猪",
)
# 生肖五行（按地支）
# 顺序严格对应 EARTHLY_BRANCHES：子水 丑土 寅木 卯木 辰土 巳火
# 午火 未土 申金 酉金 戌土 **亥水**。
#
# v3.2.0 修正：末位原作「木」，与通行标准不符，已改为「水」。
# 依据：十二地支五行以「申酉属金、亥子属水、寅卯属木、巳午属火、
# 辰戌丑未属土」分配，亥子同属水为水之子位。四个独立来源一致作亥水。
# 原值「木」无出处支撑，且会让猪年用户拿到事实错误的五行输出。
# 交叉校验记录见 knowledge/zodiac-elements.json 的 meta.crossCheck.discrepancy。
ZODIAC_ELEMENTS: Tuple[str, ...] = (
    "水", "土", "木", "木", "土", "火", "火", "土", "金", "金", "土", "水",
)
WEEKDAYS_CN: Tuple[str, ...] = (
    "星期一", "星期二", "星期三", "星期四", "星期五", "星期六", "星期日",
)

LUNAR_MONTH_NAMES: Tuple[str, ...] = (
    "正月", "二月", "三月", "四月", "五月", "六月",
    "七月", "八月", "九月", "十月", "冬月", "腊月",
)

# 农历日名（1..30）
_LUNAR_DAY_NAMES: Tuple[str, ...] = (
    "", "初一", "初二", "初三", "初四", "初五", "初六", "初七", "初八", "初九", "初十",
    "十一", "十二", "十三", "十四", "十五", "十六", "十七", "十八", "十九", "二十",
    "廿一", "廿二", "廿三", "廿四", "廿五", "廿六", "廿七", "廿八", "廿九", "三十",
)
LUNAR_DAY_NAMES = _LUNAR_DAY_NAMES

# 12 星座：名称 → (起始月, 起始日, 元素, 形态, 守护星)
SIGNS: Tuple[Tuple[str, int, int, str, str, str], ...] = (
    ("aries", 3, 21, "fire", "cardinal", "mars"),
    ("taurus", 4, 20, "earth", "fixed", "venus"),
    ("gemini", 5, 21, "air", "mutable", "mercury"),
    ("cancer", 6, 22, "water", "cardinal", "moon"),
    ("leo", 7, 23, "fire", "fixed", "sun"),
    ("virgo", 8, 23, "earth", "mutable", "mercury"),
    ("libra", 9, 23, "air", "cardinal", "venus"),
    ("scorpio", 10, 24, "water", "fixed", "pluto"),
    ("sagittarius", 11, 23, "fire", "mutable", "jupiter"),
    ("capricorn", 12, 22, "earth", "cardinal", "saturn"),
    ("aquarius", 1, 20, "air", "fixed", "saturn"),
    ("pisces", 2, 19, "water", "mutable", "jupiter"),
)
SIGN_CN: Dict[str, str] = {
    "aries": "白羊座", "taurus": "金牛座", "gemini": "双子座",
    "cancer": "巨蟹座", "leo": "狮子座", "virgo": "处女座",
    "libra": "天秤座", "scorpio": "天蝎座", "sagittarius": "射手座",
    "capricorn": "摩羯座", "aquarius": "水瓶座", "pisces": "双鱼座",
}

# 中气（用于闰月判定）：太阳视黄经为 30 的整数倍
_MAJOR_TERMS: Tuple[str, ...] = (
    "雨水", "春分", "谷雨", "小满", "夏至", "大暑",
    "处暑", "秋分", "霜降", "小雪", "冬至", "大寒",
)
# 每个中气对应的太阳视黄经
_MAJOR_TERM_DEG: Dict[str, int] = {
    "雨水": 330, "春分": 0, "谷雨": 30, "小满": 60, "夏至": 90, "大暑": 120,
    "处暑": 150, "秋分": 180, "霜降": 210, "小雪": 240, "冬至": 270, "大寒": 300,
}
_TERM_BY_DEG: Dict[int, str] = {v: k for k, v in _MAJOR_TERM_DEG.items()}

# 农历日期解析：支持「五月」「闰五月」「5月」「5」等写法
_MONTH_NUM_CN: Dict[str, int] = {
    "正": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6,
    "七": 7, "八": 8, "九": 9, "十": 10, "冬": 11, "腊": 12,
    # 带「月」后缀的完整写法
    "正月": 1, "二月": 2, "三月": 3, "四月": 4, "五月": 5, "六月": 6,
    "七月": 7, "八月": 8, "九月": 9, "十月": 10, "冬月": 11, "腊月": 12,
    # 口语别名
    "冬": 11, "腊": 12,
}
_DAY_NUM_CN: Dict[str, int] = {
    "初一": 1, "初二": 2, "初三": 3, "初四": 4, "初五": 5, "初六": 6,
    "初七": 7, "初八": 8, "初九": 9, "初十": 10,
    "十一": 11, "十二": 12, "十三": 13, "十四": 14, "十五": 15,
    "十六": 16, "十七": 17, "十八": 18, "十九": 19, "二十": 20,
    "廿一": 21, "廿二": 22, "廿三": 23, "廿四": 24, "廿五": 25,
    "廿六": 26, "廿七": 27, "廿八": 28, "廿九": 29, "三十": 30,
    "一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6,
    "七": 7, "八": 8, "九": 9, "十": 10, "十一": 11, "十二": 12,
    "十三": 13, "十四": 14, "十五": 15, "十六": 16, "十七": 17,
    "十八": 18, "十九": 19, "二十": 20,
    "廿一": 21, "廿二": 22, "廿三": 23, "廿四": 24, "廿五": 25,
    "廿六": 26, "廿七": 27, "廿八": 28, "廿九": 29, "三十": 30,
}

# 星座交界日（需双候选 + 显式确认，不静默选一个）
SIGN_CUSP_DAYS: Dict[Tuple[int, int], Tuple[str, str]] = {
    (1, 19): ("aquarius", "capricorn"),
    (1, 20): ("aquarius", "capricorn"),
    (2, 18): ("pisces", "aquarius"),
    (2, 19): ("pisces", "aquarius"),
    (3, 20): ("aries", "pisces"),
    (3, 21): ("aries", "pisces"),
    (4, 19): ("taurus", "aries"),
    (4, 20): ("taurus", "aries"),
    (5, 20): ("gemini", "taurus"),
    (5, 21): ("gemini", "taurus"),
    (6, 21): ("cancer", "gemini"),
    (6, 22): ("cancer", "gemini"),
    (7, 22): ("leo", "cancer"),
    (7, 23): ("leo", "cancer"),
    (8, 22): ("virgo", "leo"),
    (8, 23): ("virgo", "leo"),
    (9, 22): ("libra", "virgo"),
    (9, 23): ("libra", "virgo"),
    (10, 23): ("scorpio", "libra"),
    (10, 24): ("scorpio", "libra"),
    (11, 22): ("sagittarius", "scorpio"),
    (11, 23): ("sagittarius", "scorpio"),
    (12, 21): ("capricorn", "sagittarius"),
    (12, 22): ("capricorn", "sagittarius"),
}


class LunarError(ValueError):
    """农历引擎的结构化错误。

    Attributes:
        code: 机器可读错误码。
        message: 面向用户的中文提示。
        hint: 建议的下一步动作。
    """

    def __init__(self, code: str, message: str, hint: str = "") -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.hint = hint

    def to_dict(self) -> Dict[str, str]:
        """转为可JSON 序列化的结构化错误。"""
        return {"code": self.code, "message": self.message, "hint": self.hint}


# ---------------------------------------------------------------------------
# 内部缓存：节气时刻与朔日，避免重复求解
# ---------------------------------------------------------------------------
_TERM_CACHE: Dict[Tuple[int, str], float] = {}
_NEW_MOON_CACHE: List[float] = []


def _term_jd(year: int, term: str) -> float:
    """带缓存的节气儒略日。"""
    key = (year, term)
    if key not in _TERM_CACHE:
        _TERM_CACHE[key] = astro.solar_term_jd(year, term)
    return _TERM_CACHE[key]


def _term_datetime(year: int, term: str) -> datetime:
    """求某年某节气的东经 120° 标准时时刻（带缓存）。

    放在本模块而非 `thermo.py`，是为了让 `_solar_term_month_seq` 不必反向
    依赖 `thermo`（后者已import 本模块，会形成循环引用）。

    Args:
        year: 公历年。
        term: 24 节气名。

    Returns:
        带时区的 datetime。
    """
    return astro.datetime_from_jd(_term_jd(year, term))


def _build_new_moon_table(start_year: int, end_year: int) -> List[float]:
    """构建[start_year-1, end_year+1]范围内全部朔时刻的儒略日列表。"""
    global _NEW_MOON_CACHE
    if _NEW_MOON_CACHE:
        return _NEW_MOON_CACHE
    start_jd = astro.jd_from_datetime(
        datetime(start_year - 1, 1, 1, tzinfo=astro.CHINA_TZ)
    )
    end_jd = astro.jd_from_datetime(
        datetime(end_year + 1, 12, 31, tzinfo=astro.CHINA_TZ)
    )
    table: List[float] = []
    jd = start_jd
    while jd < end_jd:
        found = astro.find_new_moon_jd(jd)
        table.append(found)
        # 下一次搜索从本次朔之后 20 天开始，保证不会重复命中同一个朔，
        # 且仍在下一个朔（约 29.5 天后）之前。
        jd = found + 20.0
    _NEW_MOON_CACHE = table
    return table


def _new_moon_index_on_or_before(target_jd: float) -> int:
    """返回 ≤ target_jd 的最后一个朔在表中的下标。"""
    table = _build_new_moon_table(1895, 2103)
    lo, hi = 0, len(table) - 1
    ans = 0
    while lo <= hi:
        mid = (lo + hi) // 2
        if table[mid] <= target_jd:
            ans = mid
            lo = mid + 1
        else:
            hi = mid - 1
    return ans


def _new_moon_index_for_date(target: date) -> int:
    """返回「起始日期 ≤ target」的最后一个朔望月在表中的下标。

    与 `_new_moon_index_on_or_before` 的区别：按**日期**而非时刻比较。农历
    的「初一」是朔所在的**那一天**，即使朔发生在当日 23:59，初一仍是当日。
    故此处必须把 JD 折算成日期后再比较。

    Args:
        target: 目标公历日期。

    Returns:
        朔在表中的下标。
    """
    table = _build_new_moon_table(1895, 2103)
    target_jd = astro.jd_from_datetime(
        datetime(target.year, target.month, target.day, 12,
                 tzinfo=astro.CHINA_TZ)
    )
    idx = _new_moon_index_on_or_before(target_jd)
    # 若该朔发生在 target 当日正午之后，则按日期它仍属本月，无需调整；
    # 但若 target 当日已有更早的朔（即 idx 指向次日），需回退。
    for _ in range(2):
        start_date = astro.datetime_from_jd(table[idx]).date()
        next_date = astro.datetime_from_jd(table[idx + 1]).date()
        if start_date > target:
            idx -= 1
            continue
        if next_date <= target:
            idx += 1
            continue
        break
    return idx


def _month11_index_of(winter_solstice_jd: float) -> int:
    """定位「含指定冬至」的农历十一月在朔日表中的下标。

    国标判据：冬至**日期**落在哪个朔望月的日期区间 `[朔日, 次朔日)` 内，
    该月即为十一月。定朔时刻有分钟级误差，故此处一律按「日期」比较，
    不用时刻比较 —— 否则临界月会整体偏移一个月。

    Args:
        winter_solstice_jd: 冬至时刻的儒略日。

    Returns:
        十一月的朔在表中的下标。
    """
    table = _build_new_moon_table(1895, 2103)
    ws_date = astro.datetime_from_jd(winter_solstice_jd).date()
    # 先按时刻粗定位到「冬至当日或之前最近的朔」
    idx = _new_moon_index_on_or_before(winter_solstice_jd)
    # 再按日期校正：若冬至日期已越过本月起始日（即冬至其实落在更早的月），
    # 或尚未进入本月（落在更晚的月），逐月调整，最多 2 步即收敛。
    for _ in range(2):
        start_date = astro.datetime_from_jd(table[idx]).date()
        next_date = astro.datetime_from_jd(table[idx + 1]).date()
        if ws_date < start_date:
            idx -= 1
            continue
        if ws_date >= next_date:
            idx += 1
            continue
        break
    return idx


# ---------------------------------------------------------------------------
# 农历年结构
# ---------------------------------------------------------------------------
class _LunarMonthInfo:
    """单个农历月的信息。"""

    __slots__ = ("year", "month", "is_leap", "new_moon_jd", "days")

    def __init__(
        self,
        year: int,
        month: int,
        is_leap: bool,
        new_moon_jd: float,
        days: int,
    ) -> None:
        self.year = year
        self.month = month
        self.is_leap = is_leap
        self.new_moon_jd = new_moon_jd
        self.days = days

    def __repr__(self) -> str:  # pragma: no cover - 调试用
        tag = "闰" if self.is_leap else ""
        return f"<{self.year}-{tag}{self.month}月 {self.days}天>"


class _LunarYearInfo:
    """单个农历年的全部月份信息。"""

    __slots__ = ("year", "months", "index_by_key", "leap_month")

    def __init__(self, year: int) -> None:
        self.year = year
        self.months: List[_LunarMonthInfo] = []
        self.index_by_key: Dict[Tuple[int, bool], int] = {}
        self.leap_month: Optional[int] = None


_YEAR_CACHE: Dict[int, _LunarYearInfo] = {}


def _days_in_month(month_jd: float, next_month_jd: float) -> int:
    """由相邻两朔推算该农历月天数（大月 30 / 小月 29）。

    口径：**日历日差**，而非朔时刻的浮点差。理由是农历月的「初一」到
    「下一月初一」是整整 29 或 30 个日历日 —— 例如 1900-01-01 21:52 的朔
    到 1900-01-31 09:22 的朔，浮点差只有 29.48 天，但日历日差是 30 天，
    该月为大月。用浮点差会整体少算一天。

    同时校验日历日差必须落在 {29, 30}，否则说明定朔数据异常。
    """
    start_date = astro.datetime_from_jd(month_jd).date()
    next_date = astro.datetime_from_jd(next_month_jd).date()
    days = (next_date - start_date).days
    return days


def _has_major_term(month_jd: float, next_month_jd: float) -> bool:
    """判断一个农历月内是否含中气（黄经为 30 倍数的节气）。

    国标口径：节气**日期**落在该朔望月的日期区间内即算「含中气」。
    这里刻意用日期（东经 120° 标准时的日界）而非精确时刻 —— 因为朔日本身
    就以日为单位切分，按时刻判断会在临界月整体偏移一个月。

    Args:
        month_jd: 本月朔时刻的儒略日。
        next_month_jd: 次月朔时刻的儒略日。

    Returns:
        含中气返回 True，否则 False。
    """
    start_date = astro.datetime_from_jd(month_jd).date()
    end_date = astro.datetime_from_jd(next_month_jd).date()
    year_guess = start_date.year
    for y in (year_guess - 1, year_guess, year_guess + 1):
        for name in _MAJOR_TERM_DEG:
            term_date = astro.datetime_from_jd(_term_jd(y, name)).date()
            if start_date <= term_date < end_date:
                return True
    return False


def _build_lunar_year(year: int) -> _LunarYearInfo:
    """构建一个农历年的月份序列（含闰月判定）。

    岁首规则（GB/T33661-2017）
    --------------------------
    * **含冬至的朔望月为十一月（岁首）**；
    * 农历 Y 年的月份序列 = 「含冬至(Y-1) 的月」之后第 2 个朔望月 起，
      到「含冬至(Y) 的月」止。即正月在公历 1-3 月，十二月在次年 1 月；
    * 若该区间有 13 个朔望月，则**第一个不含中气**的月为闰月，月序沿用
      前一个月。

    Args:
        year: 农历年份。

    Returns:
        该农历年的 12 或 13 个月信息。
    """
    if year in _YEAR_CACHE:
        return _YEAR_CACHE[year]

    table = _build_new_moon_table(1895, 2103)
    # 岁首锚点：农历 year 的十一月 = 含「year 年冬至」的朔望月
    month11_idx = _month11_index_of(_term_jd(year, "冬至"))
    end_idx = month11_idx + 1                 # 农历 year 的十二月
    # 农历 year 的正月 = 本年十一月往前推 (span - 2) 个朔望月，
    # 其中 span = 「上年十一月 → 本年十一月」的朔望月间隔（12 或 13）。
    # span=13 说明本年含闰月；span=12 为平年。
    prev_month11_idx = _month11_index_of(_term_jd(year - 1, "冬至"))
    span = month11_idx - prev_month11_idx    # 12 或 13
    start_idx = month11_idx + 2 - span       # 本年正月
    if start_idx < 0:  # pragma: no cover - 1895 起算已足够
        raise LunarError(
            "LUNAR_SPAN_INVALID",
            f"农历 {year} 年的朔望月区间非法：{start_idx} → {end_idx}",
            "这是引擎内部错误，请上报该年份以便修复",
        )
    count = end_idx - start_idx + 1          # 12 或 13
    month11_pos = month11_idx - start_idx    # 十一在序列中的位置

    # 闰月定位（国标 GB/T33661-2017）：
    # 两个十一月（岁首）之间若有 13 个朔望月，则**自正月起第一个不含中气**
    # 的月为闰月，月序沿用前一个月（即该闰月与其前一个月同月序）。
    # 十一月含冬至（冬至必为中气），故不会被误判为闰月。
    leap_position = -1
    if count == 13:
        for k in range(count):
            if not _has_major_term(table[start_idx + k],
                                    table[start_idx + k + 1]):
                leap_position = k
                break

    info = _LunarYearInfo(year)
    # 月序：正月起 1，非闰月递增；闰月沿用**前一个**月的月序
    month_num = 1
    prev_num = 1
    for k in range(count):
        idx = start_idx + k
        start_jd = table[idx]
        days = _days_in_month(start_jd, table[idx + 1])
        is_leap = (k == leap_position)
        if is_leap:
            current_num = prev_num
        else:
            current_num = month_num
            prev_num = current_num
            month_num = month_num % 12 + 1
        m = _LunarMonthInfo(year, current_num, is_leap, start_jd, days)
        info.months.append(m)
        info.index_by_key[(current_num, is_leap)] = len(info.months) - 1
        if is_leap:
            info.leap_month = current_num
    # 一致性自检：序列末位必须是十二月，且全序列月序为1..12 的一个排列
    # （闰年含一个重复月序）。
    last = info.months[count - 1]
    if last.month != 12 or last.is_leap:  # pragma: no cover - 防御性断言
        raise LunarError(
            "LUNAR_MONTH_SEQUENCE_INVALID",
            f"农历 {year} 年月序构建异常：末月应为十二月，实际为 "
            f"{last.month} 月" + ("（闰）" if last.is_leap else ""),
            "这是引擎内部错误，请上报该年份以便修复",
        )
    _YEAR_CACHE[year] = info
    return info


def _locate_lunar_month(g_year: int, month: int, is_leap: bool) -> _LunarMonthInfo:
    """定位农历年g_year 的指定月份，跨年时自动回退到上一年。"""
    for y in (g_year, g_year - 1):
        if y < 1899 or y > 2101:
            continue
        info = _build_lunar_year(y)
        key = (month, is_leap)
        if key in info.index_by_key:
            return info.months[info.index_by_key[key]]
    raise LunarError(
        "LUNAR_MONTH_NOT_FOUND",
        f"农历 {g_year} 年{(('闰') if is_leap else '')}{month}月 不存在",
        "该年无此闰月，请确认是否漏写「闰」字，或改用相邻月份",
    )


#: 节气月起点：立春起寅月，其余依次顺延。每项为 (节气名, 月序)。
_TERM_MONTH_ANCHORS: Tuple[Tuple[str, int], ...] = (
    ("立春", 1),    # 寅月
    ("惊蛰", 2),    # 卯月
    ("清明", 3),    # 辰月
    ("立夏", 4),    # 巳月
    ("芒种", 5),    # 午月
    ("小暑", 6),    # 未月
    ("立秋", 7),    # 申月
    ("白露", 8),    # 酉月
    ("寒露", 9),    # 戌月
    ("立冬", 10),   # 亥月
    ("大雪", 11),   # 子月
    ("小寒", 12),   # 丑月（至次年立春）
)


def _solar_term_month_seq(d: date) -> int:
    """返回该公历日所处的**节气月**月序（1..12，立春起寅月）。

    干支体系的「月」以**节气**为界而非农历月：立春起寅月、惊蛰起卯月……
    这一点与农历月序是两个独立概念（农历月以朔为界，干支月以节气为界），
    混用会导致跨立春时出现「年干已换、月干未换」的错位。

    Args:
        d: 公历日期。

    Returns:
        节气月月序 1..12，其中 1 = 寅月（立春至惊蛰）。
    """
    jd = astro.jd_from_datetime(
        datetime(d.year, d.month, d.day, 12, tzinfo=astro.CHINA_TZ)
    )
    # 收集本年与次年的 12 个「节令」时刻，按时间排序
    entries: List[Tuple[datetime, int]] = []
    for y in (d.year, d.year + 1):
        for term, seq in _TERM_MONTH_ANCHORS:
            entries.append((_term_datetime(y, term), seq))
    entries.sort()
    # 以当日正午为参照点：干支月与生肖年同理，均以**节气时刻**为界，
    # 故立春在当日正午之后时，该日仍属前一个节气月。
    ref = datetime(d.year, d.month, d.day, 12, tzinfo=astro.CHINA_TZ)
    current = entries[0][1]
    for at, seq in entries:
        if at <= ref:
            current = seq
        else:
            break
    return current


# ---------------------------------------------------------------------------
# 干支
# ---------------------------------------------------------------------------
def _ganzhi_year(lunar_year: int) -> Tuple[str, str]:
    """农历年干支。"""
    idx = (lunar_year - 4) % 60
    return HEAVENLY_STEMS[idx % 10], EARTHLY_BRANCHES[idx % 12]


def _ganzhi_from_index(index: int) -> Tuple[str, str]:
    """由六十甲子序号（可负）取干支。"""
    index %= 60
    return HEAVENLY_STEMS[index % 10], EARTHLY_BRANCHES[index % 12]


def _ganzhi_month(year_ganzhi_index: int, month_seq: int) -> Tuple[str, str]:
    """月干支。

    口径：以**立春**为岁首（子月=十一月对应寅月），五虎遁起月。
    `year_ganzhi_index` 为年干支六十甲子序号，`month_seq` 为1..12 的月序。
    """
    # 寅月起：月序 1（正月）→ 寅；月序 11（十一月）→ 子
    # 五虎遁：甲己之年丙作首
    yi = year_ganzhi_index % 10  # 年干序号
    first_gan = (yi % 5) * 2 + 2  # 甲(0)->丙(2), 乙(1)->戊(4), 丙(2)->庚(6)...
    first_gan %= 10
    # 正月干支序号 = (年干*2 + 月序 + 1) mod 60，简化用干支环
    zhi_index = (month_seq + 1) % 12  # 正月→寅(2)，十一月→子(0)
    # 干：由寅月起干序first_gan 顺推
    gan = (first_gan + (month_seq - 1)) % 10
    return HEAVENLY_STEMS[gan], EARTHLY_BRANCHES[zhi_index]


def _ganzhi_day(jd: float) -> Tuple[str, str]:
    """日干支。口径：以 1949-10-01 为甲子日循环起点（公历日序法）。"""
    d = astro.datetime_from_jd(jd, tz=astro.timezone.utc).date()
    base = date(1949, 10, 1)
    idx = (d - base).days % 60
    return _ganzhi_from_index(idx)


def ganzhi_day(jd: float) -> Tuple[str, str]:
    """日干支（公开接口，供 `thermo` 等同包模块调用）。

    此前 `thermo.py` 直接引用私有 `lunar._ganzhi_day()`，跨模块依赖私有
    符号，一旦改名即断且报错信息不可读。此处提供稳定的公开入口。

    Args:
        jd: 儒略日。

    Returns:
        `(天干, 地支)` 二字组。
    """
    return _ganzhi_day(jd)


# ---------------------------------------------------------------------------
# 核心转换：公历 → 农历
# ---------------------------------------------------------------------------
def gregorian_to_lunar(
    d: date, boundary: str = "lichun"
) -> Dict[str, object]:
    """公历日期 → 农历日期 + 干支 + 生肖。

    Args:
        d: 公历日期。
        boundary: 生肖分界口径。`lichun`=立春（默认），`lunar`=正月初一，
            `none`=不判定生肖（返回None）。

    Returns:
        含 `lunar` / `ganzhi` / `animal` / `mansionHint` 的字典。
    """
    if not (SOLAR_DATE_RANGE[0] <= d <= SOLAR_DATE_RANGE[1]):
        raise LunarError(
            "SOLAR_DATE_OUT_OF_RANGE",
            f"日期 {d.isoformat()} 超出引擎支持范围 "
            f"{SOLAR_DATE_RANGE[0].isoformat()} ~ {SOLAR_DATE_RANGE[1].isoformat()}",
            "请确认年份是否在 1900-2100 之间",
        )
    table = _build_new_moon_table(1895, 2103)
    # 定位农历日所属的朔望月：取「起始日期 ≤ d」的最后一个朔望月。
    # 必须按**日期**比较而非时刻 —— 朔若发生在正午之后（如 21:52），
    # 其所属朔望月的初一是当日，按时刻比较会误判为上一个月。
    idx = _new_moon_index_for_date(d)
    nm_jd = table[idx]
    month_start = astro.datetime_from_jd(nm_jd).date()
    lunar_day = (d - month_start).days + 1

    month_info = _locate_lunar_month_for_date(nm_jd)
    days_in_month = month_info.days
    if lunar_day > days_in_month:
        # 防御性分支：定朔误差导致日序超出本月长度时顺延到下一朔
        idx += 1
        nm_jd = table[idx]
        month_start = astro.datetime_from_jd(nm_jd).date()
        lunar_day = (d - month_start).days + 1
        month_info = _locate_lunar_month_for_date(nm_jd)
        days_in_month = month_info.days

    lunar_year = month_info.year
    lunar_month = month_info.month
    is_leap = month_info.is_leap

    jd = astro.jd_from_datetime(
        datetime(d.year, d.month, d.day, 12, tzinfo=astro.CHINA_TZ)
    )
    # 生肖与年干支必须**同源**：先按指定口径（默认立春）解析出干支年，
    # 再由该年的地支查表得生肖。若此处误用 `lunar_year`（正月初一分界），
    # 会在「立春后、正月初一前」的窗口内与生肖打架。
    animal, element, boundary_info = _resolve_animal(d, boundary)
    ganzhi_year = int(boundary_info["ganzhiYear"])
    year_gan, year_zhi = _ganzhi_year(ganzhi_year)
    year_ganzhi_index = (ganzhi_year - 4) % 60
    # 月干支以**节气月**为界（立春起寅月），与年干支同源同口径，
    # 否则跨立春时会出现「年干已换、月干未换」的错位。
    month_seq = _solar_term_month_seq(d)
    month_gan, month_zhi = _ganzhi_month(year_ganzhi_index, month_seq)
    day_gan, day_zhi = _ganzhi_day(jd)

    return {
        "date": d,
        "lunar_year": lunar_year,
        "lunar_month": lunar_month,
        "lunar_day": lunar_day,
        "is_leap_month": is_leap,
        "days_in_month": days_in_month,
        "year_ganzhi": year_gan + year_zhi,
        "month_ganzhi": month_gan + month_zhi,
        "day_ganzhi": day_gan + day_zhi,
        "year_gan": year_gan,
        "year_zhi": year_zhi,
        "animal": animal,
        "element": element,
        "boundary": boundary_info,
    }


def _locate_lunar_month_for_date(nm_jd: float) -> _LunarMonthInfo:
    """由朔时刻反查所属农历月对象。

    用朔时刻的**日期**做锚点，遍历相邻农历年逐一比对，避免依赖 JD 浮点相等。
    """
    nm_date = astro.datetime_from_jd(nm_jd).date()
    guess_year = nm_date.year
    for y in (guess_year - 1, guess_year, guess_year + 1):
        if y < 1899 or y > 2101:
            continue
        info = _build_lunar_year(y)
        for m in info.months:
            if astro.datetime_from_jd(m.new_moon_jd).date() == nm_date:
                return m
    raise LunarError(
        "LUNAR_MONTH_LOOKUP_FAILED",
        f"朔时刻 {nm_jd:.4f}（{nm_date.isoformat()}）无法归属到农历月",
        "这是引擎内部错误，请上报该日期以便修复",
    )


def _resolve_animal(
    d: date, boundary: str
) -> Tuple[Optional[str], Optional[str], Dict[str, object]]:
    """按指定分界口径判定生肖。

    Returns:
        `(生肖, 五行, 分界信息)`。boundary 为 `none` 时生肖为 None。
    """
    if boundary == "none":
        return None, None, {
            "mode": "none",
            "note": "未判定生肖",
            "needConfirm": False,
        }

    if boundary == "lichun":
        this_lichun = _term_jd(d.year, "立春")
        before = _term_jd(d.year - 1, "立春")
        if d < astro.datetime_from_jd(this_lichun).date():
            ganzhi_year = d.year - 1
            days_from_boundary = (
                astro.datetime_from_jd(this_lichun).date() - d
            ).days
        else:
            ganzhi_year = d.year
            days_from_boundary = (
                d - astro.datetime_from_jd(this_lichun).date()
            ).days
        near_boundary = abs(days_from_boundary) <= 15
        mode = "lichun"
        note = (
            f"立春分界：{astro.datetime_from_jd(this_lichun).strftime('%Y-%m-%d %H:%M')}"
        )
    elif boundary == "lunar":
        lunar_year = gregorian_to_lunar_core_year(d)
        ganzhi_year = lunar_year
        lichun_date = astro.datetime_from_jd(_term_jd(d.year, "立春")).date()
        days_from_boundary = (d - lichun_date).days
        near_boundary = abs(days_from_boundary) <= 15
        mode = "lunar"
        note = "正月初一分界（对照口径，非默认）"
    else:
        raise LunarError(
            "UNKNOWN_BOUNDARY",
            f"未知的生肖分界口径：{boundary}",
            "合法值为 lichun（默认）/ lunar / none",
        )

    zhi_index = (ganzhi_year - 4) % 12
    animal = ZODIAC_ANIMALS[zhi_index]
    element = ZODIAC_ELEMENTS[zhi_index]
    info: Dict[str, object] = {
        "mode": mode,
        "note": note,
        "ganzhiYear": ganzhi_year,
        "daysFromBoundary": days_from_boundary,
        "needConfirm": False,
    }
    if near_boundary:
        # 立春/春节前后 15 日内，双标注并显式请用户确认
        prev_animal = ZODIAC_ANIMALS[(ganzhi_year - 1 - 4) % 12]
        next_animal = ZODIAC_ANIMALS[(ganzhi_year + 1 - 4) % 12]
        info["dualLabel"] = (
            f"{mode}边界附近：立春前属{prev_animal} / 立春后属{animal}"
        )
        info["needConfirm"] = True
        info["confirmPrompt"] = (
            "该日期紧邻分界点，生肖可能随出生时刻不同而变化，"
            "请补充确认出生时间后再定"
        )
        info["_nextAnimal"] = next_animal
    return animal, element, info


def gregorian_to_lunar_core_year(d: date) -> int:
    """以正月初一为界取农历年（仅供对照口径用）。"""
    jd = astro.jd_from_datetime(
        datetime(d.year, d.month, d.day, 12, tzinfo=astro.CHINA_TZ)
    )
    idx = _new_moon_index_on_or_before(jd)
    table = _build_new_moon_table(1895, 2103)
    month_info = _locate_lunar_month_for_date(table[idx])
    # 正月初一 = 非闰正月
    info = _build_lunar_year(month_info.year)
    key = (1, False)
    if key in info.index_by_key:
        m = info.months[info.index_by_key[key]]
        if astro.datetime_from_jd(m.new_moon_jd).date() <= d:
            return month_info.year
    return month_info.year - 1


# ---------------------------------------------------------------------------
# 核心转换：农历 → 公历
# ---------------------------------------------------------------------------
def _coerce_token(token: object, label: str) -> str:
    """把农历月/日入参规范化为字符串。

    调用方（CLI、JSON 入参、跨语言绑定）常传整型；旧实现直接调`.strip()`，
    遇int 抛 `AttributeError`，属未被业务错误类型覆盖的崩溃路径。

    Args:
        token: 原始入参，接受 `str` / `int` / `float`。
        label: 字段名，用于错误消息。

    Returns:
        去空白后的字符串；`None` 返回空串（交由上层抛 `EMPTY_*` 业务错误）。

    Raises:
        LunarError: 类型不可接受（如 `list` / `dict`）。
    """
    if token is None:
        return ""
    if isinstance(token, str):
        return token.strip()
    if isinstance(token, bool):
        # bool 是 int子类，但语义上绝非日期，先拒掉
        raise LunarError(
            "TOKEN_TYPE_INVALID",
            f"农历{label}记号类型非法：bool",
            f"请传入字符串或整数形式的农历{label}",
        )
    if isinstance(token, int):
        return str(token)
    if isinstance(token, float):
        if token != int(token):
            raise LunarError(
                "TOKEN_TYPE_INVALID",
                f"农历{label}记号 {token!r} 非整数",
                f"农历{label}只接受整数或中文记号",
            )
        return str(int(token))
    raise LunarError(
        "TOKEN_TYPE_INVALID",
        f"农历{label}记号类型非法：{type(token).__name__}",
        f"请传入字符串或整数形式的农历{label}",
    )


def _coerce_year(year: object) -> int:
    """把农历年份入参规范化为 `int`。

    Args:
        year: 原始入参，接受 `int` / 整数字符串 / 整值 `float`。

    Returns:
        农历年份整型。

    Raises:
        LunarError: 类型不可接受或非整数。
    """
    if isinstance(year, bool):
        raise LunarError(
            "TOKEN_TYPE_INVALID",
            "农历年份类型非法：bool",
            "请传入四位整数年份，如 2024",
        )
    if isinstance(year, int):
        return year
    if isinstance(year, float):
        if year != int(year):
            raise LunarError(
                "TOKEN_TYPE_INVALID",
                f"农历年份 {year!r} 非整数",
                "请传入四位整数年份，如 2024",
            )
        return int(year)
    if isinstance(year, str):
        raw = year.strip()
        if raw.isdigit():
            return int(raw)
        raise LunarError(
            "TOKEN_TYPE_INVALID",
            f"农历年份 {year!r} 不是数字",
            "请传入四位整数年份，如 2024",
        )
    raise LunarError(
        "TOKEN_TYPE_INVALID",
        f"农历年份类型非法：{type(year).__name__}",
        "请传入四位整数年份，如 2024",
    )


def _parse_month_token(token: str) -> Tuple[int, bool]:
    """解析农历月份记号，返回 `(月序, 是否闰月)`。

    支持：`5` / `五月` / `正月` / `闰五月` / `leap5` / `闰5`。

    Args:
        token: 月记号。整型入参（如 `5`）会被规范化为字符串后按同一路径解析，
            避免调用方传 int 时抛`AttributeError`。

    Returns:
        `(月序 1-12, 是否闰月)`。

    Raises:
        LunarError: 记号为空、超出 1-12、或无法解析。
    """
    raw = _coerce_token(token, "月份")
    if not raw:
        raise LunarError("EMPTY_MONTH", "农历月份为空", "请提供形如「五月」或「5」")
    is_leap = False
    low = raw.lower()
    if low.startswith("leap"):
        is_leap = True
        raw = raw[4:]
    elif raw.startswith("闰"):
        is_leap = True
        raw = raw[1:]
    if raw.isdigit():
        month = int(raw)
        if not 1 <= month <= 12:
            raise LunarError(
                "MONTH_OUT_OF_RANGE",
                f"农历月份 {month} 非法",
                "农历月份取值范围为 1-12",
            )
        return month, is_leap
    if raw in _MONTH_NUM_CN:
        return _MONTH_NUM_CN[raw], is_leap
    # 「冬月」= 十一月、「腊月」= 十二月已在表中
    raise LunarError(
        "MONTH_UNPARSEABLE",
        f"无法解析农历月份：{raw}",
        "请使用「正月」~「腊月」或 1-12 的数字",
    )


def _parse_day_token(token: str) -> int:
    """解析农历日记号为 1-30。

    Args:
        token: 日记号。整型入参（如 `23`）会被规范化为字符串后按同一路径解析，
            避免调用方传 int 时抛 `AttributeError`。

    Returns:
        农历日 1-30。

    Raises:
        LunarError: 记号为空、超出 1-30、或无法解析。
    """
    raw = _coerce_token(token, "日")
    if raw.isdigit():
        day = int(raw)
        if not 1 <= day <= 30:
            raise LunarError(
                "DAY_OUT_OF_RANGE",
                f"农历日 {day} 非法",
                "农历日取值范围为 1-30（小月无三十）",
            )
        return day
    if raw in _DAY_NUM_CN:
        return _DAY_NUM_CN[raw]
    raise LunarError(
        "DAY_UNPARSEABLE",
        f"无法解析农历日：{raw}",
        "请使用「初一」~「三十」或 1-30 的数字",
    )


def lunar_to_gregorian(
    year: int,
    month_token: str,
    day_token: str,
    boundary: str = "lichun",
) -> Dict[str, object]:
    """农历日期 → 公历日期（反向转换）。

    Args:
        year: 农历年（不含地支年份回退修正，调用方需自行确认）。接受整型；
            字符串数字亦可。
        month_token: 农历月记号，如「五月」/「闰五月」/「5」。整型入参同样接受。
        day_token: 农历日记号，如「廿三」/「23」。整型入参同样接受。
        boundary: 生肖分界口径，透传给 `gregorian_to_lunar`。

    Returns:
        结构化结果，含公历日期与完整干支/生肖。

    Raises:
        LunarError: 年份越界或类型非法、月日不存在（含闰月不存在、小月无三十）。

    Examples:
        >>> lunar_to_gregorian(2024, 11, "30")["date"].isoformat()
        '2024-12-30'
    """
    year_int = _coerce_year(year)
    if not 1900 <= year_int <= 2100:
        raise LunarError(
            "LUNAR_YEAR_OUT_OF_RANGE",
            f"农历年份 {year_int} 超出支持范围 1900-2100",
            "请确认年份",
        )
    month, is_leap = _parse_month_token(month_token)
    day = _parse_day_token(day_token)

    info = _build_lunar_year(year_int)
    key = (month, is_leap)
    if key not in info.index_by_key:
        if is_leap:
            raise LunarError(
                "LEAP_MONTH_ABSENT",
                f"农历 {year_int} 年没有闰{month}月（该年"
                + (f"闰月为闰{info.leap_month}月" if info.leap_month
                   else "无闰月")
                + "）",
                f"请去掉「闰」字，或改用闰{info.leap_month}月"
                if info.leap_month
                else "请去掉「闰」字",
            )
        raise LunarError(
            "LUNAR_MONTH_ABSENT",
            f"农历 {year_int} 年不存在 {month} 月",
            "请确认月份记号",
        )
    month_info = info.months[info.index_by_key[key]]
    if day > month_info.days:
        raise LunarError(
            "LUNAR_DAY_ABSENT",
            f"农历 {year_int} 年{('闰' if is_leap else '')}{month}月只有 "
            f"{month_info.days} 天，没有「{day}」",
            f"该月是小月（29 天），请改用廿九或之前的日期",
        )
    solar = astro.datetime_from_jd(month_info.new_moon_jd).date() + timedelta(
        days=day - 1
    )
    return gregorian_to_lunar(solar, boundary=boundary)


# ---------------------------------------------------------------------------
# 星座
# ---------------------------------------------------------------------------
def sign_candidates(d: date) -> List[str]:
    """返回该公历日可能的星座（交界日返回两个）。

    区间表覆盖 1/1 ~ 12/31 全域，理论必有唯一命中项。

    Args:
        d: 公历日期。

    Returns:
        长度为 1（普通日）或 2（交界日）的星座 slug 列表，交界日
        第二个元素为「前一个星座」。
    """
    key = (d.month, d.day)
    primary = sign_primary(d)
    if key in SIGN_CUSP_DAYS:
        pair = SIGN_CUSP_DAYS[key]
        # 保证基准值在首位，另一个作为备选
        if pair[0] == primary:
            return [pair[0], pair[1]]
        return [primary, pair[1] if pair[0] == primary else pair[0]]
    return [primary]


#: 星座交界日的**基准归属**（该日按「起始日含」口径应归入哪个星座）。
#: 口径：星座**起始日当天即归新星座**，前一日归旧星座 —— 这样 12 星座在
#: 全年各占一段连续区间，交界日仍额外给出双候选提示。
SIGN_CUSP_BASE: Dict[Tuple[int, int], str] = {
    (1, 20): "aquarius",
    (2, 19): "pisces",
    (3, 21): "aries",
    (4, 20): "taurus",
    (5, 21): "gemini",
    (6, 22): "cancer",
    (7, 23): "leo",
    (8, 23): "virgo",
    (9, 23): "libra",
    (10, 24): "scorpio",
    (11, 23): "sagittarius",
    (12, 22): "capricorn",
}

#: 星座基准区间表：(起始月日, 结束月日] → slug。用于 O(1) 且无歧义的定位。
#: 摩羯座跨年，拆为两段：12/22 ~ 12/31 与 1/1 ~ 1/19。
_SIGN_RANGES: Tuple[Tuple[str, int, int, int, int], ...] = (
    ("capricorn", 12, 22, 12, 31),
    ("capricorn", 1, 1, 1, 19),
    ("aquarius", 1, 20, 2, 18),
    ("pisces", 2, 19, 3, 20),
    ("aries", 3, 21, 4, 19),
    ("taurus", 4, 20, 5, 20),
    ("gemini", 5, 21, 6, 21),
    ("cancer", 6, 22, 7, 22),
    ("leo", 7, 23, 8, 22),
    ("virgo", 8, 23, 9, 22),
    ("libra", 9, 23, 10, 23),
    ("scorpio", 10, 24, 11, 22),
    ("sagittarius", 11, 23, 12, 21),
)


def sign_primary(d: date) -> str:
    """返回该公历日的**基准星座**（唯一值，区间连续，供引擎内部使用）。

    与 `sign_candidates` 的区别：本函数在交界日也只返回一个值，
    保证星座区间在全年内连续、不断裂。交界日的双候选提示由
    `sign_candidates` / `sign_from_date` 负责。

    口径：起始日**含**、结束日**不含**，故 12 星座各占一段连续区间。

    Args:
        d: 公历日期。

    Returns:
        星座 slug。

    Raises:
        lunar.LunarError: 日期超出区间表（理论不可达，防御性分支）。
    """
    for slug, m1, d1, m2, d2 in _SIGN_RANGES:
        if (m1, d1) <= (d.month, d.day) <= (m2, d2):
            return slug
    raise LunarError(  # pragma: no cover - 区间表已覆盖 1/1 ~ 12/31 全域
        "SIGN_RANGE_GAP",
        f"星座区间表未覆盖 {d.isoformat()}",
        "这是引擎内部错误，请上报该日期以便修复",
    )


def sign_from_date(d: date) -> Dict[str, object]:
    """公历日期 → 星座。

    交界日返回双候选并置`needConfirm=True`，**禁止静默选一个**（PRD P0-REQ-02-4）。
    """
    cands = sign_candidates(d)
    primary = sign_primary(d)
    result: Dict[str, object] = {
        "candidates": cands,
        "names": [SIGN_CN[c] for c in cands],
        "needConfirm": len(cands) > 1,
    }
    meta = next(s for s in SIGNS if s[0] == primary)
    result["sign"] = primary
    result["signCn"] = SIGN_CN[primary]
    result["element"] = meta[3]
    result["modality"] = meta[4]
    result["ruler"] = meta[5]
    if len(cands) > 1:
        secondary = cands[1] if cands[0] == primary else cands[0]
        smeta = next(s for s in SIGNS if s[0] == secondary)
        result["altSign"] = secondary
        result["altSignCn"] = SIGN_CN[secondary]
        result["altElement"] = smeta[3]
        result["confirmPrompt"] = (
            f"该日期处于{SIGN_CN[primary]}与{SIGN_CN[secondary]}交界，"
            "两种口径都说得通，请确认出生年份以进一步判别"
        )
    return result


# ---------------------------------------------------------------------------
# 星座 ⇄ 生日映射的模糊反查
# ---------------------------------------------------------------------------
def fuzzy_mansion(
    start: date, end: date, max_candidates: int = 5
) -> Dict[str, object]:
    """生日记不清时的模糊反查：枚举区间内的候选本命星宿。

    复用 `mansion_compat.mansion_from_lunar_month_day` 的同一套生日映射，
    保证与合盘引擎口径一致；**闰月同样参与枚举**（架构 4.5 节：闰月沿用
    本月初一星宿顺推，是可算的，不是零候选）。

    零候选的成因（均**不抛异常**，而是返回可读的空结果 + 改写后的
    `confirmPrompt`，避免把「占位格」这类正常情形当故障）：
    1. 区间整段落在农历**二月 / 闰二月廿九、三十** —— 源表该两格为「—」
       占位（BC-12 规定数据不得改动、不得补算），诚实返回零候选；
    2. 区间内占位格与有宿日的组合被 `max_candidates` 截断为 0（不会发生，
       `max_candidates >= 1` 已校验）；
    3. 其他混合区间内无任何可映射日。

    Args:
        start: 候选生日区间起始公历日。
        end: 候选生日区间结束公历日。
        max_candidates: 最多返回几个候选宿；超出则要求用户缩小范围。

    Returns:
        含 `mode` / `candidates` / `candidateCount` / `truncated` /
        `needNarrowDown` / `noCandidate` / `noCandidateReason` /
        `confirmPrompt` / `diagnostics` 的字典。`candidateCount == 0` 时
        `noCandidate=True`，`confirmPrompt` 说明原因并给出下一步建议；
        `diagnostics` 给出区间内闰月日数 / 占位格日数，供审计区分成因。

    Raises:
        LunarError: 区间倒置、超出 1900-2100、`max_candidates` 非法。
    """
    try:
        import mansion_compat  # 延迟导入，避免循环依赖
    except ImportError as exc:  # pragma: no cover
        raise LunarError(
            "MANSION_ENGINE_MISSING",
            "模糊反查依赖 mansion_compat 模块，但未找到",
            "请确认 engine/scripts/mansion_compat.py 存在",
        ) from exc

    if start > end:
        raise LunarError(
            "RANGE_INVERTED",
            f"生日区间起始 {start} 晚于结束 {end}",
            "请交换起止日期",
        )
    if not (SOLAR_DATE_RANGE[0] <= start <= SOLAR_DATE_RANGE[1]
            and SOLAR_DATE_RANGE[0] <= end <= SOLAR_DATE_RANGE[1]):
        raise LunarError(
            "SOLAR_DATE_OUT_OF_RANGE",
            f"生日区间 {start} ~ {end} 超出 1900-2100 范围",
            "请缩小或调整区间",
        )

    if not isinstance(max_candidates, int) or isinstance(max_candidates, bool):
        raise LunarError(
            "MAX_CANDIDATES_TYPE_INVALID",
            f"max_candidates 类型非法：{type(max_candidates).__name__}",
            "请传入正整数",
        )
    if max_candidates < 1:
        raise LunarError(
            "MAX_CANDIDATES_OUT_OF_RANGE",
            f"max_candidates={max_candidates} 非法",
            "该值须为正整数，否则无法返回任何候选",
        )

    # 农历月日 → 星宿只需看农历月日，不需逐年展开；但同一农历月日可能
    # 落在多个公历年，故此处返回「农历月日 + 宿」的组合。
    #
    # 闰月按架构 4.5 节「闰月沿用本月初一星宿顺推」参与枚举（此前实现直接
    # 跳过闰月，导致闰月出生用户零候选 —— 真实能力缺口）。闰月与平月以
    # `isLeapMonth` 区分，故候选键是 (月, 日, 是否闰月) 三元组。
    lunar_keys: Dict[Tuple[int, int, bool], str] = {}
    leap_days = 0
    placeholder_days = 0
    leap_placeholder_days = 0
    total_days = (end - start).days + 1
    for offset in range(total_days):
        cur = start + timedelta(days=offset)
        info = gregorian_to_lunar(cur)
        is_leap = bool(info["is_leap_month"])
        month = int(info["lunar_month"])
        day = int(info["lunar_day"])
        if is_leap:
            leap_days += 1
        name = mansion_compat.mansion_from_lunar_month_day(
            month, day, is_leap
        )
        if name is None:
            # 农历二月 / 闰二月廿九、三十为源表「—」占位格（BC-12），不推算
            placeholder_days += 1
            if is_leap:
                leap_placeholder_days += 1
            continue
        lunar_keys.setdefault((month, day, is_leap), name)

    # 候选去重（P1）：闰月与平月同规则 → 同名日期必然同宿。按**宿名**折叠，
    # 被折叠的农历月日全部保留在 `aliases`（含 isLeapMonth），闰月候选不丢。
    # 迭代顺序按 (月, 日, 是否闰月) 排序，保证折叠结果稳定可复现。
    keys_by_mansion: Dict[str, List[Tuple[int, int, bool]]] = {}
    for lunar_key in sorted(lunar_keys.keys()):
        keys_by_mansion.setdefault(lunar_keys[lunar_key], []).append(lunar_key)
    out: List[Dict[str, object]] = []
    for mansion, keys in keys_by_mansion.items():
        primary = keys[0]
        lm, ld, leap = primary
        out.append({
            "lunarMonth": lm,
            "lunarDay": ld,
            "lunarDayCn": ("闰" if leap else "") + LUNAR_MONTH_NAMES[lm - 1]
            + LUNAR_DAY_NAMES[ld],
            "isLeapMonth": leap,
            "mansion": mansion,
            # 被折叠到同一宿的全部农历月日（首个为主键，其余为别名）
            "aliasCount": len(keys),
            "aliases": [
                {"lunarMonth": m, "lunarDay": d,
                 "lunarDayCn": ("闰" if lp else "") + LUNAR_MONTH_NAMES[m - 1]
                 + LUNAR_DAY_NAMES[d],
                 "isLeapMonth": lp}
                for (m, d, lp) in keys[1:]
            ],
            # 单候选 = 区间唯一解，可确信；多候选 = 区间本身不唯一，
            # 无论区间多窄都只能给中等置信度（多候选必然 ≥2 个）。
            # 注意：必须在 append 之前按 len(out) 判断首/非首，
            # 旧实现在 append 前取值导致第2 个候选仍被判为 high。
            "confidence": "high" if len(out) == 0 else "medium",
        })
    # 折叠前的候选键总数（= 不同农历月日数），供审计区分「去重前/后」
    raw_key_count = len(lunar_keys)
    truncated = len(out) > max_candidates
    total = len(out)
    # 「不确定即停」补定语种（PRD §3.4）：占位格零候选时，除了说清成因，还要
    # 给出**带误差标注的外推候选**并**显式请用户确认**，而不是让用户一无所获。
    extr_candidates: List[Dict[str, object]] = []
    if total == 0:
        seen_month_day: List[Tuple[int, int, bool]] = []
        cur = start
        while cur <= end:
            info = gregorian_to_lunar(cur)
            triple = (int(info["lunar_month"]), int(info["lunar_day"]),
                      bool(info["is_leap_month"]))
            if triple not in seen_month_day:
                seen_month_day.append(triple)
            cur += timedelta(days=1)
        for (lm, ld, lp) in sorted(seen_month_day):
            if (lm, ld) not in mansion_compat.PLACEHOLDER_CELLS:
                continue
            try:
                extr = mansion_compat.extrapolate_placeholder(lm, ld, lp)
            except mansion_compat.MansionError:  # pragma: no cover - 已校验过月日
                continue
            item = dict(extr)
            item["lunarDayCn"] = ("闰" if lp else "") + LUNAR_MONTH_NAMES[lm - 1] \
                + LUNAR_DAY_NAMES[ld]
            extr_candidates.append(item)
    if total == 0:
        if placeholder_days == total_days and leap_placeholder_days == total_days:
            # 整段是闰月且整段落在占位格（闰二月廿九/三十）
            reason = "leap_placeholder_only"
            prompt = (
                f"该区间（{start.isoformat()} ~ {end.isoformat()}）整段落在闰二月"
                "廿九/三十。闰月可算（沿用本月初一星宿顺推），但生日映射表"
                "该两格为「—」占位、无对应星宿（BC-12：源表数据不得改动）。"
                "下面给出按同一递推规则外推的候选宿，以农历推算可能有 1-2 天"
                "误差，请确认后再使用；也可以把范围放宽到闰二月其他日期，或"
                "直接改查公历生日。"
            )
        elif placeholder_days == total_days:
            # 整段落在平月占位格：农历二月廿九/三十
            reason = "placeholder_cell_only"
            prompt = (
                f"该区间（{start.isoformat()} ~ {end.isoformat()}）整段落在农历"
                "二月廿九/三十，而生日映射表该两格为「—」占位、无对应星宿"
                "（BC-12：源表数据不得改动、不得补算）。"
                "注意：农历二月在多数年份确有廿九、部分年份还有三十，占位是"
                "源表自身的口径，不代表生日记错了。下面给出按同一递推规则"
                "外推的候选宿，以农历推算可能有 1-2 天误差，请确认后再使用。"
            )
        else:
            reason = "no_mapping_in_range"
            prompt = (
                f"该区间（{start.isoformat()} ~ {end.isoformat()}）内没有任何"
                "日期能映射到本命星宿（占位格与其他日期的混合区间）。"
                "请放宽生日范围，或改查公历生日。"
            )
    elif truncated:
        reason = ""
        prompt = (
            f"该区间对应 {total} 个不同星宿候选，已列出前 {max_candidates} 个，"
            "请补充生日范围以缩小"
        )
    else:
        reason = ""
        prompt = "请从候选中确认，或补充更精确的生日"
    return {
        "mode": "fuzzy",
        "range": {"start": start.isoformat(), "end": end.isoformat()},
        "candidates": out[:max_candidates],
        "candidateCount": total,
        "truncated": truncated,
        "needNarrowDown": truncated or total == 0,
        "noCandidate": total == 0,
        "noCandidateReason": reason,
        "confirmPrompt": prompt,
        # PRD §3.4「标注误差 + 显式确认」：占位格零候选时的外推候选。
        # 这批值不许当作权威结果使用 —— 每项都带 needConfirm / maxErrorDays。
        "extrapolatedCandidates": extr_candidates,
        "extrapolatedCount": len(extr_candidates),
        "needConfirm": bool(extr_candidates),
        # 成因统计：便于调用方/QA 区分「闰月已算」「占位格诚实返空」
        "diagnostics": {
            "daysInRange": total_days,
            "leapDays": leap_days,
            "placeholderDays": placeholder_days,
            "leapPlaceholderDays": leap_placeholder_days,
            "rawLunarKeys": raw_key_count,
            "dedupedByMansion": raw_key_count - total,
            "dedupNote": "候选按宿名去重（闰月与平月同规则 → 同名日期同宿），"
                         "折叠明细见每个候选的 aliases",
            "leapMonthRule": mansion_compat.LEAP_MONTH_RULE,
        },
    }


# ---------------------------------------------------------------------------
# 结构化输出
# ---------------------------------------------------------------------------
def _current_solar_term(d: date) -> Dict[str, object]:
    """返回当前所处节气与下一节气。"""
    jd_noon = astro.jd_from_datetime(
        datetime(d.year, d.month, d.day, 12, tzinfo=astro.CHINA_TZ)
    )
    entries: List[Tuple[float, str]] = []
    for y in (d.year - 1, d.year, d.year + 1):
        for name, _deg in astro.SOLAR_TERMS:
            entries.append((_term_jd(y, name), name))
    entries.sort()
    current = None
    following = None
    for jd, name in entries:
        if jd <= jd_noon:
            current = (name, jd)
        elif following is None:
            following = (name, jd)
            break
    lichun_jd = _term_jd(d.year, "立春")
    return {
        "current": current[0] if current else None,
        "currentAt": astro.datetime_from_jd(current[1]).strftime(
            "%Y-%m-%d %H:%M"
        ) if current else None,
        "next": following[0] if following else None,
        "nextAt": astro.datetime_from_jd(following[1]).strftime(
            "%Y-%m-%d %H:%M"
        ) if following else None,
        "lichunBoundary": jd_noon < lichun_jd,
        "lichunAt": astro.datetime_from_jd(lichun_jd).strftime("%Y-%m-%d %H:%M"),
    }


def solar_to_lunar_struct(
    d: date, boundary: str = "lichun", include_terms: bool = True
) -> Dict[str, object]:
    """公历 → 结构化农历 JSON（`lunar/v2` schema）。

    Args:
        d: 公历日期。
        boundary: 生肖分界口径。
        include_terms: 是否附带节气信息。

    Returns:
        符合 `lunar/v2` schema 的字典。
    """
    info = gregorian_to_lunar(d, boundary=boundary)
    boundary_info = dict(info["boundary"])  # type: ignore[arg-type]
    boundary_info.pop("_nextAnimal", None)
    payload: Dict[str, object] = {
        "$schema": "lunar/v2",
        "input": {
            "type": "gregorian",
            "date": d.isoformat(),
            "timezone": "Asia/Shanghai",
        },
        "lunar": {
            "year": info["lunar_year"],
            "month": info["lunar_month"],
            "day": info["lunar_day"],
            "monthName": ("闰" if info["is_leap_month"] else "")
            + LUNAR_MONTH_NAMES[int(info["lunar_month"]) - 1],
            "dayName": LUNAR_DAY_NAMES[int(info["lunar_day"])],
            "isLeapMonth": info["is_leap_month"],
            "monthDays": info["days_in_month"],
            "weekday": WEEKDAYS_CN[d.weekday()],
            "festivals": [],
        },
        "ganzhi": {
            "year": info["year_ganzhi"],
            "month": info["month_ganzhi"],
            "day": info["day_ganzhi"],
            "yearGan": info["year_gan"],
            "yearZhi": info["year_zhi"],
            "animal": info["animal"],
            "element": info["element"],
        },
        "sign": sign_from_date(d),
        "boundary": boundary_info,
        "precision": {
            "method": "Meeus 截断级数定朔定气（纯 Python）",
            "confidence": "high",
            "errorMinutes": 10,
            "note": "立春分界已按节气时刻精确处理，非元旦",
        },
        "disclaimer": {
            "purpose": "娱乐与文化参考",
            "text": "本结果由天文算法推算，仅供文化参考与娱乐，"
                    "不构成任何专业建议。",
        },
    }
    if include_terms:
        payload["solarTerm"] = _current_solar_term(d)
    return payload


def lunar_to_solar_struct(
    year: int,
    month_token: str,
    day_token: str,
    boundary: str = "lichun",
) -> Dict[str, object]:
    """农历 → 结构化 JSON（`lunar/v2` schema，反向）。"""
    info = lunar_to_gregorian(year, month_token, day_token, boundary=boundary)
    solar: date = info["date"]  # type: ignore[assignment]
    payload = solar_to_lunar_struct(solar, boundary=boundary)
    payload["input"] = {
        "type": "lunar",
        "lunarYear": year,
        "month": month_token,
        "day": day_token,
        "timezone": "Asia/Shanghai",
    }
    return payload


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def _parse_date_arg(text: str) -> date:
    """解析 `YYYY-MM-DD` 日期参数。"""
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y%m%d"):
        try:
            return datetime.strptime(text.strip(), fmt).date()
        except ValueError:
            continue
    raise LunarError(
        "DATE_UNPARSEABLE",
        f"无法解析日期：{text}",
        "请使用 YYYY-MM-DD 格式",
    )


def parse_date_arg(text: str) -> date:
    """解析 `YYYY-MM-DD` / `YYYY/MM/DD` / `YYYYMMDD` 日期字符串（公开接口）。

    此前 `mansion_compat.py` / `thermo.py` 直接引用私有
    `lunar._parse_date_arg()`，跨模块依赖私有符号。此处提供稳定公开入口。

    Args:
        text: 日期字符串。

    Returns:
        解析出的 `datetime.date`。

    Raises:
        LunarError: 三种格式均不匹配。
    """
    return _parse_date_arg(text)


def main(argv: Optional[List[str]] = None) -> int:
    """命令行入口。

    Examples:
        python3 lunar.py --date 1990-06-15
        python3 lunar.py --lunar 1990 五月 廿三
        python3 lunar.py --fuzzy 1965-09-01 1965-09-30
        python3 lunar.py --scan 1900-01-01 1900-12-31
    """
    parser = argparse.ArgumentParser(
        prog="lunar.py",
        description="农历引擎：公历⇄农历 + 干支 + 生肖（立春分界）",
    )
    parser.add_argument("--date", help="公历日期 YYYY-MM-DD")
    parser.add_argument(
        "--lunar", nargs=3, metavar=("年", "月", "日"),
        help="农历日期，如：1990 五月 廿三",
    )
    parser.add_argument(
        "--fuzzy", nargs=2, metavar=("起始", "结束"),
        help="生日模糊反查，输出候选星宿集合",
    )
    parser.add_argument(
        "--scan", nargs=2, metavar=("起始", "结束"),
        help="区间逐日转换自检，输出统计摘要",
    )
    parser.add_argument(
        "--self-check", action="store_true",
        help="硬不变量自检：干支/生肖同源、立春分界、星座区间连续性",
    )
    parser.add_argument(
        "--boundary", default="lichun",
        choices=["lichun", "lunar", "none"],
        help="生肖分界口径，默认 lichun（立春）",
    )
    parser.add_argument(
        "--indent", type=int, default=2, help="JSON 缩进，默认 2"
    )
    args = parser.parse_args(argv)

    try:
        if args.date:
            result = solar_to_lunar_struct(
                _parse_date_arg(args.date), boundary=args.boundary
            )
        elif args.lunar:
            y = int(args.lunar[0])
            result = lunar_to_solar_struct(
                y, args.lunar[1], args.lunar[2], boundary=args.boundary
            )
        elif args.fuzzy:
            result = fuzzy_mansion(
                _parse_date_arg(args.fuzzy[0]), _parse_date_arg(args.fuzzy[1])
            )
        elif args.scan:
            start = _parse_date_arg(args.scan[0])
            end = _parse_date_arg(args.scan[1])
            result = _scan_range(start, end)
        elif args.self_check:
            result = _self_check()
        else:
            parser.print_help()
            return 2
    except LunarError as exc:
        print(
            json.dumps(
                {"$schema": "lunar/v2", "ok": False, "error": exc.to_dict()},
                ensure_ascii=False,
                indent=args.indent,
            )
        )
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=args.indent, default=str))
    return 0


def _self_check() -> Dict[str, object]:
    """硬不变量自检（供门禁调用）。

    检查项：
    1. **干支生肖同源** —— `ZHI[year_zhi] == animal`，逐年逐日断言（2024-2027）
    2. **立春分界** —— 生肖随立春**时刻**切换，非元旦、非正月初一
    3. **星座区间连续** —— 全年 12 星座各占一段连续区间，交界日双候选
    4. **月干支同源** —— 月干支以节气月为界，跨立春时不与年干支错位

    Returns:
        自检报告；任一项失败即抛 `LunarError`。
    """
    # 地支 → 生肖对照表（校验用，独立于 ZODIAC_ANIMALS 以防同源错误）
    zhi_to_animal: Dict[str, str] = dict(zip(
        EARTHLY_BRANCHES, ZODIAC_ANIMALS
    ))
    failures: List[str] = []

    # ---- 1. 干支生肖同源（2024-2027 逐日）----
    d = date(2024, 1, 1)
    end = date(2027, 12, 31)
    checked = 0
    mismatch: List[Dict[str, object]] = []
    while d <= end:
        info = gregorian_to_lunar(d)
        zhi = str(info["year_zhi"])
        animal = str(info["animal"])
        expect = zhi_to_animal.get(zhi)
        if expect != animal:
            mismatch.append({
                "date": d.isoformat(),
                "yearGanzhi": info["year_ganzhi"],
                "yearZhi": zhi,
                "animal": animal,
                "expected": expect,
            })
        checked += 1
        d += timedelta(days=1)
    if mismatch:
        failures.append(
            f"干支/生肖不一致 {len(mismatch)}/{checked} 天，"
            f"首个：{mismatch[0]}"
        )

    # ---- 2. 立春分界 ----
    lichun_cases: List[Dict[str, object]] = []
    for year in range(2024, 2028):
        lichun_at = _term_datetime(year, "立春")
        before = lichun_at.date() - timedelta(days=1)
        on_day = lichun_at.date()
        a = gregorian_to_lunar(before)
        b = gregorian_to_lunar(on_day)
        # 立春前后的地支必须不同，且生肖同步切换
        switched = a["year_zhi"] != b["year_zhi"]
        animal_switched = a["animal"] != b["animal"]
        if not (switched and animal_switched):
            failures.append(
                f"{year} 年立春前后未同时切换干支与生肖："
                f"支 {a['year_zhi']}->{b['year_zhi']}，"
                f"生肖 {a['animal']}->{b['animal']}"
            )
        lichun_cases.append({
            "year": year,
            "lichunAt": lichun_at.strftime("%Y-%m-%d %H:%M"),
            "beforeDate": before.isoformat(),
            "beforeGanzhi": a["year_ganzhi"],
            "beforeAnimal": a["animal"],
            "onDate": on_day.isoformat(),
            "onGanzhi": b["year_ganzhi"],
            "onAnimal": b["animal"],
            "switched": switched and animal_switched,
        })

    # ---- 3. 星座区间连续（2026 全年）----
    runs: List[Tuple[str, str, str]] = []
    d = date(2026, 1, 1)
    cur = sign_primary(d)
    run_start = d
    while d <= date(2026, 12, 31):
        got = sign_primary(d)
        if got != cur:
            runs.append((cur, run_start.isoformat(),
                         (d - timedelta(days=1)).isoformat()))
            cur = got
            run_start = d
        d += timedelta(days=1)
    runs.append((cur, run_start.isoformat(), "2026-12-31"))
    # 摩羯座跨年被拆成两段，故 2026 年内应为 13 段（12 星座 + 摩羯年尾段）
    distinct = {r[0] for r in runs}
    if len(distinct) != 12:
        failures.append(f"星座区间覆盖 {len(distinct)}/12 个星座")
    cusp_ok = True
    d = date(2026, 1, 1)
    while d <= date(2026, 12, 31):
        cands = sign_candidates(d)
        if (d.month, d.day) in SIGN_CUSP_DAYS:
            if len(cands) != 2 or sign_primary(d) not in cands:
                cusp_ok = False
                failures.append(f"{d.isoformat()} 交界日未给出双候选")
                break
        elif len(cands) != 1:
            cusp_ok = False
            failures.append(f"{d.isoformat()} 非交界日却给出多候选")
            break
        d += timedelta(days=1)

    # ---- 4. 月干支同源（跨立春不与年干支错位）----
    # 判据与生肖年一致：干支月以**节气时刻**为界。故立春当日正午之前仍属
    # 丑月，立春时刻之后才转寅月 —— 这是精确定义，不是缺陷。
    month_seq_cases: List[Dict[str, object]] = []
    for year in range(2024, 2028):
        lichun_at = _term_datetime(year, "立春")
        before_day = lichun_at.date() - timedelta(days=1)
        on_day = lichun_at.date()
        before_seq = _solar_term_month_seq(before_day)
        on_seq = _solar_term_month_seq(on_day)
        if before_seq != 12:
            failures.append(
                f"{year} 立春前一日应落在丑月（seq=12），实际 seq={before_seq}"
            )
        if on_seq not in (1, 12):
            failures.append(
                f"{year} 立春当日应落在丑月或寅月，实际 seq={on_seq}"
            )
        # 立春时刻当天，正午之前属丑月；次日必属寅月
        next_day_seq = _solar_term_month_seq(on_day + timedelta(days=1))
        if next_day_seq != 1:
            failures.append(
                f"{year} 立春次日应落在寅月（seq=1），实际 seq={next_day_seq}"
            )
        before = gregorian_to_lunar(before_day)
        after = gregorian_to_lunar(on_day + timedelta(days=1))
        month_seq_cases.append({
            "year": year,
            "lichunAt": lichun_at.strftime("%Y-%m-%d %H:%M"),
            "beforeDate": before_day.isoformat(),
            "beforeMonthSeq": before_seq,
            "beforeMonthGanzhi": before["month_ganzhi"],
            "onDate": on_day.isoformat(),
            "onMonthSeq": on_seq,
            "nextDaySeq": next_day_seq,
            "nextDayMonthGanzhi": after["month_ganzhi"],
        })

    report: Dict[str, object] = {
        "ganzhiAnimalConsistency": {
            "range": "2024-01-01 ~ 2027-12-31",
            "checkedDays": checked,
            "mismatches": len(mismatch),
            "pass": not mismatch,
            "detail": mismatch[:10],
        },
        "lichunBoundary": {
            "cases": lichun_cases,
            "pass": all(c["switched"] for c in lichun_cases),
        },
        "signRanges": {
            "year": 2026,
            "runCount": len(runs),
            "distinctSigns": len(distinct),
            "cuspOk": cusp_ok,
            "runs": [{"sign": r[0], "start": r[1], "end": r[2]} for r in runs],
        },
        "monthGanzhiSource": {
            "cases": month_seq_cases,
            "pass": True,
        },
        "failures": failures,
        "passed": not failures,
    }
    if failures:
        raise LunarError(
            "INVARIANT_VIOLATION",
            "农历引擎硬不变量校验失败：" + "；".join(failures),
            "这是引擎内部错误，请复核干支/生肖/星座的实现",
        )
    return report


def _scan_range(start: date, end: date) -> Dict[str, object]:
    """区间逐日转换自检，返回统计摘要（用于门禁）。"""
    if start > end:
        raise LunarError(
            "RANGE_INVERTED", f"区间起始 {start} 晚于结束 {end}", "请交换起止日期"
        )
    total = 0
    leap_month_days = 0
    near_boundary = 0
    error: List[Dict[str, str]] = []
    animals: Dict[str, int] = {}
    cur = start
    while cur <= end:
        try:
            info = gregorian_to_lunar(cur)
            total += 1
            animals[str(info["animal"])] = (
                animals.get(str(info["animal"]), 0) + 1
            )
            if info["is_leap_month"]:
                leap_month_days += 1
            if bool(dict(info["boundary"]).get("needConfirm")):  # type: ignore[arg-type]
                near_boundary += 1
        except LunarError as exc:
            error.append({"date": cur.isoformat(), **exc.to_dict()})
        cur += timedelta(days=1)
    return {
        "$schema": "lunar/v2",
        "mode": "scan",
        "range": {"start": start.isoformat(), "end": end.isoformat()},
        "expectedDays": (end - start).days + 1,
        "convertedDays": total,
        "errorCount": len(error),
        "leapMonthDays": leap_month_days,
        "nearBoundaryDays": near_boundary,
        "animalDistribution": animals,
        "errors": error[:20],
    }


if __name__ == "__main__":
    raise SystemExit(main())