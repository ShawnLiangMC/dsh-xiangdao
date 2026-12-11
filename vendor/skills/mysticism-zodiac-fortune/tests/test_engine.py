# -*- coding: utf-8 -*-
"""运势引擎的确定性与结构契约。

**与 `tools/selftest.py` 的分工**：selftest 的门禁 1 验的是「730 天 ×
12 星座全量同日可复现」，抽样规模大、跑得慢；本文件验的是**同一日同一
星座两次调用是否字节级一致**这条最小契约，以及卡片结构本身的字段
完整性。两者判据重叠但粒度不同，且本文件可以在没有 pytest 的环境下
用 `python3 tests/test_engine.py` 直接跑。

运行：
    python3 tests/test_engine.py        # 无 pytest
    pytest tests/test_engine.py         # 有 pytest 时
"""

from __future__ import annotations

import json
import sys
from datetime import date, timedelta
from pathlib import Path
from typing import Dict

sys.path.insert(0, str(Path(__file__).resolve().parent))

from conftest import (  # noqa: E402
    DATA_DIR,
    KNOWLEDGE_DIR,
    load_module,
    run_module_tests,
)

FE = load_module("fortune_engine")

#: 抽样日期与星座。刻意避开节气切换日，让断言只针对确定性本身。
SAMPLE_DATES = (date(2026, 1, 15), date(2026, 3, 21), date(2026, 6, 15),
                date(2026, 9, 23), date(2026, 12, 22))


def _card(d: date, sign: str) -> Dict[str, object]:
    return FE.build_card(d, sign)


def test_same_day_same_sign_twice_identical() -> None:
    """同日同星座算两次，两次结果逐字节一致（门禁 1 的最小形态）。"""
    for d in SAMPLE_DATES:
        for sign in FE.SIGNS:
            a = json.dumps(_card(d, sign), ensure_ascii=False, sort_keys=True)
            b = json.dumps(_card(d, sign), ensure_ascii=False, sort_keys=True)
            assert a == b, f"{d} {sign} 两次调用结果不一致"


def test_card_structure_complete() -> None:
    """卡片必须含五个维度，每维带 `key`/`label`/`score`/`text`。"""
    for d in SAMPLE_DATES:
        for sign in FE.SIGNS:
            card = _card(d, sign)
            assert card.get("$schema"), f"{d} {sign} 卡片缺 $schema"
            dims = card["dimensions"]
            assert len(dims) == len(FE.DIMENSIONS), (
                f"{d} {sign} 维度数 {len(dims)} != "
                f"规格 {len(FE.DIMENSIONS)}")
            keys = [dim["key"] for dim in dims]
            assert keys == list(FE.DIMENSIONS), (
                f"{d} {sign} 维度键序 {keys} != 规格 {list(FE.DIMENSIONS)}")
            for dim in dims:
                assert str(dim["text"]).strip(), (
                    f"{d} {sign} 维度 {dim['key']} 正文为空")
                assert str(dim["label"]).strip(), (
                    f"{d} {sign} 维度 {dim['key']} 标签为空")


def test_score_range_within_spec() -> None:
    """总分与逐维分数都落在规格区间（门禁 2 的最小形态）。"""
    for d in SAMPLE_DATES:
        for sign in FE.SIGNS:
            card = _card(d, sign)
            total = card["scoreTotal"]
            assert isinstance(total, int), f"{d} {sign} 总分类型异常"
            assert FE.SCORE_MIN <= total <= FE.SCORE_MAX, (
                f"{d} {sign} 总分 {total} 越界 "
                f"[{FE.SCORE_MIN}, {FE.SCORE_MAX}]")
            for key, value in card["scores"].items():
                assert FE.DIM_SCORE_MIN <= value <= FE.DIM_SCORE_MAX, (
                    f"{d} {sign} 维度 {key} 分数 {value} 越界 "
                    f"[{FE.DIM_SCORE_MIN}, {FE.DIM_SCORE_MAX}]")
            assert card["tier"] in FE.TIERS, (
                f"{d} {sign} 档位 {card['tier']} 不在 {FE.TIERS}")


def test_unknown_sign_rejected() -> None:
    """未知星座名必须抛 `FortuneError`，不得静默出一张卡。"""
    try:
        FE.build_card(date(2026, 1, 15), "not_a_sign")
    except FE.FortuneError:
        return
    raise AssertionError("未知星座名未被拒绝，静默产出了卡片")


def test_dimensions_have_distinct_text() -> None:
    """同一张卡的五个维度正文不得完全相同（门禁 4 的最小形态）。"""
    for d in SAMPLE_DATES:
        for sign in FE.SIGNS:
            texts = [dim["text"] for dim in _card(d, sign)["dimensions"]]
            assert len(set(texts)) == len(texts), (
                f"{d} {sign} 同卡维度正文出现重复：{texts}")


def test_pool_file_loadable() -> None:
    """文案池 `knowledge/quotes.json` 必须存在且结构完整。

    **注意维度数为何不等**：引擎对外输出五维（含 `health`），文案池的
    `dimensions` 只有四个（overall/love/career/wealth），健康文案单独放在
    `healthQuotes` 键下。这是有意的分工，不是缺项，故此处分开校验。
    """
    pool_path = KNOWLEDGE_DIR / "quotes.json"
    assert pool_path.is_file(), f"文案池缺失：{pool_path}"
    pool = json.loads(pool_path.read_text(encoding="utf-8"))
    assert pool.get("$schema"), "文案池缺 $schema"
    for key in ("meta", "dimensions", "disclaimer"):
        assert key in pool, f"文案池缺 {key}"
    core = set(pool["dimensions"])
    assert core == set(FE.DIMENSIONS) - {"health"}, (
        f"文案池核心维度 {sorted(core)} 与引擎规格（除 health 外）不一致")
    assert "healthQuotes" in pool, "文案池缺 healthQuotes"
    assert "health" in FE.DIMENSIONS, "引擎规格缺 health 维度"


def test_consecutive_days_differ() -> None:
    """相邻两天的运势不应完全相同（同文案的退化形态）。"""
    for sign in ("aries", "leo", "scorpio"):
        d = date(2026, 5, 1)
        a = _card(d, sign)
        b = _card(d + timedelta(days=1), sign)
        assert json.dumps(a, ensure_ascii=False, sort_keys=True) != \
            json.dumps(b, ensure_ascii=False, sort_keys=True), (
            f"{sign} 连续两日输出完全相同")


if __name__ == "__main__":
    print("test_engine.py · 运势引擎确定性")
    passed, failed, total = run_module_tests(globals())
    sys.exit(1 if failed else 0)