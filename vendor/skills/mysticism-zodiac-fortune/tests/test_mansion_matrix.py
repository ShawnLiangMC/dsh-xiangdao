# -*- coding: utf-8 -*-
"""二十八宿合盘矩阵的完整性与对称性。

**判据来源**：`engine/data/mansion-matrix.json` 的 `meta.invariants`
四条声明，以及 `references/capability-mansion.md` §3.3 表格里的同一批
不变量。本文件把这些声明**逐条落成可执行断言**。

**与 `tools/selftest.py` 的分工**：selftest 的门禁体系里没有覆盖矩阵
对称性与分布恒定（实测 `selftest.py` 全文对「对称」0 命中、对 `756`
仅 1 处引用），所以本文件不是重复造，而是补上这块判据。

运行：
    python3 tests/test_mansion_matrix.py
    pytest tests/test_mansion_matrix.py
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from conftest import (  # noqa: E402
    DATA_DIR,
    load_module,
    run_module_tests,
)

MC = load_module("mansion_compat")

MATRIX_PATH = DATA_DIR / "mansion-matrix.json"
MATRIX = json.loads(MATRIX_PATH.read_text(encoding="utf-8"))
ROWS = MATRIX["matrix"]
META = MATRIX["meta"]

#: 期望的关系类型分布（`meta.invariants` 第 3 条）。
EXPECTED_TYPE_DIST = {
    "荣亲": 168, "友衰": 168, "安坏": 168, "危成": 196, "业胎": 56,
}

#: 期望的距离分布（`meta.invariants` 第 4 条）。
EXPECTED_DIST_DIST = {"近": 252, "中": 224, "远": 224, None: 56}


def test_mansion_ring_is_28_unique() -> None:
    """宿序必须是 28 个互不相同的宿名。"""
    assert len(MC.MANSIONS) == 28, f"宿数 {len(MC.MANSIONS)} != 28"
    assert len(set(MC.MANSIONS)) == 28, "宿序含重复宿名"
    assert list(MATRIX["mansions"]) == list(MC.MANSIONS), (
        "落盘数据的宿序与引擎 MANSIONS 不一致")


def test_four_symbols_partition_28() -> None:
    """四象归属必须把 28 宿干净地切成四组各七宿。"""
    counts = Counter(MC.FOUR_SYMBOLS.values())
    assert dict(counts) == {"青龙": 7, "玄武": 7, "白虎": 7, "朱雀": 7}, (
        f"四象分组不是各七宿：{dict(counts)}")
    assert set(MC.FOUR_SYMBOLS) == set(MC.MANSIONS), (
        "四象归属未覆盖全部 28 宿")


def test_pair_count_is_756() -> None:
    """矩阵必须是 756 组异宿配对（28 × 27），不含自配。"""
    assert len(ROWS) == META["pairCount"] == 756, (
        f"矩阵行数 {len(ROWS)} 与 meta.pairCount {META['pairCount']} 不一致")
    assert len(ROWS) == 28 * 27, f"矩阵行数 {len(ROWS)} != 28 × 27 = 756"


def test_no_self_pairs() -> None:
    """矩阵刻意不含自配，矩阵里查不到 `角 × 角`。"""
    for row in ROWS:
        assert row["host"] != row["guest"], (
            f"矩阵含自配：{row['host']} × {row['guest']}")


def test_all_pairs_present_exactly_once() -> None:
    """每一组异宿配对恰好出现一次，不重不漏。"""
    seen = Counter((row["host"], row["guest"]) for row in ROWS)
    duplicated = [k for k, v in seen.items() if v > 1]
    assert not duplicated, f"配对重复出现：{duplicated[:5]}"
    expected = {(a, b) for a in MC.MANSIONS for b in MC.MANSIONS if a != b}
    assert set(seen) == expected, (
        f"配对集合不符：缺 {len(expected - set(seen))} 组，"
        f"多 {len(set(seen) - expected)} 组")


def test_symmetry_type() -> None:
    """不变式①：∀(i,j) i≠j，`type(i,j) == type(j,i)`。"""
    index = {(r["host"], r["guest"]): r for r in ROWS}
    for host, guest in index:
        assert index[(host, guest)]["type"] == index[(guest, host)]["type"], (
            f"{host} × {guest} 与 {guest} × {host} 的 type 不对称")


def test_symmetry_distance_is_asymmetric_by_design() -> None:
    """距离**不要求对称**，这是有据可依的设计而非缺陷。

    `engine/scripts/mansion_compat.py` 的 `classify()` 第四步注释原文：
    「文档明确『A 对 B 的关系 ≠ B 对 A 的关系』，故距离不要求对称，
    但必须可复现、可解释。」距离按**本命方顺数口径**（有向步数 n）
    划分，与 `arc`（短弧，对称）不是一回事。

    所以本断言验的是「距离由 n 唯一决定且可复现」，而不是「距离对称」。
    写成对称性断言会把这条设计判成 bug —— 那才是真正的假红。
    """
    ring = list(MC.MANSIONS)
    for host in MC.MANSIONS:
        ih = ring.index(host)
        for guest in MC.MANSIONS:
            if host == guest:
                continue
            ig = ring.index(guest)
            n = (ig - ih) % 28                     # 有向顺数步数
            rel_type = MC.classify(host, guest)["type"]
            if rel_type in ("命之星", "业胎"):
                expected = None
            elif (1 <= n <= 8) or (n >= 27):
                expected = "近"
            elif 9 <= n <= 17:
                expected = "中"
            else:
                expected = "远"
            got = MC.classify(host, guest)["distance"]
            assert got == expected, (
                f"{host}×{guest}（n={n}，{rel_type}）距离 {got} != "
                f"按有向口径应为 {expected}")


def test_arc_is_symmetric_short_arc() -> None:
    """`arc` 是短弧间距，必须对称（与 distance 不同，它才是对称量）。"""
    index = {(r["host"], r["guest"]): r for r in ROWS}
    for host, guest in index:
        assert index[(host, guest)]["arc"] == index[(guest, host)]["arc"], (
            f"{host} × {guest} 与 {guest} × {host} 的 arc 不对称")
        assert index[(host, guest)]["arc"] == \
            min(index[(host, guest)]["arc"], 28 - index[(host, guest)]["arc"]), (
            f"{host} × {guest} 的 arc 不是短弧值")


def test_role_swap_self_reflecting() -> None:
    """不变式②：角色互换自反，(hostRole, guestRole) 换向后互相一致。"""
    index = {(r["host"], r["guest"]): r for r in ROWS}
    for host, guest in index:
        forward = index[(host, guest)]
        reverse = index[(guest, host)]
        assert forward["hostRole"] == reverse["guestRole"], (
            f"{host}×{guest} 的 hostRole 与反向的 guestRole 不一致")
        assert forward["guestRole"] == reverse["hostRole"], (
            f"{host}×{guest} 的 guestRole 与反向的 hostRole 不一致")


def test_type_distribution_constant() -> None:
    """不变式③：荣亲168/友衰168/安坏168/危成196/业胎56。"""
    actual = Counter(r["type"] for r in ROWS)
    assert dict(actual) == EXPECTED_TYPE_DIST, (
        f"关系分布变了：{dict(actual)} != {EXPECTED_TYPE_DIST}")


def test_distance_distribution_constant() -> None:
    """不变式④：近252/中224/远224/无距离56。"""
    actual = Counter(r["distance"] for r in ROWS)
    assert dict(actual) == EXPECTED_DIST_DIST, (
        f"距离分布变了：{dict(actual)} != {EXPECTED_DIST_DIST}")


def test_type_distance_correspondence() -> None:
    """关系类型与距离强对应：业胎恒为无距离。"""
    for row in ROWS:
        if row["type"] == "业胎":
            assert row["distance"] is None, (
                f"{row['host']} × {row['guest']} 业胎却带距离")


def test_every_row_has_required_fields() -> None:
    """每一行都带齐关系类型、角色、四象、古典释义与关键词。"""
    for row in ROWS:
        where = f"{row['host']} × {row['guest']}"
        assert row["type"] in MC.RELATION_TYPES, f"{where} type 非法"
        assert row["hostRole"] and row["guestRole"], f"{where} 缺角色"
        assert str(row["classical"]).strip(), f"{where} 缺古典释义"
        assert row["keywords"], f"{where} 缺关键词"
        assert 2 <= row["compatibilityIndex"] <= 5, (
            f"{where} compatibilityIndex 越界")
        syms = row["fourSymbols"]
        assert syms["host"] == MC.FOUR_SYMBOLS[row["host"]], (
            f"{where} 四象与引擎归属不一致")
        assert syms["guest"] == MC.FOUR_SYMBOLS[row["guest"]], (
            f"{where} 四象与引擎归属不一致")


def test_regression_anchor() -> None:
    """回归锚点：角 × 亢 = 近荣亲（角为亲方，亢为荣方）。"""
    row = next(r for r in ROWS if r["host"] == "角" and r["guest"] == "亢")
    assert row["type"] == "荣亲", f"角×亢 type 实为 {row['type']}"
    assert row["distance"] == "近", f"角×亢 distance 实为 {row['distance']}"
    assert row["hostRole"] == "亲", f"角为亲方，实为 {row['hostRole']}"
    assert row["guestRole"] == "荣", f"亢为荣方，实为 {row['guestRole']}"


def test_classify_matches_matrix() -> None:
    """引擎 `classify()` 的结果与落盘矩阵逐字段一致（源同一条查表路径）。"""
    sample = ROWS[::97]                     # 抽样 8 组，避免全量过慢
    for row in sample:
        got = MC.classify(row["host"], row["guest"])
        for field in ("type", "distance", "hostRole", "guestRole",
                      "compatibilityIndex"):
            assert got[field] == row[field], (
                f"{row['host']}×{row['guest']} 的 {field} 不一致："
                f"引擎 {got[field]} vs 矩阵 {row[field]}")


def test_same_mansion_branch() -> None:
    """同宿走引擎分支：`命之星`，distance恒null、arc 恒 0、relation 恒同象。"""
    for mansion in MC.MANSIONS:
        got = MC.classify(mansion, mansion)
        assert got["type"] == "命之星", f"{mansion}×{mansion} type 非命之星"
        assert got["distance"] is None, f"{mansion}×{mansion} distance 非空"
        assert got["arc"] == 0, f"{mansion}×{mansion} arc 非 0"
        assert got["fourSymbols"]["relation"] == "同象", (
            f"{mansion}×{mansion} 四象关系非同象")


def test_birthday_mapping_grid_complete() -> None:
    """生日映射表：360 格中 358 格有效，2 格为占位。

    **占位的表示法是 JSON `null`，不是字符串「—」**。`meta.placeholderNote`
    里写的是「二月廿九、二月三十为『—』占位」，那是源表（Markdown 表格）
    的字面写法；落盘时已转成 `null`。按字符串比对会得到「占位格一个都
    找不到」的假失败，故此处按 `None` 判。
    """
    bmap = json.loads(
        (DATA_DIR / "birthday-mapping.json").read_text(encoding="utf-8"))
    meta = bmap["meta"]
    assert meta["totalCells"] == 360, f"总格数 {meta['totalCells']} != 360"
    assert meta["validCells"] == 358, f"有效格数 {meta['validCells']} != 358"
    assert meta["placeholderCells"] == 2, "占位格数不是 2"
    assert len(bmap["grid"]) == 30 and len(bmap["grid"][0]) == 12, (
        "生日映射表不是 30 × 12")

    # 占位格按「月序 + 日序」定位，二月廿九与三十。
    placeholders = [(month, day)
                    for day in range(1, 31)
                    for month in range(1, 13)
                    if bmap["grid"][day - 1][month - 1] is None]
    assert placeholders == [(2, 29), (2, 30)], (
        f"占位格位置变了：{placeholders}")

    # 闰月表按引擎规则外推，占位格同样为 None。
    leap_placeholders = [(month, day)
                         for day in range(1, 31)
                         for month in range(1, 13)
                         if bmap["leapGrid"][day - 1][month - 1] is None]
    assert leap_placeholders == placeholders, (
        f"闰月表占位格与平月不一致：{leap_placeholders}")

    # 其余 358 格必须都是合法宿名，不得有第三种取值。
    valid = set(MC.MANSIONS)
    for day in range(30):
        for month in range(12):
            value = bmap["grid"][day][month]
            if value is None:
                continue
            assert value in valid, (
                f"第{day + 1}日×第{month + 1}月取值 {value!r} 不是合法宿名")


if __name__ == "__main__":
    print("test_mansion_matrix.py · 二十八宿矩阵完整性")
    passed, failed, total = run_module_tests(globals())
    sys.exit(1 if failed else 0)