#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""meihua-yishu-divination 子技能自检（P0 发布门禁）。

检查项：
  S0  数据底座形态守卫（随包副本存在，且为引擎实际读取路径）
  S1  起卦四法基本路径（time / num 三数 / num 两数 / text / hex）
  S2  体用铁律 384 组（64 卦 × 6 个动爻位置，含变卦体卦不变）
  S3  五行生克与旺衰完备性
  S4  农历往返抽样（1900-2100，覆盖闰月年）
  S5  日柱与旬空锚点（含 1900-01-31、2000-01-01、2026-10-13、2100-12-31）
  S6  CLI 冒烟（三个子命令、--json 信封、--day-boundary 行为差异）
  S7  与数据底座一致性（本技能排出的卦名与卦序按seq 全覆盖）
  S8  日柱核准铁律文本一致性（SKILL.md 推理链含核准日柱且顺序居首 / 要求取自
      calendar.day_ganzhi 与 xunkong.branches / 解卦指南日柱先核准章 / 引擎输出确有这两个字段）

用法：PYTHONDONTWRITEBYTECODE=1 python3 selftest.py   全部通过退出码 0

S7 的比对基准直接取引擎实际读取的那份底座，源码树形态与单独安装形态共用
同一套代码。底座缺失时引擎在导入阶段抛 DataBaseError，本自检捕获后记
S0.1 失败并以退出码 1 结束，不抛栈，便于直接看出处置方向。
"""

import json
import subprocess
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
# v3 扁平布局：本文件位于 <包根>/scripts/，故 SCRIPT_DIR.parent 即包根。
PACKAGE_DIR = SCRIPT_DIR.parent
sys.path.insert(0, str(SCRIPT_DIR))

results = []

try:
    import meihua_meihua as mh  # noqa: E402
    IMPORT_ERROR = ""
except Exception as error:  # noqa: E402  底座缺失时引擎抛 DataBaseError
    mh = None
    IMPORT_ERROR = "{}: {}".format(type(error).__name__, error)

# S7 比对基准：直接取引擎实际读取的路径，与引擎共用同一套候选顺序
# （本地副本优先、兄弟目录回退），因此单独安装时S7 仍拿本地副本比对，
# 不会与引擎读到不同的文件。
DATA_CANDIDATES = tuple(mh.DATA_CANDIDATES) if mh else ()
DATA_PATH = mh.DATA_PATH if mh else (DATA_CANDIDATES[0] if DATA_CANDIDATES else None)
CLI = SCRIPT_DIR / "meihua_meihua.py"
ENV = {"PYTHONDONTWRITEBYTECODE": "1", "PATH": "/usr/bin:/bin"}

# 固定时间戳，保证自检可复现（不依赖当前时间）
FIXED_SOLAR = (2026, 10, 13)
FIXED_HOUR = 15

# S8 日柱核准铁律：推理链固定顺序的六个环节
DAY_CHAIN_STEPS = (
    "核准日柱", "定旬空", "定用神与体用", "判旺衰", "判空破", "定终级",
)

# S8 文本一致性校验所用文档（路径一律相对 __file__ 解析）
SKILL_MD = PACKAGE_DIR / "SKILL.md"
GUIDE_MD = PACKAGE_DIR / "references" / "meihua-interpretation-guide.md"


def read_own_doc(path):
    """读取本技能内的文档；不可读时返回空串，由断言给出失败。

    这两个文件随包发布，独立安装形态下同样可达，故不用跳过机制：
    读不到即判失败，避免门禁被静默跳过。

    Args:
        path: 文档的 Path 对象。

    Returns:
        str: 文件文本；读取失败时返回空串。
    """
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return ""


def check(name, ok, detail=""):
    """记录并打印一条检查结果。

    Args:
        name: 检查项名称
        ok: 是否通过
        detail: 失败时的补充说明
    """
    results.append((name, ok, detail))
    status = "通过" if ok else "失败"
    print("  [{}] {}{}".format(status, name, "：{}".format(detail) if detail and not ok else ""))


def build_calendar_default(hour=FIXED_HOUR, **kwargs):
    """以固定公历时间组装历法，避免自检随运行时刻漂移。"""
    return mh.build_calendar(
        solar_year=FIXED_SOLAR[0],
        solar_month=FIXED_SOLAR[1],
        solar_day=FIXED_SOLAR[2],
        hour=hour,
        **kwargs
    )


def s1_casting_paths():
    """S1 起卦四法基本路径：卦名、动爻、体用定位逐项核对。"""
    print("-" * 62)
    print("S1 起卦四法基本路径")

    calendar = build_calendar_default()
    time_cast = mh.cast_by_time(
        int(calendar["year_branch_num"]),
        int(calendar["lunar"]["month"]),
        int(calendar["lunar"]["day"]),
        int(calendar["hour_branch_num"]),
    )
    time_result = mh.paipan(
        upper=int(time_cast["upper"]), lower=int(time_cast["lower"]),
        moving=int(time_cast["moving"]), cast_detail=time_cast["detail"],
        method="time-solar", question="自检：时间起卦", calendar=calendar,
        timestamp="2026-10-13 15:00:00",
    )
    # 固定时间 2026-10-13 15 时（申时序数 9）：农历丙午年九月初四，年支午序数 7
    # 上卦 =（7 + 9 + 4）% 8 = 4 → 震；下卦 =（7 + 9 + 4 + 9）% 8 = 5 → 巽
    # 动爻 =（7 + 9 + 4 + 9）% 6 = 5 → 第 5 爻（上卦）
    check("S1.1 时间起卦本卦为雷风恒",
          time_result["ben_gua"]["name"] == "恒",
          "实际 {}".format(time_result["ben_gua"]["name"]))
    check("S1.2 时间起卦动爻为第 5 爻",
          time_result["moving_line"] == 5,
          "实际第 {} 爻".format(time_result["moving_line"]))
    check("S1.3 时间起卦体用定位为巽体震用",
          time_result["ti_yong"]["ti_name"] == "巽"
          and time_result["ti_yong"]["yong_name"] == "震",
          "实际 {}体{}用".format(
              time_result["ti_yong"]["ti_name"], time_result["ti_yong"]["yong_name"]))
    check("S1.4 时间起卦互卦为泽天夬",
          time_result["hu_gua"]["name"] == "夬",
          "实际 {}".format(time_result["hu_gua"]["name"]))

    num3 = mh.cast_by_numbers([17, 8, 5])
    num3_result = mh.paipan(
        upper=num3["upper"], lower=num3["lower"], moving=num3["moving"],
        cast_detail=num3["detail"], method="num3", calendar=calendar,
    )
    check("S1.5 三数起卦（17 8 5）本卦为天地否",
          num3_result["ben_gua"]["name"] == "否" and num3_result["moving_line"] == 5,
          "实际 {} 第{}爻".format(
              num3_result["ben_gua"]["name"], num3_result["moving_line"]))
    check("S1.6 三数起卦体用定位为坤体乾用（动爻在上卦）",
          num3_result["ti_yong"]["ti_name"] == "坤"
          and num3_result["ti_yong"]["yong_name"] == "乾",
          "实际 {}体{}用".format(
              num3_result["ti_yong"]["ti_name"], num3_result["ti_yong"]["yong_name"]))

    num2 = mh.cast_by_numbers([17, 8])
    num2_result = mh.paipan(
        upper=num2["upper"], lower=num2["lower"], moving=num2["moving"],
        cast_detail=num2["detail"], method="num2", calendar=calendar,
    )
    check("S1.7 两数起卦（17 8）动爻为第 1 爻",
          num2_result["moving_line"] == 1 and num2_result["ben_gua"]["name"] == "否",
          "实际 {} 第{}爻".format(
              num2_result["ben_gua"]["name"], num2_result["moving_line"]))
    check("S1.8 两数起卦体用定位为乾体坤用（动爻在下卦）",
          num2_result["ti_yong"]["ti_name"] == "乾"
          and num2_result["ti_yong"]["yong_name"] == "坤",
          "实际 {}体{}用".format(
              num2_result["ti_yong"]["ti_name"], num2_result["ti_yong"]["yong_name"]))

    text_cast = mh.cast_by_text("今日出行吉否", int(calendar["hour_branch_num"]))
    text_result = mh.paipan(
        upper=text_cast["upper"], lower=text_cast["lower"], moving=text_cast["moving"],
        cast_detail=text_cast["detail"], method="text-char-count", calendar=calendar,
    )
    check("S1.9 文字起卦（6 字、申时序数 9）本卦为水山蹇",
          text_result["ben_gua"]["name"] == "蹇" and text_result["moving_line"] == 3,
          "实际 {} 第{}爻".format(
              text_result["ben_gua"]["name"], text_result["moving_line"]))
    check("S1.10 文字起卦输出口径说明",
          "简化法" in text_cast["note"] and "笔画" in text_cast["note"])

    hex_cast = mh.cast_by_hex(1, 5, 3)
    hex_result = mh.paipan(
        upper=hex_cast["upper"], lower=hex_cast["lower"], moving=hex_cast["moving"],
        cast_detail=hex_cast["detail"], method="given-hexagram", calendar=calendar,
    )
    check("S1.11 直接给卦（乾上巽下）本卦为天风姤",
          hex_result["ben_gua"]["name"] == "姤",
          "实际 {}".format(hex_result["ben_gua"]["name"]))
    check("S1.12 直接给卦体用定位为乾体巽用，变卦用坎",
          hex_result["ti_yong"]["ti_name"] == "乾"
          and hex_result["ti_yong"]["yong_name"] == "巽"
          and hex_result["ti_yong"]["bian_yong_name"] == "坎",
          "实际 {}体{}用变{}".format(
              hex_result["ti_yong"]["ti_name"], hex_result["ti_yong"]["yong_name"],
              hex_result["ti_yong"]["bian_yong_name"]))
    check("S1.13 五卦结构齐备",
          all(text_result[key]["name"] for key in
              ("ben_gua", "hu_gua", "bian_gua", "cuo_gua", "zong_gua")))

    # 余数为 0 的取法：卦数取 8、动爻取 6
    zero_upper = mh.cast_by_numbers([8, 16, 12])
    check("S1.14 余数为 0 时卦数取 8、动爻取 6",
          zero_upper["upper"] == 8 and zero_upper["lower"] == 8
          and zero_upper["moving"] == 6,
          "实际 上{} 下{} 动{}".format(
              zero_upper["upper"], zero_upper["lower"], zero_upper["moving"]))


def s2_ti_yong_law():
    """S2 体用铁律 384 组：64 卦 × 6 个动爻位置。"""
    print("-" * 62)
    print("S2 体用铁律 384 组（64 卦 × 6 动爻）")

    bad_use = []
    bad_ti = []
    bad_bian_ti = []
    bad_bian_yong = []
    total = 0

    for upper in range(1, 9):
        for lower in range(1, 9):
            lines = mh.lines_from_trigrams(upper, lower)
            ben = mh.gua_from_lines(lines)
            for moving in range(1, 7):
                total += 1
                result = mh.ti_yong(lines, moving)
                moving_gua = mh.trigram_of_position(lines, moving)
                still_gua = ben["upper"] if moving <= 3 else ben["lower"]
                bian = mh.gua_from_lines(mh.bian_gua(lines, moving))
                bian_still = bian["upper"] if moving <= 3 else bian["lower"]

                if result["yong_name"] != moving_gua:
                    bad_use.append((upper, lower, moving))
                if result["ti_name"] != still_gua:
                    bad_ti.append((upper, lower, moving))
                if result["bian_ti_name"] != bian_still:
                    bad_bian_ti.append((upper, lower, moving))
                if result["bian_ti_name"] != result["ti_name"]:
                    bad_bian_ti.append((upper, lower, moving))
                if result["bian_yong_name"] == result["yong_name"]:
                    bad_bian_yong.append((upper, lower, moving))

    check("S2.1 组合总数为 384", total == 384, "实际 {}".format(total))
    check("S2.2 有动爻者为用（384 组全对）", not bad_use,
          "异常 {} 组，例如 {}".format(len(bad_use), bad_use[:3]))
    check("S2.3 无动爻者为体（384 组全对）", not bad_ti,
          "异常 {} 组，例如 {}".format(len(bad_ti), bad_ti[:3]))
    check("S2.4 变卦中体卦保持不变（384 组全对）", not bad_bian_ti,
          "异常 {} 组，例如 {}".format(len(bad_bian_ti), bad_bian_ti[:3]))
    check("S2.5 变卦中用卦必变（384 组全对）", not bad_bian_yong,
          "异常 {} 组，例如 {}".format(len(bad_bian_yong), bad_bian_yong[:3]))

    # 互卦公式（已知案例对照）
    tai_lines = mh.lines_from_trigrams(8, 1)
    qian_lines = mh.lines_from_trigrams(1, 1)
    kun_lines = mh.lines_from_trigrams(8, 8)
    check("S2.6 互卦公式（泰互归妹、乾互乾、坤互坤）",
          mh.gua_from_lines(mh.hu_gua(tai_lines))["name"] == "归妹"
          and mh.gua_from_lines(mh.hu_gua(qian_lines))["name"] == "乾"
          and mh.gua_from_lines(mh.hu_gua(kun_lines))["name"] == "坤")

    # 错卦全反、综卦倒序
    wrong_cuo = []
    wrong_zong = []
    for upper in range(1, 9):
        for lower in range(1, 9):
            lines = mh.lines_from_trigrams(upper, lower)
            cuo = mh.cuo_gua(lines)
            zong = mh.zong_gua(lines)
            if any(cuo[i] != 1 - lines[i] for i in range(6)):
                wrong_cuo.append((upper, lower))
            if any(zong[i] != lines[5 - i] for i in range(6)):
                wrong_zong.append((upper, lower))
    check("S2.7 错卦六爻全反", not wrong_cuo, "异常 {}".format(wrong_cuo[:3]))
    check("S2.8 综卦六爻倒序", not wrong_zong, "异常 {}".format(wrong_zong[:3]))

    # 泰之错卦为否、否之综卦为泰（正反互证）
    check("S2.9 泰错卦为否、否综卦为泰",
          mh.gua_from_lines(mh.cuo_gua(tai_lines))["name"] == "否"
          and mh.gua_from_lines(mh.zong_gua(mh.lines_from_trigrams(1, 8)))["name"] == "泰")


def s3_wuxing_completeness():
    """S3 五行生克与旺衰完备性。"""
    print("-" * 62)
    print("S3 五行生克与旺衰完备性")

    elements = "金木水火土"

    def follow(mapping, start, steps):
        """沿生克映射走若干步，返回终点的五行。"""
        current = start
        for _ in range(steps):
            current = mapping[current]
        return current

    # 相生闭环：金生水 水生木 木生火 火生土 土生金，走 5 步回到原点
    generate_ok = all(follow(mh.WUXING_GENERATE, item, 5) == item for item in elements)
    check("S3.1 相生五环自洽（金生水水生木木生火火生土土生金）", generate_ok)

    # 相克闭环：金克木 木克土 土克水 水克火 火克金，走 5 步回到原点
    overcome_ok = all(follow(mh.WUXING_OVERCOME, item, 5) == item for item in elements)
    check("S3.2 相克五环自洽（金克木木克土土克水水克火火克金）", overcome_ok)

    # 相生不等于相克
    no_overlap = not any(
        mh.WUXING_GENERATE[a] == b and mh.WUXING_OVERCOME[a] == b
        for a in elements for b in elements
    )
    check("S3.3 相生与相克两两不重叠", no_overlap)

    # 五种体用关系全部可达
    relations = {mh.wuxing_relation(a, b) for a in elements for b in elements}
    expected = {"用生体", "体克用", "体生用", "用克体", "体用比和"}
    check("S3.4 体用关系五种齐备", relations == expected,
          "实际 {}".format(sorted(relations)))

    # 关系方向与生克表一致（逐对核对 25 组）
    bad_direction = []
    for ti in elements:
        for yong in elements:
            relation = mh.wuxing_relation(ti, yong)
            if ti == yong:
                expected_relation = "体用比和"
            elif mh.WUXING_GENERATE[yong] == ti:
                expected_relation = "用生体"
            elif mh.WUXING_GENERATE[ti] == yong:
                expected_relation = "体生用"
            elif mh.WUXING_OVERCOME[yong] == ti:
                expected_relation = "用克体"
            else:
                expected_relation = "体克用"
            if relation != expected_relation:
                bad_direction.append((ti, yong, relation, expected_relation))
    check("S3.5 生克方向逐对一致（25 组）", not bad_direction,
          "异常 {}".format(bad_direction[:3]))

    # 每个月支下五行旺衰五态各出现一次
    bad_wang = []
    for branch in mh.BRANCHES:
        states = sorted(mh.wangshuai_state(item, branch) for item in elements)
        if states != sorted(["旺", "相", "休", "囚", "死"]):
            bad_wang.append((branch, states))
    check("S3.6 十二月支下旺相休囚死各一次", not bad_wang, "异常 {}".format(bad_wang[:3]))

    # 已知旺衰对照：秋（酉）金旺水相土休火囚木死
    autumn = {item: mh.wangshuai_state(item, "酉") for item in elements}
    check("S3.7 秋月（酉）金旺水相土休火囚木死",
          autumn == {"金": "旺", "水": "相", "土": "休", "火": "囚", "木": "死"},
          "实际 {}".format(autumn))
    # 已知旺衰对照：夏（午）火旺土相木休水囚金死
    summer = {item: mh.wangshuai_state(item, "午") for item in elements}
    check("S3.8 夏月（午）火旺土相木休水囚金死",
          summer == {"火": "旺", "土": "相", "木": "休", "水": "囚", "金": "死"},
          "实际 {}".format(summer))

    # 落空逐卦核对：甲寅旬空子丑时坎（配子）与艮（配丑寅）落空
    void_chi_chou = sorted(name for name in mh.GUA_NAME.values()
                           if mh.is_void(name, ["子", "丑"]))
    check("S3.9 甲寅旬空子丑时坎与艮落空", void_chi_chou == ["坎", "艮"],
          "实际 {}".format(void_chi_chou))
    # 甲午旬空辰巳时巽（配辰巳）落空，坎（配子）不落空
    void_chen_si = sorted(name for name in mh.GUA_NAME.values()
                          if mh.is_void(name, ["辰", "巳"]))
    check("S3.10 甲午旬空辰巳时仅巽落空", void_chen_si == ["巽"],
          "实际 {}".format(void_chen_si))


def s4_lunar_roundtrip():
    """S4 农历往返抽样：公历→农历→公历一致。"""
    print("-" * 62)
    print("S4 农历往返抽样（1900-2100）")

    check("S4.1 农历表覆盖 1900 至 2100 年，共 201 项",
          len(mh.LUNAR_INFO) == 201 and mh.LUNAR_MIN_YEAR == 1900
          and mh.LUNAR_MAX_YEAR == 2100,
          "实际 {} 项".format(len(mh.LUNAR_INFO)))
    check("S4.2 起点为 1900-01-31（农历正月初一）",
          mh.solar_to_lunar(1900, 1, 31)["month"] == 1
          and mh.solar_to_lunar(1900, 1, 31)["day"] == 1)
    check("S4.3 压缩表终点为 2101-01-28（末年 354 天无闰月）",
          mh.lunar_last_solar_date() == (2101, 1, 28),
          "实际 {}".format(mh.lunar_last_solar_date()))

    # 春节对照：公历正月初一必须换算为农历正月初一
    spring_festivals = [
        (1949, 1, 29), (1984, 2, 2), (2000, 2, 5), (2020, 1, 25), (2021, 2, 12),
        (2022, 2, 1), (2023, 1, 22), (2024, 2, 10), (2025, 1, 29), (2026, 2, 17),
        (2033, 1, 31), (2050, 1, 23),
    ]
    bad_spring = []
    for year, month, day in spring_festivals:
        lunar = mh.solar_to_lunar(year, month, day)
        if not (lunar["month"] == 1 and lunar["day"] == 1 and not lunar["is_leap"]):
            bad_spring.append((year, month, day, lunar))
    check("S4.4 春节对照（12 个年份均为正月初一）", not bad_spring,
          "异常 {}".format(bad_spring[:3]))

    # 固定抽样序列（可复现，不使用随机数）
    samples = [
        (1900, 1, 31), (1900, 2, 1), (1900, 12, 31),
        (1949, 10, 1), (1970, 1, 1), (1984, 2, 2), (2000, 1, 1), (2000, 2, 29),
        (2017, 6, 24), (2020, 1, 25), (2023, 3, 22), (2024, 2, 10), (2025, 10, 6),
        (2026, 10, 13), (2033, 12, 22), (2044, 2, 2), (2053, 7, 15),
        (2066, 5, 27), (2077, 8, 3), (2088, 6, 11), (2099, 2, 2), (2101, 1, 28),
    ]
    # 每 7 年取一天，铺满 1900-2101
    samples.extend([(year, 6, 15) for year in range(1900, 2102, 7)])

    bad = []
    for year, month, day in samples:
        lunar = mh.solar_to_lunar(year, month, day)
        back = mh.lunar_to_solar(
            lunar["year"], lunar["month"], lunar["day"], lunar["is_leap"])
        if back != (year, month, day):
            bad.append((year, month, day, back))
    check("S4.5 公历农历往返一致（{} 个抽样日）".format(len(samples)), not bad,
          "异常 {}".format(bad[:3]))

    # 闰月年覆盖：所有含闰月的农历年，闰月首日与末日往返一致
    leap_years = [year for year in range(1900, 2101) if mh.leap_month_of(year) != 0]
    bad_leap = []
    leap_count = 0
    for year in leap_years:
        leap_month = mh.leap_month_of(year)
        for lunar_day in (1, 15, 29):
            if lunar_day > mh.leap_days_of(year):
                continue
            leap_count += 1
            try:
                solar = mh.lunar_to_solar(year, leap_month, lunar_day, True)
                back = mh.solar_to_lunar(*solar)
            except ValueError as error:
                bad_leap.append((year, leap_month, lunar_day, str(error)))
                continue
            if not back["is_leap"] or back["month"] != leap_month or back["day"] != lunar_day:
                bad_leap.append((year, leap_month, lunar_day, back))
    check("S4.6 含闰月的农历年不少于 40 个", len(leap_years) >= 40,
          "实际 {} 个".format(len(leap_years)))
    check("S4.7 闰月日期往返一致（{} 个抽样日）".format(leap_count), not bad_leap,
          "异常 {}".format(bad_leap[:3]))

    # 选定闰月年的具体核对
    check("S4.8 2020 年闰四月初一为 2020-05-23",
          mh.lunar_to_solar(2020, 4, 1, True) == (2020, 5, 23))
    check("S4.9 2023 年闰二月初一为 2023-03-22",
          mh.lunar_to_solar(2023, 2, 1, True) == (2023, 3, 22))
    check("S4.10 2025 年闰六月初一为 2025-07-25",
          mh.lunar_to_solar(2025, 6, 1, True) == (2025, 7, 25))
    check("S4.11 2017 年闰六月初一为 2017-07-23",
          mh.lunar_to_solar(2017, 6, 1, True) == (2017, 7, 23))

    # 农历日序连续性：任一年逐日推进，日序 1..N 恰好覆盖一遍
    bad_sequence = []
    for year in (1900, 1984, 2000, 2020, 2023, 2024, 2025, 2099, 2100):
        seen = set()
        for month_no, is_leap, days in mh.lunar_month_sequence(year):
            for day in range(1, days + 1):
                solar = mh.lunar_to_solar(year, month_no, day, is_leap)
                back = mh.solar_to_lunar(*solar)
                seen.add((back["month"], back["is_leap"], back["day"]))
        expected = mh.lunar_year_days(year)
        if len(seen) != expected:
            bad_sequence.append((year, len(seen), expected))
    check("S4.12 农历日序逐日连续（9 个代表年全覆盖）", not bad_sequence,
          "异常 {}".format(bad_sequence))

    # 越界报错
    boundary_ok = False
    try:
        mh.solar_to_lunar(1900, 1, 30)
    except ValueError:
        try:
            mh.solar_to_lunar(2101, 1, 29)
        except ValueError:
            boundary_ok = True
    check("S4.13 超出表范围时报错", boundary_ok)


def s5_day_ganzhi_anchors():
    """S5 日柱与旬空锚点。日柱一律以脚本输出为准，不凭记忆。"""
    print("-" * 62)
    print("S5 日柱与旬空锚点")

    # 锚点表：以两个独立来源互相印证
    # 甲辰（1900-01-31）、甲戌（1900-01-01）、戊午（2000-01-01）、
    # 庚申（2026-10-13）、丁未（2100-12-31）
    anchors = [
        ((1900, 1, 31), "甲辰", "甲辰旬", ["寅", "卯"]),
        ((2000, 1, 1), "戊午", "甲寅旬", ["子", "丑"]),
        ((2026, 10, 13), "庚申", "甲寅旬", ["子", "丑"]),
        ((2100, 12, 31), "丁未", "甲辰旬", ["寅", "卯"]),
        ((1970, 1, 1), "辛巳", "甲戌旬", ["申", "酉"]),
        ((1949, 10, 1), "甲子", "甲子旬", ["戌", "亥"]),
        ((2024, 2, 10), "甲辰", "甲辰旬", ["寅", "卯"]),
    ]
    bad_name = []
    bad_xun = []
    bad_void = []
    for (year, month, day), day_ganzhi, xun, void in anchors:
        jdn = mh.jdn_from_date(year, month, day)
        index = mh.day_ganzhi_index(jdn)
        if mh.ganzhi_name(index) != day_ganzhi:
            bad_name.append((year, month, day, mh.ganzhi_name(index), day_ganzhi))
        if mh.xun_name(index) != xun:
            bad_xun.append((year, month, day, mh.xun_name(index), xun))
        if mh.xunkong_branches(index) != void:
            bad_void.append((year, month, day, mh.xunkong_branches(index), void))

    check("S5.1 已知日期日柱正确（6 个锚点）", not bad_name, "异常 {}".format(bad_name))
    check("S5.2 旬名正确（6 个锚点）", not bad_xun, "异常 {}".format(bad_xun))
    check("S5.3 旬空两支正确（6 个锚点）", not bad_void, "异常 {}".format(bad_void))

    # 独立交叉校验：以 1949-10-01 甲子日为锚点按日序差推算
    from datetime import date as date_cls

    def cross_check(year, month, day):
        base = date_cls(1949, 10, 1)
        target = date_cls(year, month, day)
        return mh.ganzhi_name((target - base).days % 60)

    mismatch = []
    for year in range(1900, 2101, 1):
        jdn = mh.jdn_from_date(year, 7, 1)
        if mh.ganzhi_name(mh.day_ganzhi_index(jdn)) != cross_check(year, 7, 1):
            mismatch.append(year)
    check("S5.4 与独立锚点算法逐年一致（201 个年份）", not mismatch,
          "异常 {}".format(mismatch[:5]))

    # 连续 60 日严格递增且成环
    base_jdn = mh.jdn_from_date(2026, 1, 1)
    indexes = [mh.day_ganzhi_index(base_jdn + i) for i in range(60)]
    check("S5.5 日柱连续 60 日严格递增并成环",
          all(indexes[i + 1] == (indexes[i] + 1) % 60 for i in range(59))
          and indexes[0] == mh.day_ganzhi_index(base_jdn + 60))

    # 六旬旬空两支互不重复且覆盖十二支
    xun_void = {}
    for index in range(60):
        xun_name = mh.xun_name(index)
        xun_void.setdefault(xun_name, set()).update(mh.xunkong_branches(index))
    covered = set()
    for branches in xun_void.values():
        covered |= branches
    check("S5.6 六旬共六组旬空，恰好覆盖十二支且互不重复",
          len(xun_void) == 6 and sorted(covered) == sorted(mh.BRANCHES)
          and all(len(item) == 2 for item in xun_void.values()),
          "实际 {} 组，覆盖 {}".format(len(xun_void), sorted(covered)))

    # 甲寅旬空子丑
    jia_yin_index = mh.ganzhi_index("甲寅")
    check("S5.7 甲寅旬空子丑",
          mh.xun_name(jia_yin_index) == "甲寅旬"
          and mh.xunkong_branches(jia_yin_index) == ["子", "丑"])

    # 换日口径：23 点换日与 0 点换日行为不同
    late = build_calendar_default(hour=23, day_boundary="late")
    midnight = build_calendar_default(hour=23, day_boundary="midnight")
    check("S5.8 默认 23 点换日，23 时日柱进位",
          late["day_ganzhi"] == "辛酉" and midnight["day_ganzhi"] == "庚申",
          "late={} midnight={}".format(late["day_ganzhi"], midnight["day_ganzhi"]))
    early_late = build_calendar_default(hour=22, day_boundary="late")
    early_midnight = build_calendar_default(hour=22, day_boundary="midnight")
    check("S5.9 22 时两种换日口径结果相同",
          early_late["day_ganzhi"] == early_midnight["day_ganzhi"])

    # 年柱以立春（2 月 4 日）近似分界
    before_lichun = mh.build_calendar(
        solar_year=2026, solar_month=1, solar_day=20, hour=12)
    after_lichun = mh.build_calendar(
        solar_year=2026, solar_month=2, solar_day=4, hour=12)
    check("S5.10 年柱以 2 月 4 日近似分界",
          before_lichun["year_ganzhi"] == "乙巳" and after_lichun["year_ganzhi"] == "丙午",
          "1月20日={} 2月4日={}".format(
              before_lichun["year_ganzhi"], after_lichun["year_ganzhi"]))

    # 月支来源标注
    auto = build_calendar_default()
    manual = build_calendar_default(month_branch_override="子")
    check("S5.11 月支来源可标注为节气近似或手工指定",
          auto["month_branch_source"] == "solar-term-approx"
          and manual["month_branch_source"] == "manual"
          and manual["month_branch"] == "子")

    # 手工指定日柱覆盖推算值
    override = build_calendar_default(day_ganzhi_override="甲子")
    check("S5.12 手工指定日柱生效并标注来源",
          override["day_ganzhi"] == "甲子" and override["day_ganzhi_source"] == "manual"
          and override["xun"] == "甲子旬")


def s6_cli_smoke():
    """S6 CLI 冒烟：三个子命令、--json 信封、--day-boundary 差异。"""
    print("-" * 62)
    print("S6 CLI 冒烟")

    base_args = ["--solar", "2026-10-13", "--hour", "15"]

    proc_time = subprocess.run(
        [sys.executable, str(CLI), "time", "--solar", "2026-10-13", "--hour", "15",
         "--question", "自检：时间起卦"],
        capture_output=True, text=True, env=ENV)
    check("S6.1 time 子命令可用",
          proc_time.returncode == 0 and "【体用定位】" in proc_time.stdout,
          proc_time.stderr[-200:])
    check("S6.2 文本输出含五卦与推理链",
          all(key in proc_time.stdout
              for key in ("【本卦】", "【互卦】", "【变卦】", "【错卦】", "【综卦】",
                          "有动爻者为用", "【旺衰】", "【旬空】", "【应期参考数】")))

    proc_lunar = subprocess.run(
        [sys.executable, str(CLI), "time", "--lunar", "2026-8-7", "--hour", "15",
         "--year-branch", "7"],
        capture_output=True, text=True, env=ENV)
    check("S6.3 time 子命令农历模式可用",
          proc_lunar.returncode == 0 and "2026年八月初七" in proc_lunar.stdout,
          proc_lunar.stderr[-200:])

    proc_num = subprocess.run(
        [sys.executable, str(CLI), "num", "17", "8", "5"] + base_args,
        capture_output=True, text=True, env=ENV)
    check("S6.4 num 子命令可用",
          proc_num.returncode == 0 and "天地否" in proc_num.stdout,
          proc_num.stderr[-200:])

    proc_text = subprocess.run(
        [sys.executable, str(CLI), "text", "今日出行吉否"] + base_args,
        capture_output=True, text=True, env=ENV)
    check("S6.5 text 子命令可用",
          proc_text.returncode == 0 and "口径说明" in proc_text.stdout,
          proc_text.stderr[-200:])

    proc_hex = subprocess.run(
        [sys.executable, str(CLI), "hex", "--upper", "1", "--lower", "5",
         "--moving", "3", "--month-branch", "酉", "--day-ganzhi", "甲午"] + base_args,
        capture_output=True, text=True, env=ENV)
    check("S6.6 hex 子命令可用",
          proc_hex.returncode == 0 and "天风姤" in proc_hex.stdout,
          proc_hex.stderr[-200:])

    # --json 信封
    envelopes = {}
    json_ok = True
    json_detail = ""
    for name, argv in (
            ("time", ["time", "--solar", "2026-10-13", "--hour", "15"]),
            ("num", ["num", "17", "8", "5"]),
            ("text", ["text", "今日出行吉否"]),
            ("hex", ["hex", "--upper", "1", "--lower", "5", "--moving", "3"]),
    ):
        proc = subprocess.run(
            [sys.executable, str(CLI)] + argv + base_args + ["--json"],
            capture_output=True, text=True, env=ENV)
        try:
            envelope = json.loads(proc.stdout)
        except json.JSONDecodeError as error:
            json_ok = False
            json_detail = "{}: {}".format(name, error)
            break
        envelopes[name] = envelope
        required = {"engine", "engine_version", "schema_version", "question",
                    "method", "timestamp", "result", "disclaimer"}
        if not required <= set(envelope.keys()):
            json_ok = False
            json_detail = "{} 缺字段 {}".format(name, required - set(envelope.keys()))
            break
        if envelope["engine"] != "meihua" or envelope["schema_version"] != "1.0":
            json_ok = False
            json_detail = "{} 引擎名或 schema 版本不符".format(name)
            break
        if "不构成医疗、法律、投资、婚姻等专业建议" not in envelope["disclaimer"]:
            json_ok = False
            json_detail = "{} 免责声明不完整".format(name)
            break
        result = envelope["result"]
        required_result = {"ben_gua", "moving_line", "hu_gua", "bian_gua", "cuo_gua",
                           "zong_gua", "ti_yong", "relation", "wangshuai",
                           "xunkong", "yingqi", "calendar", "cast"}
        if not required_result <= set(result.keys()):
            json_ok = False
            json_detail = "{} result 缺字段 {}".format(
                name, required_result - set(result.keys()))
            break
    check("S6.7 四法 --json 信封字段完整", json_ok, json_detail)

    # 同参数结果可复现
    repeat_ok = True
    for name, argv in (("hex", ["hex", "--upper", "1", "--lower", "5", "--moving", "3"]),):
        first = subprocess.run(
            [sys.executable, str(CLI)] + argv + base_args + ["--json"],
            capture_output=True, text=True, env=ENV)
        second = subprocess.run(
            [sys.executable, str(CLI)] + argv + base_args + ["--json"],
            capture_output=True, text=True, env=ENV)
        left = json.loads(first.stdout)["result"]
        right = json.loads(second.stdout)["result"]
        if left["ben_gua"]["name"] != right["ben_gua"]["name"] \
                or left["ti_yong"]["reasoning"] != right["ti_yong"]["reasoning"]:
            repeat_ok = False
    check("S6.8 同参数两次运行结果一致", repeat_ok)

    # --day-boundary 默认与 midnight 行为不同
    late_proc = subprocess.run(
        [sys.executable, str(CLI), "hex", "--upper", "1", "--lower", "5",
         "--moving", "3", "--solar", "2026-10-13", "--hour", "23", "--json"],
        capture_output=True, text=True, env=ENV)
    midnight_proc = subprocess.run(
        [sys.executable, str(CLI), "hex", "--upper", "1", "--lower", "5",
         "--moving", "3", "--solar", "2026-10-13", "--hour", "23",
         "--day-boundary", "midnight", "--json"],
        capture_output=True, text=True, env=ENV)
    late_env = json.loads(late_proc.stdout)["result"]
    midnight_env = json.loads(midnight_proc.stdout)["result"]
    check("S6.9 --day-boundary midnight 与默认行为不同",
          late_env["calendar"]["day_ganzhi"] != midnight_env["calendar"]["day_ganzhi"]
          and late_env["calendar"]["day_boundary"] == "late"
          and midnight_env["calendar"]["day_boundary"] == "midnight",
          "late={} midnight={}".format(
              late_env["calendar"]["day_ganzhi"], midnight_env["calendar"]["day_ganzhi"]))

    # 错误参数返回非 0 退出码
    error_proc = subprocess.run(
        [sys.executable, str(CLI), "hex", "--upper", "9", "--lower", "1",
         "--moving", "3"],
        capture_output=True, text=True, env=ENV)
    check("S6.10 非法参数返回退出码 1 且有中文报错",
          error_proc.returncode == 1 and "参数错误" in error_proc.stderr)

    # 无子命令时打印帮助
    help_proc = subprocess.run(
        [sys.executable, str(CLI)], capture_output=True, text=True, env=ENV)
    check("S6.11 无子命令时打印帮助并返回 1",
          help_proc.returncode == 1 and "usage" in help_proc.stdout.lower())


def s7_data_base_consistency():
    """S7 与数据底座一致性：卦名与卦序按 seq 全覆盖。

    基准取引擎实际读取的那份底座（本地副本优先、兄弟目录回退），
    因此在源码树形态与单独安装形态下都有效。
    """
    print("-" * 62)
    print("S7 与数据底座一致性")

    try:
        with open(DATA_PATH, encoding="utf-8") as handle:
            payload = json.load(handle)
    except (OSError, json.JSONDecodeError) as error:
        check("S7.1 数据底座可读", False, str(error))
        return
    check("S7.1 数据底座可读", True)

    by_seq = {int(item["seq"]): item for item in payload.get("hexagrams", [])}
    check("S7.2 底座含 64 卦且 seq 为 1-64",
          len(by_seq) == 64 and sorted(by_seq) == list(range(1, 65)),
          "实际 {} 条".format(len(by_seq)))

    # 引擎排出的每一卦（含五卦结构）都要能按 seq 在底座中找到同名卦
    missing = []
    name_mismatch = []
    seq_mismatch = []
    checked = 0
    for upper in range(1, 9):
        for lower in range(1, 9):
            lines = mh.lines_from_trigrams(upper, lower)
            derived = {
                "ben": lines,
                "hu": mh.hu_gua(lines),
                "bian": mh.bian_gua(lines, 3),
                "cuo": mh.cuo_gua(lines),
                "zong": mh.zong_gua(lines),
            }
            for label, six in derived.items():
                info = mh.gua_from_lines(six)
                checked += 1
                if info["seq"] == 0:
                    missing.append((label, upper, lower))
                    continue
                base = by_seq.get(int(info["seq"]))
                if base is None:
                    missing.append((label, info["seq"]))
                    continue
                if base["name"] != info["name"]:
                    name_mismatch.append(
                        (label, info["seq"], info["name"], base["name"]))
                if base["full_name"] != info["full_name"]:
                    name_mismatch.append(
                        (label, info["seq"], info["full_name"], base["full_name"]))
                if base["binary"] != six_to_binary(six):
                    seq_mismatch.append((label, info["seq"]))
    check("S7.3 五卦结构共 {} 组全部命中底座".format(checked), not missing,
          "缺失 {}".format(missing[:3]))
    check("S7.4 卦名与全称逐条一致", not name_mismatch,
          "不一致 {}".format(name_mismatch[:3]))
    check("S7.5 卦序与六爻二进制逐条一致", not seq_mismatch,
          "不一致 {}".format(seq_mismatch[:3]))

    # 上下卦组合唯一且全覆盖
    keys = ["{}{}".format(item["upper_trigram"], item["lower_trigram"])
            for item in payload.get("hexagrams", [])]
    combos = {"{}{}".format(upper_name, lower_name)
              for upper_name in mh.GUA_NAME.values()
              for lower_name in mh.GUA_NAME.values()}
    check("S7.6 上下卦 64 组合唯一且全覆盖",
          len(set(keys)) == 64 and set(keys) == combos)

    # 引擎索引与底座逐条对齐
    index_mismatch = []
    for key, (seq, name, full_name) in mh.HEXAGRAM_TABLE.items():
        upper_name, lower_name = key[0], key[1]
        base = next((item for item in payload.get("hexagrams", [])
                     if item["upper_trigram"] == upper_name
                     and item["lower_trigram"] == lower_name), None)
        if base is None or int(base["seq"]) != seq or base["name"] != name \
                or base["full_name"] != full_name:
            index_mismatch.append(key)
    check("S7.7 引擎 64 卦索引与底座逐条对齐", not index_mismatch,
          "不一致 {}".format(index_mismatch[:3]))

    # 已知卦例抽查
    known = [
        ((8, 1), 11, "泰", "地天泰", "111000"),
        ((1, 8), 12, "否", "天地否", "000111"),
        ((1, 1), 1, "乾", "乾为天", "111111"),
        ((8, 8), 2, "坤", "坤为地", "000000"),
        ((6, 6), 29, "坎", "坎为水", "010010"),
        ((3, 3), 30, "离", "离为火", "101101"),
    ]
    bad_known = []
    for (upper, lower), seq, name, full_name, binary in known:
        info = mh.gua_from_lines(mh.lines_from_trigrams(upper, lower))
        if (info["seq"], info["name"], info["full_name"], info["binary"]) \
                != (seq, name, full_name, binary):
            bad_known.append((upper, lower, info["name"], info["seq"], info["binary"]))
    check("S7.8 已知卦例六条全对", not bad_known, "异常 {}".format(bad_known))


def s8_day_ganzhi_verification_text():
    """S8 日柱核准铁律的文本一致性（PRD P1-7）。

    日柱一变旬空全变，故核准日柱必须排在定体用与判旺衰之前。本组把这条
    铁律锁成文本断言：文档改漏或调序即失败，避免铁律退化为口头约定。

    比对的两个文件随包发布，独立安装形态下同样可达，故读不到即判失败，
    不用跳过机制。
    """
    print("-" * 62)
    print("S8 日柱核准铁律文本一致性")

    skill_doc = read_own_doc(SKILL_MD)
    guide_doc = read_own_doc(GUIDE_MD)

    check("S8.1 SKILL.md 含核准日柱步骤", "核准日柱" in skill_doc)
    check("S8.2 SKILL.md 推理链顺序完整且日柱居首",
          all(step in skill_doc for step in DAY_CHAIN_STEPS)
          and skill_doc.index("核准日柱 → 定旬空") < skill_doc.index("定用神与体用 → 判旺衰"))
    check("S8.3 SKILL.md 要求日柱旬空取自脚本字段",
          "day_ganzhi" in skill_doc and "xunkong" in skill_doc)
    check("S8.4 SKILL.md 明示日柱核准为判级前置", "判级前置" in skill_doc)
    check("S8.5 interpretation-guide.md 含日柱先核准章", "日柱先核准" in guide_doc)
    check("S8.6 解卦指南写明日柱一变旬空全变",
          "日柱一变" in guide_doc and "旬空随之全变" in guide_doc)
    check("S8.7 解卦指南要求日柱旬空逐字出现", "视为未核准" in guide_doc)
    check("S8.8 日柱核准章排在体用铁律之前",
          guide_doc.index("日柱先核准") < guide_doc.index("## 一、体用铁律"))
    check("S8.9 解卦指南日柱核准标注为铁律", "铁律" in guide_doc)

    # 引擎输出确实带这两个字段，文档要求有事实基础
    calendar = build_calendar_default()
    num_cast = mh.cast_by_numbers([17, 8, 5])
    unit_result = mh.paipan(
        upper=int(num_cast["upper"]), lower=int(num_cast["lower"]),
        moving=int(num_cast["moving"]), cast_detail=num_cast["detail"],
        method="num", question="S8 日柱核准字段核对", calendar=calendar,
        timestamp="2026-10-13 15:00:00",
    )
    day_ganzhi = unit_result.get("calendar", {}).get("day_ganzhi")
    xunkong_obj = unit_result.get("xunkong") or {}
    check("S8.10 引擎输出含 calendar.day_ganzhi 与 xunkong.branches",
          bool(day_ganzhi) and len(xunkong_obj.get("branches") or []) == 2,
          "day_ganzhi={} branches={}".format(
              day_ganzhi, xunkong_obj.get("branches")))


def six_to_binary(six):
    """六爻元组转二进制字符串。

    Args:
        six: 六爻序列

    Returns:
        六位二进制字符串。
    """
    return "".join(str(bit) for bit in six)


def s0_data_base_shape():
    """S0 数据底座形态守卫：随包副本存在，且引擎实际读的就是它。

    本组锁死「不得退回跨目录硬依赖」：源码树形态与单独安装形态都必须通过。
    引擎导入失败（底座缺失或损坏）时在此报出，不抛栈。
    """
    print("-" * 62)
    print("S0 数据底座形态守卫")

    local_copy = DATA_CANDIDATES[0] if DATA_CANDIDATES else None
    local_exists = bool(local_copy and local_copy.is_file())
    engine_reads_local = bool(mh) and DATA_PATH == local_copy
    check("S0.1 随包数据副本存在且为引擎实际读取路径",
          local_exists and engine_reads_local,
          "副本存在={} 引擎读取本地副本={}".format(local_exists, engine_reads_local))


def main():
    """运行全部自检项并输出汇总。

    Returns:
        退出码 0 表示全部通过，1 表示存在失败项。
    """
    print("=" * 62)
    print("meihua-yishu-divination 子技能自检")
    print("=" * 62)

    if not mh:
        # 引擎导入失败说明数据底座缺失或损坏，其余检查项无从谈起。
        print("引擎导入失败：{}".format(IMPORT_ERROR))
        check("S0.1 随包数据副本存在且为引擎实际读取路径", False, IMPORT_ERROR)
        print("-" * 62)
        print("通过 0/{}".format(len(results)))
        print("失败项: {}".format("；".join(name for name, _, _ in results)))
        print("\n[结论] 存在失败项，未达发布门禁")
        return 1

    print("引擎版本 {}　schema {}\n".format(mh.ENGINE_VERSION, mh.SCHEMA_VERSION))

    s0_data_base_shape()
    s1_casting_paths()
    s2_ti_yong_law()
    s3_wuxing_completeness()
    s4_lunar_roundtrip()
    s5_day_ganzhi_anchors()
    s6_cli_smoke()
    s7_data_base_consistency()
    s8_day_ganzhi_verification_text()

    print("-" * 62)
    passed = sum(1 for _, ok, _ in results if ok)
    print("通过 {}/{}".format(passed, len(results)))
    failed = [name for name, ok, _ in results if not ok]
    if failed:
        print("失败项: {}".format("；".join(failed)))
        print("\n[结论] 存在失败项，未达发布门禁")
        return 1
    print("\n[结论] 全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())