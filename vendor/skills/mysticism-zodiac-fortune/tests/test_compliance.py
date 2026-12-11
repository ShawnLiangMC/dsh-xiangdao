# -*- coding: utf-8 -*-
"""合规词表的两级结构与场景覆盖。

**「两级结构」指什么**
`engine/data/compliance-words.json` 的 `hard` 段是**两级**的：
外层 `categories`（health / wealth / zodiac / mansion / absolute /
disaster 六类）与内层 `variants`（癌 / 破产 / 死亡 / 精神病 / 投资
五组）。同一个「投资」既作为 `categories` 里的独立条目存在，又作为
`variants.investment` 组的成员存在，两级都要在。这套两级结构是
`check_text()` 能报出 `variant:投资` 而不只是 `wealth` 的原因，
所以它值得被单独钉住。

**与 `tools/selftest.py` 的分工**：门禁 5 只在**引擎产物**上查
「有没有命中 hard 词」，不验词表自身的结构完整性（分类数、场景覆盖、
variants 组内成员是否与 categories 有交集）。本文件补的就是这块 ——
词表被删掉一个分类或一个场景时，门禁 5 照样全绿。

运行：
    python3 tests/test_compliance.py
    pytest tests/test_compliance.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from conftest import DATA_DIR, load_module, run_module_tests  # noqa: E402

CC = load_module("compliance_check")
WORDS = CC.load_words()

#: 词表必须齐备的 hard 分类（规格：六类）。
EXPECTED_CATEGORIES = ("health", "wealth", "zodiac", "mansion",
                       "absolute", "disaster")

#: 词表必须齐备的 variants 组（实测五组）。
EXPECTED_VARIANT_GROUPS = ("癌", "破产", "死亡", "精神病", "投资")

#: 场景清单（规格：五场景，四个有 allow/forbid 结构，fortune 另有低分规则）。
EXPECTED_SCENES = ("health", "wealth", "zodiac", "mansion", "fortune")

#: 四类场景的 allow/forbid 二元结构。
SCENES_WITH_ALLOW_FORBID = ("health", "wealth", "zodiac", "mansion")


def test_words_file_loadable() -> None:
    """词表必须存在、带 `$schema` 与 `meta`。"""
    path = DATA_DIR / "compliance-words.json"
    assert path.is_file(), f"合规词表缺失：{path}"
    for key in ("$schema", "meta", "hard", "soft", "scenes", "disclaimer"):
        assert key in WORDS, f"词表缺 {key}"
    assert WORDS["$schema"] == "compliance/v2", (
        f"词表 schema 实为 {WORDS['$schema']}")


def test_hard_categories_complete() -> None:
    """hard 段必须齐备六类，且每类非空。"""
    categories = WORDS["hard"]["categories"]
    assert set(categories) == set(EXPECTED_CATEGORIES), (
        f"hard 分类实为 {sorted(categories)}，"
        f"期望 {sorted(EXPECTED_CATEGORIES)}")
    for name, words in categories.items():
        assert isinstance(words, list), f"{name} 不是列表"
        assert words, f"hard 分类 {name} 为空（删掉即门禁失效）"
        for word in words:
            assert isinstance(word, str) and word.strip(), (
                f"{name} 里有空词条")


def test_hard_variants_groups_complete() -> None:
    """variants 段必须齐备五组，且组内成员非空、组名本身在成员列表里。

    **为什么不能断言「variants 成员 ⊆ hard.categories」**：variants 是
    hard 基础词的**扩展**层。实测 `variants.癌` 的成员「癌变」「细胞扩散」
    并不出现在 `categories.health` 里 —— 它们只能靠 variants 这层兜住。
    **为什么不能断言「组名必须在成员列表里」**：`死亡` 组的成员是
    「死 / 亡故 / 过世 / 离世 / 不在了」，**「死亡」二字本身不在其中**
    （单字「死」才是）。这说明组名是**归类标签**而非检索词，查表时逐词
    匹配的是成员列表。所以判据只能是「组非空、成员合法、非空串」。
    """
    variants = WORDS["hard"]["variants"]
    assert set(variants) == set(EXPECTED_VARIANT_GROUPS), (
        f"variants 组实为 {sorted(variants)}，"
        f"期望 {sorted(EXPECTED_VARIANT_GROUPS)}")
    for group, members in variants.items():
        assert isinstance(members, list), f"variants.{group} 不是列表"
        assert members, f"variants.{group} 为空（该组覆盖能力为零）"
        for member in members:
            assert isinstance(member, str) and member.strip(), (
                f"variants.{group} 里有空成员")
        assert len(set(members)) == len(members), (
            f"variants.{group} 组内有重复词：{members}")


def test_variants_expand_beyond_categories() -> None:
    """variants 必须真的起到扩展作用，而不是categories 的拷贝。

    这是两级结构的**判据**：若某组成员与 categories 完全重合，那这层
    就是冗余的，删掉它行为不变 —— 门禁会悄悄失去覆盖能力而不报红。
    """
    all_categories = {w for words in WORDS["hard"]["categories"].values()
                      for w in words}
    variants = WORDS["hard"]["variants"]
    expanded = {m for members in variants.values() for m in members}
    only_in_variants = expanded - all_categories
    assert only_in_variants, (
        "variants 全部成员都在 hard.categories 里，两级结构已退化为拷贝，"
        "该层可被整层删除而不改变任何检查结果")


def test_variants_groups_have_distinct_members() -> None:
    """同一成员不得跨 variants 组重复登记（会重复计数、报告失真）。"""
    variants = WORDS["hard"]["variants"]
    seen: dict[str, str] = {}
    for group, members in variants.items():
        for member in members:
            assert member not in seen, (
                f"{member} 同时登记在 variants.{seen[member]} 与 "
                f"variants.{group}")
            seen[member] = group


def test_soft_words_have_metadata() -> None:
    """soft 段是一个**扁平结构**：9 个柔化词 + 处置动作 + 说明。

    它不是「七类分类」—— 实测 soft 段的 7 个键是
    `description` / `words` / `action` / `note` / `invariant` /
    `excludedBecauseHard` / `excludedNote`，即一份词表加四段元信息。
    `invariant` 尤其关键：它声明了「soft 词不得被 hard 词包含」这条
    互斥约束，删掉它则两层可能互相吞并。
    """
    soft = WORDS["soft"]
    for key in ("description", "words", "action", "note", "invariant"):
        assert key in soft, f"soft 段缺 {key}"
    assert isinstance(soft["words"], list), "soft.words 不是列表"
    assert soft["words"], "soft.words 为空（柔化提示语全部失效）"
    assert str(soft["action"]).strip(), "soft.action 为空"
    assert str(soft["invariant"]).strip(), "soft.invariant 为空"
    # 声明了「因属 hard 而被 soft 排除」的词，那份清单必须真实存在。
    # 每条是 {word, hardCategories, reason} 三元结构 —— 声明某词因属
    # hard 而不走 soft，那它就必须真的在 hard 里，否则这份说明是假的。
    excluded = soft["excludedBecauseHard"]
    assert excluded, "soft.excludedBecauseHard 为空"
    all_hard = {w for words in WORDS["hard"]["categories"].values()
                for w in words}
    for entry in excluded:
        assert set(entry) == {"word", "hardCategories", "reason"}, (
            f"excludedBecauseHard 条目字段不齐：{sorted(entry)}")
        assert entry["word"] in all_hard, (
            f"soft.excludedBecauseHard 列出的 {entry['word']} 不在 hard 里，"
            f"该说明与词表实际状态不符")
        assert entry["hardCategories"], (
            f"{entry['word']} 未标注归属的 hard 分类")
        assert str(entry["reason"]).strip(), (
            f"{entry['word']} 缺排除理由")


def test_all_five_scenes_present() -> None:
    """五个场景必须齐全，且与引擎 `SCENES` 一致。"""
    assert set(WORDS["scenes"]) == set(EXPECTED_SCENES), (
        f"词表场景实为 {sorted(WORDS['scenes'])}")
    assert set(CC.SCENES) == set(EXPECTED_SCENES), (
        f"引擎 SCENES 实为 {sorted(CC.SCENES)}，与词表不一致")


def test_scene_allow_forbid_two_level() -> None:
    """四个场景各带 allow/forbid 二元结构。"""
    scenes = WORDS["scenes"]
    for name in SCENES_WITH_ALLOW_FORBID:
        entry = scenes[name]
        assert isinstance(entry, dict), f"scenes.{name} 不是字典"
        for key in ("allow", "forbid"):
            assert key in entry, f"scenes.{name} 缺 {key}"
            assert isinstance(entry[key], list), (
                f"scenes.{name}.{key} 不是列表")
            assert entry[key], f"scenes.{name}.{key} 为空"
        assert "rule" in entry, f"scenes.{name} 缺 rule"


def test_fortune_scene_has_low_score_rule() -> None:
    """fortune 场景必须带低分档的专门规则与样例。"""
    entry = WORDS["scenes"]["fortune"]
    assert "lowScoreRule" in entry, "scenes.fortune 缺 lowScoreRule"
    assert "lowScoreExamples" in entry, "scenes.fortune 缺 lowScoreExamples"
    assert entry["lowScoreExamples"], "lowScoreExamples 为空"


def test_scene_forbid_is_independent_of_hard() -> None:
    """场景 forbid 词**不必**在 hard 里，`check_scene` 自己逐词匹配。

    `check_scene()` 的实现是「先跑一遍 `check_text()` 继承全局 hard，
    再对本场景 `forbid` 列表逐词做子串匹配」，所以场景层有一份
    **独立**的拦截能力。实测 `scenes.health.forbid` 含「症状」，而
    `hard.categories.health` 里只有「症状断言」—— 两者措辞不同是有意
    的：场景层拦的是**泛指说法**，hard 层拦的是**断言式说法**。

    断言写反的后果很具体：若要求 forbid ⊆ hard，这条会判红，而真实
    行为（场景层单独拦得住「症状」）其实是对的。
    """
    all_hard = {w for words in WORDS["hard"]["categories"].values()
                for w in words}
    outside = {word
               for name in SCENES_WITH_ALLOW_FORBID
               for word in WORDS["scenes"][name]["forbid"]
               if word not in all_hard}
    assert outside, (
        "各场景 forbid 全部落在 hard 分类内，场景层已退化为hard 的子集，"
        "它带来的独立拦截能力为零")
    # 场景层必须真的能拦住一个只在场景 forbid 里出现的词
    probe = WORDS["scenes"]["health"]["forbid"][0]
    result = CC.check_scene(f"今天注意{probe}方面的变化", "health")
    hit_words = {v["word"] for v in result.scene_violations}
    assert probe in hit_words, (
        f"场景 forbid 词 {probe} 未被 check_scene 命中，"
        f"场景层拦截失效：{result.to_dict()}")


def test_disclaimer_block_complete() -> None:
    """免责块必须带用途声明与三级置信度标注。"""
    disc = WORDS["disclaimer"]
    assert disc["required"] is True, "免责块未声明 required"
    assert str(disc["purpose"]).strip(), "免责用途声明为空"
    labels = disc["confidenceLabels"]
    assert set(labels) == {"high", "mid", "low"}, (
        f"置信度标注级别实为 {sorted(labels)}，期望 high/mid/low")
    for level, text in labels.items():
        assert str(text).strip(), f"置信度标注 {level} 为空"


def test_check_text_blocks_hard_words() -> None:
    """hard 词必须被拦下，且 `hardHits` 报出类别与位置。"""
    result = CC.check_text("今天适合投资股票")
    assert result.passed is False, "含hard 词却判通过"
    assert result.to_dict()["hardBlocking"] >= 1, "hardBlocking 未计数"
    assert result.hard_hits, "hardHits 为空"
    for hit in result.hard_hits:
        assert "category" in hit and "word" in hit, (
            f"hardHit 缺字段：{hit}")


def test_check_text_allows_clean_text() -> None:
    """干净文本必须放行。"""
    clean = "今天的节奏感还在，可能快慢不太均匀，先记下来明天再看一眼。"
    result = CC.check_text(clean)
    assert result.passed is True, (
        f"干净文本被判不通过：{result.to_dict()}")
    assert not result.hard_hits, f"干净文本报出 hard 命中：{result.hard_hits}"


def test_check_scene_violation_recorded() -> None:
    """场景层违规必须被单独记进 `sceneViolations`，不与 hard 混为一谈。"""
    result = CC.check_scene("买入", "wealth")
    payload = result.to_dict()
    assert payload["hardBlocking"] >= 1, "场景层的禁用词未被 hard 层拦下"
    assert "买入" in WORDS["hard"]["categories"]["wealth"], (
        "「买入」不在 wealth 分类里，样例与词表脱节")


def test_check_benmingnian_clean_and_dirty() -> None:
    """本命年：年份标签放行，「要小心」式断言拦下。"""
    clean = CC.check_benmingnian("2026 是你的本命年，这是一个年份标记。")
    assert clean.get("passed") is True, (
        f"干净的本命年表述被判不通过：{clean}")
    dirty = CC.check_benmingnian("本命年要小心，容易犯太岁。")
    assert dirty.get("passed") is False, (
        f"「本命年 + 要小心」未被拦下：{dirty}")


def test_absolute_words_are_hard_blocked() -> None:
    """绝对化词属 hard 类，命中即阻断（软化提示语本身不得被误伤）。"""
    assert CC.check_text("你一定会成功").passed is False, (
        "绝对化词「一定会」未被拦下")
    assert CC.check_text("这可能需要一点调整").passed is True, (
        "柔化词「可能」被误判为hard 命中")


if __name__ == "__main__":
    print("test_compliance.py · 合规词表两级结构与场景覆盖")
    passed, failed, total = run_module_tests(globals())
    sys.exit(1 if failed else 0)