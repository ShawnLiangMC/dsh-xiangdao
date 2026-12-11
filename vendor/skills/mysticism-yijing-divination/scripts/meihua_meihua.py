#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""梅花易数排盘引擎（v2.0.0）。

职责：把所有可确定性计算一次做完，取象与判断留给模型。

数据底座定位策略（本地副本优先，兄弟目录回退）：
  卦序与卦名依赖 64 卦数据底座 hexagrams-full.json。本技能自带一份随包发布的
  副本 references/hexagrams-full.json，与 gua 子技能底座同源且逐字节一致；
  运行时先读本技能副本，副本缺失时回退兄弟目录 ../gua/references/。
  两个候选都不存在时抛出 DataBaseError 并给出中文处置提示，不静默退化为
  上下卦拼接。这样本技能单独打包安装（无兄弟目录）也能正常排出卦名与卦序。

覆盖范围：
  起卦八法中可自动化的四法（时间、报数、文字、直接给卦）
  农历与干支（农历压缩表 1900 至 2100 年，含闰月；
  起点 1900-01-31 为农历庚子年正月初一，末年 2100 共 354 天无闰月，
  故表终点落在公历 2101-01-28）
  主卦、互卦、变卦、错卦、综卦五卦结构
  体用定位与五行、主卦与变卦的体用生克
  月令旺衰（旺相休囚死）、旬空落空核对
  应期参考数（动爻数、体卦先天数、用卦先天数）

体用铁律（第一法则，定错则全盘皆错）：
  本卦中有动爻的那个卦为用，没有动爻的那个卦为体；
  变卦中体卦保持不变，用卦随动爻改变。

约定：
  先天八卦数：乾 1 兑 2 离 3 震 4 巽 5 坎 6 艮 7 坤 8；余数 0 取 8。
  六爻数组 lines[0..5] 自下而上，lines[0] 为初爻；1 为阳爻，0 为阴爻。
  动爻爻位 1-6，1 为初爻，6 为上爻；动爻落在下卦（1-3 爻）则下卦为用。

纯 Python 标准库，零第三方依赖，python3 运行。
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

SCRIPT_DIR = Path(__file__).resolve().parent
PACKAGE_DIR = SCRIPT_DIR.parent

# 数据底座候选路径（相对本文件解析，不含绝对路径）：
#  1. 包级单副本 references/hexagrams-full.json，v3 形态下全包唯一事实真源；
#  2. v2 形态的本模块随包副本路径，保留作兜底（v3 中不存在，恒不命中）。
# 单副本不变量由 scripts/selftest_all.py 第五段守护：全包命中数 != 1 即判失败。
DATA_CANDIDATES = (
    PACKAGE_DIR / "references" / "hexagrams-full.json",
    PACKAGE_DIR / "references" / "hexagrams-full.json.bak",
)

# 实际生效的数据底座路径，由 _bootstrap_data_base() 按候选顺序确定。
DATA_PATH: Path = DATA_CANDIDATES[0]


class DataBaseError(RuntimeError):
    """数据底座缺失或不可读。

    卦序与卦名完全依赖数据底座，底座缺失时排盘结果不可信，因此直接报错，
    不退化为上下卦拼接。
    """


def _relative_label(path: Path) -> str:
    """把候选路径显示为相对本技能目录的形式，便于报错时定位。

    Args:
        path: 候选数据底座路径。

    Returns:
        相对本技能目录的路径文本，含 `references/hexagrams-full.json`
        或 `references/hexagrams-full.json` 形式，不含绝对路径。
    """
    try:
        return os.path.relpath(str(path), str(SKILL_DIR))
    except ValueError:
        # Windows 跨盘符时 relpath 不可用，退回文件名，至少不泄漏绝对路径。
        return path.name


def resolve_data_path() -> Path:
    """按候选顺序定位数据底座，返回首个存在的路径。

    Returns:
        数据底座路径。

    Raises:
        DataBaseError: 两个候选路径都不存在。
    """
    for candidate in DATA_CANDIDATES:
        if candidate.is_file():
            return candidate
    listed = "、".join(_relative_label(path) for path in DATA_CANDIDATES)
    raise DataBaseError(
        "数据底座缺失：已按候选顺序查找 {}，均不存在。卦序与卦名依赖该文件，"
        "请从发布包恢复本技能的 references/hexagrams-full.json"
        "（与 gua 子技能底座同源、逐字节一致），不要手改，走构建管道重建。".format(listed))


def _bootstrap_data_base() -> None:
    """定位并加载数据底座，结果写入模块级 DATA_PATH 与卦象索引表。

    作为库导入时，底座缺失直接抛出 DataBaseError，让调用方立刻看到中文报错；
    作为命令行执行时，改为打印中文报错并以退出码 1 结束，避免抛栈。

    Raises:
        DataBaseError: 底座定位失败，或文件不可读、不是合法 JSON。
    """
    global DATA_PATH
    try:
        DATA_PATH = resolve_data_path()
        _load_hexagram_base()
    except DataBaseError as error:
        if __name__ == "__main__":
            print("数据错误: {}".format(error), file=sys.stderr)
            sys.exit(1)
        raise

ENGINE_NAME = "meihua"
ENGINE_VERSION = "2.0.0"
SCHEMA_VERSION = "1.0"
DISCLAIMER = (
    "卦象为传统文化参考与自我反思之用，不构成医疗、法律、投资、婚姻等专业建议；"
    "重大决策请结合现实理性判断。"
)

# ---------------------------------------------------------------------------
# 一、八卦与五行基础数据
# ---------------------------------------------------------------------------

# 先天八卦数 -> 卦名
GUA_NAME: Dict[int, str] = {
    1: "乾", 2: "兑", 3: "离", 4: "震", 5: "巽", 6: "坎", 7: "艮", 8: "坤",
}

# 先天八卦数 -> 卦符
GUA_SYMBOL: Dict[int, str] = {
    1: "☰", 2: "☱", 3: "☲", 4: "☳", 5: "☴", 6: "☵", 7: "☶", 8: "☷",
}

# 先天八卦数 -> 五行
GUA_WUXING: Dict[int, str] = {
    1: "金", 2: "金", 3: "火", 4: "木", 5: "木", 6: "水", 7: "土", 8: "土",
}

# 先天八卦数 -> 后天方位
GUA_DIRECTION: Dict[int, str] = {
    1: "西北", 2: "西", 3: "南", 4: "东", 5: "东南", 6: "北", 7: "东北", 8: "西南",
}

# 先天八卦数 -> 卦象人物
GUA_FAMILY: Dict[int, str] = {
    1: "父", 2: "少女", 3: "中女", 4: "长男", 5: "长女", 6: "中男", 7: "少男", 8: "母",
}

# 先天八卦数 -> 天时物象
GUA_IMAGE: Dict[int, str] = {
    1: "天", 2: "泽", 3: "火", 4: "雷", 5: "风", 6: "水", 7: "山", 8: "地",
}

# 先天八卦数 -> 三爻二进制（自下而上）
TRIGRAM_BITS: Dict[int, Tuple[int, int, int]] = {
    1: (1, 1, 1), 2: (1, 1, 0), 3: (1, 0, 1), 4: (1, 0, 0),
    5: (0, 1, 1), 6: (0, 1, 0), 7: (0, 0, 1), 8: (0, 0, 0),
}

# 卦名 -> 先天数（反查用）
NAME_TO_NUM: Dict[str, int] = {value: key for key, value in GUA_NAME.items()}

# 八卦配地支（用于旬空落空核对与应期参考）
GUA_BRANCHES: Dict[str, List[str]] = {
    "坎": ["子"], "艮": ["丑", "寅"], "震": ["卯"], "巽": ["辰", "巳"],
    "离": ["午"], "坤": ["未", "申"], "兑": ["酉"], "乾": ["戌", "亥"],
}

# 五行相生：金生水 水生木 木生火 火生土 土生金
WUXING_GENERATE: Dict[str, str] = {
    "金": "水", "水": "木", "木": "火", "火": "土", "土": "金",
}

# 五行相克：金克木 木克土 土克水 水克火 火克金
WUXING_OVERCOME: Dict[str, str] = {
    "金": "木", "木": "土", "土": "水", "水": "火", "火": "金",
}

# 地支与天干
BRANCHES: List[str] = [
    "子", "丑", "寅", "卯", "辰", "巳", "午", "未", "申", "酉", "戌", "亥",
]
STEMS: List[str] = [
    "甲", "乙", "丙", "丁", "戊", "己", "庚", "辛", "壬", "癸",
]

# 农历日序 -> 中文日名
_LUNAR_DAY_NAMES: List[str] = [
    "初一", "初二", "初三", "初四", "初五", "初六", "初七", "初八", "初九", "初十",
    "十一", "十二", "十三", "十四", "十五", "十六", "十七", "十八", "十九", "二十",
    "廿一", "廿二", "廿三", "廿四", "廿五", "廿六", "廿七", "廿八", "廿九", "三十",
]

