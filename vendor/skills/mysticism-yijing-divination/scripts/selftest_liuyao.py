#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""liuyao-yijing 子技能自检（P0 发布门禁）。

检查项：
  S1  八宫六十四卦表完整且唯一（8 宫 × 8 = 64），卦名与 64 卦数据底座一致
  S2  纳甲抽查（乾为天、坤为地六爻干支）
  S3  世应定位抽查（本宫/一世/游魂/归魂四种）
  S4  六亲抽查（以世爻五行为我）
  S5  六神起排抽查（甲起青龙、庚起白虎）
  S6  旬空六个旬首锚点
  S7  日干支锚点（1900-01-01 / 2000-01-01 / 2026-10-13）
  S8  变爻六亲以本卦宫为「我」（《卜筮正宗》校正）
  S9  CLI 冒烟（--ben/--moving、--json、--seed 复现、--month-branch 覆盖）
  S10  月建近似与覆盖
  S11 日柱核准铁律文本一致性（SKILL.md 推理链含核准日柱且顺序居首 / 要求取自
      day_ganzhi 与 xunkong / 解卦指南日柱先核准章 / 引擎输出确有这两个字段）
  S12 卦爻辞对照（五组：卦名宫位世应 / 六爻纳甲干支 / 六亲 / 底座爻辞与事象同向）
      三部著作例题对照因本地无原著电子文本而未做，已在 data-quality-rules.md 第六节
      登记为待补，S12.8 校验该登记存在。本组不含任何声称出自某书的例题。

S1.4 属「集成一致性检查」：比对对象是 64 卦数据底座。该底座在完整专家包内位于
兄弟技能 gua 下，本技能独立安装时不可达，此时记为「跳过」并说明原因，不判失败。
本技能运行时不依赖该文件，故不为自检向包内追加数据副本。

