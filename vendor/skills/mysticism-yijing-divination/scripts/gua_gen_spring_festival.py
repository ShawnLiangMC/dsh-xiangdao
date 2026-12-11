#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""春节日期表落盘与校验脚本（v2.2.1）。

职责：把「农历正月初一到公历日期」的来源表落盘为
references/gua-spring-festival.json，或对既有表做只读校验。

两种运行模式
------------
默认模式（只读校验，不写盘、不跨技能）：

    cd scripts
    PYTHONDONTWRITEBYTECODE=1 python3 gen_spring_festival.py

读取随包表 references/gua-spring-festival.json，核对年份区间、条数、日期格式与
meta 字段，打印结论。退出码 0 表示既有表可用，1 表示表缺失或损坏。

重建模式（须显式给出来源文件）：

    PYTHONDONTWRITEBYTECODE=1 python3 gen_spring_festival.py \
        --source <lunar-json> [--out <spring-festival-json>]

--source 接受由本包 meihua 农历引擎导出的农历正月初一表，两种结构皆可：

    {"lunar_new_year": {"1900": "1900-01-31", ...}}
    {"1900": "1900-01-31", ...}

--out 缺省写回 references/gua-spring-festival.json。

数据来源与许可
--------------
数据由本包自有资产生成，不引用、不复制任何第三方数据文件：

- 生成源：本专家包 meihua 子技能 scripts/meihua.py 中的 lunar_to_solar()。
  该农历引擎已对外部春节与闰月锚点做过核验，其压缩表覆盖 1900-01-31 至
  2100-12-29。
- 来源表由维护者在完整专家包内导出一次，导出命令见下方「来源表导出命令」。
  本脚本只消费该 JSON，不感知 meihua 的模块路径，也不导入该模块。
- 运行期 zodiac.py 只读落盘后的 JSON，不导入任何兄弟技能，各子技能保持独立打包。

来源表导出命令（维护者执行，只需一次；不在本脚本内）
--------------------------------------------------
在专家包根目录执行下列命令，把农历引擎的输出重定向为来源表文件：

    PYTHONDONTWRITEBYTECODE=1 python3 -c "
    import json, sys
    sys.path.insert(0, 'skills/meihua-yishu-divination/scripts')
    import meihua
    table = {str(y): '{:04d}-{:02d}-{:02d}'.format(*meihua.lunar_to_solar(y, 1, 1))
             for y in range(1900, 2101)}
    json.dump({'lunar_new_year': table}, open('lunar-new-year.json', 'w'),
              ensure_ascii=False, indent=1)
    "

随后把该文件路径传给本脚本的 --source。导出动作刻意留在脚本之外，
使 gua 子技能对 meihua 无运行期依赖，也不跨技能导入。

为什么要落表（历史缺陷记录）
---------------------------
zodiac.py 曾用「冬至之后第二个朔日为正月初一」的天文近似直接算春节，
在 1900 至 2100 年间有 6 年与农历表不符：1901、1920、1985、1996、2015 差 30 天，
1916 差 1 天。根因是该近似以冬至的力学时瞬间做比较，遇到与冬至同日或紧邻的朔日时
月序整体错位一个月。改为查表优先后消除该偏差；天文近似仅用于表外年份并明确标注。

