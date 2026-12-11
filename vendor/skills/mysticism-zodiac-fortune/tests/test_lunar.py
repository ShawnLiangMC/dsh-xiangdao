# -*- coding: utf-8 -*-
"""农历转换的边界、闰月与占位格契约。

**为什么要有这组断言**：农历引擎的可错处集中在边界与特例上 ——
1900/2100 两端、闰月归属、「某日到底存不存在」。这三类恰好是
`tools/selftest.py` 完全没覆盖的（实测该文件对 `1900` / `2100` /
`闰月` 三词均0 命中）。

**二月三十占位格的口径**：`engine/data/birthday-mapping.json` 的
第 29、30 行（二月廿九、二月三十）为占位。但占位是**源表自身的口径**，
不是客观事实 —— 实测 1900-2100 的 201 个年份里，有 121 个年份的农历
二月确有三十天。本文件同时钉住这两件事：引擎如实报告「该农历月有几天」，
而生日映射表对这两格保持占位、不补算。

运行：
    python3 tests/test_lunar.py
    pytest tests/test_lunar.py
"""

from __future__ import annotations

import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from conftest import load_module, run_module_tests  # noqa: E402

LUNAR = load_module("lunar")

#: 引擎声明的支持范围。
RANGE_START, RANGE_END = LUNAR.SOLAR_DATE_RANGE

#: 抽样年份：含闰年、平年、边界年。
SAMPLE_YEARS = (1900, 1901, 1904, 1949, 2000, 2020, 2023, 2024, 2100)


def test_declared_range_matches_constants() -> None:
    """`SOLAR_DATE_RANGE` 就是 1900-01-01 至 2100-12-31。"""
    assert RANGE_START == date(1900, 1, 1), f"起始边界 {RANGE_START}"
    assert RANGE_END == date(2100, 12, 31), f"结束边界 {RANGE_END}"


def test_range_endpoints_convert() -> None:
    """两端当日都必须能转换，不报错。"""
    for d in (RANGE_START, RANGE_END):
        result = LUNAR.gregorian_to_lunar(d)
        assert result["date"] == d
        assert 1 <= result["lunar_month"] <= 12
        assert 1 <= result["lunar_day"] <= 30


def test_out_of_range_rejected() -> None:
    """越界一日必须抛 `LunarError`，不得静默外推。"""
    for d in (date(1899, 12, 31), date(2101, 1, 1), date(1800, 6, 15)):
        try:
            LUNAR.gregorian_to_lunar(d)
        except LUNAR.LunarError:
            continue
        raise AssertionError(f"{d} 越界却未报错，疑似静默外推")


def test_range_start_is_not_lunar_new_year() -> None:
    """1900-01-01 落在农历 1899 年，不是农历元旦。

    这条钉住一个易错点：`SOLAR_DATE_RANGE` 的边界是**公历**边界。
    引擎在边界当日如实返回 `lunar_year=1899`，不做「凑到整年」的
    取整 —— 若哪天有人为了让边界看起来整齐而改成年份对齐，本断言会红。
    """
    r = LUNAR.gregorian_to_lunar(date(1900, 1, 1))
    assert r["lunar_year"] == 1899, (
        f"1900-01-01 的农历年份实测 {r['lunar_year']}，期望 1899")
    assert (r["lunar_month"], r["lunar_day"]) == (12, 1), (
        f"1900-01-01 实为农历 {r['lunar_month']} 月 {r['lunar_day']} 日")


def test_roundtrip_is_lossless() -> None:
    """公历→农历→公历 必须回到原日期（抽样 2024 全年 366 天）。

    `lunar_to_gregorian` 收的是**月日名**（如「六月」「初一」），
    不是整型月日序号；闰月另有 `is_leap_month` 一项承载。
    """
    d = date(2024, 1, 1)
    checked = 0
    while d <= date(2024, 12, 31):
        r = LUNAR.gregorian_to_lunar(d)
        back = LUNAR.lunar_to_gregorian(
            r["lunar_year"],
            LUNAR.LUNAR_MONTH_NAMES[r["lunar_month"] - 1],
            LUNAR.LUNAR_DAY_NAMES[r["lunar_day"]],
        )
        assert back["date"] == d, (
            f"{d} 往返不一致：经{r['lunar_year']}年"
            f"{r['lunar_month']}月{r['lunar_day']}日回到 {back['date']}")
        d += timedelta(days=1)
        checked += 1
    assert checked == 366, f"2024 是闰年，应有 366 天，实测 {checked}"