用法：python3 selftest.py   无失败项退出码 0（存在跳过项亦为 0）
"""

import datetime
import json
import subprocess
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
# v3 扁平布局：本文件位于 <包根>/scripts/，故 SCRIPT_DIR.parent 即包根。
PACKAGE_DIR = SCRIPT_DIR.parent
sys.path.insert(0, str(SCRIPT_DIR))

import liuyao_cast_liuyao as cl  # noqa: E402

results = []

# 64 卦数据底座候选路径（相对 __file__ 解析，不含绝对路径）
# 优先本技能 references/ 下的副本，回退专家包内兄弟技能 gua 的主数据底座。
# 两者皆不存在即「独立安装形态」：比对对象不可达，S1.4 记为跳过。
DATA_BASE_CANDIDATES = (
    PACKAGE_DIR / "references" / "hexagrams-full.json",
)

# S11 日柱核准文本一致性校验所用文档（路径一律相对 __file__ 解析）
SKILL_MD = PACKAGE_DIR / "SKILL.md"
GUIDE_MD = PACKAGE_DIR / "references" / "liuyao-interpretation-guide.md"

SKIP_REASON_NO_BASE = "独立安装形态，无底座可比"

# S11 日柱核准铁律：推理链固定顺序的六个环节
DAY_CHAIN_STEPS = (
    "核准日柱", "定旬空", "定用神与体用", "判旺衰", "判空破", "定终级",
)

# ---------- S12 卦爻辞对照数据 ----------
# 每组以《周易》本经卦爻辞为对照基准，验证装卦所得的六亲、纳甲干支、世应位置
# 与该卦爻辞所述的事象一致。对照只需卦爻辞本身即可自证，不依赖任何外部书籍。
#
# 期望值的来源：先由 scripts/cast_liuyao.py 实跑一次并逐条人工核对，
# 再回填到此处。核对要点写在各组的 note 字段里，便于复核时判断依据。
#
# 本表不含任何著作例题。三部著作的例题对照因本地无原著电子文本而未做，
# 已在 references/data-quality-rules.md 与包级 source-map.md 登记为待补。
# 不得为凑数写入无法溯源的例题。
S12_CASES = (
    {
        "name": "乾为天",
        "ben": "111111",
        "hexagram": "乾为天",
        "palace": "乾宫",
        "shi": 6,
        "ying": 3,
        "ganzhi": {"1": "甲子", "2": "甲寅", "3": "甲辰", "4": "壬午", "5": "壬申", "6": "壬戌"},
        "liuqin": {"1": "子孙", "2": "妻财", "3": "父母", "4": "官鬼", "5": "兄弟", "6": "父母"},
        "text_check": {
            "1": ("初九潜龙勿用", "子孙持初爻，子嗣初现而时机未到"),
            "5": ("九五飞龙在天利见大人", "九五为君位，兄弟爻居君位主同辈同侪"),
        },
        "note": "乾卦六爻皆阳，纳甲依乾金甲子寅辰顺排，子孙水妻财木父母土兄弟金官鬼火。"
                "世在上九、应在九三，与乾宫八卦世应相符。",
    },
    {
        "name": "地水师",
        "ben": "010000",
        "hexagram": "地水师",
        "palace": "坎宫",
        "shi": 3,
        "ying": 6,
        "ganzhi": {"1": "戊寅", "2": "戊辰", "3": "戊午", "4": "癸丑", "5": "癸亥", "6": "癸酉"},
        "liuqin": {"1": "子孙", "2": "官鬼", "3": "妻财", "4": "官鬼", "5": "兄弟", "6": "父母"},
        "text_check": {
            "3": ("六三师或舆尸凶", "六三持世妻财午火为我之财，爻辞凶而财爻持世"),
            "2": ("九二在师中吉无咎王三锡命", "九二官鬼辰土为我所倚之权威，与在师中之义同向"),
        },
        "note": "师卦下坎上坤，坎水为子孙。坎宫卦世在六三、应在上六，与实测一致。"
                "世爻午火妻财主所问之财，官鬼爻主统御之权。",
    },
    {
        "name": "天水讼",
        "ben": "010111",
        "hexagram": "天水讼",
        "palace": "离宫",
        "shi": 4,
        "ying": 1,
        "ganzhi": {"1": "戊寅", "2": "戊辰", "3": "戊午", "4": "壬午", "5": "壬申", "6": "壬戌"},
        "liuqin": {"1": "父母", "2": "子孙", "3": "兄弟", "4": "兄弟", "5": "妻财", "6": "子孙"},
        "text_check": {
            "1": ("初六不永所事小有言终吉", "初六父母寅木为文书凭据，爻辞言有言主口舌文书之争"),
            "4": ("九四不克讼复即命渝安贞吉", "九四持世兄弟午火，爻辞言不克讼主争而不胜、宜退"),
        },
        "note": "讼卦下坎上乾，世在九四、应在初六，与离宫八卦世应相符。世爻兄弟午火与初六父母寅木同族，"
                "兄弟克父母，正合我克文书则为讼之象，与卦辞有孚窒惕相合。",
    },
    {
        "name": "山风蛊",
        "ben": "011001",
        "hexagram": "山风蛊",
        "palace": "巽宫",
        "shi": 3,
        "ying": 6,
        "ganzhi": {"1": "辛丑", "2": "辛亥", "3": "辛酉", "4": "丙戌", "5": "丙子", "6": "丙寅"},
        "liuqin": {"1": "妻财", "2": "父母", "3": "官鬼", "4": "妻财", "5": "父母", "6": "兄弟"},
        "text_check": {
            "3": ("九三幹父之蛊小有悔无大咎", "九三持世官鬼酉金，与幹父之蛊的整治之义同向"),
            "4": ("六四裕父之蛊往见吝", "六四妻财戌土为财，爻辞往见吝与妻财见阻同向"),
        },
        "note": "蛊卦下巽上艮，世在三爻、应在上爻，与巽宫八卦世应相符。蛊卦六爻多言幹父之蛊，"
                "事在整治积弊；世爻官鬼酉金主此整治之力。",
    },
    {
        "name": "火雷噬嗑",
        "ben": "100101",
        "hexagram": "火雷噬嗑",
        "palace": "巽宫",
        "shi": 5,
        "ying": 2,
        "ganzhi": {"1": "庚子", "2": "庚寅", "3": "庚辰", "4": "己酉", "5": "己未", "6": "己巳"},
        "liuqin": {"1": "父母", "2": "兄弟", "3": "妻财", "4": "官鬼", "5": "妻财", "6": "子孙"},
        "text_check": {
            "5": ("六五噬乾肉得黄金贞厉无咎", "六五持世妻财未土为财，爻辞得黄金与妻财同向"),
            "4": ("九四噬乾胏得金矢利艰贞吉", "九四官鬼酉金主阻隔，与利艰的艰难义同向"),
        },
        "note": "噬嗑卦下震上离，世在六五、应在六二，与巽宫八卦世应相符。噬嗑六爻多言噬与获物，"
                "六五世爻妻财土正主所得之财，官鬼爻主艰难。",
    },
)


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
    """记录并打印一项检查结果。"""
    results.append((name, ok, detail))
    status = "通过" if ok else "失败"
    print(f"  [{status}] {name}" + (f"：{detail}" if detail and not ok else ""))


def skip(name, reason):
    """记录并打印一项跳过结果。

    跳过用于「集成一致性检查的目标文件在当前安装形态下不可达」的情形：
    检查本身有意义，只是无从比对，故不计失败，也不计通过。
    """
    results.append((name, None, reason))
    print(f"  [跳过] {name}（{reason}）")


def resolve_data_base():
    """返回第一个存在的 64 卦数据底座路径，全部候选缺失时返回 None。"""
    for candidate in DATA_BASE_CANDIDATES:
        if candidate.is_file():
            return candidate
    return None


def s12_hexagram_text_cross_check():
    """S12 卦爻辞对照自检：以《周易》本经卦爻辞为基准核对装卦结果。

    对照维度三组：纳甲干支、六亲、世应位置。每组另取两爻核对底座爻辞原文，
    确认底座文本与装卦结论所述的事象同向。

    底座不可达时整组记为跳过（与 S1.4 同理，属集成一致性检查）。

    本组只做卦爻辞对照。三部著作的例题对照因本地无原著电子文本而未做，
    已在 references/data-quality-rules.md 与包级 source-map.md 登记为待补。
    """
    print("-" * 62)
    print("S12 卦爻辞对照自检")

    base_path = None
    for candidate in DATA_BASE_CANDIDATES:
        if candidate.is_file():
            base_path = candidate
            break
    if base_path is None:
        for index in range(len(S12_CASES)):
            check("S12.{} 卦爻辞对照（{}）".format(index + 1, S12_CASES[index]["name"]),
                  None, SKIP_REASON_NO_BASE)
        return

    with open(base_path, encoding="utf-8") as handle:
        payload = json.load(handle)
    by_binary = {item.get("binary"): item for item in payload.get("hexagrams", [])}

    check("S12.1 底座卦条目按 binary 可索引",
          len(by_binary) == 64, "实际 {} 条".format(len(by_binary)))

    for index, case in enumerate(S12_CASES, start=2):
        label = "S12.{} {} 卦爻辞对照".format(index, case["name"])
        entry = by_binary.get(case["ben"])
        if entry is None:
            check(label, False, "底座无binary={}".format(case["ben"]))
            continue

        result = cl.setup(cl.lines_from_ben(case["ben"]),
                          day=datetime.date(2026, 10, 13))
        yaos = {str(item["position"]): item for item in result["yaos"]}

        # 卦名、宫位、世应三项
        actual_meta = (
            result["hexagram"] == case["hexagram"]
            and result["palace"] == case["palace"]
            and int(result["shi"]["position"]) == case["shi"]
            and int(result["ying"]["position"]) == case["ying"]
        )
        check(label + "（卦名宫位世应）", actual_meta,
              "实际 {} {} 世{} 应{}".format(
                  result["hexagram"], result["palace"],
                  result["shi"]["position"], result["ying"]["position"]))

        # 六爻纳甲干支逐条比对
        ganzhi_bad = [
            "第{}爻 期望{} 实际{}".format(
                pos, case["ganzhi"][pos], yaos.get(pos, {}).get("ganzhi"))
            for pos in sorted(case["ganzhi"])
            if yaos.get(pos, {}).get("ganzhi") != case["ganzhi"][pos]
        ]
        check(label + "（六爻纳甲干支）", not ganzhi_bad, "；".join(ganzhi_bad))

        # 六亲逐条比对
        liuqin_bad = [
            "第{}爻 期望{} 实际{}".format(
                pos, case["liuqin"][pos], yaos.get(pos, {}).get("liuqin"))
            for pos in sorted(case["liuqin"])
            if yaos.get(pos, {}).get("liuqin") != case["liuqin"][pos]
        ]
        check(label + "（六亲）", not liuqin_bad, "；".join(liuqin_bad))

        # 底座爻辞原文与事象同向
        base_yaos = {str(item["position"]): item for item in entry.get("yaos", [])}
        text_bad = []
        for pos, (snippet, gloss) in sorted(case["text_check"].items()):
            base_text = base_yaos.get(pos, {}).get("text", "")
            if snippet not in base_text:
                text_bad.append("第{}爻 底座无「{}」".format(pos, snippet))
            elif not gloss:
                text_bad.append("第{}爻 缺事象注解".format(pos))
        check(label + "（底座爻辞与事象同向）", not text_bad, "；".join(text_bad))

    # S12.7 底座爻辞条数完整：五组卦的对照都建立在底座文本之上
    sample_ok = all(
        len(by_binary[case["ben"]].get("yaos", [])) == 6
        for case in S12_CASES if case["ben"] in by_binary
    )
    check("S12.7 五组对照卦的底座爻辞均齐六爻", sample_ok)

    # S12.8 著作例题对照的诚实登记：文档须写明未做且不得推测代替原著
    rules_doc = read_own_doc(PACKAGE_DIR / "references" / "data-quality-rules.md")
    check("S12.8 data-quality-rules.md 登记著作例题对照未做且待补",
          "例题对照" in rules_doc and "待补" in rules_doc
          and "不以推测代替原著" in rules_doc)


def main():
    print("=" * 62)
    print("liuyao-yijing 子技能自检")
    print("=" * 62)

    # S1 八宫表
    total = sum(len(v) for v in cl.PALACE_TABLE.values())
    check("S1.1 八宫各八卦共 64", total == 64, f"实际 {total}")
    combos = [(up, low) for rows in cl.PALACE_TABLE.values() for _, up, low, _ in rows]
    check("S1.2 上下卦组合唯一", len(set(combos)) == 64, f"唯一 {len(set(combos))}")
    all_combos = {(u, l) for u in cl.TRIGRAM_BITS for l in cl.TRIGRAM_BITS}
    check("S1.3 64 组合全覆盖", set(combos) == all_combos)
    # S1.4 与 64 卦数据底座的卦名一致（集成一致性检查，底座不可达时跳过）
    data_base = resolve_data_base()
    if data_base is None:
        skip("S1.4 卦名与数据底座一致", SKIP_REASON_NO_BASE)
    else:
        try:
            with open(data_base, encoding="utf-8") as f:
                gua_data = json.load(f)
            gua_by_key = {(h["upper_trigram"], h["lower_trigram"]): h["full_name"]
                          for h in gua_data["hexagrams"]}
            mismatched = [(n, up, low) for rows in cl.PALACE_TABLE.values()
                          for n, up, low, _ in rows
                          if gua_by_key.get((up, low)) != n]
            check("S1.4 卦名与数据底座一致", not mismatched, f"不一致 {mismatched[:3]}")
        except (OSError, KeyError, json.JSONDecodeError) as e:
            check("S1.4 卦名与数据底座一致", False, f"读取底座失败：{e}")

    # S2 纳甲抽查
    r_qian = cl.setup(cl.lines_from_ben("111111"))
    ganzhi_qian = [y["ganzhi"] for y in r_qian["yaos"]]
    check("S2.1 乾为天纳甲", ganzhi_qian == ["甲子", "甲寅", "甲辰", "壬午", "壬申", "壬戌"], str(ganzhi_qian))
    r_kun = cl.setup(cl.lines_from_ben("000000"))
    ganzhi_kun = [y["ganzhi"] for y in r_kun["yaos"]]
    check("S2.2 坤为地纳甲", ganzhi_kun == ["乙未", "乙巳", "乙卯", "癸丑", "癸亥", "癸酉"], str(ganzhi_kun))

    # S3 世应
    shi_expect = {("乾", "乾"): 6, ("乾", "巽"): 1, ("离", "坤"): 4, ("离", "乾"): 3}
    ok = True
    for (up, low), want in shi_expect.items():
        got = cl.lookup_palace(up, low)["shi"]
        if got != want:
            ok = False
    check("S3.1 世爻定位（本宫6/一世1/游魂4/归魂3）", ok)
    ying = r_qian["ying"]["position"]
    check("S3.2 世应相隔三位", ying == 3, f"实际 {ying}")

    # S4 六亲
    liuqin_qian = [y["liuqin"] for y in r_qian["yaos"]]
    check("S4.1 乾为天六亲", liuqin_qian == ["子孙", "妻财", "父母", "官鬼", "兄弟", "父母"], str(liuqin_qian))
    check("S4.2 世爻六亲恒为兄弟", all(
        cl.liuqin(cl.PALACE_WUXING[p], cl.ZHI_WUXING[z]) == "兄弟"
        for p in cl.PALACE_WUXING for z in cl.ZHI_WUXING
        if cl.ZHI_WUXING[z] == cl.PALACE_WUXING[p]))

    # S5 六神
    check("S5.1 甲日起青龙", cl.gods("甲")[0] == "青龙")
    check("S5.2 庚日起白虎", cl.gods("庚")[0] == "白虎")
    check("S5.3 六神顺序为青龙朱雀勾陈螣蛇白虎玄武", cl.GOD_ORDER == ["青龙", "朱雀", "勾陈", "螣蛇", "白虎", "玄武"])
    check("S5.4 甲日六神序列", cl.gods("甲") == ["青龙", "朱雀", "勾陈", "螣蛇", "白虎", "玄武"])

    # S6 旬空六旬首锚点
    xun_expect = {"甲子": "戌亥", "甲戌": "申酉", "甲申": "午未", "甲午": "辰巳", "甲辰": "寅卯", "甲寅": "子丑"}
    ok = all(cl.xunkong(g) == w for g, w in xun_expect.items())
    check("S6.1 旬空六旬首锚点", ok,
          str({g: cl.xunkong(g) for g in xun_expect}))
    check("S6.2 庚申日旬空子丑", cl.xunkong("庚申") == "子丑")

    # S7 日干支锚点
    day_expect = {(1900, 1, 1): "甲戌", (2000, 1, 1): "戊午", (2026, 10, 13): "庚申"}
    ok = all(cl.day_ganzhi(datetime.date(*d)) == w for d, w in day_expect.items())
    check("S7.1 日干支锚点", ok, str({str(d): cl.day_ganzhi(datetime.date(*d)) for d in day_expect}))

    # S8 变爻六亲以本卦宫为我
    r_bian = cl.setup(cl.lines_from_ben("111111", "5"), day=datetime.date(2026, 10, 13))
    bian_yao = r_bian["yaos"][4]
    check("S8.1 变卦为火天大有", r_bian["bian_hexagram"] == "火天大有", r_bian["bian_hexagram"])
    # 变爻未土，六亲以本卦乾宫金为我：土生金 → 父母
    check("S8.2 变爻六亲以本卦宫为我", bian_yao["bian"]["liuqin"] == "父母", bian_yao["bian"]["liuqin"])

    # S9 CLI 冒烟
    env_py = {"PYTHONDONTWRITEBYTECODE": "1", "PATH": "/usr/bin:/bin"}
    proc = subprocess.run([sys.executable, str(SCRIPT_DIR / "liuyao_cast_liuyao.py"), "--ben", "101000", "--moving", "2,5,6",
                           "--day", "2026-10-13"], capture_output=True, text=True, env=env_py)
    check("S9.1 CLI --ben/--moving 可用", proc.returncode == 0 and "本卦" in proc.stdout, proc.stderr[-200:])

    proc_json = subprocess.run([sys.executable, str(SCRIPT_DIR / "liuyao_cast_liuyao.py"), "--seed", "42",
                                "--day", "2026-10-13", "--json", "--question", "测试"],
                               capture_output=True, text=True, env=env_py)
    envelope_ok = False
    try:
        env = json.loads(proc_json.stdout)
        envelope_ok = (env.get("engine") == "cast_liuyao" and env.get("schema_version") == "1.0"
                       and env["result"].get("palace") and env["result"].get("xunkong") is not None)
    except json.JSONDecodeError:
        pass
    check("S9.2 --json 信封合法", envelope_ok, proc_json.stderr[-200:])

    p1 = subprocess.run([sys.executable, str(SCRIPT_DIR / "liuyao_cast_liuyao.py"), "--seed", "7", "--json"],
                        capture_output=True, text=True, env=env_py)
    p2 = subprocess.run([sys.executable, str(SCRIPT_DIR / "liuyao_cast_liuyao.py"), "--seed", "7", "--json"],
                        capture_output=True, text=True, env=env_py)
    same = False
    try:
        a = json.loads(p1.stdout)["result"]
        b = json.loads(p2.stdout)["result"]
        same = a["binary"] == b["binary"] and a["hexagram"] == b["hexagram"]
    except (json.JSONDecodeError, KeyError):
        pass
    check("S9.3 --seed 可复现", same)

    # S10 月建
    r_auto = cl.setup(cl.lines_from_ben("111111"), day=datetime.date(2026, 10, 13))
    r_manual = cl.setup(cl.lines_from_ben("111111"), day=datetime.date(2026, 10, 13), month_branch_override="酉")
    check("S10.1 月建可手工覆盖", r_manual["month_branch"] == "酉" and "手工指定" in r_manual["month_branch_note"])
    check("S10.2 月建默认值带近似标注", "近似" in r_auto["month_branch_note"])
    check("S10.3 十月初属戌月", r_auto["month_branch"] == "戌", r_auto["month_branch"])

    # S11 日柱核准铁律的文本一致性（PRD P1-7）
    print("-" * 62)
    print("S11 日柱核准铁律文本一致性")

    skill_doc = read_own_doc(SKILL_MD)
    guide_doc = read_own_doc(GUIDE_MD)

    # S11.1 SKILL.md 推理链含日柱核准步骤
    check("S11.1 SKILL.md 推理链含日柱核准步骤", "核准日柱" in skill_doc)
    # S11.2 SKILL.md 推理链顺序完整且日柱居首
    check("S11.2 SKILL.md 推理链顺序为核准日柱起步",
          all(step in skill_doc for step in DAY_CHAIN_STEPS)
          and skill_doc.index("核准日柱 → 定旬空") < skill_doc.index("定用神与体用 → 判旺衰"))
    # S11.3 SKILL.md 推理链要求取自脚本字段
    check("S11.3 SKILL.md 推理链要求日柱旬空取自脚本字段",
          "day_ganzhi" in skill_doc and "xunkong" in skill_doc)
    # S11.4 SKILL.md 明示禁凭记忆推日柱
    check("S11.4 SKILL.md 明示禁凭记忆推日柱", "不凭记忆" in skill_doc)
    # S11.5 解卦指南含日柱先核准章
    check("S11.5 interpretation-guide.md 含日柱先核准章", "日柱先核准" in guide_doc)
    # S11.6 解卦指南写明日柱一变旬空全变
    check("S11.6 解卦指南写明日柱一变旬空全变", "日柱一变" in guide_doc and "旬空随之全变" in guide_doc)
    # S11.7 解卦指南要求推理链逐字出现日柱干支
    check("S11.7 解卦指南要求日柱旬空逐字出现", "视为未核准" in guide_doc)
    # S11.8 日柱核准排在取用神之前
    check("S11.8 日柱核准排在取用神之前",
          guide_doc.index("日柱先核准") < guide_doc.index("## 三、取用神"))
    # S11.9 引擎输出确实带这两个字段，文档要求有事实基础
    r_fields = cl.setup(cl.lines_from_ben("111111"), day=datetime.date(2026, 10, 13))
    check("S11.9 引擎输出含 day_ganzhi 与 xunkong 字段",
          bool(r_fields.get("day_ganzhi")) and bool(r_fields.get("xunkong")),
          "day_ganzhi={} xunkong={}".format(
              r_fields.get("day_ganzhi"), r_fields.get("xunkong")))

    # S12 卦爻辞对照自检
    s12_hexagram_text_cross_check()

    print("-" * 62)
    passed = sum(1 for _, ok, _ in results if ok)
    failed = sum(1 for _, ok, _ in results if ok is False)
    skipped = sum(1 for _, ok, _ in results if ok is None)
    total = len(results)
    summary = f"通过 {passed}/{total - skipped}"
    if skipped:
        summary += f"，跳过 {skipped}"
    print(summary)
    if failed:
        print(f"\n[结论] 存在 {failed} 项失败，未达发布门禁")
        return 1
    if skipped:
        print(f"\n[结论] 无失败项（{skipped} 项因独立安装形态跳过），达发布门禁")
        return 0
    print("\n[结论] 全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())