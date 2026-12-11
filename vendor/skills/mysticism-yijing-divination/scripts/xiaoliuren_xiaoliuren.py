#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""道传小六壬排盘引擎（v2.0.0）。

职责：按三宫算法排盘（天宫/地宫/人宫/时辰），给出五行、六亲、死六神、活六神。
只做确定性计算，吉凶判断在规则层（references/xiaoliuren-liugong-jiejue.md）。

核心校正（道传体系，与网络常见版本不同）：
  留连属土、小吉属水；网络版本多标为留连水、小吉土，勿混用。

纯 Python 标准库，python3 运行。

用法：
  python3 xiaoliuren.py num 3 5 7                    # 数字起卦
  python3 xiaoliuren.py time --lunar-month 1 --lunar-day 5 --hour-zhi 卯   # 时间起卦（农历）
  python3 xiaoliuren.py gong --tiangong 大安 --digong 留连 --rengong 速喜  # 宫位直选
  python3 xiaoliuren.py num 3 5 7 --json             # JSON 信封
"""

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

ENGINE_NAME = "xiaoliuren"
ENGINE_VERSION = "2.0.0"
SCHEMA_VERSION = "1.0"
DISCLAIMER = "小六壬排盘为传统文化参考，不构成医疗、法律、投资、婚姻等专业建议；重大决策请结合现实理性判断。"

# 六宫固定顺序（大安→留连→速喜→赤口→小吉→空亡），索引 0-5
LIUGONG_ORDER = ["大安", "留连", "速喜", "赤口", "小吉", "空亡"]
# 宫值映射（算法输出值 → 宫名）
GONG_VALUE_TO_NAME = {0: "空亡", 1: "大安", 2: "留连", 3: "速喜", 4: "赤口", 5: "小吉"}
GONG_WUXING = {"空亡": "土", "大安": "木", "留连": "土", "速喜": "火", "赤口": "金", "小吉": "水"}
GONG_JIXIONG = {"空亡": "大凶", "大安": "大吉", "留连": "中吉", "速喜": "吉", "赤口": "凶", "小吉": "小吉"}
DEAD_GOD = {"大安": "青龙木", "留连": "四方土", "速喜": "朱雀火",
            "赤口": "白虎金", "小吉": "玄武水", "空亡": "勾陈土"}

ZHI_ORDER = ["子", "丑", "寅", "卯", "辰", "巳", "午", "未", "申", "酉", "戌", "亥"]
ZHI_WUXING = {"子": "水", "丑": "土", "寅": "木", "卯": "木", "辰": "土", "巳": "火",
              "午": "火", "未": "土", "申": "金", "酉": "金", "戌": "土", "亥": "水"}
HOUR_RANGE = {"子": "23:00-01:00", "丑": "01:00-03:00", "寅": "03:00-05:00", "卯": "05:00-07:00",
              "辰": "07:00-09:00", "巳": "09:00-11:00", "午": "11:00-13:00", "未": "13:00-15:00",
              "申": "15:00-17:00", "酉": "17:00-19:00", "戌": "19:00-21:00", "亥": "21:00-23:00"}

# 活六神起始宫（按时辰）
LIVE_GOD_START = {"子": "大安", "午": "大安", "丑": "留连", "未": "留连", "寅": "速喜", "申": "速喜",
                  "卯": "赤口", "酉": "赤口", "辰": "小吉", "戌": "小吉", "巳": "空亡", "亥": "空亡"}
LIVE_GOD_ORDER = ["青龙", "朱雀", "勾陈", "白虎", "玄武", "腾蛇"]

SHENG = {"金": "水", "水": "木", "木": "火", "火": "土", "土": "金"}
KE = {"金": "木", "木": "土", "土": "水", "水": "火", "火": "金"}


def preprocess(num):
    """数字预处理：0 视为 10。"""
    return 10 if num == 0 else num


def gong_value_to_name(value):
    return GONG_VALUE_TO_NAME[value % 6]


def three_gong(n1, n2, n3):
    """三宫推算算法：输入三个数，输出（天宫值, 地宫值, 人宫值）。"""
    p1, p2, p3 = preprocess(n1), preprocess(n2), preprocess(n3)
    tian = p1 % 6
    di = (tian + p2 - 1) % 6
    ren = (di + p3 - 1) % 6
    return tian, di, ren


def cast_by_numbers(n1, n2, n3):
    tian, di, ren = three_gong(n1, n2, n3)
    return {"method": "num", "inputs": [preprocess(n1), preprocess(n2), preprocess(n3)],
            "values": {"天宫": tian, "地宫": di, "人宫": ren},
            "tiangong": gong_value_to_name(tian), "digong": gong_value_to_name(di), "rengong": gong_value_to_name(ren)}


def cast_by_time(lunar_month, lunar_day, hour_zhi):
    """时间起卦法：农历月、日、时辰序号分别作三数，算法与数字起卦相同。"""
    hour_index = ZHI_ORDER.index(hour_zhi) + 1
    tian, di, ren = three_gong(lunar_month, lunar_day, hour_index)
    return {"method": "time", "inputs": [lunar_month, lunar_day, hour_index],
            "values": {"天宫": tian, "地宫": di, "人宫": ren},
            "tiangong": gong_value_to_name(tian), "digong": gong_value_to_name(di), "rengong": gong_value_to_name(ren)}


def cast_by_gong(tiangong, digong, rengong):
    """宫位直选法：直接指定三宫，不经计算。"""
    for name in (tiangong, digong, rengong):
        if name not in LIUGONG_ORDER:
            raise ValueError(f"宫名须为六宫之一（大安/留连/速喜/赤口/小吉/空亡）：{name}")
    return {"method": "gong", "inputs": [tiangong, digong, rengong],
            "values": {"天宫": None, "地宫": None, "人宫": None},
            "tiangong": tiangong, "digong": digong, "rengong": rengong}


def liuqin(wo_wuxing, other_wuxing):
    """六亲：以人宫五行为「我」。"""
    if other_wuxing == wo_wuxing:
        return "兄弟"
    if SHENG[other_wuxing] == wo_wuxing:
        return "父母"
    if SHENG[wo_wuxing] == other_wuxing:
        return "子孙"
    if KE[wo_wuxing] == other_wuxing:
        return "妻财"
    return "官鬼"


def live_gods(hour_zhi):
    """活六神：按起始宫沿六宫顺序依次分配。"""
    start = LIVE_GOD_START[hour_zhi]
    start_index = LIUGONG_ORDER.index(start)
    result = {}
    for i, gong in enumerate(LIUGONG_ORDER):
        result[gong] = LIVE_GOD_ORDER[(i - start_index + 6) % 6]
    return result


def current_hour_zhi():
    now = datetime.now()
    hour = now.hour
    # 子时 23:00-01:00
    if hour == 23 or hour == 0:
        return "子"
    return ZHI_ORDER[((hour + 1) // 2) % 12]


def paipan(cast_result, hour_zhi=None):
    """完整排盘：三宫五行、六亲、死六神、活六神、体用关系。"""
    hour_zhi = hour_zhi or current_hour_zhi()
    tiangong, digong, rengong = cast_result["tiangong"], cast_result["digong"], cast_result["rengong"]
    wo = GONG_WUXING[rengong]
    hour_wuxing = ZHI_WUXING[hour_zhi]
    live = live_gods(hour_zhi)

    palaces = []
    for role, gong in [("天宫", tiangong), ("地宫", digong), ("人宫", rengong)]:
        palaces.append({
            "role": role,
            "gong": gong,
            "wuxing": GONG_WUXING[gong],
            "jixiong": GONG_JIXIONG[gong],
            "shishen": "我" if role == "人宫" else liuqin(wo, GONG_WUXING[gong]),
            "dead_god": DEAD_GOD[gong],
            "live_god": live[gong],
        })

    # 体用：人宫为体（所问之事本体），时辰为用（外部环境）
    ti_yong = "比和"
    if hour_wuxing == wo:
        ti_yong = "比和"
    elif SHENG[hour_wuxing] == wo:
        ti_yong = "用生体"
    elif SHENG[wo] == hour_wuxing:
        ti_yong = "体生用"
    elif KE[wo] == hour_wuxing:
        ti_yong = "体克用"
    else:
        ti_yong = "用克体"

    return {
        "cast": cast_result,
        "hour_zhi": hour_zhi,
        "hour_range": HOUR_RANGE[hour_zhi],
        "hour_wuxing": hour_wuxing,
        "palaces": palaces,
        "wo_wuxing": wo,
        "ti_yong": ti_yong,
        "live_god_start": LIVE_GOD_START[hour_zhi],
        "live_gods": live,
        "correction_note": "道传体系：留连属土、小吉属水；网络常见版本作留连水、小吉土，勿混用。",
    }


def render_text(result):
    lines = []
    lines.append("【排盘结果】")
    lines.append("━━━━━━━━━━━━━━━━━━━━━━")
    header = f"{'':10s}" + "".join(f"{p['role']:　<8}" for p in result["palaces"]) + f"{'时辰':　<8}"
    lines.append(header)
    lines.append(f"{'宫位':　<8}" + "".join(f"{p['gong']:　<10}" for p in result["palaces"]) + f"{result['hour_zhi'] + '时':　<10}")
    lines.append(f"{'五行':　<8}" + "".join(f"{p['wuxing']:　<10}" for p in result["palaces"]) + f"{result['hour_wuxing']:　<10}")
    lines.append(f"{'六亲':　<8}" + "".join(f"{p['shishen']:　<10}" for p in result["palaces"]) + f"{'—':　<10}")
    lines.append(f"{'死神':　<8}" + "".join(f"{p['dead_god']:　<10}" for p in result["palaces"]) + f"{'—':　<10}")
    lines.append(f"{'活神':　<8}" + "".join(f"{p['live_god']:　<10}" for p in result["palaces"]) + f"{'—':　<10}")
    lines.append("━━━━━━━━━━━━━━━━━━━━━━")
    c = result["cast"]
    lines.append(f"起卦方式: {c['method']}　输入: {c['inputs']}　时辰: {result['hour_zhi']}")
    lines.append(f"体用关系: 人宫({result['wo_wuxing']})为体，时辰({result['hour_wuxing']})为用 → {result['ti_yong']}")
    lines.append(f"活六神起于: {result['live_god_start']}")
    lines.append(f"注: {result['correction_note']}")
    return "\n".join(lines)


def build_envelope(result, question=""):
    return {
        "engine": ENGINE_NAME,
        "engine_version": ENGINE_VERSION,
        "schema_version": SCHEMA_VERSION,
        "question": question,
        "method": result["cast"]["method"],
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "result": result,
        "disclaimer": DISCLAIMER,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description="道传小六壬排盘引擎：三宫推算 + 六亲 + 死活六神")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_num = sub.add_parser("num", help="数字起卦：num 3 5 7")
    p_num.add_argument("n1", type=int)
    p_num.add_argument("n2", type=int)
    p_num.add_argument("n3", type=int)

    p_time = sub.add_parser("time", help="时间起卦（农历月日 + 时辰）")
    p_time.add_argument("--lunar-month", type=int, required=True)
    p_time.add_argument("--lunar-day", type=int, required=True)
    p_time.add_argument("--hour-zhi", required=True, choices=ZHI_ORDER)

    p_gong = sub.add_parser("gong", help="宫位直选")
    p_gong.add_argument("--tiangong", required=True, choices=LIUGONG_ORDER)
    p_gong.add_argument("--digong", required=True, choices=LIUGONG_ORDER)
    p_gong.add_argument("--rengong", required=True, choices=LIUGONG_ORDER)

    for p in (p_num, p_time, p_gong):
        p.add_argument("--live-hour", dest="live_hour_zhi", default=None, choices=ZHI_ORDER,
                       help="活六神所用时辰（默认当前时辰）")
        p.add_argument("--json", action="store_true")
        p.add_argument("--question", default="")

    args = parser.parse_args(argv)

    if args.cmd == "num":
        cast = cast_by_numbers(args.n1, args.n2, args.n3)
    elif args.cmd == "time":
        cast = cast_by_time(args.lunar_month, args.lunar_day, args.hour_zhi)
    else:
        cast = cast_by_gong(args.tiangong, args.digong, args.rengong)

    result = paipan(cast, hour_zhi=args.live_hour_zhi)

    if args.json:
        print(json.dumps(build_envelope(result, args.question), ensure_ascii=False, indent=1))
    else:
        print(render_text(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())