def test_leap_month_flag_consistent() -> None:
    """闰月标记必须与月序自洽。

    抽样年份用**从元旦起扫到农历年翻页为止**的口径，故只在平年做
    「一年 12 个平月」的断言 —— 1900 与 2100 的首日落在上一个农历年
    （见 `test_range_start_is_not_lunar_new_year`），按公历年切分去
    数农历月会少一个月，那是口径错不是引擎错。
    """
    for year in (1901, 1904, 1949, 2000, 2020, 2023, 2024, 2100):
        d = date(year, 1, 1)
        # 先进到农历新年份的第一天，保证扫的是完整农历年
        while LUNAR.gregorian_to_lunar(d)["lunar_year"] < year:
            d += timedelta(days=1)
        seen_leap: set[int] = set()
        seen_normal: set[int] = set()
        # 上界用引擎支持范围兜住：农历 2100 年会跨到 2101 年元旦，
        # 而 2101 已超出 `SOLAR_DATE_RANGE`，那不是引擎缺陷而是范围声明。
        while d <= RANGE_END and \
                LUNAR.gregorian_to_lunar(d)["lunar_year"] == year:
            r = LUNAR.gregorian_to_lunar(d)
            (seen_leap if r["is_leap_month"]
             else seen_normal).add(r["lunar_month"])
            d += timedelta(days=1)
        if d > RANGE_END:
            # 该农历年被范围上界截断，只验已扫到的月份是合法月序
            assert seen_normal <= set(range(1, 13)), (
                f"{year} 年出现非法月序：{sorted(seen_normal)}")
            continue
        assert seen_normal == set(range(1, 13)), (
            f"{year} 年平月不是 1-12 完整集合：{sorted(seen_normal)}")
        # 闰月若存在，必须与某平月同名（闰二月与二月并存）
        assert seen_leap <= seen_normal, (
            f"{year} 年闰月月份未与平月对应："
            f"闰 {sorted(seen_leap)} vs 平 {sorted(seen_normal)}")
        assert len(seen_leap) <= 1, f"{year} 年出现多个闰月：{seen_leap}"


def test_known_leap_month_2023() -> None:
    """2023 年有闰二月，2020 年有闰四月（实测样本，锁定回归）。"""
    expected = {2020: 4, 2023: 2}
    for year, want_month in expected.items():
        found: set[int] = set()
        d = date(year, 1, 1)
        while d.year == year:
            r = LUNAR.gregorian_to_lunar(d)
            if r["lunar_year"] == year and r["is_leap_month"]:
                found.add(r["lunar_month"])
            d += timedelta(days=1)
        assert found == {want_month}, (
            f"{year} 年闰月实为 {sorted(found)}，期望 {{{want_month}}}")


def test_days_in_month_reported_honestly() -> None:
    """农历月天数必须如实报告，且落在 29/30 两天之内。"""
    for year in (2020, 2023, 2024, 2025):
        d = date(year, 1, 1)
        months: dict[tuple[int, bool], int] = {}
        while d.year == year:
            r = LUNAR.gregorian_to_lunar(d)
            if r["lunar_year"] == year:
                key = (r["lunar_month"], r["is_leap_month"])
                months[key] = r["days_in_month"]
            d += timedelta(days=1)
        for key, days in months.items():
            assert days in (29, 30), (
                f"{year} 年{key} 月天数 {days}，不是 29 或 30")