# 农历月序 -> 中文月名
_LUNAR_MONTH_NAMES: List[str] = [
    "", "正月", "二月", "三月", "四月", "五月", "六月",
    "七月", "八月", "九月", "十月", "冬月", "腊月",
]

# 64 卦索引：键为「上卦名+下卦名」，值为 (卦序, 卦名, 全称)。
# 卦序与卦名取自随包发布的数据副本 references/hexagrams-full.json（与 gua 子技能
# 底座同源、逐字节一致，路径定位见文件头 DATA_CANDIDATES），此处为运行时加载的
# 最小结构索引，只含卦序与卦名，不含卦辞爻辞文本；卦辞爻辞请到数据底座查。
HEXAGRAM_TABLE: Dict[str, Tuple[int, str, str]] = {}

# 卦序 -> Unicode 卦符；卦名 -> 八宫归属（底座不可用时留空，不影响排盘）
HEXAGRAM_SYMBOL: Dict[int, str] = {}
GUA_PALACE: Dict[str, str] = {}


def _load_hexagram_base() -> None:
    """从数据底座加载 64 卦索引、卦符与八宫归属。

    底座路径由 resolve_data_path 按「本地副本优先、兄弟目录回退」确定；
    文件损坏时同样报错，不静默退化为上下卦拼接。

    Raises:
        DataBaseError: 底座文件不可读或内容不是合法 JSON。
    """
    try:
        with open(DATA_PATH, encoding="utf-8") as handle:
            payload = json.load(handle)
    except (OSError, json.JSONDecodeError) as error:
        raise DataBaseError(
            "数据底座不可读：{}（{}）。请从发布包恢复该文件，"
            "或走构建管道重建，不要手改。".format(DATA_PATH, error)) from error
    for item in payload.get("hexagrams", []):
        key = "{}{}".format(item["upper_trigram"], item["lower_trigram"])
        HEXAGRAM_TABLE[key] = (int(item["seq"]), item["name"], item["full_name"])
        HEXAGRAM_SYMBOL[int(item["seq"])] = item.get("unicode_symbol", "")
        GUA_PALACE[item["name"]] = item.get("palace", "")


_bootstrap_data_base()


# ---------------------------------------------------------------------------
# 二、历法：公历与农历互转、干支、旬空
# ---------------------------------------------------------------------------

# 1900-2100 年农历压缩数据（通用历法数据）。
# 每年 1 个十六进制数：bit 16-4 为正月至十二月的大小月（1=大月 30 天，0=小月
# 29 天），bit 3-0 为闰月月份（0 表示无闰月）。
LUNAR_INFO: Tuple[int, ...] = (
    0x04bd8, 0x04ae0, 0x0a570, 0x054d5, 0x0d260, 0x0d950, 0x16554, 0x056a0, 0x09ad0, 0x055d2,  # 1900-1909
    0x04ae0, 0x0a5b6, 0x0a4d0, 0x0d250, 0x1d255, 0x0b540, 0x0d6a0, 0x0ada2, 0x095b0, 0x14977,  # 1910-1919
    0x04970, 0x0a4b0, 0x0b4b5, 0x06a50, 0x06d40, 0x1ab54, 0x02b60, 0x09570, 0x052f2, 0x04970,  # 1920-1929
    0x06566, 0x0d4a0, 0x0ea50, 0x06e95, 0x05ad0, 0x02b60, 0x186e3, 0x092e0, 0x1c8d7, 0x0c950,  # 1930-1939
    0x0d4a0, 0x1d8a6, 0x0b550, 0x056a0, 0x1a5b4, 0x025d0, 0x092d0, 0x0d2b2, 0x0a950, 0x0b557,  # 1940-1949
    0x06ca0, 0x0b550, 0x15355, 0x04da0, 0x0a5b0, 0x14573, 0x052b0, 0x0a9a8, 0x0e950, 0x06aa0,  # 1950-1959
    0x0aea6, 0x0ab50, 0x04b60, 0x0aae4, 0x0a570, 0x05260, 0x0f263, 0x0d950, 0x05b57, 0x056a0,  # 1960-1969
    0x096d0, 0x04dd5, 0x04ad0, 0x0a4d0, 0x0d4d4, 0x0d250, 0x0d558, 0x0b540, 0x0b6a0, 0x195a6,  # 1970-1979
    0x095b0, 0x049b0, 0x0a974, 0x0a4b0, 0x0b27a, 0x06a50, 0x06d40, 0x0af46, 0x0ab60, 0x09570,  # 1980-1989
    0x04af5, 0x04970, 0x064b0, 0x074a3, 0x0ea50, 0x06b58, 0x055c0, 0x0ab60, 0x096d5, 0x092e0,  # 1990-1999
    0x0c960, 0x0d954, 0x0d4a0, 0x0da50, 0x07552, 0x056a0, 0x0abb7, 0x025d0, 0x092d0, 0x0cab5,  # 2000-2009
    0x0a950, 0x0b4a0, 0x0baa4, 0x0ad50, 0x055d9, 0x04ba0, 0x0a5b0, 0x15176, 0x052b0, 0x0a930,  # 2010-2019
    0x07954, 0x06aa0, 0x0ad50, 0x05b52, 0x04b60, 0x0a6e6, 0x0a4e0, 0x0d260, 0x0ea65, 0x0d530,  # 2020-2029
    0x05aa0, 0x076a3, 0x096d0, 0x04afb, 0x04ad0, 0x0a4d0, 0x1d0b6, 0x0d250, 0x0d520, 0x0dd45,  # 2030-2039
    0x0b5a0, 0x056d0, 0x055b2, 0x049b0, 0x0a577, 0x0a4b0, 0x0aa50, 0x1b255, 0x06d20, 0x0ada0,  # 2040-2049
    0x14b63, 0x09370, 0x049f8, 0x04970, 0x064b0, 0x168a6, 0x0ea50, 0x06b20, 0x1a6c4, 0x0aae0,  # 2050-2059
    0x0a2e0, 0x0d2e3, 0x0c960, 0x0d557, 0x0d4a0, 0x0da50, 0x05d55, 0x056a0, 0x0a6d0, 0x055d4,  # 2060-2069
    0x052d0, 0x0a9b8, 0x0a950, 0x0b4a0, 0x0b6a6, 0x0ad50, 0x055a0, 0x0aba4, 0x0a5b0, 0x052b0,  # 2070-2079
    0x0b273, 0x06930, 0x07337, 0x06aa0, 0x0ad50, 0x14b55, 0x04b60, 0x0a570, 0x054e4, 0x0d160,  # 2080-2089
    0x0e968, 0x0d520, 0x0daa0, 0x16aa6, 0x056d0, 0x04ae0, 0x0a9d4, 0x0a2d0, 0x0d150, 0x0f252,  # 2090-2099
    0x0d520,  # 2100
)

LUNAR_MIN_YEAR = 1900
LUNAR_MAX_YEAR = 2100
LUNAR_BASE_JDN = 2415051  # 1900-01-31（农历庚子年正月初一）的儒略日序数

# 节气月支近似表：(公历月, 公历日) 之后进入该地支月令，按公历先后排列。
# 口径：按节气日近似分界，实际节气时刻漂移约 ±1 天，属近似值，
# 详见 references/data-quality-rules.md；需要精确时用 --month-branch 覆盖。
SOLAR_TERM_TABLE: Tuple[Tuple[int, int, str], ...] = (
    (1, 6, "丑"), (2, 4, "寅"), (3, 6, "卯"), (4, 5, "辰"), (5, 6, "巳"), (6, 6, "午"),
    (7, 7, "未"), (8, 8, "申"), (9, 8, "酉"), (10, 8, "戌"), (11, 7, "亥"), (12, 7, "子"),
)

# 月支 -> 当令五行（旺）
MONTH_COMMAND_ELEMENT: Dict[str, str] = {
    "寅": "木", "卯": "木",
    "巳": "火", "午": "火",
    "申": "金", "酉": "金",
    "亥": "水", "子": "水",
    "辰": "土", "戌": "土", "丑": "土", "未": "土",
}

# 月支 -> 季节
BRANCH_SEASON: Dict[str, str] = {
    "寅": "春", "卯": "春", "巳": "夏", "午": "夏", "申": "秋", "酉": "秋",
    "亥": "冬", "子": "冬", "辰": "四季末", "戌": "四季末", "丑": "四季末", "未": "四季末",
}


def jdn_from_date(year: int, month: int, day: int) -> int:
    """公历日期转儒略日序数（格里高利历）。

    Args:
        year: 公历年
        month: 公历月
        day: 公历日

    Returns:
        儒略日序数。
    """
    a = (14 - month) // 12
    y = year + 4800 - a
    m = month + 12 * a - 3
    return day + (153 * m + 2) // 5 + 365 * y + y // 4 - y // 100 + y // 400 - 32045


