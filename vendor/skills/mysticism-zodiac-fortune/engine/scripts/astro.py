#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""天文底层：儒略日换算、太阳视黄经、月亮视黄经、节气时刻求解。

本模块是整个引擎层唯一的天文数据来源，纯Python 标准库实现，零第三方依赖、
零网络调用。

算法口径
--------
* **太阳视黄经**：Meeus《Astronomical Algorithms》ch.25 低精度公式 + 黄经章动
  主项修正。1900-2100 区间定气时刻误差 < 10 分钟，满足农历「定气」判朔/判中气
  的需要。
* **月亮视黄经**：Meeus ch.47 表 47.A 截断级数（含偏心率因子 E 与 A1/A2 附加项）。
  视黄经误差 < 0.05°，对应定朔时刻误差 < 6 分钟。
* **时间基准**：`Asia/Shanghai`（UTC+8）。1900-2100 全区间统一口径，中国农历
  官方历法即以东经 120° 标准时为准。

命名与常量全部显式声明，不依赖任何外部状态。
"""

from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone
from typing import Tuple

__all__ = [
    "CHINA_TZ",
    "DEG",
    "jd_from_datetime",
    "datetime_from_jd",
    "sun_apparent_longitude",
    "moon_apparent_longitude",
    "solar_term_jd",
    "find_new_moon_jd",
    "MEAN_SYNODIC_MONTH",
    "SOLAR_TERMS",
]

# 时区：统一东经 120° 标准时（中国农历官方口径）
CHINA_TZ = timezone(timedelta(hours=8), name="Asia/Shanghai")

DEG = math.pi / 180.0

# 儒略日历元（J2000.0 = 2000-01-01 12:00 TT）
J2000 = 2451545.0

# 朔望月平均长度（天），用于定朔迭代的初值收敛
MEAN_SYNODIC_MONTH = 29.530588861

# 回归年长度（天）
TROPICAL_YEAR = 365.2421897

# 24 节气：名称 → 太阳视黄经（度）。黄经每 15 度一个节气。
SOLAR_TERMS: Tuple[Tuple[str, int], ...] = (
    ("春分", 0),
    ("清明", 15),
    ("谷雨", 30),
    ("立夏", 45),
    ("小满", 60),
    ("芒种", 75),
    ("夏至", 90),
    ("小暑", 105),
    ("大暑", 120),
    ("立秋", 135),
    ("处暑", 150),
    ("白露", 165),
    ("秋分", 180),
    ("寒露", 195),
    ("霜降", 210),
    ("立冬", 225),
    ("小雪", 240),
    ("大雪", 255),
    ("冬至", 270),
    ("小寒", 285),
    ("大寒", 300),
    ("立春", 315),
    ("雨水", 330),
    ("惊蛰", 345),
)

# 节气 → 近似公历日期（用作牛顿迭代初值，误差 ±3 天足够）
_TERM_GUESS: dict = {
    "春分": (3, 20), "清明": (4, 5), "谷雨": (4, 20), "立夏": (5, 6),
    "小满": (5, 21), "芒种": (6, 6), "夏至": (6, 21), "小暑": (7, 7),
    "大暑": (7, 23), "立秋": (8, 7), "处暑": (8, 23), "白露": (9, 8),
    "秋分": (9, 23), "寒露": (10, 8), "霜降": (10, 23), "立冬": (11, 7),
    "小雪": (11, 22), "大雪": (12, 7), "冬至": (12, 22), "小寒": (1, 6),
    "大寒": (1, 20), "立春": (2, 4), "雨水": (2, 19), "惊蛰": (3, 6),
}


# --------------------------------------------------------------------------
# 儒略日换算
# --------------------------------------------------------------------------
def jd_from_datetime(dt: datetime) -> float:
    """把带时区的 `datetime` 转为儒略日（UT）。

    Args:
        dt: 带时区信息的 datetime。若为 naive datetime，按 UTC 处理。

    Returns:
        儒略日浮点数。
    """
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    u = dt.astimezone(timezone.utc)
    y, m = u.year, u.month
    day_frac = (
        u.day
        + (u.hour + (u.minute + u.second / 60.0) / 60.0) / 24.0
        + u.microsecond / 86400.0e6
    )
    if m <= 2:
        y -= 1
        m += 12
    a = y // 100
    b = 2 - a + a // 4
    return (
        int(365.25 * (y + 4716))
        + int(30.6001 * (m + 1))
        + day_frac
        + b
        - 1524.5
    )


def datetime_from_jd(jd: float, tz: timezone = CHINA_TZ) -> datetime:
    """把儒略日转为指定时区的 `datetime`。

    Args:
        jd: 儒略日浮点数。
        tz: 目标时区，默认东经 120° 标准时。

    Returns:
        带时区的 datetime。
    """
    z = math.floor(jd + 0.5)
    f = jd + 0.5 - z
    alpha = math.floor((z - 1867216.25) / 36524.25)
    a = z + 1 + alpha - math.floor(alpha / 4)
    b = a + 1524
    c = math.floor((b - 122.1) / 365.25)
    d = math.floor(365.25 * c)
    e = math.floor((b - d) / 30.6001)
    day_frac = b - d - math.floor(30.6001 * e) + f
    day = int(math.floor(day_frac))
    frac = day_frac - day
    month = int(e - 1 if e < 14 else e - 13)
    year = int(c - 4716 if month > 2 else c - 4715)
    seconds = int(round(frac * 86400.0))
    if seconds >= 86400:
        seconds -= 86400
        day += 1
    hh, rem = divmod(seconds, 3600)
    mm, ss = divmod(rem, 60)
    return datetime(year, month, day, hh, mm, ss, tzinfo=timezone.utc).astimezone(tz)


# --------------------------------------------------------------------------
# 太阳视黄经（Meeus ch.25 低精度 + 章动主项）
# --------------------------------------------------------------------------
def sun_apparent_longitude(jd: float) -> float:
    """太阳地心视黄经。

    Args:
        jd: 儒略日。

    Returns:
        视黄经角度，区间 [0, 360)。
    """
    t = (jd - J2000) / 36525.0
    # 几何平黄经
    l0 = 280.46646 + 36000.76983 * t + 0.0003032 * t * t
    # 平近点角
    m = 357.52911 + 35999.05029 * t - 0.0001537 * t * t
    mr = math.radians(m)
    # 中心差
    c = (
        (1.914602 - 0.004817 * t - 0.000014 * t * t) * math.sin(mr)
        + (0.019993 - 0.000101 * t) * math.sin(2 * mr)
        + 0.000289 * math.sin(3 * mr)
    )
    # 黄经章动主项
    omega = math.radians(125.04 - 1934.136 * t)
    true_lon = l0 + c
    apparent = true_lon - 0.00569 - 0.00478 * math.sin(omega)
    return apparent % 360.0


# --------------------------------------------------------------------------
# 月亮视黄经（Meeus ch.47 表 47.A 截断）
# --------------------------------------------------------------------------
# (D, M, M', F, Σl 系数)，系数单位 1e-6 度
_SIGMA_L: Tuple[Tuple[int, int, int, int, int], ...] = (
    (0, 0, 1, 0, 6288774), (2, 0, -1, 0, 1274027), (2, 0, 0, 0, 658314),
    (0, 0, 2, 0, 213618), (0, 1, 0, 0, -185116), (0, 0, 0, 2, -114332),
    (2, 0, -2, 0, 58793), (2, -1, -1, 0, 57066), (2, 0, 1, 0, 53322),
    (2, -1, 0, 0, 45758), (0, 1, -1, 0, -40923), (1, 0, 0, 0, -34720),
    (0, 1, 1, 0, -30383), (2, 0, 0, -2, 15327), (0, 0, 1, 2, -12528),
    (0, 0, 1, -2, 10980), (4, 0, -1, 0, 10675), (0, 0, 3, 0, 10034),
    (4, 0, -2, 0, 8548), (2, 1, -1, 0, -7888), (2, 1, 0, 0, -6766),
    (1, 0, -1, 0, -5163), (1, 1, 0, 0, 4987), (2, -1, 1, 0, 4036),
    (2, 0, 2, 0, 3994), (4, 0, 0, 0, 3861), (2, 0, -3, 0, 3665),
    (0, 1, -2, 0, -2689), (2, 0, -1, 2, -2602), (2, -1, -2, 0, 2390),
    (1, 0, 1, 0, -2348), (2, -2, 0, 0, 2236), (0, 1, 2, 0, -2120),
    (0, 2, 0, 0, -2069), (2, -2, -1, 0, 2048), (2, 0, 1, -2, -1773),
    (2, 0, 0, 2, -1595), (4, -1, -1, 0, 1215), (0, 0, 2, 2, -1110),
    (3, 0, -1, 0, -892), (2, 1, 1, 0, -810), (4, -1, -2, 0, 759),
    (0, 2, -1, 0, -713), (2, 2, -1, 0, -700), (2, 1, -2, 0, 691),
    (2, -1, 0, -2, 596), (4, 0, 1, 0, 549), (0, 0, 4, 0, 537),
    (4, -1, 0, 0, 520), (1, 0, -2, 0, -487), (2, 1, 0, -2, -399),
    (0, 0, 2, -2, -381), (1, 1, 1, 0, 351), (3, 0, -2, 0, -340),
    (4, 0, -3, 0, 330), (2, -1, 2, 0, 327), (0, 2, 1, 0, -323),
    (1, 1, -1, 0, 299), (2, 0, 3, 0, 294), (2, 0, -1, -2, 0),
)


def _eccentricity_factor(m: int, t: float) -> float:
    """地球轨道偏心率对月亮黄经的修正因子 E / E²。"""
    e = 1.0 - 0.002516 * t - 0.0000074 * t * t
    if abs(m) == 1:
        return e
    if abs(m) == 2:
        return e * e
    return 1.0


def moon_apparent_longitude(jd: float) -> float:
    """月亮地心视黄经。

    Args:
        jd: 儒略日。

    Returns:
        视黄经角度，区间 [0, 360)。
    """
    t = (jd - J2000) / 36525.0
    lp = (
        218.3164477
        + 481267.88123421 * t
        - 0.0015786 * t * t
        + t ** 3 / 538841.0
        - t ** 4 / 65194000.0
    )
    d = (
        297.8501921
        + 445267.1114034 * t
        - 0.0018819 * t * t
        + t ** 3 / 545868.0
    )
    ms = (
        357.5291092
        + 35999.0502909 * t
        - 0.0001536 * t * t
        + t ** 3 / 24490000.0
    )
    mp = (
        134.9633964
        + 477198.8675055 * t
        + 0.0087414 * t * t
        + t ** 3 / 69699.0
    )
    f = (
        93.2720950
        + 483202.0175233 * t
        - 0.0036539 * t * t
        - t ** 3 / 3526000.0
    )
    a1 = math.radians(119.75 + 131.849 * t)
    a2 = math.radians(53.09 + 479264.290 * t)
    sigma_l = 0.0
    for cd, cm, cmp_, cf, coef in _SIGMA_L:
        arg = math.radians(cd * d + cm * ms + cmp_ * mp + cf * f)
        sigma_l += coef * _eccentricity_factor(cm, t) * math.sin(arg)
    sigma_l += 3958.0 * math.sin(a1)
    sigma_l += 1962.0 * math.sin(math.radians(lp - f))
    sigma_l += 318.0 * math.sin(a2)
    return (lp + sigma_l / 1.0e6) % 360.0


# --------------------------------------------------------------------------
# 求解器
# --------------------------------------------------------------------------
def _angular_diff(target: float, current: float) -> float:
    """求目标角与当前角的最短差值，区间 (-180, 180]。"""
    return (target - current + 180.0) % 360.0 - 180.0


def solar_term_jd(year: int, term_name: str) -> float:
    """求某年某节气的儒略日时刻（定气）。

    Args:
        year: 公历年。
        term_name: 24 节气名称之一。

    Returns:
        儒略日浮点数（UT）。

    Raises:
        ValueError: 节气名不在 24 节气表内。
    """
    table = dict(SOLAR_TERMS)
    if term_name not in table:
        raise ValueError(
            f"未知节气：{term_name}；合法值取自 24 节气表"
        )
    target = float(table[term_name])
    guess_m, guess_d = _TERM_GUESS[term_name]
    jd = jd_from_datetime(
        datetime(year, guess_m, guess_d, 12, tzinfo=timezone.utc)
    )
    # 太阳每日行度约 0.9856 度
    for _ in range(60):
        diff = _angular_diff(target, sun_apparent_longitude(jd))
        step = diff / 0.9856473
        jd += step
        if abs(step) < 1.0e-9:
            break
    return jd


def find_new_moon_jd(start_jd: float) -> float:
    """从 `start_jd` 起求其后第一个朔（新月）时刻的儒略日。

    定朔判据：月亮视黄经与太阳视黄经之差过零（月亮合月）。

    Args:
        start_jd: 搜索起始儒略日。

    Returns:
        朔时刻的儒略日浮数（UT）。
    """
    jd = start_jd
    # 粗扫：找月日黄经差由负转正的区间。步长 1 天、最多 40 天，
    # 保证能跨过一个完整朔望月（29.53 天）。
    lo: float = jd
    hi: float = jd
    found = False
    for step in range(41):
        a = jd + step * 1.0
        b = jd + (step + 1) * 1.0
        if _elongation(a) < 0.0 <= _elongation(b):
            lo, hi = a, b
            found = True
            break
    if not found:  # pragma: no cover - 40 天必然覆盖一个朔望月
        raise RuntimeError(
            f"朔时刻搜索失败：自 JD {start_jd:.4f} 起 40 天内未发现月日合朔，"
            "请检查起始儒略日是否合法"
        )
    # 二分收敛到 1 分钟精度
    for _ in range(60):
        mid = (lo + hi) / 2.0
        if _elongation(mid) < 0.0:
            lo = mid
        else:
            hi = mid
        if hi - lo < 1.0 / 1440.0:
            break
    jd = (lo + hi) / 2.0
    # 牛顿迭代：月日黄经差每日变化约 12.19 度
    for _ in range(30):
        step_days = _elongation(jd) / 12.190749
        jd -= step_days
        if abs(step_days) < 1.0e-9:
            break
    return jd


def _elongation(jd: float) -> float:
    """月日视黄经差，区间 (-180, 180]。"""
    return _angular_diff(
        moon_apparent_longitude(jd), sun_apparent_longitude(jd)
    )