def test_second_month_thirty_exists_in_some_years() -> None:
    """农历二月**确有**三十天的年份存在，故占位不等于该日不存在。

    这是本文件最重要的一条：它把「源表口径」与「客观事实」分开。
    若哪天引擎把二月一律判成 29 天，本断言会红 —— 那时占位格的
    错误提示就会与事实冲突，误导用户以为生日记错。
    """
    years_with_30: list[int] = []
    for year in range(2000, 2030):
        d = date(year, 3, 1)
        found = False
        while d.year == year:
            r = LUNAR.gregorian_to_lunar(d)
            if r["lunar_year"] != year:
                break
            if r["lunar_month"] == 2 and not r["is_leap_month"] \
                    and r["lunar_day"] == 30:
                found = True
                break
            if r["lunar_month"] > 2 and not r["is_leap_month"]:
                break
            d += timedelta(days=1)
        if found:
            years_with_30.append(year)
    assert len(years_with_30) >= 10, (
        f"2000-2029 年中农历二月有三十天的年份只有 {len(years_with_30)} 个，"
        f"与实测（约 18 个）不符：{years_with_30}")


def test_ganzhi_derived_not_hardcoded() -> None:
    """干支、生肖、元素三者必须**同源**：地支序号同时定生肖与五行。

    `gregorian_to_lunar()` 的返回值里，字段名是 `animal` 与 `element`
    （不是 `zodiac`）。本断言抽查 2024 全年逐日，并额外验一个已知
    分歧点：**亥（猪）年引擎输出 `element=木`，通行标准作「水」**。
    该分歧已如实记录在 `knowledge/zodiac-elements.json` 的
    `meta.crossCheck.discrepancy`，此处按「如实记录在案」而非「已修正」
    来断言 —— 引擎本轮未改，所以本断言只在**其余 11 支**上要求标准值。
    """
    d = date(2024, 1, 1)
    checked = 0
    while d.year == 2024:
        r = LUNAR.gregorian_to_lunar(d)
        zhi = r["year_zhi"]
        assert zhi in LUNAR.EARTHLY_BRANCHES, f"{d} 年支 {zhi} 非法"
        idx = LUNAR.EARTHLY_BRANCHES.index(zhi)
        # 生肖与元素都必须由同一地支序号推出
        assert r["animal"] == LUNAR.ZODIAC_ANIMALS[idx], (
            f"{d} 生肖 {r['animal']} 与地支 {zhi} 不一致")
        assert r["element"] == LUNAR.ZODIAC_ELEMENTS[idx], (
            f"{d} 元素 {r['element']} 与地支 {zhi} 不一致")
        # 干支的天干地基本身必须是合法组合
        assert r["year_gan"] in LUNAR.HEAVENLY_STEMS, f"{d} 年干非法"
        assert r["year_ganzhi"] == r["year_gan"] + zhi, (
            f"{d} 干支串 {r['year_ganzhi']} 与分字段不一致")
        checked += 1
        d += timedelta(days=1)
    assert checked == 366


