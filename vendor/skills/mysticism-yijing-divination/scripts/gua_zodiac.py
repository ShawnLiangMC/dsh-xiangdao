#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生肖地支速查引擎（v2.2.0）。

职责：按地支、生肖或公历年份查询生肖地支关系，输出六合、三合、三会、相冲、相害、
相刑清单，并给出五行生我、我生、克我、我克、比和五类分布。

数据底座：references/gua-zodiac.json（十二地支与生肖、五行、方位、时辰、六类关系）、
references/gua-spring-festival.json（1900 至 2100 年春节公历日期）。
关系对称性由数据构造保证：六合、六冲、六害为双向两支；三合、三会为三支成局；
三刑中寅巳申、丑戌未、子卯为互刑，辰午酉亥为自刑。

春节口径（查表优先）
--------------------
本脚本不自带农历引擎。农历正月初一（春节）优先查表，取
references/gua-spring-festival.json，该表覆盖 1900 至 2100 年共 201 年逐年可查。

表外年份退回天文近似。历史缺陷与根因（已修）：

- 旧规则「冬至之后第二个朔日为正月初一」在 1900 至 2100 年间有 6 年与农历表不符：
  1901、1920、1985、1996、2015 各差 30 天，1916 差 1 天。根因是该近似以冬至的力学时
  瞬间做比较，遇到与冬至同日或紧邻的朔日时月序整体错位一个月。
- 修正后的天文规则为：含冬至之月为农历十一月，正月为十一月之后的第二个月
  （按北京日期比较，取冬至当日或之前最近的朔，序数加 2）。该规则在表内年份仍有
  2 个边界年（1916 差 1 天、2099 差 30 天）与农历表不符，故表外年份一律标注为近似值。

查表与天文近似是两套独立方法，本脚本在表内年份同时核对二者，表外年份只给近似值并
在输出中标注。需要精确到日的农历换算（如月建、日柱）请交由带农历数据表的排盘脚本处理。

用法
----
    python3 zodiac.py --year 1990            # 该公历年春节后的年支
    python3 zodiac.py --branch 寅            # 按地支查
    python3 zodiac.py --zodiac 虎            # 按生肖查
    python3 zodiac.py --year 1990 --json      # 统一 JSON 信封

输出：与该地支六合、三合、三会、相冲、相害、相刑的地支清单（六合三合在前，
五行生克在后），并给出五行的生我、我生、克我、我克、比和分类。

