#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""六爻纳甲装卦引擎（v2.0.0）。

职责：三枚铜钱摇六次 → 京房八宫定宫与世应 → 纳甲装干支 → 六亲 → 六神 → 旬空，
输出装卦结果 JSON（唯一事实真源）。断卦判断在规则层（references/liuyao-interpretation-guide.md），
本脚本只做确定性计算，不给吉凶结论。

京房两处校正（按《卜筮正宗》）：
  1. 六神按当日日干起（甲乙青龙、丙丁朱雀、戊勾陈、己螣蛇、庚辛白虎、壬癸玄武）；
  2. 变爻六亲以本卦宫为「我」，非以变卦之宫。

纯 Python 标准库，python3 运行。

用法：
  python3 cast_liuyao.py                          # 随机摇卦并装卦（文本）
  python3 cast_liuyao.py --json                   # JSON 信封
  python3 cast_liuyao.py --ben 101000 --moving 2,5,6   # 按已摇出的六爻装卦
  python3 cast_liuyao.py --seed 42 --day 2026-10-13  # 可复现 + 指定日期
"""

import argparse
import json
import random
import sys
from datetime import date as date_cls
from pathlib import Path

ENGINE_NAME = "cast_liuyao"
ENGINE_VERSION = "2.0.0"
SCHEMA_VERSION = "1.0"
DISCLAIMER = "装卦结果为传统文化参考，不构成医疗、法律、投资、婚姻等专业建议；断吉凶须结合旺衰、用神与事理综合判断。"

GAN = "甲乙丙丁戊己庚辛壬癸"
ZHI = "子丑寅卯辰巳午未申酉戌亥"

ZHI_WUXING = {
    "子": "水", "丑": "土", "寅": "木", "卯": "木", "辰": "土", "巳": "火",
    "午": "火", "未": "土", "申": "金", "酉": "金", "戌": "土", "亥": "水",
}
WUXING_SHENG = {"金": "水", "水": "木", "木": "火", "火": "土", "土": "金"}
WUXING_KE = {"金": "木", "木": "土", "土": "水", "水": "火", "火": "金", "金": "木"}

TRIGRAM_BITS = {
    "乾": (1, 1, 1), "兑": (1, 1, 0), "离": (1, 0, 1), "震": (1, 0, 0),
    "巽": (0, 1, 1), "坎": (0, 1, 0), "艮": (0, 0, 1), "坤": (0, 0, 0),
}
BITS_TO_TRIGRAM = {v: k for k, v in TRIGRAM_BITS.items()}

# 纳甲：内卦三爻纳天干与地支（自初爻起），外卦三爻纳天干与地支（自四爻起）
NAJIA = {
    "乾": {"inner": ("甲", ("子", "寅", "辰")), "outer": ("壬", ("午", "申", "戌"))},
    "坤": {"inner": ("乙", ("未", "巳", "卯")), "outer": ("癸", ("丑", "亥", "酉"))},
    "震": {"inner": ("庚", ("子", "寅", "辰")), "outer": ("庚", ("午", "申", "戌"))},
    "巽": {"inner": ("辛", ("丑", "亥", "酉")), "outer": ("辛", ("未", "巳", "卯"))},
    "坎": {"inner": ("戊", ("寅", "辰", "午")), "outer": ("戊", ("申", "戌", "子"))},
    "离": {"inner": ("己", ("卯", "丑", "亥")), "outer": ("己", ("酉", "未", "巳"))},
    "艮": {"inner": ("丙", ("辰", "午", "申")), "outer": ("丙", ("戌", "子", "寅"))},
    "兑": {"inner": ("丁", ("巳", "卯", "丑")), "outer": ("丁", ("亥", "酉", "未"))},
}

# 京房八宫卦序：宫 -> [(卦名, 上卦, 下卦, 世位类型)]
# 世位类型：ben(6) / yi(1) / er(2) / san(3) / si(4) / wu(5) / youhun(4) / guihun(3)
PALACE_TABLE = {
    "乾": [("乾为天", "乾", "乾", "ben"), ("天风姤", "乾", "巽", "yi"),
           ("天山遁", "乾", "艮", "er"), ("天地否", "乾", "坤", "san"),
           ("风地观", "巽", "坤", "si"), ("山地剥", "艮", "坤", "wu"),
           ("火地晋", "离", "坤", "youhun"), ("火天大有", "离", "乾", "guihun")],
    "坎": [("坎为水", "坎", "坎", "ben"), ("水泽节", "坎", "兑", "yi"),
           ("水雷屯", "坎", "震", "er"), ("水火既济", "坎", "离", "san"),
           ("泽火革", "兑", "离", "si"), ("雷火丰", "震", "离", "wu"),
           ("地火明夷", "坤", "离", "youhun"), ("地水师", "坤", "坎", "guihun")],
    "艮": [("艮为山", "艮", "艮", "ben"), ("山火贲", "艮", "离", "yi"),
           ("山天大畜", "艮", "乾", "er"), ("山泽损", "艮", "兑", "san"),
           ("火泽睽", "离", "兑", "si"), ("天泽履", "乾", "兑", "wu"),
           ("风泽中孚", "巽", "兑", "youhun"), ("风山渐", "巽", "艮", "guihun")],
    "震": [("震为雷", "震", "震", "ben"), ("雷地豫", "震", "坤", "yi"),
           ("雷水解", "震", "坎", "er"), ("雷风恒", "震", "巽", "san"),
           ("地风升", "坤", "巽", "si"), ("水风井", "坎", "巽", "wu"),
           ("泽风大过", "兑", "巽", "youhun"), ("泽雷随", "兑", "震", "guihun")],
    "巽": [("巽为风", "巽", "巽", "ben"), ("风天小畜", "巽", "乾", "yi"),
           ("风火家人", "巽", "离", "er"), ("风雷益", "巽", "震", "san"),
           ("天雷无妄", "乾", "震", "si"), ("火雷噬嗑", "离", "震", "wu"),
           ("山雷颐", "艮", "震", "youhun"), ("山风蛊", "艮", "巽", "guihun")],
    "离": [("离为火", "离", "离", "ben"), ("火山旅", "离", "艮", "yi"),
           ("火风鼎", "离", "巽", "er"), ("火水未济", "离", "坎", "san"),
           ("山水蒙", "艮", "坎", "si"), ("风水涣", "巽", "坎", "wu"),
           ("天水讼", "乾", "坎", "youhun"), ("天火同人", "乾", "离", "guihun")],
    "坤": [("坤为地", "坤", "坤", "ben"), ("地雷复", "坤", "震", "yi"),
           ("地泽临", "坤", "兑", "er"), ("地天泰", "坤", "乾", "san"),
           ("雷天大壮", "震", "乾", "si"), ("泽天夬", "兑", "乾", "wu"),
           ("水天需", "坎", "乾", "youhun"), ("水地比", "坎", "坤", "guihun")],
    "兑": [("兑为泽", "兑", "兑", "ben"), ("泽水困", "兑", "坎", "yi"),
           ("泽地萃", "兑", "坤", "er"), ("泽山咸", "兑", "艮", "san"),
           ("水山蹇", "坎", "艮", "si"), ("地山谦", "坤", "艮", "wu"),
           ("雷山小过", "震", "艮", "youhun"), ("雷泽归妹", "震", "兑", "guihun")],
}

SHI_TYPE = {"ben": 6, "yi": 1, "er": 2, "san": 3, "si": 4, "wu": 5, "youhun": 4, "guihun": 3}
PALACE_WUXING = {"乾": "金", "兑": "金", "离": "火", "震": "木", "巽": "木", "坎": "水", "艮": "土", "坤": "土"}
PALACE_FULL = {"乾": "乾宫", "坎": "坎宫", "艮": "艮宫", "震": "震宫", "巽": "巽宫", "离": "离宫", "坤": "坤宫", "兑": "兑宫"}

# 六神起排：日干 → 初爻所起之神
GOD_START = {"甲": "青龙", "乙": "青龙", "丙": "朱雀", "丁": "朱雀", "戊": "勾陈",
             "己": "螣蛇", "庚": "白虎", "辛": "白虎", "壬": "玄武", "癸": "玄武"}
GOD_ORDER = ["青龙", "朱雀", "勾陈", "螣蛇", "白虎", "玄武"]

# 月建（节气近似，误差约 ±1 天）：(公历月, 公历日附近, 月支)
JIEQI = [(1, 6, "丑"), (2, 4, "寅"), (3, 6, "卯"), (4, 5, "辰"), (5, 6, "巳"), (6, 6, "午"),
         (7, 7, "未"), (8, 8, "申"), (9, 8, "酉"), (10, 8, "戌"), (11, 7, "亥"), (12, 7, "子")]

YAO_LABEL_YANG = ["初九", "九二", "九三", "九四", "九五", "上九"]
YAO_LABEL_YIN = ["初六", "六二", "六三", "六四", "六五", "上六"]


def julian_day_number(y, m, d):
    a = (14 - m) // 12
    yy = y + 4800 - a
    mm = m + 12 * a - 3
    return d + (153 * mm + 2) // 5 + 365 * yy + yy // 4 - yy // 100 + yy // 400 - 32045


def day_ganzhi(d=None):
    """当日干支。日序 =（儒略日 + 49) mod 60，0=甲子；已与独立实现跨 1900-2100 共 60 个抽样日交叉校验。"""
    d = d or date_cls.today()
    idx = (julian_day_number(d.year, d.month, d.day) + 49) % 60
    return GAN[idx % 10] + ZHI[idx % 12]


def ganzhi_index(ganzhi):
    """干支在六十甲子中的序（0=甲子）。由天干序与地支序联立求解。"""
    g = GAN.index(ganzhi[0])
    z = ZHI.index(ganzhi[1])
    for n in range(60):
        if n % 10 == g and n % 12 == z:
            return n
    raise ValueError(f"非法干支：{ganzhi}")


def xunkong(ganzhi):
    """旬空（空亡）：由日柱定。旬首 = 日序 - (日序 mod 10)，空两支为旬首地支 +10、+11。"""
    idx = ganzhi_index(ganzhi)
    head = idx - (idx % 10)
    head_zhi_index = ZHI.index(ZHI[head % 12])
    return ZHI[(head_zhi_index + 10) % 12] + ZHI[(head_zhi_index + 11) % 12]


def month_branch(d=None, override=None):
    """月建（节气近似）。需要精确节气时可手工指定 --month-branch 覆盖。"""
    if override:
        return override
    d = d or date_cls.today()
    for m, day, zhi in JIEQI:
        if d.month == m:
            return zhi if d.day >= day else ZHI[(ZHI.index(zhi) - 1) % 12]
    return "寅"


def lookup_palace(upper, lower):
    """由上卦下卦定宫、世爻位、卦名。"""
    for palace, rows in PALACE_TABLE.items():
        for name, up, low, shi in rows:
            if up == upper and low == lower:
                return {"palace": palace, "palace_full": PALACE_FULL[palace],
                        "palace_wuxing": PALACE_WUXING[palace], "name": name,
                        "shi": SHI_TYPE[shi], "shi_type": shi}
    raise ValueError(f"上卦下卦组合不在八宫六十四卦表：{upper}/{lower}")


def liuqin(palace_wuxing, yao_wuxing):
    """六亲：以世爻五行为「我」。"""
    if yao_wuxing == palace_wuxing:
        return "兄弟"
    if WUXING_SHENG[yao_wuxing] == palace_wuxing:
        return "父母"
    if WUXING_SHENG[palace_wuxing] == yao_wuxing:
        return "子孙"
    if WUXING_KE[yao_wuxing] == palace_wuxing:
        return "官鬼"
    return "妻财"


def gods(day_gan):
    start = GOD_ORDER.index(GOD_START[day_gan])
    return [GOD_ORDER[(start + i) % 6] for i in range(6)]


def cast_coins(seed=None):
    """三枚铜钱摇六次，返回自下而上的爻值（6 老阴 / 7 少阳 / 8 少阴 / 9 老阳）与掷卦明细。"""
    rng = random.Random(seed) if seed is not None else random.SystemRandom()
    lines = []
    for i in range(6):
        coins = [rng.choice([2, 3]) for _ in range(3)]
        total = sum(coins)
        kind = {6: "老阴", 7: "少阳", 8: "少阴", 9: "老阳"}[total]
        lines.append({"position": i + 1, "coins": coins, "sum": total, "kind": kind,
                      "value": total, "moving": total in (6, 9)})
    return lines


def lines_from_ben(ben, moving=None):
    """由阴阳串（自下而上，1=阳 0=阴）构造爻；moving 逗号分隔爻位。"""
    if len(ben) != 6 or any(c not in "01" for c in ben):
        raise ValueError("--ben 必须是 6 位 0/1 字符串（自下而上）")
    lines = []
    moving_set = set()
    if moving:
        for part in moving.split(","):
            part = part.strip()
            if part:
                p = int(part)
                if not 1 <= p <= 6:
                    raise ValueError("动爻位须在 1-6")
                moving_set.add(p)
    for i, c in enumerate(ben):
        pos = i + 1
        is_yang = c == "1"
        if pos in moving_set:
            kind = "老阳" if is_yang else "老阴"
            value = 9 if is_yang else 6
        else:
            kind = "少阳" if is_yang else "少阴"
            value = 7 if is_yang else 8
        lines.append({"position": pos, "coins": [], "sum": value, "kind": kind,
                      "value": value, "moving": pos in moving_set})
    return lines


def setup(lines, day=None, month_branch_override=None):
    """装卦：定宫世应、纳甲干支、六亲、六神、旬空、本卦变卦对照。"""
    bits = tuple(1 if ln["value"] in (7, 9) else 0 for ln in lines)
    lower = BITS_TO_TRIGRAM[bits[0:3]]
    upper = BITS_TO_TRIGRAM[bits[3:6]]
    info = lookup_palace(upper, lower)
    gong = info["palace"]
    palace_wuxing = info["palace_wuxing"]

    # 变卦：动爻阴阳反转（体不变用变）
    bian_bits = list(bits)
    for ln in lines:
        if ln["moving"]:
            bian_bits[ln["position"] - 1] ^= 1
    bian_lower = BITS_TO_TRIGRAM[tuple(bian_bits[0:3])]
    bian_upper = BITS_TO_TRIGRAM[tuple(bian_bits[3:6])]
    bian_info = lookup_palace(bian_upper, bian_lower) if any(ln["moving"] for ln in lines) else None

    # 月建、日辰
    d = day or date_cls.today()
    gz = day_ganzhi(d)
    yue = month_branch(d, month_branch_override)
    kong = xunkong(gz)
    god_list = gods(gz[0])

    shi_pos = info["shi"]
    ying_pos = shi_pos + 3 if shi_pos <= 3 else shi_pos - 3

    def najia_for(trigram, pos):
        spec = NAJIA[trigram]
        if pos <= 3:
            gan, zhis = spec["inner"]
            zhi = zhis[pos - 1]
        else:
            gan, zhis = spec["outer"]
            zhi = zhis[pos - 4]
        return gan + zhi, ZHI_WUXING[zhi]

    yaos = []
    for i, ln in enumerate(lines):
        pos = i + 1
        is_yang = bits[i] == 1
        label = (YAO_LABEL_YANG if is_yang else YAO_LABEL_YIN)[i]
        ganzhi, ywx = najia_for(lower if pos <= 3 else upper, pos)
        ql = liuqin(palace_wuxing, ywx)
        entry = {
            "position": pos,
            "label": label,
            "yang": is_yang,
            "value": ln["value"],
            "kind": ln["kind"],
            "moving": ln["moving"],
            "coins": ln["coins"],
            "ganzhi": ganzhi,
            "ganzhi_wuxing": ywx,
            "liuqin": ql,
            "liushen": god_list[i],
            "xunkong": ganzhi[1] in kong,
            "is_shi": pos == shi_pos,
            "is_ying": pos == ying_pos,
        }
        if ln["moving"] and bian_info:
            bz = bits[i] ^ 1
            bganzhi, bywx = najia_for(bian_lower if pos <= 3 else bian_upper, pos)
            entry["bian"] = {
                "yang": bool(bz),
                "ganzhi": bganzhi,
                "ganzhi_wuxing": bywx,
                # 《卜筮正宗》校正：变爻六亲以本卦宫为「我」
                "liuqin": liuqin(palace_wuxing, bywx),
                "xunkong": bganzhi[1] in kong,
            }
        yaos.append(entry)

    shi_yao = yaos[shi_pos - 1]
    return {
        "day_ganzhi": gz,
        "day_xun": xunkong(gz),
        "xunkong": kong,
        "month_branch": yue,
        "month_branch_note": "节气近似值，误差约 ±1 天；需精确可手工指定" if not month_branch_override else "手工指定",
        "palace": info["palace_full"],
        "palace_trigram": gong,
        "palace_wuxing": palace_wuxing,
        "hexagram": info["name"],
        "upper": upper,
        "lower": lower,
        "binary": "".join(str(b) for b in bits),
        "shi": {"position": shi_pos, "label": shi_yao["label"], "liuqin": shi_yao["liuqin"], "ganzhi": shi_yao["ganzhi"]},
        "ying": {"position": ying_pos, "label": yaos[ying_pos - 1]["label"], "liuqin": yaos[ying_pos - 1]["liuqin"], "ganzhi": yaos[ying_pos - 1]["ganzhi"]},
        "yaos": yaos,
        "moving_positions": [ln["position"] for ln in lines if ln["moving"]],
        "bian_hexagram": bian_info["name"] if bian_info else None,
        "bian_palace": bian_info["palace_full"] if bian_info else None,
        "bian_binary": "".join(str(b) for b in bian_bits) if bian_info else None,
        "notes": [
            "六神按当日日干起（甲乙青龙、丙丁朱雀、戊勾陈、己螣蛇、庚辛白虎、壬癸玄武）。",
            "变爻六亲以本卦宫为「我」（《卜筮正宗》校正）。",
            "月建为节气近似值，误差约 ±1 天；旺衰与月破判断须以实际节令为准。",
        ],
    }


def build_envelope(result, question="", method="coin"):
    return {
        "engine": ENGINE_NAME,
        "engine_version": ENGINE_VERSION,
        "schema_version": SCHEMA_VERSION,
        "question": question,
        "method": method,
        "timestamp": f"{result['day_ganzhi']}",
        "result": result,
        "disclaimer": DISCLAIMER,
    }


def render_text(result):
    out = []
    out.append("=" * 62)
    out.append(f"本卦：{result['hexagram']}（{result['palace']}，{result['shi']['position']}世）")
    out.append(f"变卦：{result['bian_hexagram'] or '无变卦（无动爻）'}")
    out.append(f"月建：{result['month_branch']}（{result['month_branch_note']}）")
    out.append(f"日辰：{result['day_ganzhi']}　旬空：{result['xunkong']}")
    out.append(f"世爻：第{result['shi']['position']}爻 {result['shi']['label']} {result['shi']['liuqin']}{result['shi']['ganzhi']}")
    out.append(f"应爻：第{result['ying']['position']}爻 {result['ying']['label']} {result['ying']['liuqin']}{result['ying']['ganzhi']}")
    out.append("=" * 62)
    out.append("| 爻位 | 六神 | 六亲 | 干支 | 动静 | 变爻 |")
    out.append("|------|------|------|------|------|------|")
    for y in reversed(result["yaos"]):
        mark = "动" if y["moving"] else ""
        kong = " 空" if y["xunkong"] else ""
        bian = ""
        if y.get("bian"):
            bian = f"{y['bian']['liuqin']}{y['bian']['ganzhi']}"
        out.append(f"| {y['position']}爻 {y['label']} | {y['liushen']} | {y['liuqin']} | {y['ganzhi']}{kong} | {mark} | {bian} |")
    out.append("")
    out.append(f"提示：{DISCLAIMER}")
    return "\n".join(out)


def main(argv=None):
    parser = argparse.ArgumentParser(description="六爻纳甲装卦引擎：摇卦 → 八宫世应 → 纳甲六亲六神旬空")
    parser.add_argument("--ben", default=None, help="已摇出的六爻阴阳串（自下而上，1=阳 0=阴），与 --moving 配合")
    parser.add_argument("--moving", default=None, help="动爻爻位，逗号分隔，如 2,5,6")
    parser.add_argument("--seed", type=int, default=None, help="随机种子（可复现）")
    parser.add_argument("--day", default=None, help="日期 YYYY-MM-DD（默认今日）")
    parser.add_argument("--month-branch", default=None, help="手工指定月支地支（如 酉）")
    parser.add_argument("--json", action="store_true", help="输出 JSON 信封")
    parser.add_argument("--question", default="", help="所问之事（写入信封）")
    args = parser.parse_args(argv)

    d = None
    if args.day:
        y, m, dd = (int(x) for x in args.day.split("-"))
        d = date_cls(y, m, dd)

    if args.ben:
        lines = lines_from_ben(args.ben, args.moving)
        method = "ben"
    else:
        lines = cast_coins(args.seed)
        method = "coin"

    result = setup(lines, day=d, month_branch_override=args.month_branch)

    if args.json:
        print(json.dumps(build_envelope(result, args.question, method), ensure_ascii=False, indent=1))
    else:
        print(render_text(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())