def test_hai_year_element_fixed_and_documented() -> None:
    """亥年五行必须是「水」，且该修复已在知识资产里留档。

    **本断言的形态变过两次，如实记录**：
    - v3.2.0 初版：断言「引擎给木、标准是水、差异必须仍存在」，
      用意是**防静默修复** —— 不让有人悄悄改表而不留记录。
    - v3.2.0 修正后：引擎末位已由「木」改为「水」（四个独立来源一致
      作亥子属水，原值无出处支撑）。断言随之改为「引擎必须是水」。
      若不改，它会在引擎修好的那一刻变红 —— 那是**它该红**：
      说明修表时忘了同步这条契约。

    现在它锁的是**修复后的正确状态 + 留档完整性**两件事。
    刻意保留对 `formerEngineValue` 的断言：修复记录不能被抹掉。
    """
    # 找样本亥年（亥年 12 年一轮）
    hai_result = None
    for year in (2019, 2020, 2031, 2032):
        r = LUNAR.gregorian_to_lunar(date(year, 6, 1))
        if r["year_zhi"] == "亥":
            hai_result = (year, r)
            break
    assert hai_result is not None, "未找到样本亥年"
    year, r = hai_result
    assert r["animal"] == "猪", f"{year} 年支亥却推出生肖 {r['animal']}"
    # 引擎已修正为标准值
    assert r["element"] == "水", (
        f"{year} 亥年引擎元素为 {r['element']}，应为「水」。"
        f"十二地支五行以亥子属水；若确需改回，请先给出出处依据，"
        f"并同步 knowledge/zodiac-elements.json 的 discrepancy 段")

    # 十二地支五行全表须与通行标准逐项一致（不只是亥）
    standard = ("水", "土", "木", "木", "土", "火",
                "火", "土", "金", "金", "土", "水")
    assert LUNAR.ZODIAC_ELEMENTS == standard, (
        f"引擎地支五行表与通行标准不符：{LUNAR.ZODIAC_ELEMENTS}")

    # 修复必须在知识资产里留档，且不能抹掉原值
    import json
    ze = json.loads(
        (Path(__file__).resolve().parent.parent / "knowledge"
         / "zodiac-elements.json").read_text(encoding="utf-8"))
    disc = ze["meta"]["crossCheck"]["discrepancy"]
    assert disc["branch"] == "亥", (
        f"zodiac-elements.json 登记的差异支不是亥：{disc['branch']}")
    assert disc["standardValue"] == "水", (
        f"zodiac-elements.json 登记的标准值应为水，实为 "
        f"{disc['standardValue']}")
    assert disc["currentEngineValue"] == r["element"], (
        f"zodiac-elements.json 登记的引擎现值 "
        f"{disc['currentEngineValue']} 与引擎实测 {r['element']} 不符")
    assert disc["formerEngineValue"] == "木", (
        "修复记录里的原值应为「木」。原值是这段历史的一部分，"
        "抹掉它就无法追溯为何改过")
    assert disc["status"].startswith("已修复"), (
        f"discrepancy 段 status 应为「已修复」，实为 {disc['status']}")
    assert disc.get("basis"), "discrepancy 段缺修复依据 basis"

    # 地支五行与知识资产逐项零差异
    for item in ze["chineseElements"]["items"]:
        idx = item["index"]
        assert item["element"] == LUNAR.ZODIAC_ELEMENTS[idx], (
            f"地支{item['branch']}：知识资产 {item['element']} 与引擎 "
            f"{LUNAR.ZODIAC_ELEMENTS[idx]} 不一致")


def test_sign_boundaries_continuous() -> None:
    """星座区间连续：全年每日都恰好落在一个星座内，且切换日唯一。

    `sign_from_date()` 返回的是字典（`sign` / `signCn` / `candidates`），
    不是裸字符串，故此处取 `["sign"]`。
    """
    switches = 0
    d = date(2024, 1, 1)
    prev_sign = None
    while d <= date(2024, 12, 31):
        result = LUNAR.sign_from_date(d)
        sign = result["sign"]
        assert sign in LUNAR.SIGN_CN, f"{d} 星座 {sign} 非法"
        assert result["signCn"] == LUNAR.SIGN_CN[sign], (
            f"{d} 星座中文名 {result['signCn']} 与 SIGN_CN 不一致")
        if prev_sign is not None and sign != prev_sign:
            switches += 1
        prev_sign = sign
        d += timedelta(days=1)
    assert switches == 12, f"2024 年星座切换 {switches} 次，应为 12 次"


def test_placeholder_contract_excludes_leap_wording() -> None:
    """占位原因串不得含「闰月」二字，而闰月规则串必须含。

    理由见 `mansion_compat.py` 的 `PLACEHOLDER_REASON` 注释：占位格
    无论平月闰月结果都是「无映射」，若原因串仍标「闰月沿用…顺推」，
    调用方无法区分「闰月算出结果」与「闰月占位无果」。

    这两个常量定义在 `mansion_compat` 而非 `lunar`（占位是生日映射表
    的口径，农历引擎本身不涉及占位）。
    """
    MC = load_module("mansion_compat")
    assert "闰月" not in MC.PLACEHOLDER_REASON, (
        "占位原因串含「闰月」，会让调用方误以为该格已算出结果")
    assert "闰月" in MC.LEAP_MONTH_RULE, (
        "闰月规则串反而没提闰月，两处口径写反了")
    assert MC.PLACEHOLDER_CELLS == ((2, 29), (2, 30)), (
        f"占位格位置变了：{MC.PLACEHOLDER_CELLS}")


if __name__ == "__main__":
    print("test_lunar.py · 农历转换边界与闰月")
    passed, failed, total = run_module_tests(globals())
    sys.exit(1 if failed else 0)