错误处理：非法地支、生肖或年份抛 ValueError 并给中文提示；CLI 退出码 2。
纯 Python 标准库，python3 运行。
"""

import argparse
import json
import math
import sys
from datetime import date
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
# v3 起数据文件按注册表命名规则加模块前缀：zodiac.json -> gua-zodiac.json，
# spring-festival.json -> gua-spring-festival.json。内容逐字节未改，仅改文件名。
DATA_PATH = SCRIPT_DIR.parent / "references" / "gua-zodiac.json"
SPRING_DATA_PATH = SCRIPT_DIR.parent / "references" / "gua-spring-festival.json"

ENGINE_NAME = "zodiac"
ENGINE_VERSION = "2.2.0"
SCHEMA_VERSION = "1.0"
DISCLAIMER = (
    "生肖地支关系为传统文化参考口径，用于辅助理解人物属性与时令方位；"
    "不构成医疗、法律、投资、婚姻等专业建议，重大决策请结合现实理性判断。"
)
APPROX_NOTE = (
    "年支以农历正月初一（春节）为界，春节前出生者归上一地支。"
    "春节日期在 1900 至 2100 年逐年查表得出；表外年份用天文近似，存在朔月错位可能，仅供估算。"
)
TABLE_NOTE = "春节日期取自 references/gua-spring-festival.json 查表，逐年可查，非近似值。"

BRANCH_ORDER = ["子", "丑", "寅", "卯", "辰", "巳", "午", "未", "申", "酉", "戌", "亥"]
ZODIAC_OF_BRANCH = {
    "子": "鼠", "丑": "牛", "寅": "虎", "卯": "兔", "辰": "龙", "巳": "蛇",
    "午": "马", "未": "羊", "申": "猴", "酉": "鸡", "戌": "狗", "亥": "猪",
}
BRANCH_OF_ZODIAC = {value: key for key, value in ZODIAC_OF_BRANCH.items()}
BRANCH_SET = frozenset(ZODIAC_OF_BRANCH)
ZODIAC_SET = frozenset(BRANCH_OF_ZODIAC)

# 关系类目：展示顺序为合、局、会、冲、害、刑，与 meta.priority 的力度次序一致
RELATION_FIELDS = ("liuhe", "sanhe", "sanhui", "liuchong", "liuhai", "xing")
RELATION_LABEL = {
    "liuhe": "六合",
    "sanhe": "三合",
    "sanhui": "三会",
    "liuchong": "六冲",
    "liuhai": "六害",
    "xing": "三刑",
}
# 五行关系类目
WUXING_CATEGORY_LABEL = {
    "bihe": "比和",
    "sheng_wo": "生我",
    "wo_sheng": "我生",
    "ke_wo": "克我",
    "wo_ke": "我克",
}

# 支持区间：春节日期表覆盖范围（表内查表，表外天文近似）
MIN_YEAR = 1900
MAX_YEAR = 2100
# 允许查询的范围（含表外近似年份）
MIN_SUPPORT_YEAR = 1600
MAX_SUPPORT_YEAR = 2200

# Meeus 朔望月公式常量
_RAD = math.pi / 180.0
_SYNODIC = 29.530588861
_JDE0_NEW_MOON = 2451550.09766
_JD_EPOCH_1970 = 2440587.5
_ORDINAL_1970 = 719163
_BEIJING_OFFSET = 8.0 / 24.0


def load_data(path=None):
    """加载生肖地支数据底座；文件缺失或损坏时抛 ValueError。"""
    target = Path(path) if path else DATA_PATH
    try:
        with open(target, encoding="utf-8") as handle:
            payload = json.load(handle)
    except OSError as exc:
        raise ValueError("生肖数据文件无法读取：{}；请确认 references/gua-zodiac.json 存在".format(target.name))
    except json.JSONDecodeError:
        raise ValueError("生肖数据文件格式损坏：{}；请从发布包恢复该文件".format(target.name))
    if not isinstance(payload, dict) or not payload.get("twelve"):
        raise ValueError("生肖数据文件缺少 twelve 数组；请从发布包恢复该文件")
    return payload


def _new_moon_jde(k):
    """Meeus 朔望月公式（含主要周期改正），返回第 k 次朔的力学时儒略日。

    Args:
        k: 整数历元序号，0 对应 2000 年 1 月的朔。

    Returns:
        float: 力学时儒略日。
    """
    t = k / 1236.85
    jde = (_JDE0_NEW_MOON + _SYNODIC * k + 0.00015437 * t ** 2
           - 0.000000150 * t ** 3 + 0.00000000073 * t ** 4)
    e = 1 - 0.002516 * t - 0.0000074 * t ** 2
    m = 2.5534 + 29.10535670 * k - 0.0000014 * t ** 2 - 0.00000011 * t ** 3
    mp = (201.5643 + 385.81693528 * k + 0.0107582 * t ** 2
          + 0.00001238 * t ** 3 - 0.000000058 * t ** 4)
    f = (160.7108 + 390.67050284 * k - 0.0016118 * t ** 2
         - 0.00000227 * t ** 3 + 0.000000011 * t ** 4)
    omega = 124.7746 - 1.56375588 * k + 0.0020672 * t ** 2 + 0.00000215 * t ** 3

    def wave(angle, coefficient):
        return coefficient * math.sin(angle * _RAD)

    correction = (
        wave(mp, -0.40720) + wave(m, 0.17241 * e) + wave(2 * mp, 0.01608)
        + wave(2 * f, 0.01039) + wave(mp - m, 0.00739 * e) + wave(mp + m, -0.00514 * e)
        + wave(2 * m, 0.00208 * e ** 2) + wave(mp - 2 * f, -0.00111)
        + wave(mp + 2 * f, -0.00057) + wave(2 * mp + m, 0.00056 * e)
        + wave(3 * mp, -0.00042) + wave(m + 2 * f, 0.00042 * e)
        + wave(m - 2 * f, 0.00038 * e) + wave(2 * mp - m, -0.00024 * e)
        + wave(omega, -0.00017) + wave(mp + 2 * m, -0.00007)
        + wave(2 * mp - 2 * f, 0.00004) + wave(3 * m, 0.00004)
        + wave(mp + m - 2 * f, 0.00003) + wave(2 * mp + 2 * f, 0.00003)
        - wave(mp + m + 2 * f, 0.00003) + wave(mp - m + 2 * f, 0.00003)
        - wave(mp - m - 2 * f, 0.00002) - wave(3 * mp + m, 0.00002)
        + wave(4 * mp, 0.00002))
    return jde + correction


def _jd_to_date(jd):
    """力学时儒略日转北京时间日期。"""
    ordinal = int(math.floor(jd + _BEIJING_OFFSET - _JD_EPOCH_1970)) + _ORDINAL_1970
    return date.fromordinal(ordinal)


def _ordinal_to_jd(day_ordinal):
    """date.toordinal() 还原为该日 00:00 UT 的儒略日。"""
    return day_ordinal - _ORDINAL_1970 + _JD_EPOCH_1970


def _load_spring_table(path=None):
    """加载春节日期表；文件缺失或损坏时抛 ValueError。"""
    target = Path(path) if path else SPRING_DATA_PATH
    try:
        with open(target, encoding="utf-8") as handle:
            payload = json.load(handle)
    except OSError:
        raise ValueError("春节日期表无法读取：{}；请确认 references/gua-spring-festival.json 存在".format(
            target.name))
    except json.JSONDecodeError:
        raise ValueError("春节日期表格式损坏：{}；请用 gen_spring_festival.py 重新生成".format(
            target.name))
    springs = payload.get("springs") if isinstance(payload, dict) else None
    if not isinstance(springs, dict) or not springs:
        raise ValueError("春节日期表缺少 springs 映射；请用 gen_spring_festival.py 重新生成")
    return springs


def spring_festival_astronomic(year):
    """天文近似算春节（不含冬至之月为十一月，正月为十一月之后第二个月）。

    用于查表范围外或查表与近似交叉核对。规则要点：以北京日期比较，
    取冬至当日或之前最近的一个朔为十一月朔，正月为其后第二个朔。
    旧规则「冬至之后第二个朔」以冬至力学时瞬间比较，逢同日或紧邻朔日会错位一月。

    Args:
        year: 公历年。

    Returns:
        date: 推算出的春节日期（近似值）。
    """
    solstice_date = date(year - 1, 12, 22)
    solstice = _ordinal_to_jd(solstice_date.toordinal())
    k = math.floor((solstice - _JDE0_NEW_MOON) / _SYNODIC)
    # 回退到冬至当日或之前（含当日）最近的一个朔，即十一月朔
    while _jd_to_date(_new_moon_jde(k)) > solstice_date:
        k -= 1
    while _jd_to_date(_new_moon_jde(k + 1)) <= solstice_date:
        k += 1
    return _jd_to_date(_new_moon_jde(k + 2))


def spring_festival(year, table=None):
    """推算该公历年的农历正月初一。

    查表范围内（1900 至 2100）取 spring-festival.json 的逐条记录；
    范围外退回天文近似，并在返回值中标注为近似。

    Args:
        year: 公历年。
        table: 已加载的春节日期表，None 表示内部加载。

    Returns:
        tuple[date, bool, bool]: (春节日期, 是否在查表范围内, 是否为查表值)。

    Raises:
        ValueError: 年份不是 4 位正整数，或表内年份缺记录。
    """
    if isinstance(year, bool) or not isinstance(year, int):
        raise ValueError("年份须为 4 位正整数，收到：{}".format(repr(year)))
    if not MIN_SUPPORT_YEAR <= year <= MAX_SUPPORT_YEAR:
        raise ValueError("年份须为 {} 至 {} 之间的整数，收到：{}".format(
            MIN_SUPPORT_YEAR, MAX_SUPPORT_YEAR, year))
    springs = _load_spring_table() if table is None else table
    if MIN_YEAR <= year <= MAX_YEAR:
        iso = springs.get(str(year))
        if not iso:
            raise ValueError("春节日期表缺少 {} 年记录；请用 gen_spring_festival.py 重新生成".format(year))
        try:
            return date.fromisoformat(str(iso)), True, True
        except ValueError:
            raise ValueError("春节日期表中 {} 年记录格式非法：{}".format(year, iso))
    return spring_festival_astronomic(year), False, False


def year_branch(year, table=None):
    """由公历年推年支（春节后为该年支，春节前归上一地支）。

    Args:
        year: 公历年。
        table: 已加载的春节日期表，None 表示内部加载。

    Returns:
        dict: 含 year / spring_festival / spring_source / branch / zodiac / ganzhi /
              boundary_note / note。
    """
    spring, in_table, from_table = spring_festival(year, table)
    # 年支序号：1984 年为甲子年，与公历年序同余
    branch = BRANCH_ORDER[(year - 1984) % 12]
    ganzhi_gan = "甲乙丙丁戊己庚辛壬癸"[(year - 1984) % 10]
    previous = BRANCH_ORDER[(year - 1 - 1984) % 12]
    if from_table:
        note = TABLE_NOTE
        source = "table"
    else:
        note = ("年份 {} 超出春节日期查表范围 {} 至 {}，春节日期为天文近似值，"
                "存在朔月错位可能，年支归属请人工复核。".format(
                    year, MIN_YEAR, MAX_YEAR))
        source = "astronomic-approx"
    return {
        "year": year,
        "spring_festival": spring.isoformat(),
        "spring_source": source,
        "spring_in_table_range": in_table,
        "branch": branch,
        "zodiac": ZODIAC_OF_BRANCH[branch],
        "ganzhi": ganzhi_gan + branch,
        "boundary_note": "春节（{}）前出生者年支归 {}（{}）".format(
            spring.isoformat(), previous, ZODIAC_OF_BRANCH[previous]),
        "note": note,
    }


def normalize_branch(value):
    """规整地支入参，支持「子」「子年」「地支：子」等写法。

    Raises:
        ValueError: 不是可识别的地支。
    """
    if not isinstance(value, str):
        raise ValueError("地支须为字符串，收到：{}".format(type(value).__name__))
    text = value.strip().replace("：", "").replace(":", "").strip()
    for prefix in ("地支", "年支"):
        if text.startswith(prefix) and text != prefix:
            text = text[len(prefix):]
            break
    for suffix in ("地支", "年支", "年"):
        if text.endswith(suffix) and text != suffix:
            text = text[:-len(suffix)]
            break
    text = text.strip()
    if text in BRANCH_SET:
        return text
    if text in ZODIAC_SET:
        raise ValueError("收到的是生肖「{}」，请改用 --branch 传地支（{}）".format(
            text, "、".join(BRANCH_ORDER)))
    raise ValueError("无法识别地支：{}；合法地支为{}".format(
        value.strip(), "、".join(BRANCH_ORDER)))


def normalize_zodiac(value):
    """规整生肖入参，支持「虎」「虎年」「生肖：虎」等写法。

    Raises:
        ValueError: 不是可识别的生肖。
    """
    if not isinstance(value, str):
        raise ValueError("生肖须为字符串，收到：{}".format(type(value).__name__))
    text = value.strip().replace("：", "").replace(":", "").strip()
    for prefix in ("生肖", "属"):
        if text.startswith(prefix) and text != prefix:
            text = text[len(prefix):]
            break
    for suffix in ("生肖", "年"):
        if text.endswith(suffix) and text != suffix:
            text = text[:-len(suffix)]
            break
    text = text.strip()
    if text in ZODIAC_SET:
        return BRANCH_OF_ZODIAC[text]
    if text in BRANCH_SET:
        raise ValueError("收到的是地支「{}」，请改用 --zodiac 传生肖（{}）".format(
            text, "、".join(ZODIAC_OF_BRANCH[branch] for branch in BRANCH_ORDER)))
    raise ValueError("无法识别生肖：{}；合法生肖为{}".format(
        value.strip(), "、".join(ZODIAC_OF_BRANCH[branch] for branch in BRANCH_ORDER)))


def find_entry(data, branch):
    """按地支取 twelve 数组中的一条记录。

    Raises:
        ValueError: 数据底座缺该地支记录。
    """
    for item in data["twelve"]:
        if item.get("branch") == branch:
            return item
    raise ValueError("生肖数据文件缺少地支「{}」记录；请从发布包恢复该文件".format(branch))


def relation_view(entry, data):
    """取该地支的六类关系清单，按合、局、会、冲、害、刑排序。

    Args:
        entry: twelve 数组中的一条记录。
        data: 数据底座整体。

    Returns:
        list[dict]: 每项含 field / label / branches / group / note。
    """
    groups = data.get("relations", {})
    out = []
    for field in RELATION_FIELDS:
        branches = list(entry.get(field, []))
        if not branches:
            continue
        group = ""
        note = ""
        if field == "sanhe":
            group = entry.get("sanhe_group", "")
            note = "三合成局，局气为{}".format(entry.get("sanhe_element", ""))
        elif field == "sanhui":
            group = entry.get("sanhui_group", "")
            note = "三会成方局，用于定方位与大势"
        elif field == "xing":
            group = entry.get("xing_group", "")
            note = entry.get("xing_note", "")
        out.append({
            "field": field,
            "label": RELATION_LABEL[field],
            "branches": branches,
            "group": group,
            "note": note,
        })
    return out


def wuxing_profile(branch, data):
    """给出该地支五行的生我、我生、克我、我克、比和五类地支分布。

    Args:
        branch: 地支。
        data: 数据底座整体。

    Returns:
        dict: 含 wuxing / category / group / note。
    """
    table = data.get("wuxing", {})
    sheng_map = table.get("sheng_map", {})
    ke_map = table.get("ke_map", {})
    group = table.get("group", {})
    wuxing = ZODIAC_WUXING.get(branch, "")
    category = {
        "bihe": wuxing,
        "sheng_wo": _inverse(sheng_map, wuxing),
        "wo_sheng": sheng_map.get(wuxing, ""),
        "ke_wo": _inverse(ke_map, wuxing),
        "wo_ke": ke_map.get(wuxing, ""),
    }
    return {
        "wuxing": wuxing,
        "category": category,
        "category_label": dict(WUXING_CATEGORY_LABEL),
        "group": {key: list(value) for key, value in group.items()},
        "note": table.get("note", ""),
    }


def _inverse(mapping, key):
    """求生克映射的反查：给定「A 生 B」求「生 A 者」。

    Raises:
        ValueError: 映射缺该键。
    """
    for source, target in mapping.items():
        if target == key:
            return source
    raise ValueError("五行生克映射缺少「{}」项；请从发布包恢复数据底座".format(key))


def query(data, branch):
    """查询单个地支的完整信息。

    Args:
        data: 数据底座。
        branch: 地支。

    Returns:
        dict: 含 branch / zodiac / wuxing / direction / hour_range / relations / wuxing_profile。
    """
    entry = find_entry(data, branch)
    return {
        "branch": branch,
        "zodiac": entry.get("zodiac", ""),
        "wuxing": entry.get("wuxing", ""),
        "wuxing_hui": entry.get("wuxing_hui", ""),
        "direction": entry.get("direction", ""),
        "hour_range": entry.get("hour_range", ""),
        "hour_start": entry.get("hour_start", ""),
        "hour_end": entry.get("hour_end", ""),
        "relations": relation_view(entry, data),
        "wuxing_profile": wuxing_profile(branch, data),
    }


def build_envelope(data, branch, query_input, source):
    """组装统一 JSON 信封。"""
    return {
        "engine": ENGINE_NAME,
        "engine_version": ENGINE_VERSION,
        "schema_version": SCHEMA_VERSION,
        "question": "生肖地支速查：{}".format(branch),
        "method": source,
        "timestamp": date.today().isoformat(),
        "result": query(data, branch),
        "source": {
            "input": query_input,
            "input_kind": source,
            "approx_note": APPROX_NOTE,
        },
        "disclaimer": DISCLAIMER,
    }


def render_text(envelope, year_info=None):
    """渲染文本输出。"""
    result = envelope["result"]
    lines = ["=" * 60]
    if year_info:
        label = "春节（查表）" if year_info.get("spring_in_table_range") else "春节（近似）"
        lines.append("年份：{}（{}）".format(
            year_info["year"], "{}年（{}）".format(year_info["ganzhi"], year_info["zodiac"])))
        lines.append("{}：{}".format(label, year_info["spring_festival"]))
        lines.append("年支分界：{}".format(year_info["boundary_note"]))
        lines.append("=" * 60)
    lines.append("地支 {}　生肖 {}　五行 {}".format(
        result["branch"], result["zodiac"], result["wuxing"]))
    lines.append("方位：{}　时辰：{}".format(result["direction"], result["hour_range"]))
    lines.append("")
    lines.append("【地支关系】六合、三合、三会在前，冲、害、刑在后")
    for item in result["relations"]:
        detail = "（{}）".format(item["group"]) if item["group"] else ""
        lines.append("  {}：{}{}".format(
            item["label"], "、".join(item["branches"]), detail))
        if item["note"]:
            lines.append("      {}".format(item["note"]))
    lines.append("")
    profile = result["wuxing_profile"]
    lines.append("【五行分布】以{}（{}）为我".format(profile["wuxing"], result["branch"]))
    lines.append("| 类别 | 五行 | 地支 |")
    lines.append("|---|---|---|")
    for key in ("sheng_wo", "wo_sheng", "ke_wo", "wo_ke", "bihe"):
        wuxing = profile["category"][key]
        members = profile["group"].get(wuxing, [])
        lines.append("| {} | {} | {} |".format(
            profile["category_label"][key], wuxing, "、".join(members) if members else "—"))
    lines.append("")
    lines.append("口径说明：六合与三合优先于普通五行生克。")
    lines.append(APPROX_NOTE)
    lines.append(DISCLAIMER)
    lines.append("=" * 60)
    return "\n".join(lines)


# 地支五行（与数据底座 twelve 字段同源，此处为查询时的快速索引）
ZODIAC_WUXING = {
    "子": "水", "丑": "土", "寅": "木", "卯": "木", "辰": "土", "巳": "火",
    "午": "火", "未": "土", "申": "金", "酉": "金", "戌": "土", "亥": "水",
}


def resolve_branch(year=None, branch=None, zodiac=None):
    """三入参解析为单一地支。三个入参互斥，只用其一。

    Args:
        year: 公历年。
        branch: 地支。
        zodiac: 生肖。

    Returns:
        tuple[str, dict | None]: (地支, 年份信息或 None)。

    Raises:
        ValueError: 未给入参、给了多个入参、或入参非法。
    """
    given = [name for name, value in
             (("year", year), ("branch", branch), ("zodiac", zodiac)) if value is not None]
    if not given:
        raise ValueError("请三选一传入查询入口：--year 年份、--branch 地支、--zodiac 生肖")
    if len(given) > 1:
        raise ValueError("三个入参互斥，本次收到 {} 个：{}；请只传其一".format(len(given), "、".join(given)))
    if year is not None:
        if isinstance(year, bool) or not isinstance(year, int):
            raise ValueError("年份须为整数，收到：{}".format(repr(year)))
        info = year_branch(year)
        return info["branch"], info
    if branch is not None:
        return normalize_branch(branch), None
    return normalize_zodiac(zodiac), None


def main(argv=None):
    """CLI 入口，返回进程退出码。"""
    parser = argparse.ArgumentParser(
        description="生肖地支速查：按年份、地支或生肖查询六合三合三会六冲六害三刑与五行生克",
        epilog=APPROX_NOTE,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--year", type=int, default=None,
                        help="公历年 {} 至 {}。年支以春节（农历正月初一）为界，"
                             "春节前出生者归上一地支。{} 至 {} 年查表得出，"
                             "范围外为天文近似值".format(
                                 MIN_SUPPORT_YEAR, MAX_SUPPORT_YEAR, MIN_YEAR, MAX_YEAR))
    parser.add_argument("--branch", default=None,
                        help="地支，{} 之一".format("、".join(BRANCH_ORDER)))
    parser.add_argument("--zodiac", default=None,
                        help="生肖，鼠牛虎兔龙蛇马羊猴鸡狗猪 之一")
    parser.add_argument("--json", action="store_true", help="输出统一 JSON 信封")
    args = parser.parse_args(argv)

    data = load_data()
    try:
        branch, year_info = resolve_branch(year=args.year, branch=args.branch, zodiac=args.zodiac)
        source = ("year" if args.year is not None
                  else "branch" if args.branch is not None else "zodiac")
        query_input = args.year if source == "year" else (args.branch or args.zodiac)
        envelope = build_envelope(data, branch, query_input, source)
    except ValueError as exc:
        print("错误：{}".format(exc), file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps(envelope, ensure_ascii=False, indent=1))
    else:
        print(render_text(envelope, year_info))
    return 0


if __name__ == "__main__":
    sys.exit(main())