def _jdn_to_date(jdn: int) -> Tuple[int, int, int]:
    """儒略日序数转公历日期。

    Args:
        jdn: 儒略日序数

    Returns:
        (公历年, 公历月, 公历日) 三元组。
    """
    a = jdn + 32044
    b = (4 * a + 3) // 146097
    c = a - 146097 * b // 4
    d = (4 * c + 3) // 1461
    e = c - 1461 * d // 4
    m = (5 * e + 2) // 153
    day = e - (153 * m + 2) // 5 + 1
    month = m + 3 - 12 * (m // 10)
    year = 100 * b + d - 4800 + m // 10
    return year, month, day


def leap_month_of(year: int) -> int:
    """返回该农历年的闰月月份，0 表示无闰月。"""
    return LUNAR_INFO[year - LUNAR_MIN_YEAR] & 0xF


def leap_days_of(year: int) -> int:
    """返回该农历年闰月的天数（无闰月时为 0）。"""
    if leap_month_of(year) == 0:
        return 0
    return 30 if (LUNAR_INFO[year - LUNAR_MIN_YEAR] & 0x10000) else 29


def month_days_of(year: int, month: int) -> int:
    """返回该农历年第 month 月的天数。"""
    return 30 if (LUNAR_INFO[year - LUNAR_MIN_YEAR] & (0x10000 >> month)) else 29


def lunar_month_sequence(year: int) -> List[Tuple[int, bool, int]]:
    """展开该农历年的月序列。

    Args:
        year: 农历年

    Returns:
        元素为 (月序, 是否闰月, 天数) 的列表。
    """
    sequence: List[Tuple[int, bool, int]] = []
    leap = leap_month_of(year)
    for month in range(1, 13):
        sequence.append((month, False, month_days_of(year, month)))
        if leap == month:
            sequence.append((month, True, leap_days_of(year)))
    return sequence


def lunar_year_days(year: int) -> int:
    """返回该农历年的总天数（含闰月）。

    Args:
        year: 农历年

    Returns:
        该年天数。
    """
    return sum(days for _, _, days in lunar_month_sequence(year))


def lunar_last_solar_date() -> Tuple[int, int, int]:
    """返回农历压缩表实际覆盖的公历末日。

    压缩表末项为 2100 年（354 天、无闰月），该农历年在公历 2100-12-29 结束，
    之后进入表外的 2101 年。农历换算的支持区间因此略窄于 1900-01-31 至
    2100-12-31，须在文档中如实标注。

    Returns:
        (公历年, 公历月, 公历日) 三元组。
    """
    offset = sum(lunar_year_days(year) for year in range(LUNAR_MIN_YEAR, LUNAR_MAX_YEAR + 1))
    return _jdn_to_date(LUNAR_BASE_JDN + offset - 1)


def solar_to_lunar(year: int, month: int, day: int) -> Dict[str, object]:
    """公历转农历。

    Args:
        year: 公历年
        month: 公历月
        day: 公历日

    Returns:
        含 year/month/day/is_leap/month_cn/day_cn 的字典。

    Raises:
        ValueError: 日期超出农历数据表覆盖范围（1900-01-31 至 2100-12-29）。
    """
    offset = jdn_from_date(year, month, day) - LUNAR_BASE_JDN
    if offset < 0:
        raise ValueError("日期早于农历数据表起点 1900-01-31")
    if offset >= sum(lunar_year_days(item) for item in range(LUNAR_MIN_YEAR, LUNAR_MAX_YEAR + 1)):
        last_year, last_month, last_day = lunar_last_solar_date()
        raise ValueError(
            "日期晚于农历数据表终点 {}-{:02d}-{:02d}（压缩表末年为 2100 年，"
            "共 {} 天；请改用 --lunar 直接给农历，或用 --day-ganzhi 手工指定日柱）".format(
                last_year, last_month, last_day, lunar_year_days(LUNAR_MAX_YEAR)))
    lunar_year = LUNAR_MIN_YEAR
    while offset >= lunar_year_days(lunar_year):
        offset -= lunar_year_days(lunar_year)
        lunar_year += 1
    for month_no, is_leap, days in lunar_month_sequence(lunar_year):
        if offset < days:
            return {
                "year": lunar_year,
                "month": month_no,
                "day": offset + 1,
                "is_leap": is_leap,
                "month_cn": ("闰" if is_leap else "") + _LUNAR_MONTH_NAMES[month_no],
                "day_cn": _LUNAR_DAY_NAMES[offset],
            }
        offset -= days
    raise ValueError("农历换算失败，请检查日期是否在支持范围内")


def lunar_to_solar(
    lunar_year: int, lunar_month: int, lunar_day: int, is_leap: bool = False
) -> Tuple[int, int, int]:
    """农历转公历。

    Args:
        lunar_year: 农历年
        lunar_month: 农历月序
        lunar_day: 农历日
        is_leap: 是否为闰月

    Returns:
        (公历年, 公历月, 公历日) 三元组。

    Raises:
        ValueError: 年份或日期超出支持范围，或该闰月不存在。
    """
    if not LUNAR_MIN_YEAR <= lunar_year <= LUNAR_MAX_YEAR:
        raise ValueError(
            "农历年份须在 {} 至 {} 之间".format(LUNAR_MIN_YEAR, LUNAR_MAX_YEAR))
    if not 1 <= lunar_month <= 12 or not 1 <= lunar_day <= 30:
        raise ValueError("农历月须为 1-12，日须为 1-30")
    offset = 0
    for year in range(LUNAR_MIN_YEAR, lunar_year):
        offset += lunar_year_days(year)
    for month_no, leap_flag, days in lunar_month_sequence(lunar_year):
        if month_no == lunar_month and leap_flag == is_leap:
            offset += lunar_day - 1
            result = _jdn_to_date(LUNAR_BASE_JDN + offset)
            last_year, last_month, last_day = lunar_last_solar_date()
            if (result[0], result[1], result[2]) > (last_year, last_month, last_day):
                raise ValueError(
                    "换算结果超出农历数据表终点 {}-{:02d}-{:02d}".format(
                        last_year, last_month, last_day))
            return result
        offset += days
    raise ValueError("该年无此农历日期（可能是闰月不存在或日序越界）")


def year_ganzhi_index(year: int, solar_month: int, solar_day: int) -> int:
    """干支年序（0-59，0 为甲子）。

    以立春（2 月 4 日）近似分界：1 月与 2 月 1 至 3 日仍算上一年。

    Args:
        year: 公历年
        solar_month: 公历月
        solar_day: 公历日

    Returns:
        干支序 0-59。
    """
    ganzhi_year = year if (solar_month, solar_day) >= (2, 4) else year - 1
    return (ganzhi_year - 1984) % 60


def day_ganzhi_index(jdn: int) -> int:
    """日柱干支序（0-59，0 为甲子）。

    锚点：1900-01-01 为甲戌日、2000-01-01 为戊午日，与通行万年历一致。

    Args:
        jdn: 儒略日序数

    Returns:
        干支序 0-59。
    """
    return (jdn + 49) % 60


def hour_branch_num(hour: int) -> int:
    """时辰地支序数（子 1 至亥 12）。

    子时跨日：23:00 起算子时，00:00 至 00:59 仍属子时。

    Args:
        hour: 24 小时制钟点

    Returns:
        地支序数 1-12。

    Raises:
        ValueError: 小时不在 0-23 范围内。
    """
    if not 0 <= hour <= 23:
        raise ValueError("小时须为 0-23 的整数，当前收到 {}".format(hour))
    return ((hour + 1) // 2) % 12 + 1


def _resolve_ganzhi(stem_mod10: int, branch_mod12: int) -> int:
    """由天干序模 10 与地支序模 12 反解干支序 0-59。"""
    for candidate in range(60):
        if candidate % 10 == stem_mod10 and candidate % 12 == branch_mod12:
            return candidate
    raise ValueError("干支组合无解：干 {} 支 {}".format(stem_mod10, branch_mod12))


def hour_ganzhi_index(day_ganzhi: int, hour: int) -> int:
    """时柱干支序（0-59），用五鼠遁由日干推出时干。

    Args:
        day_ganzhi: 日柱干支序 0-59
        hour: 24 小时制钟点

    Returns:
        干支序 0-59。
    """
    branch_index = hour_branch_num(hour) - 1
    stem_index = ((day_ganzhi % 10) % 5) * 2 + branch_index
    return _resolve_ganzhi(stem_index % 10, branch_index)


def month_ganzhi_index(year_ganzhi: int, month_branch: str) -> int:
    """月柱干支序（0-59），用五虎遁由年干推出月干。

    Args:
        year_ganzhi: 年柱干支序 0-59
        month_branch: 月支

    Returns:
        干支序 0-59。
    """
    branch_index = BRANCHES.index(month_branch)
    offset = (branch_index - 2) % 12  # 寅为正月起点
    stem_index = ((year_ganzhi % 10) % 5) * 2 + 2 + offset
    return _resolve_ganzhi(stem_index % 10, branch_index)


def ganzhi_name(index: int) -> str:
    """干支序转干支名，如 0 转「甲子」。

    Args:
        index: 干支序 0-59

    Returns:
        两字干支名。
    """
    return STEMS[index % 10] + BRANCHES[index % 12]


def ganzhi_index(name: str) -> int:
    """干支名转干支序，如「甲子」转 0。

    Args:
        name: 两字干支名

    Returns:
        干支序 0-59。

    Raises:
        ValueError: 名称不是合法干支。
    """
    for index in range(60):
        if ganzhi_name(index) == name:
            return index
    raise ValueError("「{}」不是合法干支名".format(name))


def solar_month_branch(month: int, day: int) -> str:
    """公历月日近似取节气月支。

    取不晚于该日期的最后一个节气分界日所属地支；1 月 1 至 5 日归入子月。

    Args:
        month: 公历月
        day: 公历日

    Returns:
        地支名。
    """
    key = (month, day)
    branch = SOLAR_TERM_TABLE[-1][2]
    for term_month, term_day, term_branch in SOLAR_TERM_TABLE:
        if key >= (term_month, term_day):
            branch = term_branch
    return branch


def xun_name(day_ganzhi: int) -> str:
    """日柱所在旬名。

    Args:
        day_ganzhi: 日柱干支序 0-59

    Returns:
        旬名，如甲寅旬。
    """
    return ganzhi_name((day_ganzhi // 10) * 10) + "旬"


def xunkong_branches(day_ganzhi: int) -> List[str]:
    """由日柱定旬空两支。

    旬首地支之后的两位未被该旬覆盖，即为旬空；如甲寅旬空子丑。

    Args:
        day_ganzhi: 日柱干支序 0-59

    Returns:
        长度为 2 的地支列表。
    """
    first_branch_index = ((day_ganzhi // 10) * 10) % 12
    return [BRANCHES[(first_branch_index + 10) % 12],
            BRANCHES[(first_branch_index + 11) % 12]]


# ---------------------------------------------------------------------------
# 三、卦象结构：主卦、互卦、变卦、错卦、综卦
# ---------------------------------------------------------------------------

def _bits_to_num(bits: Tuple[int, int, int]) -> int:
    """三爻二进制反查先天数。

    Args:
        bits: 三爻二进制，自下而上

    Returns:
        先天八卦数 1-8。
    """
    for num, pattern in TRIGRAM_BITS.items():
        if pattern == bits:
            return num
    raise ValueError("三爻二进制不合法")


def lines_from_trigrams(upper: int, lower: int) -> Tuple[int, ...]:
    """由上下卦先天数组成六爻（自下而上）。

    Args:
        upper: 上卦先天数 1-8
        lower: 下卦先天数 1-8

    Returns:
        长度为 6 的元组，下标 0 为初爻。

    Raises:
        ValueError: 先天数不在 1-8 范围内。
    """
    for value in (upper, lower):
        if value not in TRIGRAM_BITS:
            raise ValueError("先天八卦数须为 1-8，当前收到 {}".format(value))
    return TRIGRAM_BITS[lower] + TRIGRAM_BITS[upper]


def gua_from_lines(lines: Sequence[int]) -> Dict[str, object]:
    """六爻转卦象信息。

    Args:
        lines: 六爻序列，自下而上，1 为阳、0 为阴

    Returns:
        含 seq/name/full_name/symbol/upper/lower/upper_num/lower_num/binary/lines
        的字典；数据底座缺失时 seq 为 0、name 取上下卦名拼接。

    Raises:
        ValueError: 六爻长度或取值不合法。
    """
    if len(lines) != 6 or any(bit not in (0, 1) for bit in lines):
        raise ValueError("六爻序列长度须为 6 且每爻为 0 或 1")
    lower_num = _bits_to_num(tuple(lines[0:3]))
    upper_num = _bits_to_num(tuple(lines[3:6]))
    upper_name = GUA_NAME[upper_num]
    lower_name = GUA_NAME[lower_num]
    seq, name, full_name = HEXAGRAM_TABLE.get(
        "{}{}".format(upper_name, lower_name),
        (0, "{}{}".format(upper_name, lower_name),
         "{}{}".format(GUA_IMAGE[upper_num], GUA_IMAGE[lower_num])),
    )
    return {
        "seq": seq,
        "name": name,
        "full_name": full_name,
        "symbol": HEXAGRAM_SYMBOL.get(seq, ""),
        "upper": upper_name,
        "lower": lower_name,
        "upper_num": upper_num,
        "lower_num": lower_num,
        "binary": "".join(str(bit) for bit in lines),
        "lines": tuple(lines),
    }


def hu_gua(lines: Sequence[int]) -> Tuple[int, ...]:
    """互卦：2/3/4 爻为下互卦，3/4/5 爻为上互卦。

    Args:
        lines: 本卦六爻

    Returns:
        互卦六爻。
    """
    return (lines[1], lines[2], lines[3], lines[2], lines[3], lines[4])


def bian_gua(lines: Sequence[int], moving: int) -> Tuple[int, ...]:
    """变卦：仅动爻阴阳互变，其余不变。

    Args:
        lines: 本卦六爻
        moving: 动爻爻位 1-6

    Returns:
        变卦六爻。

    Raises:
        ValueError: 动爻爻位不在 1-6 范围内。
    """
    if not 1 <= moving <= 6:
        raise ValueError("动爻爻位须为 1-6，当前收到 {}".format(moving))
    result = list(lines)
    result[moving - 1] = 1 - result[moving - 1]
    return tuple(result)


def cuo_gua(lines: Sequence[int]) -> Tuple[int, ...]:
    """错卦：六爻全反。

    Args:
        lines: 本卦六爻

    Returns:
        错卦六爻。
    """
    return tuple(1 - bit for bit in lines)


def zong_gua(lines: Sequence[int]) -> Tuple[int, ...]:
    """综卦：六爻倒序。

    Args:
        lines: 本卦六爻

    Returns:
        综卦六爻。
    """
    return tuple(reversed(lines))


def trigram_of_position(lines: Sequence[int], position: int) -> str:
    """返回某爻位所属卦名。

    Args:
        lines: 本卦六爻
        position: 爻位 1-6

    Returns:
        卦名；1 至 3 爻属下卦，4 至 6 爻属上卦。
    """
    if not 1 <= position <= 6:
        raise ValueError("爻位须为 1-6，当前收到 {}".format(position))
    info = gua_from_lines(lines)
    return str(info["lower"]) if position <= 3 else str(info["upper"])


def ti_yong(lines: Sequence[int], moving: int) -> Dict[str, object]:
    """体用铁律定位。

    本卦中有动爻的卦为用，无动爻的卦为体；变卦中体卦不变、用卦改变。

    Args:
        lines: 本卦六爻
        moving: 动爻爻位 1-6

    Returns:
        含 ti_name/ti_num/ti_wuxing/yong_*/bian_ti_*/bian_yong_*/moving/
        moving_in/reasoning 的字典。

    Raises:
        ValueError: 动爻爻位不在 1-6 范围内。
    """
    if not 1 <= moving <= 6:
        raise ValueError("动爻爻位须为 1-6，当前收到 {}".format(moving))
    ben = gua_from_lines(lines)
    bian = gua_from_lines(bian_gua(lines, moving))
    moving_in = "下卦" if moving <= 3 else "上卦"
    position_gua = trigram_of_position(lines, moving)
    if moving <= 3:
        yong_name, ti_name = str(ben["lower"]), str(ben["upper"])
        bian_yong_name, bian_ti_name = str(bian["lower"]), str(bian["upper"])
    else:
        yong_name, ti_name = str(ben["upper"]), str(ben["lower"])
        bian_yong_name, bian_ti_name = str(bian["upper"]), str(bian["lower"])
    reasoning = (
        "动爻在第 {moving} 爻 → 第 {moving} 爻属{moving_in}（{gua}{symbol}） → "
        "依体用铁律「有动爻者为用」→ 故{yong}为用、{ti}为体；"
        "变卦中体卦{ti}保持不变，用卦变为{bian_yong}"
    ).format(
        moving=moving, moving_in=moving_in,
        gua=position_gua, symbol=GUA_SYMBOL[NAME_TO_NUM[position_gua]],
        yong=yong_name, ti=ti_name, bian_yong=bian_yong_name,
    )
    return {
        "ti_name": ti_name,
        "ti_num": NAME_TO_NUM[ti_name],
        "ti_wuxing": GUA_WUXING[NAME_TO_NUM[ti_name]],
        "yong_name": yong_name,
        "yong_num": NAME_TO_NUM[yong_name],
        "yong_wuxing": GUA_WUXING[NAME_TO_NUM[yong_name]],
        "bian_ti_name": bian_ti_name,
        "bian_ti_num": NAME_TO_NUM[bian_ti_name],
        "bian_ti_wuxing": GUA_WUXING[NAME_TO_NUM[bian_ti_name]],
        "bian_yong_name": bian_yong_name,
        "bian_yong_num": NAME_TO_NUM[bian_yong_name],
        "bian_yong_wuxing": GUA_WUXING[NAME_TO_NUM[bian_yong_name]],
        "moving": moving,
        "moving_in": moving_in,
        "reasoning": reasoning,
    }


# ---------------------------------------------------------------------------
# 四、五行生克与旺衰
# ---------------------------------------------------------------------------

# 体用生克关系 -> (吉凶基级, 白话象意)
RELATION_TABLE: Dict[str, Tuple[str, str]] = {
    "用生体": ("吉", "外来助力，事半功倍，有人相助"),
    "体克用": ("中吉", "事可成，但需主动争取，费力"),
    "体生用": ("小凶", "耗泄，付出多回报少"),
    "用克体": ("凶", "受制于人，事难成，压力大"),
    "体用比和": ("吉", "同气相助，和谐顺利"),
}

# 旺衰状态 -> 含义
WANG_STATE_MEANING: Dict[str, str] = {
    "旺": "当令得时，力气足",
    "相": "受生而次旺，力气偏强",
    "休": "生他而泄气，力量中平",
    "囚": "克他受制，力量偏弱",
    "死": "被他所克，力量最弱",
}


def wuxing_relation(ti_wuxing: str, yong_wuxing: str) -> str:
    """判体用生克关系名。

    Args:
        ti_wuxing: 体卦五行
        yong_wuxing: 用卦五行

    Returns:
        五种关系之一：用生体 / 体克用 / 体生用 / 用克体 / 体用比和。
    """
    if ti_wuxing == yong_wuxing:
        return "体用比和"
    if WUXING_GENERATE[yong_wuxing] == ti_wuxing:
        return "用生体"
    if WUXING_GENERATE[ti_wuxing] == yong_wuxing:
        return "体生用"
    if WUXING_OVERCOME[yong_wuxing] == ti_wuxing:
        return "用克体"
    return "体克用"


def relation_detail(relation: str) -> Dict[str, str]:
    """取关系对应的吉凶基级与象意。

    Args:
        relation: 关系名

    Returns:
        含 relation/level/meaning 的字典。
    """
    level, meaning = RELATION_TABLE[relation]
    return {"relation": relation, "level": level, "meaning": meaning}


def wangshuai_state(element: str, month_branch: str) -> str:
    """五行在某月支下的旺衰状态。

    推法：当令者旺，令生者相，生令者休，克令者囚，令克者死。

    Args:
        element: 五行
        month_branch: 月支

    Returns:
        旺 / 相 / 休 / 囚 / 死 之一。
    """
    command = MONTH_COMMAND_ELEMENT[month_branch]
    if element == command:
        return "旺"
    if WUXING_GENERATE[command] == element:
        return "相"
    if WUXING_GENERATE[element] == command:
        return "休"
    if WUXING_OVERCOME[element] == command:
        return "囚"
    return "死"


def wangshuai_detail(element: str, month_branch: str) -> Dict[str, str]:
    """取旺衰状态与含义。

    Args:
        element: 五行
        month_branch: 月支

    Returns:
        含 wuxing/state/meaning/month_branch/month_command/season 的字典。
    """
    state = wangshuai_state(element, month_branch)
    return {
        "wuxing": element,
        "state": state,
        "meaning": WANG_STATE_MEANING[state],
        "month_branch": month_branch,
        "month_command": MONTH_COMMAND_ELEMENT[month_branch],
        "season": BRANCH_SEASON[month_branch],
    }


def is_void(trigram_name: str, void_branches: Sequence[str]) -> bool:
    """判断某卦是否落旬空（按八卦配地支逐支核对）。

    乾戌亥、兑酉、离午、震卯、巽辰巳、坎子、艮丑寅、坤未申；
    配支不在旬空两支之内则不落空。

    Args:
        trigram_name: 卦名
        void_branches: 旬空两支

    Returns:
        True 表示落空。
    """
    return any(branch in void_branches for branch in GUA_BRANCHES[trigram_name])


# ---------------------------------------------------------------------------
# 五、起卦（八法中可自动化的四法）
# ---------------------------------------------------------------------------

def mod_eight(value: int) -> int:
    """取余 8，余 0 取 8。

    Args:
        value: 任意整数

    Returns:
        1-8 的卦数。
    """
    return value % 8 or 8


def mod_six(value: int) -> int:
    """取余 6，余 0 取 6。

    Args:
        value: 任意整数

    Returns:
        1-6 的动爻爻位。
    """
    return value % 6 or 6


def cast_by_time(
    year_branch_num: int, lunar_month: int, lunar_day: int, hour_branch_num_value: int
) -> Dict[str, object]:
    """时间起卦。

    上卦 =（年支序数 + 农历月 + 农历日）取余 8；
    下卦 =（年支序 + 月 + 日 + 时支序）取余 8；
    动爻 =（年支序 + 月 + 日 + 时支序）取余 6。

    Args:
        year_branch_num: 年支序数，子 1 至亥 12
        lunar_month: 农历月
        lunar_day: 农历日
        hour_branch_num_value: 时支序数，子 1 至亥 12

    Returns:
        含 upper/lower/moving/detail 的字典，detail 逐条记录算式。
    """
    upper_sum = year_branch_num + lunar_month + lunar_day
    lower_sum = upper_sum + hour_branch_num_value
    return {
        "upper": mod_eight(upper_sum),
        "lower": mod_eight(lower_sum),
        "moving": mod_six(lower_sum),
        "detail": [
            "上卦数 =（{} + {} + {}）% 8 = {} → {}".format(
                year_branch_num, lunar_month, lunar_day,
                upper_sum % 8, mod_eight(upper_sum)),
            "下卦数 =（{} + {} + {} + {}）% 8 = {} → {}".format(
                year_branch_num, lunar_month, lunar_day, hour_branch_num_value,
                lower_sum % 8, mod_eight(lower_sum)),
            "动爻 =（{} + {} + {} + {}）% 6 = {} → 第 {} 爻".format(
                year_branch_num, lunar_month, lunar_day, hour_branch_num_value,
                lower_sum % 6, mod_six(lower_sum)),
        ],
    }


def cast_by_numbers(numbers: Sequence[int]) -> Dict[str, object]:
    """报数起卦。

    两数：上卦取第一数、下卦取第二数、动爻取两数之和取余 6；
    三数：上卦取第一数、下卦取第二数、动爻取第三数取余 6。

    Args:
        numbers: 两个或三个正整数

    Returns:
        含 upper/lower/moving/detail 的字典。

    Raises:
        ValueError: 数量不是 2 或 3，或含非正整数。
    """
    if len(numbers) not in (2, 3):
        raise ValueError("报数起卦须给 2 个或 3 个数字，当前收到 {} 个".format(len(numbers)))
    for value in numbers:
        if value <= 0:
            raise ValueError("报数须为正整数，当前收到 {}".format(value))
    first, second = numbers[0], numbers[1]
    detail = [
        "上卦数 = {} % 8 = {} → {}".format(first, first % 8, mod_eight(first)),
        "下卦数 = {} % 8 = {} → {}".format(second, second % 8, mod_eight(second)),
    ]
    if len(numbers) == 3:
        third = numbers[2]
        detail.append("动爻数 = {} % 6 = {} → 第 {} 爻".format(
            third, third % 6, mod_six(third)))
        moving_value = third
    else:
        moving_value = first + second
        detail.append("动爻数 =（{} + {}）% 6 = {} → 第 {} 爻".format(
            first, second, moving_value % 6, mod_six(moving_value)))
    return {
        "upper": mod_eight(first),
        "lower": mod_eight(second),
        "moving": mod_six(moving_value),
        "detail": detail,
    }


def cast_by_text(text: str, hour_branch_num_value: int) -> Dict[str, object]:
    """文字起卦（简化口径，按字数取数）。

    上卦 = 字数取余 8；下卦 =（字数 + 时支序）取余 8；
    动爻 =（字数 + 时支序）取余 6。

    Args:
        text: 起卦文字
        hour_branch_num_value: 时支序数，子 1 至亥 12

    Returns:
        含 upper/lower/moving/detail/note 的字典。

    Raises:
        ValueError: 文字为空。
    """
    count = len([char for char in text if not char.isspace()])
    if count == 0:
        raise ValueError("起卦文字不能为空")
    lower_sum = count + hour_branch_num_value
    return {
        "upper": mod_eight(count),
        "lower": mod_eight(lower_sum),
        "moving": mod_six(lower_sum),
        "detail": [
            "字数 = {}".format(count),
            "上卦数 = {} % 8 = {} → {}".format(count, count % 8, mod_eight(count)),
            "下卦数 =（{} + {}）% 8 = {} → {}".format(
                count, hour_branch_num_value, lower_sum % 8, mod_eight(lower_sum)),
            "动爻 =（{} + {}）% 6 = {} → 第 {} 爻".format(
                count, hour_branch_num_value, lower_sum % 6, mod_six(lower_sum)),
        ],
        "note": "本口径按字数取数，属简化法；古法取笔画数，两种口径结果会不同。",
    }


def cast_by_hex(upper: int, lower: int, moving: int) -> Dict[str, object]:
    """直接给卦（用户已有卦象，或反推动爻时使用）。

    Args:
        upper: 上卦先天数 1-8
        lower: 下卦先天数 1-8
        moving: 动爻爻位 1-6

    Returns:
        含 upper/lower/moving/detail 的字典。

    Raises:
        ValueError: 参数越界。
    """
    for value in (upper, lower):
        if value not in TRIGRAM_BITS:
            raise ValueError("先天八卦数须为 1-8，当前收到 {}".format(value))
    if not 1 <= moving <= 6:
        raise ValueError("动爻爻位须为 1-6，当前收到 {}".format(moving))
    return {
        "upper": upper,
        "lower": lower,
        "moving": moving,
        "detail": [
            "上卦 = {}（{} {}）".format(upper, GUA_NAME[upper], GUA_SYMBOL[upper]),
            "下卦 = {}（{} {}）".format(lower, GUA_NAME[lower], GUA_SYMBOL[lower]),
            "动爻 = 第 {} 爻".format(moving),
        ],
    }


# ---------------------------------------------------------------------------
# 六、历法组装与排盘
# ---------------------------------------------------------------------------

def build_calendar(
    solar_year: int,
    solar_month: int,
    solar_day: int,
    hour: int,
    day_boundary: str = "late",
    month_branch_override: Optional[str] = None,
    day_ganzhi_override: Optional[str] = None,
    lunar_override: Optional[Tuple[int, int, int, bool]] = None,
    year_branch_override: Optional[int] = None,
) -> Dict[str, object]:
    """组装历法信息（农历、四柱、月支、旬空）。

    Args:
        solar_year: 公历年
        solar_month: 公历月
        solar_day: 公历日
        hour: 24 小时制钟点
        day_boundary: late 为 23 点换日（默认），midnight 为 0 点换日
        month_branch_override: 手工指定月支，覆盖节气近似值
        day_ganzhi_override: 手工指定日柱（两字干支），覆盖推算值
        lunar_override: 直接给定农历 (年, 月, 日, 是否闰月)，跳过公历推算
        year_branch_override: 手工指定年支序数

    Returns:
        历法字典。

    Raises:
        ValueError: 参数不合法。
    """
    if day_boundary not in ("late", "midnight"):
        raise ValueError("换日方式须为 late 或 midnight")
    jdn = jdn_from_date(solar_year, solar_month, solar_day)
    if day_boundary == "late" and hour >= 23:
        jdn += 1

    if lunar_override is None:
        lunar = solar_to_lunar(solar_year, solar_month, solar_day)
    else:
        lunar_year, lunar_month, lunar_day, is_leap = lunar_override
        if not 1 <= lunar_month <= 12 or not 1 <= lunar_day <= 30:
            raise ValueError("农历月须为 1-12，日须为 1-30")
        lunar = {
            "year": lunar_year,
            "month": lunar_month,
            "day": lunar_day,
            "is_leap": is_leap,
            "month_cn": ("闰" if is_leap else "") + _LUNAR_MONTH_NAMES[lunar_month],
            "day_cn": _LUNAR_DAY_NAMES[lunar_day - 1],
        }

    if day_ganzhi_override:
        if len(day_ganzhi_override) != 2 or day_ganzhi_override[0] not in STEMS \
                or day_ganzhi_override[1] not in BRANCHES:
            raise ValueError("日柱须为两字干支，如「甲午」")
        day_ganzhi = day_ganzhi_override
        day_ganzhi_source = "manual"
    else:
        day_ganzhi = ganzhi_name(day_ganzhi_index(jdn))
        day_ganzhi_source = "computed"
    day_ganzhi_order = ganzhi_index(day_ganzhi)

    if month_branch_override:
        if month_branch_override not in BRANCHES:
            raise ValueError("月支须为十二地支之一，如「酉」")
        month_branch = month_branch_override
        month_branch_source = "manual"
    else:
        month_branch = solar_month_branch(solar_month, solar_day)
        month_branch_source = "solar-term-approx"

    year_order = year_ganzhi_index(solar_year, solar_month, solar_day)
    year_branch_num = (year_order % 12) + 1
    if year_branch_override is not None:
        if not 1 <= year_branch_override <= 12:
            raise ValueError("年支序数须为 1-12")
        year_branch_num = year_branch_override
    year_branch = BRANCHES[year_branch_num - 1]
    if year_branch_override is not None:
        year_order = _resolve_ganzhi(year_order % 10, year_branch_num - 1)

    month_order = month_ganzhi_index(year_order, month_branch)
    hour_order = hour_ganzhi_index(day_ganzhi_order, hour)
    hour_branch_order = hour_branch_num(hour)

    return {
        "solar": "{:04d}-{:02d}-{:02d}".format(solar_year, solar_month, solar_day),
        "hour": hour,
        "hour_branch": BRANCHES[hour_branch_order - 1],
        "hour_branch_num": hour_branch_order,
        "lunar": {
            "year": lunar["year"],
            "month": lunar["month"],
            "day": lunar["day"],
            "is_leap": lunar["is_leap"],
            "text": "{}年{}{}".format(lunar["year"], lunar["month_cn"], lunar["day_cn"]),
        },
        "year_ganzhi": ganzhi_name(year_order),
        "year_branch": year_branch,
        "year_branch_num": year_branch_num,
        "month_ganzhi": ganzhi_name(month_order),
        "month_branch": month_branch,
        "month_branch_source": month_branch_source,
        "day_ganzhi": day_ganzhi,
        "day_ganzhi_source": day_ganzhi_source,
        "hour_ganzhi": ganzhi_name(hour_order),
        "day_boundary": day_boundary,
        "xun": xun_name(day_ganzhi_order),
        "xunkong": xunkong_branches(day_ganzhi_order),
        "ganzhi_text": "年 {}　月 {}　日 {}　时 {}".format(
            ganzhi_name(year_order), ganzhi_name(month_order),
            day_ganzhi, ganzhi_name(hour_order)),
    }


def paipan(
    upper: int,
    lower: int,
    moving: int,
    cast_detail: Sequence[str],
    method: str,
    question: str = "",
    calendar: Optional[Dict[str, object]] = None,
    timestamp: Optional[str] = None,
) -> Dict[str, object]:
    """排盘主函数：五卦结构 + 体用 + 生克 + 旺衰 + 旬空 + 应期参考数。

    Args:
        upper: 上卦先天数 1-8
        lower: 下卦先天数 1-8
        moving: 动爻爻位 1-6
        cast_detail: 起卦算式（逐条记录，供推理链展示）
        method: 起卦方法标识
        question: 占问句
        calendar: 历法信息，见 build_calendar
        timestamp: 起卦时间戳

    Returns:
        完整排盘结果字典。
    """
    lines = lines_from_trigrams(upper, lower)
    ben = gua_from_lines(lines)
    bian = gua_from_lines(bian_gua(lines, moving))
    hu = gua_from_lines(hu_gua(lines))
    cuo = gua_from_lines(cuo_gua(lines))
    zong = gua_from_lines(zong_gua(lines))
    ti_yong_result = ti_yong(lines, moving)

    month_branch = str(calendar["month_branch"]) if calendar else "酉"
    void_list = list(calendar["xunkong"]) if calendar else []

    ben_relation = wuxing_relation(
        str(ti_yong_result["ti_wuxing"]), str(ti_yong_result["yong_wuxing"]))
    bian_relation = wuxing_relation(
        str(ti_yong_result["ti_wuxing"]), str(ti_yong_result["bian_yong_wuxing"]))

    ti_wuxing = str(ti_yong_result["ti_wuxing"])
    yong_wuxing = str(ti_yong_result["yong_wuxing"])
    bian_yong_wuxing = str(ti_yong_result["bian_yong_wuxing"])

    return {
        "question": question,
        "timestamp": timestamp or datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "method": method,
        "calendar": calendar or {},
        "cast": {
            "upper_num": upper,
            "upper_trigram": GUA_NAME[upper],
            "lower_num": lower,
            "lower_trigram": GUA_NAME[lower],
            "moving": moving,
            "detail": list(cast_detail),
        },
        "ben_gua": ben,
        "moving_line": moving,
        "hu_gua": hu,
        "bian_gua": bian,
        "cuo_gua": cuo,
        "zong_gua": zong,
        "ti_yong": ti_yong_result,
        "relation": {
            "ben": relation_detail(ben_relation),
            "bian": relation_detail(bian_relation),
            "note": "变卦中体卦{ti}（{ti_wx}）不变，用卦由{yong}变为{bian_yong}"
                    "（{bian_yong_wx}）".format(
                        ti=ti_yong_result["ti_name"], ti_wx=ti_wuxing,
                        yong=ti_yong_result["yong_name"],
                        bian_yong=ti_yong_result["bian_yong_name"],
                        bian_yong_wx=bian_yong_wuxing),
        },
        "wangshuai": {
            "month_branch": month_branch,
            "season": BRANCH_SEASON[month_branch],
            "month_command": MONTH_COMMAND_ELEMENT[month_branch],
            "ti": wangshuai_detail(ti_wuxing, month_branch),
            "yong": wangshuai_detail(yong_wuxing, month_branch),
            "bian_yong": wangshuai_detail(bian_yong_wuxing, month_branch),
            "note": "月令{branch}（{season}），体{ti}为「{ti_state}」，"
                    "用{yong}为「{yong_state}」，变用{byong}为「{byong_state}」。"
                    "旺衰是放大器，只调节力度，不推翻生克格。".format(
                        branch=month_branch, season=BRANCH_SEASON[month_branch],
                        ti=ti_wuxing, ti_state=wangshuai_state(ti_wuxing, month_branch),
                        yong=yong_wuxing, yong_state=wangshuai_state(yong_wuxing, month_branch),
                        byong=bian_yong_wuxing,
                        byong_state=wangshuai_state(bian_yong_wuxing, month_branch)),
        },
        "xunkong": {
            "day_ganzhi": calendar.get("day_ganzhi", "") if calendar else "",
            "xun": calendar.get("xun", "") if calendar else "",
            "branches": void_list,
            "branch_map": "乾戌亥、兑酉、离午、震卯、巽辰巳、坎子、艮丑寅、坤未申",
            "ti_void": is_void(str(ti_yong_result["ti_name"]), void_list) if void_list else False,
            "yong_void": is_void(str(ti_yong_result["yong_name"]), void_list) if void_list else False,
            "note": "旬空完全由日柱决定，日柱以脚本输出为准，不凭记忆；"
                    "落空需逐卦核对配支，若无卦落空则不打空亡这张牌。",
        },
        "yingqi": {
            "moving_line": moving,
            "ti_num": ti_yong_result["ti_num"],
            "yong_num": ti_yong_result["yong_num"],
            "bian_yong_num": ti_yong_result["bian_yong_num"],
            "note": "动爻数主近期，体卦先天数主自身节奏，用卦先天数主事成之期；"
                    "应期只给区间，不给确定日期。",
        },
    }


# ---------------------------------------------------------------------------
# 七、呈现
# ---------------------------------------------------------------------------

def render_lines(lines: Sequence[int], moving: int = 0) -> List[str]:
    """渲染六爻卦画（自上而下显示，上爻在上）。

    Args:
        lines: 六爻序列
        moving: 动爻爻位，0 表示无动爻

    Returns:
        文本行列表。
    """
    rows = []
    for position in range(6, 0, -1):
        symbol = "▅▅▅▅▅" if lines[position - 1] == 1 else "▅▅ ▅▅"
        marker = "  ← 动爻" if position == moving else ""
        rows.append("第{}爻  {}{}".format(position, symbol, marker))
    return rows


def render_gua_line(label: str, gua: Dict[str, object]) -> str:
    """渲染一行卦象摘要。

    Args:
        label: 卦位标签
        gua: 卦象字典

    Returns:
        文本行。
    """
    seq = int(gua.get("seq", 0) or 0)
    seq_text = "{:02d}".format(seq) if seq else "--"
    return "【{}】{} {} - {}{}　上{}{}下{}".format(
        label, seq_text, gua.get("name", ""), gua.get("full_name", ""),
        gua.get("symbol", ""),
        gua.get("upper", ""), GUA_SYMBOL[int(gua.get("upper_num", 1))],
        gua.get("lower", ""), GUA_SYMBOL[int(gua.get("lower_num", 1))],
    )


def render_text(result: Dict[str, object]) -> str:
    """渲染完整文本排盘报告。

    Args:
        result: 排盘结果

    Returns:
        多行文本。
    """
    calendar: Dict[str, object] = result.get("calendar") or {}
    ty: Dict[str, object] = result["ti_yong"]
    relation: Dict[str, object] = result["relation"]
    wangshuai: Dict[str, object] = result["wangshuai"]
    xunkong: Dict[str, object] = result["xunkong"]
    yingqi: Dict[str, object] = result["yingqi"]
    ben_rel: Dict[str, str] = relation["ben"]
    bian_rel: Dict[str, str] = relation["bian"]
    bar = "=" * 62
    out: List[str] = [bar]

    if result.get("question"):
        out.append("问题: {}".format(result["question"]))
    out.append("起卦时间: {}".format(result["timestamp"]))
    out.append("起卦方式: {}".format(result["method"]))
    out.append(bar)

    if calendar:
        lunar: Dict[str, object] = calendar["lunar"]
        branch_note = "节气近似值，误差约 ±1 天" \
            if calendar["month_branch_source"] == "solar-term-approx" else "手工指定"
        out.extend([
            "",
            "【历法】",
            "公历: {} {} 时（{}时，序数 {}）".format(
                calendar["solar"], calendar["hour"],
                calendar["hour_branch"], calendar["hour_branch_num"]),
            "农历: {}".format(lunar["text"]),
            "四柱: {}".format(calendar["ganzhi_text"]),
            "旬空: {}，{}空{}".format(
                calendar["day_ganzhi"], calendar["xun"], "".join(calendar["xunkong"])),
            "月支: {}（{}）".format(calendar["month_branch"], branch_note),
        ])

    out.extend(["", "【起卦计算】"])
    out.extend("  " + str(item) for item in result["cast"]["detail"])
    if result["cast"].get("note"):
        out.append("  口径说明: {}".format(result["cast"]["note"]))

    for label, key in (("本卦", "ben_gua"), ("互卦", "hu_gua"), ("变卦", "bian_gua"),
                       ("错卦", "cuo_gua"), ("综卦", "zong_gua")):
        gua: Dict[str, object] = result[key]
        out.extend(["", render_gua_line(label, gua)])
        if key == "ben_gua":
            out.append("  六爻: {}（自下而上）".format(gua["binary"]))
            out.extend("  " + row for row in render_lines(gua["lines"], int(result["moving_line"])))
            if GUA_PALACE.get(str(gua["name"])):
                out.append("  所属宫: {}".format(GUA_PALACE[str(gua["name"])]))

    out.extend([
        "",
        "【体用定位】",
        "  {}".format(ty["reasoning"]),
        "  体卦: {}（{}）　用卦: {}（{}）".format(
            ty["ti_name"], ty["ti_wuxing"], ty["yong_name"], ty["yong_wuxing"]),
        "  变卦体卦: {}（{}）　变卦用卦: {}（{}）".format(
            ty["bian_ti_name"], ty["bian_ti_wuxing"],
            ty["bian_yong_name"], ty["bian_yong_wuxing"]),
        "",
        "【体用生克】",
        "  本卦: {}（体{}、用{}）→ {}　象意: {}".format(
            ben_rel["relation"], ty["ti_wuxing"], ty["yong_wuxing"],
            ben_rel["level"], ben_rel["meaning"]),
        "  变卦: {}（体{}、变用{}）→ {}　象意: {}".format(
            bian_rel["relation"], ty["ti_wuxing"], ty["bian_yong_wuxing"],
            bian_rel["level"], bian_rel["meaning"]),
        "  {}".format(relation["note"]),
        "",
        "【旺衰】",
        "  {}".format(wangshuai["note"]),
        "",
        "【旬空】",
        "  日柱 {}（{}），空{}".format(
            xunkong["day_ganzhi"], xunkong["xun"], "".join(xunkong["branches"])),
        "  配支: {}".format(xunkong["branch_map"]),
        "  体卦{}落空: {}　用卦{}落空: {}".format(
            ty["ti_name"], "是" if xunkong["ti_void"] else "否",
            ty["yong_name"], "是" if xunkong["yong_void"] else "否"),
        "  {}".format(xunkong["note"]),
        "",
        "【应期参考数】",
        "  动爻 {}；体卦{}先天数 {}；用卦{}先天数 {}；变用{}先天数 {}".format(
            yingqi["moving_line"], ty["ti_name"], yingqi["ti_num"],
            ty["yong_name"], yingqi["yong_num"],
            ty["bian_yong_name"], yingqi["bian_yong_num"]),
        "  {}".format(yingqi["note"]),
        bar,
        DISCLAIMER,
    ])
    return "\n".join(out)


def build_envelope(result: Dict[str, object]) -> Dict[str, object]:
    """组装统一 JSON 信封，字段与 gua 子技能保持一致。

    Args:
        result: 排盘结果

    Returns:
        信封字典。
    """
    return {
        "engine": ENGINE_NAME,
        "engine_version": ENGINE_VERSION,
        "schema_version": SCHEMA_VERSION,
        "question": result.get("question", ""),
        "method": result.get("method", ""),
        "timestamp": result.get("timestamp", ""),
        "result": result,
        "disclaimer": DISCLAIMER,
    }


# ---------------------------------------------------------------------------
# 八、命令行入口
# ---------------------------------------------------------------------------

def parse_branch(text: str) -> str:
    """解析月支参数，接受地支名或 1-12 序数。

    Args:
        text: 参数文本

    Returns:
        地支名。

    Raises:
        ValueError: 不是有效地支。
    """
    if text in BRANCHES:
        return text
    if text.isdigit() and 1 <= int(text) <= 12:
        return BRANCHES[int(text) - 1]
    raise ValueError("「{}」不是有效地支（可用地支名或 1-12 序数）".format(text))


def parse_year_branch(text: str) -> int:
    """解析年支参数，接受地支名或 1-12 序数。

    Args:
        text: 参数文本

    Returns:
        年支序数 1-12。

    Raises:
        ValueError: 不是有效年支。
    """
    if text in BRANCHES:
        return BRANCHES.index(text) + 1
    if text.isdigit() and 1 <= int(text) <= 12:
        return int(text)
    raise ValueError("「{}」不是有效年支（可用地支名或 1-12 序数）".format(text))


def parse_date(text: str, label: str = "日期") -> Tuple[int, int, int]:
    """解析 YYYY-M-D 形式的日期。

    Args:
        text: 日期文本
        label: 字段标签，用于报错

    Returns:
        (年, 月, 日) 三元组。

    Raises:
        ValueError: 格式或取值不合法。
    """
    parts = text.split("-")
    if len(parts) != 3:
        raise ValueError("{}格式须为 YYYY-M-D，当前收到「{}」".format(label, text))
    try:
        year, month, day = (int(part) for part in parts)
    except ValueError as error:
        raise ValueError("{}含非数字字符：{}".format(label, text)) from error
    if not 1 <= month <= 12 or not 1 <= day <= 31:
        raise ValueError("{}月日越界：{}".format(label, text))
    return year, month, day


def _add_shared_arguments(parser: argparse.ArgumentParser, with_solar: bool = True) -> None:
    """为子命令挂载通用可选参数。

    Args:
        parser: 子命令解析器
        with_solar: 是否挂载 --solar（time 子命令自行管理该参数）
    """
    if with_solar:
        parser.add_argument("--solar", default=None,
                            help="公历日期 YYYY-MM-DD，默认取今天")
    parser.add_argument("--hour", type=int, default=None,
                        help="24 小时制钟点，默认取当前小时")
    parser.add_argument("--question", default="", help="占问句")
    parser.add_argument("--month-branch", default=None,
                        help="手工指定月支（地支名或 1-12），覆盖节气近似值")
    parser.add_argument("--day-ganzhi", default=None,
                        help="手工指定日柱（两字干支），覆盖推算值")
    parser.add_argument("--day-boundary", choices=["midnight", "late"], default="late",
                        help="换日方式：late 为 23 点换日（默认），midnight 为 0 点换日")
    parser.add_argument("--json", action="store_true", help="输出统一 JSON 信封")


def _resolve_moment(args: argparse.Namespace) -> Tuple[int, int, int, int]:
    """解析公历日期与小时，缺省取当前时间。

    Args:
        args: 命令行参数

    Returns:
        (年, 月, 日, 小时)。

    Raises:
        ValueError: 参数越界。
    """
    now = datetime.now()
    if getattr(args, "solar", None):
        solar_year, solar_month, solar_day = parse_date(args.solar, "公历日期")
        try:
            solar_to_lunar(solar_year, solar_month, solar_day)
        except ValueError as error:
            raise ValueError(str(error)) from error
    else:
        solar_year, solar_month, solar_day = now.year, now.month, now.day
    hour = args.hour if args.hour is not None else now.hour
    if not 0 <= hour <= 23:
        raise ValueError("小时须为 0-23 的整数，当前收到 {}".format(hour))
    return solar_year, solar_month, solar_day, hour


def _calendar_from_args(
    args: argparse.Namespace,
    lunar_override: Optional[Tuple[int, int, int, bool]] = None,
    year_branch_override: Optional[int] = None,
) -> Dict[str, object]:
    """按命令行参数组装历法信息。

    Args:
        args: 命令行参数
        lunar_override: 直接给定农历 (年, 月, 日, 是否闰月)
        year_branch_override: 手工指定年支序数

    Returns:
        历法字典。
    """
    solar_year, solar_month, solar_day, hour = _resolve_moment(args)
    month_branch = parse_branch(args.month_branch) if args.month_branch else None
    return build_calendar(
        solar_year=solar_year,
        solar_month=solar_month,
        solar_day=solar_day,
        hour=hour,
        day_boundary=args.day_boundary,
        month_branch_override=month_branch,
        day_ganzhi_override=args.day_ganzhi,
        lunar_override=lunar_override,
        year_branch_override=year_branch_override,
    )


def _build_parser() -> argparse.ArgumentParser:
    """构建命令行解析器。

    Returns:
        解析器实例。
    """
    parser = argparse.ArgumentParser(
        description="梅花易数排盘引擎：起卦、排互变错综、定体用、旺衰旬空与应期参考数")
    subparsers = parser.add_subparsers(dest="command")

    time_parser = subparsers.add_parser("time", help="时间起卦")
    time_group = time_parser.add_mutually_exclusive_group()
    time_group.add_argument("--solar", type=str, default=None,
                            help="公历日期 YYYY-MM-DD，自动转农历与干支")
    time_group.add_argument("--lunar", type=str, default=None,
                            help="农历日期 YYYY-M-D，如 2026-8-7")
    time_parser.add_argument("--year-branch", type=str, default=None,
                              help="年支序数，子 1 至亥 12；用 --lunar 时建议显式指定")
    _add_shared_arguments(time_parser, with_solar=False)

    num_parser = subparsers.add_parser("num", help="报数起卦")
    num_parser.add_argument("numbers", nargs="+", type=int, help="两个或三个正整数")
    _add_shared_arguments(num_parser)

    text_parser = subparsers.add_parser("text", help="文字起卦（按字数取数）")
    text_parser.add_argument("text", help="起卦文字")
    _add_shared_arguments(text_parser)

    hex_parser = subparsers.add_parser("hex", help="直接给卦")
    hex_parser.add_argument("--upper", type=int, required=True, help="上卦先天数 1-8")
    hex_parser.add_argument("--lower", type=int, required=True, help="下卦先天数 1-8")
    hex_parser.add_argument("--moving", type=int, required=True, help="动爻爻位 1-6")
    _add_shared_arguments(hex_parser)

    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    """命令行主入口。

    Args:
        argv: 参数列表，缺省取 sys.argv

    Returns:
        退出码 0 表示成功，1 表示参数或数据错误。
    """
    parser = _build_parser()
    args = parser.parse_args(argv)
    if not args.command:
        parser.print_help()
        return 1

    try:
        lunar_override: Optional[Tuple[int, int, int, bool]] = None
        year_branch_override: Optional[int] = None

        if args.command == "time":
            if args.lunar:
                lunar_year, lunar_month, lunar_day = parse_date(args.lunar, "农历日期")
                if not 1 <= lunar_month <= 12 or not 1 <= lunar_day <= 30:
                    raise ValueError("农历月须为 1-12，日须为 1-30")
                solar_year, solar_month, solar_day = lunar_to_solar(
                    lunar_year, lunar_month, lunar_day)
                args.solar = "{:04d}-{:02d}-{:02d}".format(
                    solar_year, solar_month, solar_day)
                lunar_override = (lunar_year, lunar_month, lunar_day, False)
                lunar_info: Dict[str, object] = {
                    "month": lunar_month, "day": lunar_day, "year": lunar_year,
                }
            else:
                solar_year, solar_month, solar_day, hour = _resolve_moment(args)
                args.solar = "{:04d}-{:02d}-{:02d}".format(
                    solar_year, solar_month, solar_day)
                converted = solar_to_lunar(solar_year, solar_month, solar_day)
                lunar_info = converted
                lunar_override = (int(converted["year"]), int(converted["month"]),
                                  int(converted["day"]), bool(converted["is_leap"]))
            if args.year_branch:
                year_branch_override = parse_year_branch(args.year_branch)
            calendar = _calendar_from_args(args, lunar_override, year_branch_override)
            cast = cast_by_time(int(calendar["year_branch_num"]),
                                int(lunar_info["month"]), int(lunar_info["day"]),
                                int(calendar["hour_branch_num"]))
            method = "time-lunar" if args.lunar else "time-solar"

        elif args.command == "num":
            calendar = _calendar_from_args(args)
            cast = cast_by_numbers(args.numbers)
            method = "num3" if len(args.numbers) == 3 else "num2"

        elif args.command == "text":
            calendar = _calendar_from_args(args)
            cast = cast_by_text(args.text, int(calendar["hour_branch_num"]))
            method = "text-char-count"

        elif args.command == "hex":
            calendar = _calendar_from_args(args)
            cast = cast_by_hex(args.upper, args.lower, args.moving)
            method = "given-hexagram"

        else:
            parser.print_help()
            return 1

        result = paipan(
            upper=int(cast["upper"]),
            lower=int(cast["lower"]),
            moving=int(cast["moving"]),
            cast_detail=cast["detail"],
            method=method,
            question=args.question,
            calendar=calendar,
        )
        if cast.get("note"):
            result["cast"]["note"] = cast["note"]

        if args.json:
            print(json.dumps(build_envelope(result), ensure_ascii=False, indent=1))
        else:
            print(render_text(result))
        return 0

    except DataBaseError as error:
        print("数据错误: {}".format(error), file=sys.stderr)
        return 1
    except ValueError as error:
        print("参数错误: {}".format(error), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())