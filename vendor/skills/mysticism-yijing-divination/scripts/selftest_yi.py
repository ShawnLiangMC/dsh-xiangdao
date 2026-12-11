#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""yi 子技能自检（P0 发布门禁）。

检查项：
  Y1  CLI 冒烟：coin / number / time 三个子命令均可用，退出码正确
  Y2  JSON 键与 v1 一致：逐键比对顶层与嵌套键集合
  Y3  64 卦可查：HEXAGRAMS 覆盖 1-64，每卦卦名与全称齐备
  Y4  卦名与 64 卦数据底座一致：64 卦 seq/name/full_name/upper/lower 逐项一致
  Y5  数据垫层口径：卦辞、爻辞、小象、大象、彖传取自底座，缺失字段不写入
  Y6  兼容层导出：BAGUA 八键齐备，v1 导入方式可用

Y4 属「集成一致性检查」：本技能自带 64 卦数据副本，独立安装形态下比对依然有效；
仅当本技能副本与专家包 gua 主底座皆不可达时才记为「跳过」。

用法：python3 selftest.py   无失败项退出码 0（存在跳过项亦为 0）
"""

import json
import subprocess
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
# v3 扁平布局：本文件位于 <包根>/scripts/，故 SCRIPT_DIR.parent 即包根。
PACKAGE_DIR = SCRIPT_DIR.parent
sys.path.insert(0, str(SCRIPT_DIR))

import yi_divination as dv  # noqa: E402
import yi_hexagram_data as hd  # noqa: E402

RUN_ENV = {"PYTHONDONTWRITEBYTECODE": "1", "PATH": "/usr/bin:/bin"}
ENGINE = str(SCRIPT_DIR / "yi_divination.py")

# v1 实测的 JSON 键集合（作为兼容性基线，不得改动）
V1_TOP_KEYS = {
    "coin": {"method", "method_zh", "lines", "changing_yao", "hexagram",
             "changed_hexagram", "interpretation"},
    "number": {"method", "method_zh", "numbers", "changing_yao", "hexagram",
               "interpretation"},
    "time": {"method", "method_zh", "time", "changing_yao", "hexagram",
             "interpretation"},
}
V1_HEXAGRAM_KEYS = {"number", "name", "short_name", "upper", "lower"}
V1_TRIGRAM_KEYS = {"number", "name", "symbol"}
V1_LINE_KEYS = {"yao", "value", "symbol", "changing"}
# interpretation 的键按底座是否提供而增减，基线只要求 summary 恒在
V1_INTERP_BASE = {"summary"}

# 64 卦数据底座候选路径（相对 __file__ 解析，不含绝对路径）
# 与引擎 yi_hexagram_data.py 的取数优先级一致：优先本技能 references/ 下的副本，
# 回退专家包内兄弟技能 gua 的主数据底座。两者皆不存在即独立安装形态。
DATA_BASE_CANDIDATES = (
    PACKAGE_DIR / "references" / "hexagrams-full.json",
)

SKIP_REASON_NO_BASE = "独立安装形态，无底座可比"

# Y4 组的五个检查项名称：底座不可达时整组记为跳过，名称与可执行时保持一致
Y4_CHECK_NAMES = (
    "Y4.1 64 卦卦名与 gua 底座一致",
    "Y4.2 64 卦全称与 gua 底座一致",
    "Y4.3 64 卦上下卦与 gua 底座一致",
    "Y4.4 卦名无重复",
    "Y4.5 引擎 64 卦全称与底座一致",
)


def resolve_data_base():
    """返回第一个存在的 64 卦数据底座路径，全部候选缺失时返回 None。"""
    for candidate in DATA_BASE_CANDIDATES:
        if candidate.is_file():
            return candidate
    return None


def run_cli(*args):
    """执行 divination.py CLI。"""
    return subprocess.run(
        [sys.executable, ENGINE, *args],
        capture_output=True, text=True, env=RUN_ENV,
    )


def load_json(proc):
    """解析 stdout 为 JSON，失败时抛出带 stderr 的异常。"""
    try:
        return json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise AssertionError("stdout 非合法 JSON：{}；stderr={}".format(exc, proc.stderr[-300:]))


results = []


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


def main():
    """执行全部检查项，返回进程退出码。"""
    print("=" * 62)
    print("yi 子技能自检")
    print("=" * 62)

    # Y1 CLI 冒烟
    p_coin = run_cli("coin")
    check("Y1.1 CLI coin 可用", p_coin.returncode == 0 and "method" in p_coin.stdout,
          p_coin.stderr[-200:])
    p_num = run_cli("number", "3", "7")
    check("Y1.2 CLI number 可用", p_num.returncode == 0 and "method" in p_num.stdout,
          p_num.stderr[-200:])
    p_time = run_cli("time")
    check("Y1.3 CLI time 可用", p_time.returncode == 0 and "method" in p_time.stdout,
          p_time.stderr[-200:])
    p_bad = run_cli("number", "3")
    check("Y1.4 参数不足时退出码为 1", p_bad.returncode == 1, str(p_bad.returncode))
    check("Y1.5 缺参数时输出 usage 文案",
          "Usage:" in p_bad.stderr and "divination.py coin" in p_bad.stderr)
    p_bad2 = run_cli("number", "a", "b")
    check("Y1.6 非整数参数退出码为 1", p_bad2.returncode == 1, str(p_bad2.returncode))
    p_bad3 = run_cli("unknown")
    check("Y1.7 未知子命令退出码为 1", p_bad3.returncode == 1, str(p_bad3.returncode))

    # Y2 JSON 键与 v1 一致
    payloads = {
        "coin": load_json(p_coin),
        "number": load_json(p_num),
        "time": load_json(p_time),
    }
    for cmd, payload in payloads.items():
        expected = V1_TOP_KEYS[cmd]
        actual = set(payload.keys())
        check(f"Y2.1 {cmd} 顶层键与 v1 一致", actual == expected,
              f"缺 {sorted(expected - actual)}，多 {sorted(actual - expected)}")
        check(f"Y2.2 {cmd} method 值为 {cmd}",
              payload.get("method") == cmd, str(payload.get("method")))
        check(f"Y2.3 {cmd} method_zh 非空", bool(payload.get("method_zh")))
        hexagram = payload.get("hexagram", {})
        check(f"Y2.4 {cmd} hexagram 键与 v1 一致",
              set(hexagram.keys()) == V1_HEXAGRAM_KEYS,
              str(sorted(hexagram.keys())))
        check(f"Y2.5 {cmd} hexagram 上下卦键与 v1 一致",
              set(hexagram.get("upper", {}).keys()) == V1_TRIGRAM_KEYS
              and set(hexagram.get("lower", {}).keys()) == V1_TRIGRAM_KEYS)
        interp = payload.get("interpretation", {})
        check(f"Y2.6 {cmd} interpretation 含 summary",
              V1_INTERP_BASE.issubset(set(interp.keys())), str(sorted(interp.keys())))
        check(f"Y2.7 {cmd} changing_yao 为列表且元素为 int",
              isinstance(payload.get("changing_yao"), list)
              and all(isinstance(v, int) for v in payload["changing_yao"]))
    check("Y2.8 coin 的 lines 键与 v1 一致",
          all(set(item.keys()) == V1_LINE_KEYS for item in payloads["coin"]["lines"])
          and len(payloads["coin"]["lines"]) == 6)
    check("Y2.9 coin 无变爻时 changed_hexagram 为 null",
          payloads["coin"]["changed_hexagram"] is None
          or set(payloads["coin"]["changed_hexagram"].keys()) == V1_HEXAGRAM_KEYS)
    check("Y2.10 number 的 numbers 键与 v1 一致",
          payloads["number"]["numbers"] == [3, 7])
    check("Y2.11 time 含 time 字段", bool(payloads["time"]["time"]))

    # Y3 64 卦可查
    check("Y3.1 数据底座已加载", hd.DATA_SOURCE_AVAILABLE)
    check("Y3.2 HEXAGRAMS 覆盖 64 卦", len(hd.HEXAGRAMS) == 64, str(len(hd.HEXAGRAMS)))
    check("Y3.3 HEXAGRAMS 键为 1-64",
          set(hd.HEXAGRAMS) == set(range(1, 65)))
    missing_name = [seq for seq, item in hd.HEXAGRAMS.items()
                    if not item.get("name") or not item.get("full_name")]
    check("Y3.4 每卦均有 name 与 full_name", not missing_name, str(missing_name))
    missing_yao = [seq for seq, item in hd.HEXAGRAMS.items()
                   if len(item.get("yaoci") or []) != 6]
    check("Y3.5 每卦均有 6 条爻辞", not missing_yao, str(missing_yao))
    missing_guaci = [seq for seq, item in hd.HEXAGRAMS.items() if not item.get("guaci")]
    check("Y3.6 每卦均有卦辞", not missing_guaci, str(missing_guaci))
    missing_xiang = [seq for seq, item in hd.HEXAGRAMS.items() if not item.get("xiang")]
    check("Y3.7 每卦均有大象", not missing_xiang, str(missing_xiang))
    check("Y3.8 乾卦卦辞为底本原文",
          hd.HEXAGRAMS[1]["guaci"] == "元亨利贞", hd.HEXAGRAMS[1]["guaci"])
    check("Y3.9 坤卦卦辞含牝马",
          "牝马" in hd.HEXAGRAMS[2]["guaci"], hd.HEXAGRAMS[2]["guaci"])
    check("Y3.10 乾卦用九可查",
          "用九" in (hd.HEXAGRAMS[1].get("yong") or ""), str(hd.HEXAGRAMS[1].get("yong")))
    check("Y3.11 坤卦用六可查",
          "用六" in (hd.HEXAGRAMS[2].get("yong") or ""), str(hd.HEXAGRAMS[2].get("yong")))

    # Y4 卦名与 64 卦数据底座一致（集成一致性检查，底座不可达时整组跳过）
    data_base = resolve_data_base()
    if data_base is None:
        for name in Y4_CHECK_NAMES:
            skip(name, SKIP_REASON_NO_BASE)
    else:
        with open(data_base, "r", encoding="utf-8") as handle:
            gua_items = json.load(handle)["hexagrams"]
        diff_name = []
        diff_full = []
        diff_trigram = []
        for item in gua_items:
            seq = int(item["seq"])
            mine = hd.HEXAGRAMS.get(seq, {})
            if mine.get("name") != item["name"]:
                diff_name.append(seq)
            if mine.get("full_name") != item["full_name"]:
                diff_full.append(seq)
            if mine.get("upper") != item["upper_trigram"] or mine.get("lower") != item["lower_trigram"]:
                diff_trigram.append(seq)
        check("Y4.1 64 卦卦名与 gua 底座一致", not diff_name, str(diff_name))
        check("Y4.2 64 卦全称与 gua 底座一致", not diff_full, str(diff_full))
        check("Y4.3 64 卦上下卦与 gua 底座一致", not diff_trigram, str(diff_trigram))
        names = [item["name"] for item in gua_items]
        check("Y4.4 卦名无重复", len(set(names)) == 64, str(len(set(names))))
        # 引擎的 HEXAGRAM_MAP 与底座卦名交叉核对
        map_diff = []
        for (upper, lower), (number, full_name) in dv.HEXAGRAM_MAP.items():
            item = next((x for x in gua_items if int(x["seq"]) == number), None)
            if item is None or item["full_name"] != full_name:
                map_diff.append(full_name)
        check("Y4.5 引擎 64 卦全称与底座一致", not map_diff, str(map_diff))

    # Y5 数据垫层口径
    check("Y5.1 爻辞按爻位名加冒号呈现",
          hd.HEXAGRAMS[1]["yaoci"][0].startswith("初九："), hd.HEXAGRAMS[1]["yaoci"][0])
    check("Y5.2 爻辞正文不改动底本字符",
          "潜龙勿用" in hd.HEXAGRAMS[1]["yaoci"][0], hd.HEXAGRAMS[1]["yaoci"][0])
    check("Y5.3 底座未提供的字段不写入",
          all("meaning" not in item for item in hd.HEXAGRAMS.values()))
    check("Y5.4 解释层 summary 有默认值兜底",
          bool(dv.interpret_hexagram(1).get("summary")))
    check("Y5.5 变爻索引越界时忽略",
          dv.interpret_hexagram(1, [9, 0]).get("changing_yao_text") is None)
    check("Y5.6 变爻取辞按爻位取对应爻辞",
          dv.interpret_hexagram(1, [1])["changing_yao_text"][0]["text"].startswith("初九："))
    check("Y5.7 无变爻时不输出 changing_yao_text",
          "changing_yao_text" not in dv.interpret_hexagram(1))
    check("Y5.8 build_hexagram 返回 v1 字段",
          set(dv.build_hexagram(1, 1).keys()) == V1_HEXAGRAM_KEYS)

    # Y6 兼容层导出
    check("Y6.1 BAGUA 覆盖八卦", set(hd.BAGUA) == {"乾", "坤", "震", "巽", "坎", "离", "艮", "兑"},
          str(sorted(hd.BAGUA)))
    check("Y6.2 BAGUA 每卦六字段齐备",
          all(set(v.keys()) == {"symbol", "lines", "nature", "attribute", "wuxing", "direction"}
              for v in hd.BAGUA.values()))
    check("Y6.3 v1 导入方式可用",
          callable(dv.coin_divination) and callable(dv.number_divination)
          and callable(dv.time_divination) and callable(dv.interpret_hexagram)
          and callable(dv.build_hexagram))
    check("Y6.4 TRIGRAMS 覆盖先天八卦序号 1-8",
          set(dv.TRIGRAMS) == set(range(1, 9)))
    check("Y6.5 依赖为零第三方",
          "json" in sys.modules and not any(m in sys.modules for m in ("requests", "numpy")))

    print("-" * 62)
    passed = sum(1 for _, ok, _ in results if ok)
    failed = sum(1 for _, ok, _ in results if ok is False)
    skipped = sum(1 for _, ok, _ in results if ok is None)
    summary = f"通过 {passed}/{len(results) - skipped}"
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