纯 Python 标准库，python3 运行。
"""

import argparse
import json
import re
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
SKILL_DIR = SCRIPT_DIR.parent
OUT_PATH = SKILL_DIR / "references" / "gua-spring-festival.json"

MIN_YEAR = 1900
MAX_YEAR = 2100

GENERATOR = "gen_spring_festival.py"
GENERATED_BY = "小浣熊肖恩"
LICENSE = "MIT-0"

SOURCE_NOTE = (
    "由本专家包 meihua 子技能 scripts/meihua.py 的 lunar_to_solar() 生成，"
    "该农历引擎已对外部春节与闰月锚点核验，压缩表覆盖 1900-01-31 至 2100-12-29。"
    "属本包自有资产，不引用、不复制任何第三方数据文件。"
)

# ISO 日期格式（YYYY-MM-DD），用于校验来源表与落盘表的日期字段
ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

# meta 必填字段
REQUIRED_META_KEYS = ("schema_version", "generated_by", "license",
                      "generator", "generator_command", "source", "coverage")

# 随包落盘表承载映射的键名
PACKAGE_TABLE_KEYS = ("springs",)

# 农历来源表承载映射的键名
SOURCE_TABLE_KEYS = ("lunar_new_year", "springs")


def fail(message):
    """打印错误到标准错误并返回退出码 1。"""
    print("错误：{}".format(message), file=sys.stderr)
    return 1


def extract_table(payload, origin, table_keys):
    """从 JSON 对象中取出年份到日期串的映射。

    依次尝试 table_keys 指定的键；都不存在时，若顶层不含保留键 meta，
    则把顶层本身当作年份到日期的映射。

    Args:
        payload: 已解析的 JSON 对象。
        origin: 来源描述，用于错误提示。
        table_keys: 允许承载映射的键名，按优先级排列。

    Returns:
        dict[str, str]: 年份字符串到 ISO 日期串的映射。

    Raises:
        ValueError: 结构不符或含非法日期格式时抛出。
    """
    if not isinstance(payload, dict):
        raise ValueError("{} 顶层须为 JSON 对象".format(origin))
    table = None
    for key in table_keys:
        if key in payload:
            table = payload[key]
            break
    else:
        if "meta" in payload:
            raise ValueError("{} 缺 {} 键".format(
                origin, " 与 ".join(table_keys)))
        table = payload
    if not isinstance(table, dict):
        raise ValueError("{} 的 {} 须为 JSON 对象".format(origin, table_keys[0]))
    bad = sorted(key for key, value in table.items()
                 if not (isinstance(key, str) and isinstance(value, str)
                         and ISO_DATE.match(value)))
    if bad:
        raise ValueError("{} 含 {} 个非法年份或日期格式，首个为 {}".format(
            origin, len(bad), bad[0]))
    return dict(table)


def check_range(table, origin):
    """校验年份覆盖 1900 至 2100 且无缺漏，返回缺失年份列表。"""
    missing = [str(y) for y in range(MIN_YEAR, MAX_YEAR + 1) if str(y) not in table]
    if missing:
        raise ValueError("{} 缺 {} 个年份，首个为 {}".format(
            origin, len(missing), missing[0]))
    extra = sorted(key for key in table if not (key.isdigit() and MIN_YEAR <= int(key) <= MAX_YEAR))
    return missing, extra


def build_payload(table, source_desc):
    """组装 spring-festival.json 的完整结构。"""
    ordered = {str(year): table[str(year)] for year in range(MIN_YEAR, MAX_YEAR + 1)}
    return {
        "meta": {
            "schema_version": "1.0",
            "data_version": "2.2.1",
            "generated_by": GENERATED_BY,
            "license": LICENSE,
            "generator": GENERATOR,
            "generator_command": (
                "cd scripts && PYTHONDONTWRITEBYTECODE=1 "
                "python3 {} --source <lunar-json>".format(GENERATOR)),
            "source": SOURCE_NOTE,
            "source_argument": source_desc,
            "coverage": {
                "min_year": MIN_YEAR,
                "max_year": MAX_YEAR,
                "count": len(ordered),
                "missing_years": [],
            },
            "field": "springs 为年份字符串到公历日期 ISO 串的映射，键为四位年份",
            "usage": "zodiac.py 的 --year 优先查本表；表外年份退回天文近似并标注为近似值",
            "notes": [
                "本表为查表口径，1900 至 2100 年逐年可查，不做近似换算",
                "zodiac.py 的天文近似曾有 6 年偏差（1901、1920、1985、1996、2015 差 30 天，"
                "1916 差 1 天），根因是以冬至力学时瞬间比较导致月序错位；改为查表优先后消除",
                "表外年份使用修正后的天文规则（含冬至之月为十一月，正月为十一月之后第二个月），"
                "该规则在表内年份仍有 2 个边界年（1916、2099）与农历表差 1 至 30 天，"
                "故表外年份的春节日期一律标注为近似值",
                "年支以春节为界，春节前出生者归上一地支；本表只定年支，不承担农历月日换算",
            ],
            "warnings": [],
        },
        "springs": ordered,
    }


def verify_existing():
    """只读校验随包表，打印结论并返回退出码。不写盘，不导入兄弟技能。"""
    print("模式：只读校验随包表（不写盘，不跨技能导入）")
    if not OUT_PATH.is_file():
        return fail("随包表不存在：{}；请用 --source 传入农历来源表重建".format(
            OUT_PATH.name))
    try:
        payload = json.loads(OUT_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        return fail("随包表无法解析：{}".format(error))
    try:
        table = extract_table(payload, OUT_PATH.name, PACKAGE_TABLE_KEYS)
        missing, extra = check_range(table, OUT_PATH.name)
    except ValueError as error:
        return fail(str(error))
    meta = payload.get("meta") if isinstance(payload, dict) else None
    if not isinstance(meta, dict):
        return fail("随包表缺 meta 对象")
    lack = [key for key in REQUIRED_META_KEYS if not meta.get(key)]
    if lack:
        return fail("随包表 meta 缺字段：{}".format(lack))
    if meta.get("generated_by") != GENERATED_BY or meta.get("license") != LICENSE:
        return fail("随包表 meta 的作者或许可不符：{} / {}".format(
            meta.get("generated_by"), meta.get("license")))
    if extra:
        print("提示：{} 含 {} 个区间外年份（已保留，不影响查表）".format(
            OUT_PATH.name, len(extra)))
    print("  [通过] 文件：{}".format(OUT_PATH.name))
    print("  [通过] 年份范围：{} 至 {}，共 {} 条，无缺漏".format(
        MIN_YEAR, MAX_YEAR, len(table)))
    print("  [通过] meta 必填字段齐备，作者 {}，许可 {}".format(
        meta.get("generated_by"), meta.get("license")))
    print("  [通过] 结论：随包表可用，无需重建")
    return 0


def rebuild(source_path, out_path):
    """从来源表重建落盘表，打印结论并返回退出码。"""
    print("模式：重建（来源 {}）".format(source_path))
    if not source_path.is_file():
        return fail("来源表不存在：{}；导出命令见本脚本 docstring".format(source_path))
    try:
        payload = json.loads(source_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        return fail("来源表无法解析：{}".format(error))
    try:
        table = extract_table(payload, source_path.name, SOURCE_TABLE_KEYS)
        missing, extra = check_range(table, source_path.name)
    except ValueError as error:
        return fail(str(error))
    if extra:
        print("提示：来源表含 {} 个区间外年份，构建时按 {} 至 {} 截取".format(
            len(extra), MIN_YEAR, MAX_YEAR))
    out_payload = build_payload(table, source_path.name)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as handle:
        json.dump(out_payload, handle, ensure_ascii=False, indent=1)
        handle.write("\n")
    print("  [通过] 已写出：{}".format(out_path.name))
    print("  [通过] 年份范围：{} 至 {}，共 {} 条，缺 {}".format(
        MIN_YEAR, MAX_YEAR, out_payload["meta"]["coverage"]["count"],
        out_payload["meta"]["coverage"]["missing_years"] or "无"))
    print("  [通过] 结论：重建完成")
    return 0


def main():
    """解析命令行参数并执行，返回进程退出码。

    Returns:
        int: 0 表示成功，1 表示校验失败或参数错误。
    """
    parser = argparse.ArgumentParser(
        prog=GENERATOR,
        description="春节日期表落盘与校验工具。默认只读校验随包表；"
                    "重建须显式传入 --source 农历来源表。")
    parser.add_argument(
        "--source",
        metavar="LUNAR_JSON",
        help="农历正月初一来源表路径，由本包 meihua 农历引擎导出；"
             "结构可为 {\"lunar_new_year\": {\"年\": \"YYYY-MM-DD\"}} 或顶层直接为该映射")
    parser.add_argument(
        "--out",
        metavar="SPRING_JSON",
        help="重建时的输出路径，缺省写回 references/{}".format(OUT_PATH.name))
    args = parser.parse_args()

    if args.source:
        out_path = Path(args.out) if args.out else OUT_PATH
        return rebuild(Path(args.source), out_path)
    if args.out:
        return fail("--out 只能与 --source 同用；只读校验模式不接受输出路径")
    return verify_existing()


if __name__ == "__main__":
    sys.exit(main())