#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gua 子技能自检（P0 发布门禁）。

检查项：
  S1  数据底座加载（64 卦 / 384 爻 / 键完整 / 用九用六）
  S2  64 卦上下卦映射唯一且全覆盖（8×8=64 组合）
  S3  互卦公式（已知案例对照）
  S4  七种变爻取辞分支（构造 0-6 动爻场景）
  S5  CLI 冒烟（位置参数 / --json 信封 / --seed 可复现）
  S6  向后兼容（qi_gua() 返回键集合包含 v1 全部键）
  S7  verify_gua 反推动爻核验（唯一解 / 静卦 / 互卦强约束 / 动爻标注确认 / CLI / moving 入参三形式）
  S8  生肖地支速查（十二支齐备 / 六类关系对称 / 三入参等价 / JSON 信封 / 非法入参 /
      春节查表与近似交叉核对 / 历史缺陷年份回归）

用法：python3 selftest.py   全部通过退出码 0
"""

import itertools
import json
import subprocess
import sys
import tempfile
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
# v3 扁平布局：本文件位于 <包根>/scripts/，故 SCRIPT_DIR.parent 即包根。
PACKAGE_DIR = SCRIPT_DIR.parent
sys.path.insert(0, str(SCRIPT_DIR))

import gua_qi_gua as qg  # noqa: E402
import gua_verify_gua as vg  # noqa: E402
import gua_zodiac as zd  # noqa: E402

V1_KEYS = {
    "question", "time", "gua_info", "gua_name", "gua_full_name", "bian_gua_info",
    "bian_gua_name", "bian_gua_full_name", "yao_details", "binary_sequence", "bian_binary_sequence",
}

results = []


def check(name, ok, detail=""):
    results.append((name, ok, detail))
    status = "通过" if ok else "失败"
    print(f"  [{status}] {name}" + (f"：{detail}" if detail and not ok else ""))


def main():
    print("=" * 62)
    print("gua 子技能自检")
    print("=" * 62)

    # S1 数据底座
    data = qg.HEXAGRAM_DATA
    check("S1.1 卦数为 64", len(data) == 64, f"实际 {len(data)}")
    yao_total = sum(len(h.get("yaos", [])) for h in data)
    check("S1.2 爻总数为 384", yao_total == 384, f"实际 {yao_total}")
    keys_ok = all(all(k in h for k in ("index", "name", "full_name", "judgment", "upper", "lower", "palace", "binary")) for h in data)
    check("S1.3 每卦必备键齐备", keys_ok)
    check("S1.4 用九/用六存在", bool(data[0].get("yongjiu")) and bool(data[1].get("yongliu")))
    check("S1.5 卦序连续无重缺", [int(h["index"]) for h in data] == list(range(1, 65)))

    # S2 映射唯一性
    keys = [(h["upper"], h["lower"]) for h in data]
    check("S2.1 上下卦组合唯一", len(set(keys)) == 64)
    combos = {(u, l) for u in qg.BAGUA_NAMES for l in qg.BAGUA_NAMES}
    check("S2.2 64 组合全覆盖", set(keys) == combos, f"缺 {combos - set(keys)}")

    # S3 互卦公式（已知案例）
    # 泰卦（地天泰，111000）：互卦应为上震下兑（雷泽归妹）
    tai = qg.LIUSHISI_GUA[("坤", "乾")]
    hu_tai = qg.get_hu_gua(tuple(int(b) for b in tai["binary"]))
    check("S3.1 泰卦互卦为归妹", hu_tai["name"] == "归妹", f"实际 {hu_tai['name']}")
    # 乾卦（111111）：互卦为乾为天
    qian = qg.LIUSHISI_GUA[("乾", "乾")]
    hu_qian = qg.get_hu_gua(tuple(int(b) for b in qian["binary"]))
    check("S3.2 乾卦互卦为乾为天", hu_qian["name"] == "乾", f"实际 {hu_qian['name']}")

    # S4 七种取辞分支
    kun = qg.LIUSHISI_GUA[("坤", "坤")]  # 坤为地，000000
    qian_h = qg.LIUSHISI_GUA[("乾", "乾")]
    cases = [
        ([], 1, "静卦取本卦卦辞"),
        ([3], 2, "一爻变取该爻爻辞"),
        ([2, 5], 3, "二爻变取两变爻"),
        ([1, 3, 5], 4, "三爻变取本卦兼变卦卦辞"),
        ([1, 2, 4, 6], 5, "四爻变取两静爻"),
        ([1, 2, 3, 4, 5], 6, "五爻变取变卦静爻"),
        ([1, 2, 3, 4, 5, 6], 7, "六爻皆变"),
    ]
    ok_all = True
    for positions, expect_rule, desc in cases:
        texts = qg.select_texts(kun, positions, qian_h)
        rule_ok = texts["rule"] == expect_rule and texts["basis"] and all(b["text"] for b in texts["basis"])
        if not rule_ok:
            ok_all = False
            print(f"    场景 {desc}：rule={texts['rule']} 期望 {expect_rule}")
    check("S4.1 七种取辞分支", ok_all)
    # 乾六爻皆变应用「用九」
    texts_qian = qg.select_texts(qian_h, [1, 2, 3, 4, 5, 6], kun)
    check("S4.2 乾六爻皆变用「用九」", texts_qian["basis"][0]["label"] == "用九" and texts_qian["basis"][0]["text"] == "见群龙无首吉")
    # 坤六爻皆变应用「用六」
    texts_kun = qg.select_texts(kun, [1, 2, 3, 4, 5, 6], qian_h)
    check("S4.3 坤六爻皆变用「用六」", texts_kun["basis"][0]["label"] == "用六" and texts_kun["basis"][0]["text"] == "利永贞")

    # S5 CLI 冒烟
    proc = subprocess.run(
        [sys.executable, str(SCRIPT_DIR / "gua_qi_gua.py"), "自检冒烟：事业前景如何"],
        capture_output=True, text=True, env={"PYTHONDONTWRITEBYTECODE": "1", "PATH": "/usr/bin:/bin"},
    )
    check("S5.1 CLI 位置参数可用", proc.returncode == 0 and "本卦" in proc.stdout, proc.stderr[-200:])
    check("S5.2 文本输出含互卦与取辞", "互卦" in proc.stdout and "解卦取辞依据" in proc.stdout)

    proc_json = subprocess.run(
        [sys.executable, str(SCRIPT_DIR / "gua_qi_gua.py"), "信封测试", "--json", "--seed", "42"],
        capture_output=True, text=True, env={"PYTHONDONTWRITEBYTECODE": "1", "PATH": "/usr/bin:/bin"},
    )
    envelope_ok = False
    try:
        env = json.loads(proc_json.stdout)
        envelope_ok = (env.get("engine") == "qi_gua" and env.get("schema_version") == "1.0"
                       and "result" in env and "disclaimer" in env)
    except json.JSONDecodeError:
        pass
    check("S5.3 --json 信封合法", envelope_ok, proc_json.stderr[-200:])

    proc_seed1 = subprocess.run(
        [sys.executable, str(SCRIPT_DIR / "gua_qi_gua.py"), "复现测试", "--json", "--seed", "7"],
        capture_output=True, text=True, env={"PYTHONDONTWRITEBYTECODE": "1", "PATH": "/usr/bin:/bin"},
    )
    proc_seed2 = subprocess.run(
        [sys.executable, str(SCRIPT_DIR / "gua_qi_gua.py"), "复现测试", "--json", "--seed", "7"],
        capture_output=True, text=True, env={"PYTHONDONTWRITEBYTECODE": "1", "PATH": "/usr/bin:/bin"},
    )
    same = False
    try:
        r1 = json.loads(proc_seed1.stdout)["result"]
        r2 = json.loads(proc_seed2.stdout)["result"]
        same = r1["binary_sequence"] == r2["binary_sequence"] and r1["gua_name"] == r2["gua_name"]
    except (json.JSONDecodeError, KeyError):
        pass
    check("S5.4 --seed 可复现", same)

    # S6 向后兼容
    result = qg.qi_gua("兼容性测试问题")
    missing = V1_KEYS - set(result.keys())
    check("S6.1 v1 返回键全部保留", not missing, f"缺失 {missing}")
    check("S6.2 新增键存在", {"hu_gua_info", "hu_gua_name", "hu_gua_full_name", "changing_positions", "selected_texts"} <= set(result.keys()))

    # S7 verify_gua 反推动爻核验
    base_tai = vg.parse_yao_string("坤上乾下")  # 地天泰 111000
    hu_tai = vg.get_hu_yao(base_tai)
    check("S7.1 互卦推算与引擎一致", hu_tai == tuple(int(b) for b in qg.get_hu_gua(base_tai)["binary"]))

    # 地天泰动第 2、5 爻得水火既济（101010），应唯一反推回 [2, 5]
    rep = vg.verify(base_tai, hu_yao=hu_tai, bian_yao="101010", moving=[2, 5])
    check("S7.2 变卦可唯一反推动爻位", rep["unique"] and rep["moving_candidates"] == [[2, 5]],
          f"实际候选 {rep['moving_candidates'][:3]}")
    check("S7.3 互卦自洽", rep["hu"]["match"] is True and rep["consistent"])
    check("S7.4 动爻标注与变卦一致", rep["moving_confirmed"] is True)

    # 静卦：本卦与变卦相同，候选为空动爻
    rep_static = vg.verify(base_tai, bian_yao="111000")
    check("S7.5 静卦识别", rep_static["moving_candidates"] == [[]] and "静卦" in rep_static["verdict"])

    # 互卦与本卦矛盾时必须判不自洽（互卦为强约束）
    rep_bad = vg.verify(base_tai, hu_yao="000111", bian_yao="101010")
    check("S7.6 互卦矛盾判不自洽", rep_bad["hu"]["match"] is False and not rep_bad["consistent"])

    # 动爻标注错误须被识别
    rep_wrong = vg.verify(base_tai, bian_yao="101010", moving=[1, 3])
    check("S7.7 动爻标注错误可识别", rep_wrong["moving_confirmed"] is False)

    # 穷举回环：本卦全 64 种动爻组合均可反推回包含原组合的候选集
    exhaustive_ok = True
    for size in range(7):
        for combo in itertools.combinations(range(1, 7), size):
            positions = list(combo)
            derived = vg.flip_yao(base_tai, positions)
            if positions not in vg.verify(base_tai, bian_yao=derived)["moving_candidates"]:
                exhaustive_ok = False
    check("S7.8 全 64 种动爻组合回环自洽", exhaustive_ok)

    # 输入校验：非法六爻与越界动爻位须抛错
    err_ok = True
    for bad in (lambda: vg.verify("11100"), lambda: vg.verify(base_tai, moving=[7])):
        try:
            bad()
            err_ok = False
        except ValueError:
            pass
    check("S7.9 非法输入抛 ValueError", err_ok)

    proc_verify = subprocess.run(
        [sys.executable, str(SCRIPT_DIR / "gua_verify_gua.py"), "--gua", "111000",
         "--hu", "110100", "--bian", "101010", "--moving", "2,5"],
        capture_output=True, text=True, env={"PYTHONDONTWRITEBYTECODE": "1", "PATH": "/usr/bin:/bin"},
    )
    check("S7.10 verify_gua CLI 退出码 0",
          proc_verify.returncode == 0 and "第 2、5 爻" in proc_verify.stdout,
          proc_verify.stderr[-200:])

    proc_verify_bad = subprocess.run(
        [sys.executable, str(SCRIPT_DIR / "gua_verify_gua.py"), "--gua", "111000", "--hu", "000111"],
        capture_output=True, text=True, env={"PYTHONDONTWRITEBYTECODE": "1", "PATH": "/usr/bin:/bin"},
    )
    check("S7.11 verify_gua CLI 不自洽退出码 1", proc_verify_bad.returncode == 1)

    proc_verify_json = subprocess.run(
        [sys.executable, str(SCRIPT_DIR / "gua_verify_gua.py"), "--gua", "111000", "--bian", "101010", "--json"],
        capture_output=True, text=True, env={"PYTHONDONTWRITEBYTECODE": "1", "PATH": "/usr/bin:/bin"},
    )
    json_ok = False
    try:
        payload = json.loads(proc_verify_json.stdout)
        json_ok = (payload.get("engine") == "verify_gua" and payload["base"]["binary"] == "111000"
                   and payload["moving_candidates"] == [[2, 5]] and "disclaimer" in payload)
    except json.JSONDecodeError:
        pass
    check("S7.12 verify_gua --json 信封合法", json_ok, proc_verify_json.stderr[-200:])

    # S7.13-S7.15 moving 入参三形式等价（标量 / 字符串 / 序列）
    forms = (2, "2", [2], (2,))
    claims = [vg.verify(base_tai, bian_yao="101010", moving=m)["moving_claimed"] for m in forms]
    verdicts = {vg.verify(base_tai, bian_yao="101010", moving=m)["verdict"] for m in forms}
    check("S7.13 moving 三形式规整一致", all(c == [2] for c in claims) and len(verdicts) == 1,
          f"实际 {claims}")

    # 原始缺陷复现：moving 传标量整数不得抛裸 TypeError
    scalar_ok = True
    try:
        rep_scalar = vg.verify((1, 1, 1, 1, 1, 1), moving=3)
        scalar_ok = rep_scalar["moving_claimed"] == [3]
    except TypeError:
        scalar_ok = False
    check("S7.14 moving 传标量不再抛裸 TypeError", scalar_ok)

    # flip_yao 与 verify 共用同一规整逻辑（单值与多值分组比对）
    flip_ok = (vg.flip_yao(base_tai, 2) == vg.flip_yao(base_tai, "2") == vg.flip_yao(base_tai, [2])
               and vg.flip_yao(base_tai, "2,5") == vg.flip_yao(base_tai, [5, 2]) == vg.flip_yao(base_tai, (2, 5))
               and vg.flip_yao(base_tai, None) == base_tai == vg.flip_yao(base_tai, []))
    check("S7.15 flip_yao 三形式一致", flip_ok)

    # S7.16 非法动爻位一律抛 ValueError（0 / 7 / "abc" / 布尔 / 浮点）
    bad_values = (0, 7, "abc", [0], [7], "2,7", True, 2.5)
    err_kinds_ok = True
    for bad in bad_values:
        try:
            vg.verify(base_tai, bian_yao="101010", moving=bad)
            err_kinds_ok = False
        except ValueError:
            pass
        except Exception:
            err_kinds_ok = False
    check("S7.16 非法动爻位抛 ValueError", err_kinds_ok)

    # S7.17 空形式等价于未提供
    empty_ok = all(vg.normalize_moving(x) is None for x in (None, "", [], ","))
    check("S7.17 空形式等价于未提供", empty_ok)

    # S7.18 CLI 单值 --moving 可用
    proc_verify_scalar = subprocess.run(
        [sys.executable, str(SCRIPT_DIR / "gua_verify_gua.py"), "--gua", "111111", "--moving", "2"],
        capture_output=True, text=True, env={"PYTHONDONTWRITEBYTECODE": "1", "PATH": "/usr/bin:/bin"},
    )
    check("S7.18 CLI --moving 单值可用",
          proc_verify_scalar.returncode == 0 and "第 2 爻" in proc_verify_scalar.stdout,
          proc_verify_scalar.stderr[-200:])

    # S7.19 CLI 非法 --moving 退出码 2 并给中文提示
    proc_verify_badmv = subprocess.run(
        [sys.executable, str(SCRIPT_DIR / "gua_verify_gua.py"), "--gua", "111000", "--moving", "9"],
        capture_output=True, text=True, env={"PYTHONDONTWRITEBYTECODE": "1", "PATH": "/usr/bin:/bin"},
    )
    check("S7.19 CLI 非法动爻退出码 2 且有中文提示",
          proc_verify_badmv.returncode == 2 and "动爻位" in proc_verify_badmv.stderr,
          proc_verify_badmv.stderr[-200:])

    # S8 生肖地支速查
    zodiac_data = zd.load_data()
    twelve = zodiac_data["twelve"]
    by_branch = {item["branch"]: item for item in twelve}

    # S8.1-S8.2 十二地支与十二生肖齐备、无重无缺
    check("S8.1 十二地支齐备且无重复",
          [item["branch"] for item in twelve] == zd.BRANCH_ORDER
          and len(by_branch) == 12,
          str(len(twelve)))
    check("S8.2 十二生肖齐备且与地支一一对应",
          all(item["zodiac"] == zd.ZODIAC_OF_BRANCH[item["branch"]] for item in twelve)
          and {item["zodiac"] for item in twelve} == set(zd.ZODIAC_OF_BRANCH.values()))

    # S8.3-S8.6 两支关系须双向对称（甲的六合是乙，则乙的六合是甲）
    def pair_symmetric(field):
        return all(branch in by_branch[other][field]
                   for branch in zd.BRANCH_ORDER
                   for other in by_branch[branch][field])

    check("S8.3 六合 6 组双向对称", pair_symmetric("liuhe"))
    check("S8.4 六冲 6 组双向对称", pair_symmetric("liuchong"))
    check("S8.5 六害 6 组双向对称", pair_symmetric("liuhai"))
    check("S8.6 六合六冲六害各为 6 组（12 支每支恰好一个对位）",
          all(len(by_branch[branch][field]) == 1
              for branch in zd.BRANCH_ORDER
              for field in ("liuhe", "liuchong", "liuhai")))

    # S8.7-S8.8 三合四局、三会四方局：三支成局且组内两两互为同组
    def group_wellformed(field):
        return all(
            len(by_branch[branch][field]) == 2
            and all(branch in by_branch[partner][field]
                    for partner in by_branch[branch][field])
            for branch in zd.BRANCH_ORDER)

    check("S8.7 三合 4 局每局 3 支且组内互为三合", group_wellformed("sanhe"))
    check("S8.8 三会 4 局每局 3 支且组内互为三会", group_wellformed("sanhui"))
    check("S8.9 三合局名齐备（申子辰水等 4 局）",
          {item["sanhe_group"] for item in twelve} == {
              "申子辰合水局", "亥卯未合木局", "寅午戌合火局", "巳酉丑合金局"})
    check("S8.10 三会方局名齐备（东方木等 4 方）",
          {item["sanhui_group"] for item in twelve} == {
              "寅卯辰会东方木", "巳午未会南方火", "申酉戌会西方金", "亥子丑会北方水"})

    # S8.11 三刑口径：寅巳申、丑戌未为三支互刑；子卯为两支互刑；辰午酉亥为自刑
    xing_ok = True
    for branch in zd.BRANCH_ORDER:
        entry = by_branch[branch]
        kind = entry["xing_kind"]
        if kind == "自刑":
            xing_ok = xing_ok and entry["xing"] == [branch]
        else:
            expected = 1 if kind == "无礼之刑" else 2
            xing_ok = (xing_ok and len(entry["xing"]) == expected
                       and all(branch in by_branch[partner]["xing"]
                               for partner in entry["xing"]))
    check("S8.11 三刑互刑两组、自刑四支", xing_ok)
    check("S8.12 三刑组名齐备（无恩、恃势、无礼、自刑）",
          {item["xing_kind"] for item in twelve} == {"无恩之刑", "恃势之刑", "无礼之刑", "自刑"})

    # S8.13 五行与方位、时辰字段齐备且地支唯一
    check("S8.13 每支五行、方位、时辰齐备",
          all(item["wuxing"] and item["direction"] and item["hour_range"]
              for item in twelve))
    check("S8.14 时辰区间连续覆盖 24 小时",
          sorted(item["hour_start"] for item in twelve)
          == sorted(item["hour_end"] for item in twelve))

    # S8.15 三入参等价：同一地支用年份、地支、生肖查，结果完全一致
    data_by_year = zd.query(zodiac_data, zd.resolve_branch(year=1998)[0])
    data_by_branch = zd.query(zodiac_data, zd.resolve_branch(branch="寅")[0])
    data_by_zodiac = zd.query(zodiac_data, zd.resolve_branch(zodiac="虎")[0])
    check("S8.15 三入参查询结果一致（1998/寅/虎 同指寅木虎）",
          data_by_year == data_by_branch == data_by_zodiac
          and data_by_year["branch"] == "寅" and data_by_year["zodiac"] == "虎")

    # S8.16 查询结果与数据文件逐字一致（脚本不额外捏造关系）
    sample_entry = by_branch["申"]
    sample_query = zd.query(zodiac_data, "申")
    check("S8.16 查询结果与数据文件一致",
          sample_query["zodiac"] == sample_entry["zodiac"]
          and sample_query["wuxing"] == sample_entry["wuxing"]
          and all(any(item["field"] == field and item["branches"] == sample_entry[field]
                      for item in sample_query["relations"])
                  for field in zd.RELATION_FIELDS if sample_entry[field]))

    # S8.17 五行五类齐备（生我/我生/克我/我克/比和）
    profile = zd.query(zodiac_data, "寅")["wuxing_profile"]
    check("S8.17 五行五类齐备且取值合法",
          set(profile["category"]) == {"bihe", "sheng_wo", "wo_sheng", "ke_wo", "wo_ke"}
          and all(value in {"木", "火", "土", "金", "水"}
                  for value in profile["category"].values()))

    # S8.18 春节日期：查表口径逐条比对（1900 至 2100 逐年可查）
    # 回归锚点含 6 个历史缺陷年份：1901、1916、1920、1985、1996、2015
    # 旧的天文近似在这 6 年分别差 30、1、30、30、30、30 天
    spring_table = zd._load_spring_table()
    spring_ok = True
    for year, expect in ((1900, "1900-01-31"), (1901, "1901-02-19"), (1916, "1916-02-03"),
                         (1920, "1920-02-20"), (1984, "1984-02-02"), (1985, "1985-02-20"),
                         (1990, "1990-01-27"), (1996, "1996-02-19"), (2000, "2000-02-05"),
                         (2015, "2015-02-19"), (2024, "2024-02-10"), (2025, "2025-01-29"),
                         (2026, "2026-02-17"), (2030, "2030-02-03"), (2099, "2099-01-21")):
        got = zd.spring_festival(year)[0].isoformat()
        if got != expect:
            spring_ok = False
            print("    春节锚点 {} 期望 {} 得 {}".format(year, expect, got))
    check("S8.18 春节查表日期逐条一致（15 个锚点，含 6 个历史缺陷年份）", spring_ok)

    # S8.19 春节表覆盖 1900 至 2100 逐年无缺
    coverage_ok = (len(spring_table) == 201
                   and all(str(year) in spring_table for year in range(1900, 2101)))
    check("S8.19 春节表覆盖 1900 至 2100 共 201 年无缺漏", coverage_ok)

    # S8.20 查表与天文近似交叉核对（表内年份，容许 2 个边界年差异）
    cross_bad = []
    for year in range(1900, 2101):
        table_date = zd.spring_festival(year)[0]
        astro_date = zd.spring_festival_astronomic(year)
        if table_date != astro_date:
            cross_bad.append(year)
    check("S8.20 查表与天文近似在表内一致（差异仅限已知边界年）",
          set(cross_bad) == {1916, 2099}, "差异年 {}".format(cross_bad))

    # S8.21 表外年份退回近似并明确标注
    outside_ok = True
    for year in (1899, 2101, 1850, 2150):
        info = zd.year_branch(year)
        if (info["spring_source"] != "astronomic-approx"
                or "近似" not in info["note"] or info["spring_in_table_range"]):
            outside_ok = False
    check("S8.21 表外年份标注为天文近似值", outside_ok)

    # S8.22 表内年份标注为查表值且附来源
    inside_ok = all(zd.year_branch(year)["spring_source"] == "table"
                    and "查表" in zd.year_branch(year)["note"]
                    for year in (1900, 1996, 2015, 2100))
    check("S8.22 表内年份标注为查表值", inside_ok)

    # S8.23 春节表文件缺失或缺记录时报错
    tmp_bad = Path(tempfile.gettempdir()) / "_gua_selftest_bad_spring.json"
    try:
        tmp_bad.write_text(json.dumps({"meta": {}}), encoding="utf-8")
        try:
            zd._load_spring_table(tmp_bad)
            spring_err_ok = False
        except ValueError as exc:
            spring_err_ok = "springs" in str(exc)
        check("S8.23 春节表缺 springs 映射抛 ValueError", spring_err_ok)
    finally:
        if tmp_bad.exists():
            tmp_bad.unlink()

    try:
        zd._load_spring_table(PACKAGE_DIR / "references" / "not-exist.json")
        missing_ok = False
    except ValueError as exc:
        missing_ok = "无法读取" in str(exc)
    check("S8.24 春节表文件缺失抛 ValueError", missing_ok)

    # S8.25 年支与生肖对应（1984 甲子鼠、1990 庚午马、2024 甲辰龙）
    ganzhi_ok = (zd.year_branch(1984)["zodiac"] == "鼠"
                 and zd.year_branch(1990)["zodiac"] == "马"
                 and zd.year_branch(2024)["zodiac"] == "龙"
                 and zd.year_branch(2024)["ganzhi"] == "甲辰")
    check("S8.25 年支干支与生肖对应（1984 鼠 / 1990 马 / 2024 甲辰龙）", ganzhi_ok)

    # S8.26 元数据齐备：schema_version、作者、许可、notes、优先级
    meta = zodiac_data.get("meta", {})
    check("S8.26 meta 含 schema_version、generated_by、license、notes、priority",
          bool(meta.get("schema_version")) and bool(meta.get("generated_by"))
          and bool(meta.get("license")) and isinstance(meta.get("notes"), list)
          and meta["notes"] and isinstance(meta.get("priority"), list) and meta["priority"])

    # S8.21 --json 信封合法
    proc_zodiac = subprocess.run(
        [sys.executable, str(SCRIPT_DIR / "gua_zodiac.py"), "--branch", "寅", "--json"],
        capture_output=True, text=True, env={"PYTHONDONTWRITEBYTECODE": "1", "PATH": "/usr/bin:/bin"},
    )
    zodiac_json_ok = False
    try:
        envelope = json.loads(proc_zodiac.stdout)
        zodiac_json_ok = (envelope.get("engine") == "zodiac"
                          and envelope.get("schema_version") == "1.0"
                          and envelope["result"]["branch"] == "寅"
                          and envelope["source"]["approx_note"]
                          and "disclaimer" in envelope)
    except (json.JSONDecodeError, KeyError):
        pass
    check("S8.27 zodiac --json 信封合法", zodiac_json_ok, proc_zodiac.stderr[-200:])

    # S8.28 非法入参抛 ValueError（入参缺失、多入参、错字、地支生肖错位）
    err_inputs = (
        lambda: zd.resolve_branch(),
        lambda: zd.resolve_branch(branch="寅", zodiac="虎"),
        lambda: zd.resolve_branch(branch="甲"),
        lambda: zd.resolve_branch(zodiac="麒"),
        lambda: zd.resolve_branch(branch="虎"),
        lambda: zd.resolve_branch(zodiac="寅"),
        lambda: zd.resolve_branch(year=1599),
        lambda: zd.resolve_branch(year=2201),
        lambda: zd.resolve_branch(year="1990"),
        lambda: zd.resolve_branch(year=1990.0),
        lambda: zd.resolve_branch(year=True),
    )
    zodiac_err_ok = True
    for bad in err_inputs:
        try:
            bad()
            zodiac_err_ok = False
        except ValueError:
            pass
    check("S8.28 非法入参抛 ValueError", zodiac_err_ok)

    # S8.23 CLI 退出码：正常 0，入参错误 2
    proc_zodiac_bad = subprocess.run(
        [sys.executable, str(SCRIPT_DIR / "gua_zodiac.py"), "--branch", "甲"],
        capture_output=True, text=True, env={"PYTHONDONTWRITEBYTECODE": "1", "PATH": "/usr/bin:/bin"},
    )
    proc_zodiac_ok = subprocess.run(
        [sys.executable, str(SCRIPT_DIR / "gua_zodiac.py"), "--zodiac", "鼠"],
        capture_output=True, text=True, env={"PYTHONDONTWRITEBYTECODE": "1", "PATH": "/usr/bin:/bin"},
    )
    check("S8.29 CLI 正常退出码 0 且含地支与五行",
          proc_zodiac_ok.returncode == 0 and "地支 子" in proc_zodiac_ok.stdout
          and "五行 水" in proc_zodiac_ok.stdout, proc_zodiac_ok.stderr[-200:])
    check("S8.30 CLI 非法入参退出码 2 且给中文提示",
          proc_zodiac_bad.returncode == 2 and "无法识别地支" in proc_zodiac_bad.stderr,
          proc_zodiac_bad.stderr[-200:])

    # S8.25 数据路径相对 __file__ 解析，源码不含绝对路径字面量
    zodiac_source = (SCRIPT_DIR / "gua_zodiac.py").read_text(encoding="utf-8")
    abs_markers = ("/Us" + "ers/", "C:" + chr(92) + "Users", chr(92) + "Users")
    check("S8.31 zodiac 源码不含绝对路径字面量",
          not any(marker in zodiac_source for marker in abs_markers))

    print("-" * 62)
    passed = sum(1 for _, ok, _ in results if ok)
    print(f"通过 {passed}/{len(results)}")
    if passed != len(results):
        print("\n[结论] 存在失败项，未达发布门禁")
        return 1
    print("\n[结论] 全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
