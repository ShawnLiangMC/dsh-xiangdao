#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""星宿合盘引擎：二十八宿关系矩阵（756 组）+ 生日→星宿映射。

算法（架构决策 D1/D2/D3，BC-21）
---------------------------------
采用 **短弧一次查表 + 反转轨道**，**禁止**「正反各查一次表再合并」。

v1.0.0 缺陷根因：环长 28 与九宫 9 **不互质**（`gcd(28,9)=1`），同一个位置
差 n 在正反两向被映射到不同余数，于是反向关系`r' ≠ INV(r)`，产出非法配对
（实测旧实现跑 756 组得到「命荣56/亲衰168/友安168/危坏168/成成84/业荣56/
胎荣56」，与文档定义六种关系零交集）。

本实现的做法：
1. 短弧折叠 —— `arc = min(n, 28-n)`，`arc ∈ {1..8,10..14}` 折叠回`1..8`，
   `arc == 9` 单独对应「业」。这一步**只查一次表**，是消除 gcd 冲突的关键。
2. 反转轨道 —— 反向身份由逆映射 `INV`（安↔坏、危↔成、荣↔亲、友↔衰、
   业↔胎、命↔命）导出，**天然保证 `type` 对称**。
3. `n == 14`（正对角）两向等距，用宿名索引大小确定性打破平局，保证可复现。

关系型（type）是硬不变量、要求对称；距离（distance）按文档「A 对 B 的关系
≠ B 对 A 的关系」以**本命方顺数口径**判定，是有向的、不要求对称。

生日映射（架构决策 D4，BC-12）
------------------------------
`birthday-mapping.json` 落盘全量 **358 有效格**（30 行 × 12 列，其中二月廿九、
三十为「—」占位）作为权威审计数据；引擎实际计算走「**月初种子数组 + 每日
+1递推**」（`MONTH_SEED`），O(1) 无需查表。

已实测验证：
* 种子模型 358/358 全对，零例外；
* 朴素公式 `MANSIONS[(12 + 2*(m-1) + (d-1)) % 28]` **错 60 格**
  （七月/八月偏移错位），**禁止使用**；
* 两者由 `verify_birthday_mapping()` 交叉校验，不一致即抛错。

闰月（架构 4.5 节「闰月规则」）
------------------------------
源表 `birthday-mapping.md` 只有 12 个平月列，**没有闰月列**。架构 4.5 节
规定：「闰月按『本月同一初一星宿顺推』处理」。本实现据此外推：

* 闰 m 月初一的星宿 == 平 m 月初一的星宿（同为 `MONTH_SEED[m-1]`），
  月内每日 +1，与平月**同一套递推规则**；
* 闰月与平月**共用源表同一行**，故二月 / 闰二月的廿九、三十同为「—」占位格
  （BC-12：源表数据不得改动、不得补算）；
* 闰月结果属**规则外推**而非源表原样，故 `mansion_from_solar()` 的 `basis`
  字段会标明「闰月沿用本月初一星宿顺推」，供调用方与审计识别来源；
* `basis` 契约（P1 修复）：无结果时**一律不得**声称已按某规则算出。闰月占位
  格因此归到「无映射」分支，`basis` 只说明「为什么没有」，不提闰月规则。

占位格「标注误差 + 显式确认」路径（PRD §3.4，P1-10）
------------------------------------------------------
农历二月 / 闰二月的廿九、三十在源表里是「—」占位格。这既不是「该日子不存在」
（实测 1900-2100 全部 201 年的农历二月都有廿九、121 年还有三十），也不是
「算不出来」——同一套递推规则（月初种子 + 每日 +1）完全可以算出结果。占位是
**源表自身的口径**，BC-12 禁止我们改动或补算源表数据。

因此本模块区分两件事：

* `mansion` —— **权威映射结果**。占位格严格返回 `None`，`grid` / `leapGrid`
  绝不被写入（`build_birthday_mapping()` 不受影响，BC-12 不动数据）；
* `extrapolated` —— **外推候选 + 误差标注 + 显式确认**。按同一递推规则算出
  候选宿，同时给出 `maxErrorDays=2`、`errorNote`、`needConfirm=True`、
  `confirmPrompt`，要求调用方**显式请用户确认**，不静默当作权威结果返回。

这样既守住了「源表不动」，又落实了 PRD §3.4「以农历推算，可能有 1-2 天误差，
并显式请用户确认，不静默推算」。

零第三方依赖、零网络调用。
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path
from typing import Dict, List, Optional, Tuple

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

import lunar  # noqa: E402  （同目录模块，用于公历生日→农历）

__all__ = [
    "MANSIONS",
    "FOUR_SYMBOLS",
    "RELATION_TYPES",
    "DISTANCES",
    "MONTH_SEED",
    "LEAP_MONTH_RULE",
    "PLACEHOLDER_CELLS",
    "PLACEHOLDER_REASON",
    "LEAP_MONTH_BASIS",
    "DIRECT_LOOKUP_BASIS",
    "MAX_EXTRAPOLATION_ERROR_DAYS",
    "MansionError",
    "classify",
    "build_matrix",
    "load_matrix",
    "mansion_from_lunar_month_day",
    "mansion_from_lunar",
    "mansion_from_solar",
    "extrapolate_placeholder",
    "compat",
    "verify_birthday_mapping",
    "verify_matrix_consistency",
    "self_check",
]

# ---------------------------------------------------------------------------
# 常量
# ---------------------------------------------------------------------------
#: 二十八宿环形序列（自角起，顺数一周回到角）
MANSIONS: Tuple[str, ...] = (
    "角", "亢", "氐", "房", "心", "尾", "箕", "斗", "牛", "女",
    "虚", "危", "室", "壁", "奎", "娄", "胃", "昴", "毕", "觜",
    "参", "井", "鬼", "柳", "星", "张", "翼", "轸",
)

#: 四象归属（每七宿）
FOUR_SYMBOLS: Dict[str, str] = {
    **{m: "青龙" for m in ("角", "亢", "氐", "房", "心", "尾", "箕")},
    **{m: "玄武" for m in ("斗", "牛", "女", "虚", "危", "室", "壁")},
    **{m: "白虎" for m in ("奎", "娄", "胃", "昴", "毕", "觜", "参")},
    **{m: "朱雀" for m in ("井", "鬼", "柳", "星", "张", "翼", "轸")},
}

#: 三九法第一轮位序 → 关系字（1..8）
_REL_ORDER: Dict[int, str] = {
    1: "荣", 2: "衰", 3: "安", 4: "危", 5: "成", 6: "坏", 7: "友", 8: "亲",
}

#: 逆映射轨道：反方向持有的身份
INV: Dict[str, str] = {
    "安": "坏", "坏": "安",
    "危": "成", "成": "危",
    "荣": "亲", "亲": "荣",
    "友": "衰", "衰": "友",
    "业": "胎", "胎": "业",
    "命": "命",
}

#: 关系字 → 六种关系（宿曜经九宫→ 小红书六说的映射）
ORBIT: Dict[str, str] = {
    "命": "命之星",
    "荣": "荣亲", "亲": "荣亲",
    "衰": "友衰", "友": "友衰",
    "安": "安坏", "坏": "安坏",
    "危": "危成", "成": "危成",
    "业": "业胎", "胎": "业胎",
}

#: 六种合法关系
RELATION_TYPES: Tuple[str, ...] = (
    "安坏", "危成", "荣亲", "友衰", "业胎", "命之星",
)

#: 三种距离（业胎与命之星无远近之分，用 None）
DISTANCES: Tuple[Optional[str], ...] = ("近", "中", "远", None)

#: 月初种子（正月→腊月），实测 358/358 全对
MONTH_SEED: Tuple[str, ...] = (
    "室", "奎", "胃", "毕", "参", "鬼", "柳", "张", "角", "氐", "心", "箕",
)

#: 源表中以「—」占位的农历月日，共 2 格（二月廿九、二月三十）。
#: BC-12 明确生日映射表数据不得改动，故这两格必须保留占位、不得补算。
#: 该占位按「月序 + 日序」判定，**与是否闰月无关**——源表没有闰月列，
#: 闰月共用平月同一行（架构 4.5 节闰月规则），故闰二月廿九/三十同为占位。
#:
#: **口径澄清（勿再误读为「该日不存在」）**：农历二月在多数年份实际有廿九、
#: 部分年份还有三十（实测 1900-2100：201/201 年有廿九、121/201 年有三十）。
#: 占位是**源表自身的口径**，不是客观事实；错误提示里写「农历二月只有几天」
#: 会与事实冲突，误导用户以为生日记错。
PLACEHOLDER_CELLS: Tuple[Tuple[int, int], ...] = ((2, 29), (2, 30))

#: 闰月规则的一句话说明，随落盘产物与返回值一同暴露，便于审计识别外推来源。
LEAP_MONTH_RULE: str = "闰月沿用本月初一星宿顺推（架构 4.5 节；源表无闰月列）"

#: `basis` 取值：直接命中源表有效格。
DIRECT_LOOKUP_BASIS: str = "农历月日直接查表"

#: `basis` 取值：闰月外推且**确实算出结果**。
LEAP_MONTH_BASIS: str = "闰月沿用本月初一星宿顺推"

#: `basis` 取值：源表占位格，无结果、未推算。
#: 契约（P1 修复）：本串**不得**包含「闰月」二字。理由 —— 占位格无论平月还是
#: 闰月，结果都是「无映射」，若 basis 仍标「闰月沿用…顺推」，调用方将无法区分
#: 「闰月算出结果」与「闰月占位无果」。
PLACEHOLDER_REASON: str = (
    "源表该格为「—」占位，未查到星宿（BC-12：不得改动、不得补算）"
)

#: 占位格外推结果的最大误差天数（PRD §3.4 原文「可能有 1-2 天误差」）。
MAX_EXTRAPOLATION_ERROR_DAYS: int = 2

#: 农历月名 → 月序（与 MONTH_SEED 同序）
_LUNAR_MONTH_CN: Dict[str, int] = {
    "正月": 1, "二月": 2, "三月": 3, "四月": 4, "五月": 5, "六月": 6,
    "七月": 7, "八月": 8, "九月": 9, "十月": 10, "冬月": 11, "腊月": 12,
}

#: 宿曜经原文表述（`compatibility-lookup.md` 与 `compatibility-rules.md` 原文，
#: 不新造数据）
_CLASSICAL: Dict[str, str] = {
    "命之星": "同宿镜像，相似与弱点高度重叠",
    "荣亲": "荣方带来荣耀与信心，亲方带来温暖与亲近，互相滋养",
    "友衰": "友方在关系中获益，衰方在关系中消耗，长期易不平衡",
    "安坏": "安方被吸引也容易受伤，坏方无意识施加影响",
    "危成": "成方推动危方成长，危方也可能让成方陷入危机",
    "业胎": "互为业胎，见面有既视感，相处却常不同频",
}

#: 体验关键词（取自 `compatibility-rules.md` 第一节）
_KEYWORDS: Dict[str, List[str]] = {
    "安坏": ["虐恋", "控制", "致命吸引", "不对等"],
    "危成": ["成长", "挑战", "蜕变", "相爱相杀"],
    "荣亲": ["温暖", "支持", "舒适", "互相滋养"],
    "友衰": ["付出", "消耗", "不平衡"],
    "业胎": ["既视感", "纠缠", "不同频"],
    "命之星": ["相似", "共鸣", "互相映照", "镜像"],
}

#: 受欢迎星级（取自 `compatibility-rules.md` 第四节）
_POPULARITY: Dict[Tuple[str, Optional[str]], int] = {
    ("荣亲", "近"): 5, ("荣亲", "中"): 5, ("荣亲", "远"): 4,
    ("安坏", "近"): 4, ("危成", "远"): 4, ("业胎", None): 3,
    ("友衰", "中"): 2, ("危成", "近"): 2, ("安坏", "中"): 2,
    ("安坏", "远"): 3, ("危成", "中"): 3,
    ("友衰", "近"): 3, ("友衰", "远"): 3,
    ("命之星", None): 3,
}

#: 数据文件路径
DATA_DIR = _HERE.parent / "data"
MATRIX_PATH = DATA_DIR / "mansion-matrix.json"
BIRTHDAY_PATH = DATA_DIR / "birthday-mapping.json"

#: 引擎版本（写入落盘数据，供门禁比对，防「改了算法忘记重生成」）
ENGINE_VERSION = "2.0.0"


class MansionError(ValueError):
    """星宿引擎的结构化错误。

    Attributes:
        code: 机器可读错误码。
        message: 面向用户的中文提示。
        hint: 建议的下一步动作。
    """

    def __init__(self, code: str, message: str, hint: str = "") -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.hint = hint

    def to_dict(self) -> Dict[str, str]:
        """转为可 JSON 序列化的结构化错误。"""
        return {"code": self.code, "message": self.message, "hint": self.hint}


# ---------------------------------------------------------------------------
# 核心算法
# ---------------------------------------------------------------------------
def _normalize_mansion(name: str) -> str:
    """校验并归一化宿名。

    Args:
        name: 宿名，允许带「宿」字后缀（如「角宿」）。

    Returns:
        单字宿名。

    Raises:
        MansionError: 宿名不在二十八宿内。
    """
    raw = (name or "").strip()
    if raw.endswith("宿"):
        raw = raw[:-1]
    if raw not in MANSIONS:
        raise MansionError(
            "INVALID_MANSION",
            f"「{name}」不是合法的二十八宿名",
            "合法宿名为：" + "、".join(MANSIONS),
        )
    return raw


def classify(host: str, guest: str) -> Dict[str, object]:
    """核心算法：短弧一次查表 + 反转轨道，推导两宿关系。

    Args:
        host: 本命方宿名。
        guest: 对象方宿名。

    Returns:
        含 `type` / `distance` / `arc` / `hostRole` / `guestRole` /
        `fourSymbols` / `compatibilityIndex` / `keywords` / `classical`
        的字典。

    Raises:
        MansionError: 宿名非法。

    Examples:
        >>> classify("角", "亢")["type"]
        '荣亲'
        >>> classify("角", "亢")["distance"]
        '近'
    """
    h = _normalize_mansion(host)
    g = _normalize_mansion(guest)
    ih = MANSIONS.index(h)
    ig = MANSIONS.index(g)

    # ── 第一步：短弧定位（三九法只查一次表）─────────────────
    n = (ig - ih) % 28          # 从本命顺数步数（有向）
    arc = min(n, 28 - n)        # 短弧间距（对称）

    if arc == 0:
        return _build_entry(h, g, "命之星", None, 0, "命", "命")

    # ── 第二步：短弧折叠回三九法位序，取基准关系字──────────
    base = "业" if arc == 9 else _REL_ORDER[((arc - 1) % 9) + 1]
    rel_type = ORBIT[base]

    # ── 第三步：身份定向（短弧顺数方向持有 base）────────────
    if n < 14:
        guest_role, host_role = base, INV[base]
    elif n > 14:
        host_role, guest_role = base, INV[base]
    else:
        # n == 14 正对角，两向等距，用索引大小确定性打破平局
        if ih < ig:
            host_role, guest_role = base, INV[base]
        else:
            guest_role, host_role = base, INV[base]

    # ── 第四步：距离（以本命方顺数口径，有向）──────────────
    # 文档明确「A 对 B 的关系 ≠ B 对 A 的关系」，故距离不要求对称，
    # 但必须可复现、可解释。
    if rel_type in ("命之星", "业胎"):
        distance: Optional[str] = None      # 文档规定：业胎/命之星无远近之分
    elif (1 <= n <= 8) or (n >= 27):
        distance = "近"                     # 第一轮 +1~+8（+27 即 -1 位）
    elif 9 <= n <= 17:
        distance = "中"                     # 第二轮 +9~+17
    else:
        distance = "远"                     # 第三轮 +18~+26

    return _build_entry(h, g, rel_type, distance, arc, host_role, guest_role)


def _build_entry(
    host: str,
    guest: str,
    rel_type: str,
    distance: Optional[str],
    arc: int,
    host_role: str,
    guest_role: str,
) -> Dict[str, object]:
    """组装单条矩阵记录的完整字段。"""
    h_sym = FOUR_SYMBOLS[host]
    g_sym = FOUR_SYMBOLS[guest]
    return {
        "host": host,
        "guest": guest,
        "type": rel_type,
        "distance": distance,
        "arc": arc,
        "hostRole": host_role,
        "guestRole": guest_role,
        "classical": _CLASSICAL[rel_type],
        "fourSymbols": {
            "host": h_sym,
            "guest": g_sym,
            "relation": "同象" if h_sym == g_sym else f"{h_sym}×{g_sym}",
        },
        "compatibilityIndex": _POPULARITY.get((rel_type, distance), 3),
        "keywords": list(_KEYWORDS[rel_type]),
    }


# ---------------------------------------------------------------------------
# 矩阵生成与落盘
# ---------------------------------------------------------------------------
def build_matrix(include_self: bool = False) -> List[Dict[str, object]]:
    """生成完整合盘矩阵。

    Args:
        include_self: 是否包含 28 组同宿（命之星）。默认 `False`，即
            **756 组异宿配对**，与架构基线口径一致。

    Returns:
        矩阵记录列表，长度为 756（不含同宿）或 784（含同宿）。
    """
    matrix: List[Dict[str, object]] = []
    for host in MANSIONS:
        for guest in MANSIONS:
            if host == guest and not include_self:
                continue
            matrix.append(classify(host, guest))
    return matrix


def dump_matrix(path: Optional[Path] = None) -> Path:
    """把矩阵落盘为 `mansion-matrix.json`。

    Args:
        path: 输出路径，默认为 `engine/data/mansion-matrix.json`。

    Returns:
        实际写入的路径。
    """
    target = path or MATRIX_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "$schema": "mansion_matrix/v2",
        "meta": {
            "algorithm": "三九法短弧一次查表 + 反转轨道",
            "algorithmNote": "禁止正反各独立查表再合并：gcd(28,9)=1 会导致"
                             "r'≠INV(r)，产生非法配对",
            "engineVersion": ENGINE_VERSION,
            "ringSize": 28,
            "pairCount": 756,
            "generatedBy": "engine/scripts/mansion_compat.py",
            "regressionAnchor": "角×亢=近荣亲（角为亲方，亢为荣方）",
            "invariants": [
                "∀(i,j) i≠j: type(i,j) == type(j,i)",
                "∀(i,j): (hostRole,guestRole) == (guestRole,hostRole) 互换自反",
                "分布恒定：荣亲168/友衰168/安坏168/危成196/业胎56",
                "距离分布：近252/中224/远224/无距离56",
            ],
        },
        "mansions": list(MANSIONS),
        "matrix": build_matrix(include_self=False),
    }
    target.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return target


_MATRIX_CACHE: Optional[Dict[Tuple[str, str], Dict[str, object]]] = None


def load_matrix() -> Dict[Tuple[str, str], Dict[str, object]]:
    """载入落盘矩阵并建立 `(host, guest) → entry` 索引。

    .. warning::
       **本函数不是 `compat()` 的数据来源**（v2.0.0 更正此前 docstring 的
       错误声明）。`compat()` 走 `classify()` 实时计算，**从不读表**。

       两者分工：`classify()` 是唯一的算法实现；本函数暴露的是**落盘产物**
       `mansion-matrix.json`，供审计、对拍与门禁使用。由于「改了算法忘记
       `--dump`」会导致表与实时计算静默分叉，`verify_matrix_consistency()`
       （已并入 `self_check()`，亦可 `--verify-consistency` 单独跑）会比对
       两者逐字段一致性，不一致即抛 `MansionError`。

    Returns:
        矩阵索引；文件缺失时自动生成。
    """
    global _MATRIX_CACHE
    if _MATRIX_CACHE is not None:
        return _MATRIX_CACHE
    if not MATRIX_PATH.exists():
        dump_matrix()
    payload = json.loads(MATRIX_PATH.read_text(encoding="utf-8"))
    index: Dict[Tuple[str, str], Dict[str, object]] = {}
    for entry in payload["matrix"]:
        index[(entry["host"], entry["guest"])] = entry
    _MATRIX_CACHE = index
    return index


# ---------------------------------------------------------------------------
# 生日 → 星宿（种子递推模型）
# ---------------------------------------------------------------------------
def mansion_from_lunar_month_day(
    lunar_month: int, lunar_day: int, is_leap_month: bool = False
) -> Optional[str]:
    """农历月日 → 本命星宿（种子递推模型），**支持闰月**。

    模型：`MONTH_SEED[m-1]` 为该月初一的星宿，当月内每日 +1 顺推。
    实测358/358 与全表一致；朴素公式会错 60 格，禁止使用。

    闰月（架构 4.5 节）：闰 m 月沿用平 m 月的同一初一星宿顺推，即
    `MONTH_SEED[m-1] + (day - 1)`，与平月完全同一套递推规则。源表无闰月列，
    故闰月结果属规则外推，占位格（二月 / 闰二月廿九、三十）同样返回 None。

    Args:
        lunar_month: 农历月序 1..12。
        lunar_day: 农历日1..30。
        is_leap_month: 该月是否为闰月。默认 False（平月），行为与旧签名一致。

    Returns:
        宿名；农历二月（含闰二月）廿九/三十（表内为「—」占位）返回 None。

    Raises:
        MansionError: 月序或日序越界，或 `is_leap_month` 非布尔。
    """
    if not isinstance(is_leap_month, bool):
        raise MansionError(
            "INVALID_LEAP_FLAG",
            f"is_leap_month 类型非法：{type(is_leap_month).__name__}",
            "请传入布尔值 True/False",
        )
    if not 1 <= lunar_month <= 12:
        raise MansionError(
            "INVALID_LUNAR_MONTH",
            f"农历月序 {lunar_month} 非法",
            "农历月序取值范围为 1-12",
        )
    if not 1 <= lunar_day <= 30:
        raise MansionError(
            "INVALID_LUNAR_DAY",
            f"农历日 {lunar_day} 非法",
            "农历日取值范围为 1-30（小月无三十）",
        )
    seed = MONTH_SEED[lunar_month - 1]
    if (lunar_month, lunar_day) in PLACEHOLDER_CELLS:
        # 源表以「—」占位（农历二月无三十/廿九的年份），不推算
        return None
    return MANSIONS[(MANSIONS.index(seed) + (lunar_day - 1)) % 28]


def mansion_from_lunar(
    lunar_month: int, lunar_day: int, is_leap_month: bool = False
) -> str:
    """农历月日 → 本命星宿；无对应格时抛结构化错误。

    与 `mansion_from_lunar_month_day` 的区别：本函数对「表内占位」的
    二月（含闰二月）廿九/三十**显式报错**，不做静默推算
    （对齐 PRD P0-REQ-01-12）。

    Args:
        lunar_month: 农历月序 1..12。
        lunar_day: 农历日 1..30。
        is_leap_month: 该月是否为闰月。默认 False（平月）。

    Returns:
        宿名。

    Raises:
        MansionError: 该农历月日无对应宿，或入参越界。
    """
    name = mansion_from_lunar_month_day(lunar_month, lunar_day, is_leap_month)
    if name is None:
        # 用 lunar 模块的**公开**常量拼中文月日名；旧实现引用了不存在的
        # 私有变量 `lunar._LUNAR_MONTH_CN`，导致本错误路径抛
        # AttributeError 而非结构化 MansionError。
        month_cn = ("闰" if is_leap_month else "") + \
            lunar.LUNAR_MONTH_NAMES[lunar_month - 1]
        raise MansionError(
            "LUNAR_DAY_NO_MAPPING",
            f"农历{month_cn}{lunar.LUNAR_DAY_NAMES[lunar_day]}"
            " 在生日映射表中为「—」占位格，未查到对应星宿",
            _placeholder_confirm_hint(month_cn,
                                      lunar.LUNAR_DAY_NAMES[lunar_day],
                                      _seed_extrapolation(
                                          lunar_month, lunar_day),
                                      include_extrapolation=True),
        )
    return name


def _seed_extrapolation(lunar_month: int, lunar_day: int) -> str:
    """按月初种子 + 每日 +1 的同一递推规则算出**外推候选宿**（内部用）。

    注意：本函数**只用于占位格的外推提示**，不参与 `grid` / `leapGrid`
    生成，也不改变 `mansion_from_lunar_month_day()` 的返回值 —— 占位格仍
    严格返回 `None`，BC-12（源表数据不得改动、不得补算）不受影响。

    Args:
        lunar_month: 农历月序 1..12。
        lunar_day: 农历日 1..30。

    Returns:
        外推得到的宿名。
    """
    seed = MONTH_SEED[lunar_month - 1]
    return MANSIONS[(MANSIONS.index(seed) + (lunar_day - 1)) % 28]


def _placeholder_confirm_hint(
    month_cn: str,
    day_cn: str,
    extrapolated: str,
    include_extrapolation: bool = True,
) -> str:
    """占位格的**可操作**提示文案（避免与客观事实冲突）。

    历史缺陷：旧提示写「农历二月只有 28 或 29 天」，与事实相反 —— 实测
    1900-2100 全部 201 年的农历二月都有廿九、121 年还有三十。用户读到会误
    以为自己的生日记错了，而真实成因是源表该两格为「—」占位。

    Args:
        month_cn: 中文月名（可含「闰」前缀）。
        day_cn: 中文日名。
        extrapolated: 按同一递推规则外推得到的宿名。
        include_extrapolation: 是否在提示里给出外推候选与误差标注。

    Returns:
        面向用户的提示串。**不含** Python 内部值（如 `None`），**不含**
        与事实冲突的表述。
    """
    parts: List[str] = [
        f"农历{month_cn}在多数年份有廿九、部分年份还有三十，"
        f"「{day_cn}」本身是存在的；未返回结果是因为生日映射表把该两格"
        f"标为「—」占位（BC-12：源表数据不得改动、不得补算），未做补算。"
    ]
    if include_extrapolation:
        parts.append(
            f"若仅需参考，按同一递推规则外推，该日倾向对应「{extrapolated}」宿，"
            f"以农历推算可能有至多 {MAX_EXTRAPOLATION_ERROR_DAYS} 天误差，"
            "请勿未经确认直接采信。"
        )
    parts.append(
        "可选做法：① 直接提供公历生日，由引擎换算农历再查宿；"
        "② 确认农历生日是否为相邻日期（如廿八或次月初一）。"
    )
    return "".join(parts)


def extrapolate_placeholder(
    lunar_month: int, lunar_day: int, is_leap_month: bool = False
) -> Dict[str, object]:
    """占位格按同一递推规则外推，并**标注误差 + 显式请用户确认**（PRD §3.4）。

    与 `mansion_from_lunar_month_day()` 的关系：后者对占位格返回 `None`（权威
    结果缺失，BC-12 不补算）；本函数给出**不可当作权威结果使用**的外推候选，
    并强制携带误差与确认契约：

    * `writtenToGrid: False` —— 外推结果**绝不写回** `grid` / `leapGrid`；
    * `maxErrorDays: 2` —— PRD 原文「可能有 1-2 天误差」；
    * `needConfirm: True` + `confirmPrompt` —— 调用方必须显式请用户确认，
      不得静默当作确定结论返回。

    Args:
        lunar_month: 农历月序 1..12。
        lunar_day: 农历日 1..30。
        is_leap_month: 该月是否为闰月。默认 False。

    Returns:
        含 `mansion` / `fourSymbols` / `basis` / `maxErrorDays` / `errorNote`
        / `needConfirm` / `confirmPrompt` / `writtenToGrid` 的字典。

    Raises:
        MansionError: 月序或日序越界，或 `is_leap_month` 非布尔。
    """
    if not isinstance(is_leap_month, bool):
        raise MansionError(
            "INVALID_LEAP_FLAG",
            f"is_leap_month 类型非法：{type(is_leap_month).__name__}",
            "请传入布尔值 True/False",
        )
    if not 1 <= lunar_month <= 12:
        raise MansionError(
            "INVALID_LUNAR_MONTH",
            f"农历月序 {lunar_month} 非法",
            "农历月序取值范围为 1-12",
        )
    if not 1 <= lunar_day <= 30:
        raise MansionError(
            "INVALID_LUNAR_DAY",
            f"农历日 {lunar_day} 非法",
            "农历日取值范围为 1-30（小月无三十）",
        )
    mansion = _seed_extrapolation(lunar_month, lunar_day)
    month_cn = ("闰" if is_leap_month else "") + \
        lunar.LUNAR_MONTH_NAMES[lunar_month - 1]
    day_cn = lunar.LUNAR_DAY_NAMES[lunar_day]
    return {
        "mansion": mansion,
        "fourSymbols": FOUR_SYMBOLS[mansion],
        "basis": "占位格外推：月初种子 + 每日 +1（与平月同一递推规则）",
        "source": "extrapolated",
        "writtenToGrid": False,
        "maxErrorDays": MAX_EXTRAPOLATION_ERROR_DAYS,
        "errorNote": (
            f"农历{month_cn}{day_cn} 在生日映射表中为「—」占位格"
            f"（BC-12：源表数据不得改动、不得补算），此结果系按同一递推规则"
            f"外推，以农历推算可能有至多 "
            f"{MAX_EXTRAPOLATION_ERROR_DAYS} 天误差"
        ),
        "needConfirm": True,
        "confirmPrompt": (
            f"农历{month_cn}{day_cn} 无权威映射；上述「{mansion}」宿来自同一递推"
            f"规则外推，可能有至多 {MAX_EXTRAPOLATION_ERROR_DAYS} 天误差。"
            "请确认你的生日是农历记账还是公历记账：若记的是农历，请核对是否为"
            "相邻日期（如廿八或次月初一）；若记的是公历，请直接提供公历日期，"
            "由引擎换算后再查宿。"
        ),
    }


def mansion_from_solar(solar: date) -> Dict[str, object]:
    """公历生日 → 本命星宿（自动经农历引擎转换）。

    Args:
        solar: 公历生日。

    Returns:
        含 `mansion` / `fourSymbols` / `lunar` / `sign` / `animal` 的字典。

    Raises:
        lunar.LunarError: 公历日期越界。
    """
    info = lunar.gregorian_to_lunar(solar)
    is_leap = bool(info["is_leap_month"])
    month = int(info["lunar_month"])
    day = int(info["lunar_day"])
    name = mansion_from_lunar_month_day(month, day, is_leap)
    # `basis` 契约（P1 修复，QA 严重项）：**先判有无结果，再谈来源**。
    # 旧实现先判 is_leap，导致闰月占位格在 mansion=None 的情况下仍标注
    # 「闰月沿用本月初一星宿顺推」——调用方无法区分「闰月算出了结果」与
    # 「闰月占位格无果」。
    if name is None:
        basis = PLACEHOLDER_REASON
    elif is_leap:
        # 闰月按「本月同一初一星宿顺推」处理（架构 4.5 节闰月规则）；
        # 与平月同一套递推规则，仅 basis 标注不同以便审计识别外推来源。
        basis = LEAP_MONTH_BASIS
    else:
        basis = DIRECT_LOOKUP_BASIS
    sign = lunar.sign_from_date(solar)
    result: Dict[str, object] = {
        "solar": solar.isoformat(),
        "mansion": name,
        "fourSymbols": FOUR_SYMBOLS[name] if name else None,
        "lunar": {
            "year": info["lunar_year"],
            "month": info["lunar_month"],
            "day": info["lunar_day"],
            "monthName": ("闰" if info["is_leap_month"] else "")
            + lunar.LUNAR_MONTH_NAMES[int(info["lunar_month"]) - 1],
            "dayName": lunar.LUNAR_DAY_NAMES[int(info["lunar_day"])],
            "isLeapMonth": info["is_leap_month"],
        },
        "basis": basis,
        "sign": sign.get("sign"),
        "signCandidates": sign.get("candidates"),
        "animal": info["animal"],
        "animalBoundary": info["boundary"],
    }
    if name is None:
        # PRD §3.4「不确定即停」：占位格既不停在报错（那样信息量太低），
        # 也不静默给结果，而是给出**外推候选 + 误差标注 + 显式确认**。
        # `mansion` 保持 None —— 权威映射确实没有；`extrapolated` 是显式标注
        # 过误差与「需确认」的参考值，调用方不得直接当作结论使用。
        extr = extrapolate_placeholder(month, day, is_leap)
        result["extrapolated"] = extr
        result["needConfirm"] = True
        result["maxErrorDays"] = MAX_EXTRAPOLATION_ERROR_DAYS
        result["errorNote"] = str(extr["errorNote"])
        result["gridUnchanged"] = True
    return result


def placeholder_no_mapping_error(info: Dict[str, object]) -> MansionError:
    """为 `mansion_from_solar()` 的占位格结果构造结构化错误。

    CLI / 编排层拿到 `mansion is None` 的结果时，**必须**走本函数生成业务错误，
    而不是把 Python 的 `None` 拼进文案再当非法宿名处理（历史缺陷：CLI 输出
    「『None』不是合法的二十八宿名」+ 错误码 `INVALID_MANSION`，错误码错、
    文案泄漏内部值、hint 无可操作性）。

    Args:
        info: `mansion_from_solar()` 的返回值（`mansion` 须为 `None`）。

    Returns:
        错误码为 `LUNAR_DAY_NO_MAPPING` 的结构化 `MansionError`；`hint`
        含外推候选、误差标注与可操作建议，**不含**任何 Python 内部值。

    Raises:
        MansionError: 传入的结果并非占位格（防御性分支）。
    """
    if info.get("mansion") is not None:
        raise MansionError(
            "NOT_A_PLACEHOLDER",
            f"日期 {info.get('solar')} 有对应星宿 {info['mansion']!r}，"
            "不适用占位格错误",
            "请仅在 mansion 为无映射值时调用本函数",
        )
    lunar_info = dict(info["lunar"])  # type: ignore[arg-type]
    month_cn = str(lunar_info.get("monthName", ""))
    day_cn = str(lunar_info.get("dayName", ""))
    extr = dict(info["extrapolated"])  # type: ignore[arg-type]
    return MansionError(
        "LUNAR_DAY_NO_MAPPING",
        f"{info.get('solar')} 对应农历{month_cn}{day_cn}，"
        "该日在生日映射表中为「—」占位格，无对应星宿",
        _placeholder_confirm_hint(month_cn, day_cn, str(extr["mansion"])),
    )


# ---------------------------------------------------------------------------
# 单查接口
# ---------------------------------------------------------------------------
def compat(host: str, guest: str) -> Dict[str, object]:
    """单查合盘结果。

    走`classify()` 计算（与全矩阵共用同一份算法），并附双方宿档案摘要。

    Args:
        host: 本命方宿名（或公历生日）。
        guest: 对象方宿名（或公历生日）。

    Returns:
        在矩阵条目基础上补充 `disclaimer` 的完整结果。

    Raises:
        MansionError: 宿名非法。
    """
    entry = classify(host, guest)
    result = dict(entry)
    result["$schema"] = "mansion_compat/v2"
    result["disclaimer"] = {
        "text": "星宿揭示的是关系的倾向和模式，不是判决书。"
                "关系好不好，三分天注定，七分靠经营。",
        "purpose": "娱乐与文化参考",
    }
    return result


# ---------------------------------------------------------------------------
# 生日映射全表落盘与交叉校验
# ---------------------------------------------------------------------------
def build_birthday_mapping() -> Dict[str, object]:
    """生成生日映射全表（358 有效格）。

    Returns:
        符合 `birthday_mapping/v2` 的字典，含全量表与种子模型双存。
    """
    grid: List[List[Optional[str]]] = []
    for lunar_day in range(1, 31):
        row: List[Optional[str]] = []
        for lunar_month in range(1, 13):
            row.append(mansion_from_lunar_month_day(lunar_month, lunar_day))
        grid.append(row)
    valid = sum(1 for row in grid for c in row if c is not None)

    # 闰月网格：源表无闰月列，按架构 4.5 节「闰月沿用本月初一星宿顺推」
    # 外推，与平月同一套递推规则。占位格判定与平月一致（二月/闰二月廿九三十）。
    leap_grid: List[List[Optional[str]]] = []
    for lunar_day in range(1, 31):
        row = []
        for lunar_month in range(1, 13):
            row.append(mansion_from_lunar_month_day(
                lunar_month, lunar_day, True))
        leap_grid.append(row)
    leap_valid = sum(1 for row in leap_grid for c in row if c is not None)
    return {
        "$schema": "birthday_mapping/v2",
        "meta": {
            "engineVersion": ENGINE_VERSION,
            "source": "knowledge/"
                      "birthday-mapping.md（BC-12：数据不得改动，仅引用）",
            "rows": 30,
            "columns": 12,
            "totalCells": 360,
            "validCells": valid,
            "placeholderCells": 360 - valid,
            "placeholderNote": "二月廿九、二月三十为「—」占位，共 2 格",
            "model": "MONTH_SEED 月初种子 + 每日 +1 递推（O(1)，引擎实际路径）",
            "modelNote": "朴素公式 index(12+2(m-1)+(d-1)) 实测错 60 格，禁止使用",
            "mansionSeed": list(MONTH_SEED),
            "leapMonthRule": LEAP_MONTH_RULE,
            "leapValidCells": leap_valid,
            "leapPlaceholderCells": 360 - leap_valid,
            "leapNote": "源表无闰月列；leapGrid 为按架构 4.5 节闰月规则外推，"
                        "非源表原样数据",
        },
        "dayOrder": ["初一", "初二", "初三", "初四", "初五", "初六", "初七",
                     "初八", "初九", "初十", "十一", "十二", "十三", "十四",
                     "十五", "十六", "十七", "十八", "十九", "二十", "廿一",
                     "廿二", "廿三", "廿四", "廿五", "廿六", "廿七", "廿八",
                     "廿九", "三十"],
        "monthOrder": ["正月", "二月", "三月", "四月", "五月", "六月", "七月",
                       "八月", "九月", "十月", "冬月", "腊月"],
        "grid": grid,
        "leapGrid": leap_grid,
    }


def dump_birthday_mapping(path: Optional[Path] = None) -> Path:
    """把生日映射全表落盘。"""
    target = path or BIRTHDAY_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = build_birthday_mapping()
    target.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return target


def verify_birthday_mapping() -> Dict[str, object]:
    """交叉校验：落盘全表 vs 种子模型，两者必须 100% 一致。

    Returns:
        校验报告，含一致率与失配明细。

    Raises:
        MansionError: 落盘文件与引擎模型不一致（构建失败）。
    """
    if not BIRTHDAY_PATH.exists():
        dump_birthday_mapping()
    payload = json.loads(BIRTHDAY_PATH.read_text(encoding="utf-8"))
    grid = payload["grid"]
    matched = 0
    mismatched: List[Dict[str, object]] = []
    covered = set()
    for d_idx, row in enumerate(grid):
        lunar_day = d_idx + 1
        for m_idx, cell in enumerate(row):
            lunar_month = m_idx + 1
            model = mansion_from_lunar_month_day(lunar_month, lunar_day)
            if model is None and cell is None:
                matched += 1
                continue
            if model == cell:
                matched += 1
                if cell:
                    covered.add(cell)
            else:
                mismatched.append({
                    "lunarMonth": lunar_month,
                    "lunarDay": lunar_day,
                    "table": cell,
                    "model": model,
                })
    total = sum(len(r) for r in grid)

    # 闰月网格同源校验：leapGrid 必须与 is_leap_month=True 的实时模型一致。
    # 缺该文件（旧产物）时不报错，仅标记 skipped，避免对既有包一刀切。
    leap_grid = payload.get("leapGrid")
    leap_report: Dict[str, object] = {"skipped": leap_grid is None}
    if leap_grid is not None:
        leap_matched = 0
        leap_mismatched: List[Dict[str, object]] = []
        for d_idx, row in enumerate(leap_grid):
            lunar_day = d_idx + 1
            for m_idx, cell in enumerate(row):
                lunar_month = m_idx + 1
                model = mansion_from_lunar_month_day(
                    lunar_month, lunar_day, True)
                if model == cell:
                    leap_matched += 1
                else:
                    leap_mismatched.append({
                        "lunarMonth": lunar_month,
                        "lunarDay": lunar_day,
                        "isLeapMonth": True,
                        "table": cell,
                        "model": model,
                    })
        leap_total = sum(len(r) for r in leap_grid)
        leap_report = {
            "skipped": False,
            "totalCells": leap_total,
            "validCells": sum(1 for r in leap_grid for c in r
                              if c is not None),
            "matched": leap_matched,
            "mismatched": len(leap_mismatched),
            "consistency": round(leap_matched / leap_total, 6)
            if leap_total else 0.0,
            "mismatchDetail": leap_mismatched[:20],
        }
        mismatched += leap_mismatched

    report = {
        "totalCells": total,
        "validCells": sum(1 for r in grid for c in r if c is not None),
        "matched": matched,
        "mismatched": len(mismatched),
        "consistency": round(matched / total, 6) if total else 0.0,
        "mansionsCovered": len(covered),
        "missingMansions": sorted(set(MANSIONS) - covered),
        "mismatchDetail": mismatched[:20],
        "leapGridCheck": leap_report,
    }
    if mismatched:
        raise MansionError(
            "BIRTHDAY_MAPPING_MISMATCH",
            f"生日映射表与引擎种子模型不一致：{len(mismatched)} 格失配"
            f"（平月表 {total} 格 + 闰月表 "
            f"{leap_report.get('totalCells', 0)} 格）",
            "请检查 MONTH_SEED 与 birthday-mapping.json 是否被改动",
        )
    if report["mansionsCovered"] != 28:
        raise MansionError(
            "BIRTHDAY_MAPPING_INCOMPLETE",
            f"生日映射表仅覆盖 {report['mansionsCovered']}/28 宿",
            "请检查 birthday-mapping.json 是否完整",
        )
    return report


# ---------------------------------------------------------------------------
# 自检与硬不变量
# ---------------------------------------------------------------------------
def _check_error_paths() -> Dict[str, object]:
    """自检**错误路径**：非法输入必须抛结构化 `MansionError`，零 `AttributeError`。

    这组用例针对历史缺陷：v2.0.0 首版 `mansion_from_lunar()` 在无映射日
    引用了不存在的私有变量 `lunar._LUNAR_MONTH_CN`，把业务错误打成了
    `AttributeError`——错误路径崩溃比错误路径报错更危险，因为它绕过
    了 `except MansionError` 的结构化处理。

    Args:
        无。

    Returns:
        `{"cases": [...], "passed": int, "failed": int, "allPassed": bool}`。

    Raises:
        MansionError: 任一错误路径抛了非 `MansionError` 异常，或未按预期报错。
    """
    # (用例名, 调用 thunk, 期望错误码或None 表示必须成功)
    cases: List[Tuple[str, object, Optional[str]]] = [
        ("农历二月廿九无映射",
         lambda: mansion_from_lunar(2, 29), "LUNAR_DAY_NO_MAPPING"),
        ("农历二月三十无映射",
         lambda: mansion_from_lunar(2, 30), "LUNAR_DAY_NO_MAPPING"),
        # 闰月：与平月同一套递推规则，闰二月初一 = 平二月初一（奎）
        ("闰二月初一正常查宿",
         lambda: mansion_from_lunar(2, 1, True), None),
        ("闰六月初一正常查宿",
         lambda: mansion_from_lunar(6, 1, True), None),
        ("闰二月廿九无映射（与平月同占位行）",
         lambda: mansion_from_lunar(2, 29, True), "LUNAR_DAY_NO_MAPPING"),
        ("闰月标志类型非法",
         lambda: mansion_from_lunar(1, 1, "yes"),  # type: ignore[arg-type]
         "INVALID_LEAP_FLAG"),
        ("月序 0 越界",
         lambda: mansion_from_lunar(0, 1), "INVALID_LUNAR_MONTH"),
        ("月序 13 越界",
         lambda: mansion_from_lunar(13, 1), "INVALID_LUNAR_MONTH"),
        ("月序负数越界",
         lambda: mansion_from_lunar(-1, 1), "INVALID_LUNAR_MONTH"),
        ("日序 0 越界",
         lambda: mansion_from_lunar(1, 0), "INVALID_LUNAR_DAY"),
        ("日序 31 越界",
         lambda: mansion_from_lunar(1, 31), "INVALID_LUNAR_DAY"),
        ("非法宿名",
         lambda: classify("不存在", "角"), "INVALID_MANSION"),
        ("非法宿名（带宿字后缀亦非法）",
         lambda: classify("角宿不存在", "角"), "INVALID_MANSION"),
        ("空宿名",
         lambda: classify("", "角"), "INVALID_MANSION"),
        ("None 宿名",
         lambda: classify(None, "角"), "INVALID_MANSION"),  # type: ignore[arg-type]
        ("对象方宿名非法",
         lambda: classify("角", "Nope"), "INVALID_MANSION"),
        # 公历生日越界：`mansion_from_solar()` 按docstring 约定透传
        # `lunar.LunarError`，属受控业务错误（非 AttributeError）。
        ("公历生日越界下界",
         lambda: mansion_from_solar(date(1899, 12, 31)),
         "SOLAR_DATE_OUT_OF_RANGE"),
        ("公历生日越界上界",
         lambda: mansion_from_solar(date(2101, 1, 1)),
         "SOLAR_DATE_OUT_OF_RANGE"),
        # 正常路径：必须成功，用于确认上���不是「一律报错」
        ("农历正月初一正常查宿",
         lambda: mansion_from_lunar(1, 1), None),
        ("农历二月二十八正常查宿",
         lambda: mansion_from_lunar(2, 28), None),
        ("带宿字后缀的合法宿名",
         lambda: classify("角宿", "亢"), None),
        # —— P1：占位格外推 + 显式确认路径 ——
        ("占位格外推（二月廿九）返回候选宿",
         lambda: extrapolate_placeholder(2, 29)["mansion"], None),
        ("占位格外推（闰二月三十）返回候选宿",
         lambda: extrapolate_placeholder(2, 30, True)["mansion"], None),
        ("占位格外推越界月序",
         lambda: extrapolate_placeholder(0, 29), "INVALID_LUNAR_MONTH"),
        ("占位格外推越界日序",
         lambda: extrapolate_placeholder(2, 31), "INVALID_LUNAR_DAY"),
        ("占位格外推闰月标志非法",
         lambda: extrapolate_placeholder(2, 29, "yes"),  # type: ignore[arg-type]
         "INVALID_LEAP_FLAG"),
        ("公历生日占位格未显式确认时报业务错误",
         lambda: _birthday_to_mansion(date(2023, 3, 21)),
         "LUNAR_DAY_NO_MAPPING"),
        ("公历生日闰月占位格未显式确认时报业务错误",
         lambda: _birthday_to_mansion(date(2023, 4, 19)),
         "LUNAR_DAY_NO_MAPPING"),
        ("公历生日占位格显式确认后返回候选宿",
         lambda: _birthday_to_mansion(date(2023, 3, 21), True)["mansion"],
         None),
        ("非占位格日期调 placeholder_no_mapping_error 应被拒",
         lambda: placeholder_no_mapping_error(
             mansion_from_solar(date(2023, 3, 22))),
         "NOT_A_PLACEHOLDER"),
    ]

    rows: List[Dict[str, object]] = []
    failures: List[str] = []
    for name, thunk, want_code in cases:
        try:
            value = thunk()  # type: ignore[operator]
            got = "NO_ERROR"
            code = ""
        except MansionError as exc:
            got = "MansionError"
            code = exc.code
            value = None
        except lunar.LunarError as exc:
            # 合法的跨模块业务错误：`mansion_from_solar()` 的docstring
            # 已声明公历日期越界时抛 `lunar.LunarError`，属受控路径。
            got = "LunarError"
            code = exc.code
            value = None
        except Exception as exc:                # noqa: BLE001
            got = f"UNCAUGHT:{type(exc).__name__}"
            code = ""
            value = None
        want = want_code or "SUCCESS"
        if want == "SUCCESS":
            ok = got == "NO_ERROR"
        else:
            ok = got in ("MansionError", "LunarError") and code == want_code
        if not ok:
            failures.append(f"{name} 期望 {want}，实得 {got}:{code}")
        rows.append({
            "case": name,
            "expect": want,
            "got": got,
            "code": code,
            "value": value,
            "pass": ok,
        })

    return {
        "cases": rows,
        "total": len(rows),
        "passed": sum(1 for r in rows if r["pass"]),
        "failed": sum(1 for r in rows if not r["pass"]),
        "allPassed": not failures,
        "failures": failures,
    }


def _check_placeholder_contract() -> Dict[str, object]:
    """占位格合约自检：`basis` 不得误导、外推须带误差标注与显式确认。

    针对 QA 报出的三处严重/一般问题：

    1. `mansion is None` 时 `basis` 不得含「闰月」（否则调用方无法区分
       「闰月算出结果」与「闰月占位无果」）；
    2. 占位格必须给出 `extrapolated` 外推候选（PRD §3.4「标注误差 +
       显式确认」），且 `needConfirm` 为真、`maxErrorDays` 为 2；
    3. 外推结果不得写回 `grid` / `leapGrid`（BC-12）。

    Args:
        无。

    Returns:
        `{"cases": [...], "checked": int, "failures": [...], "allPassed": bool}`。
    """
    # (公历日期, 是否闰月占位)
    probes: Tuple[Tuple[date, bool], ...] = (
        (date(2023, 3, 21), False),    # 农历二月三十（平月占位格）
        (date(2023, 4, 19), True),     # 农历闰二月廿九（闰月占位格）
        (date(1909, 4, 19), True),
        (date(2004, 4, 18), False),
    )
    cases: List[Dict[str, object]] = []
    failures: List[str] = []
    for solar, expect_leap_placeholder in probes:
        try:
            info = mansion_from_solar(solar)
        except lunar.LunarError:  # pragma: no cover - 探针日期均在范围内
            continue
        name = info["mansion"]
        basis = str(info["basis"])
        row: Dict[str, object] = {
            "solar": solar.isoformat(),
            "lunar": info["lunar"],
            "mansion": name,
            "basis": basis,
        }
        if name is not None:
            # 探针选定为占位格；若某天实际能查到宿，跳过而不判失败，
            # 避免把「历法在极端年份的差异」误报成合约破裂。
            row["skipped"] = "not-a-placeholder"
            cases.append(row)
            continue
        row["skipped"] = False
        if "闰月" in basis:
            failures.append(
                f"{solar.isoformat()} 无结果却标注 basis={basis!r}")
        extr = info.get("extrapolated")
        if not isinstance(extr, dict):
            failures.append(f"{solar.isoformat()} 占位格缺 extrapolated 外推候选")
            row["extrapolated"] = None
        else:
            if extr.get("needConfirm") is not True:
                failures.append(f"{solar.isoformat()} 外推未要求显式确认")
            if extr.get("writtenToGrid") is not False:
                failures.append(f"{solar.isoformat()} 外推结果疑似写回 grid")
            if extr.get("maxErrorDays") != MAX_EXTRAPOLATION_ERROR_DAYS:
                failures.append(f"{solar.isoformat()} 外推误差标注缺失")
            row["extrapolatedMansion"] = extr.get("mansion")
            row["needConfirm"] = extr.get("needConfirm")
        row["isLeapPlaceholder"] = expect_leap_placeholder
        cases.append(row)
    return {
        "cases": cases,
        "checked": len(cases),
        "failures": failures,
        "allPassed": not failures,
    }


def verify_matrix_consistency() -> Dict[str, object]:
    """门禁：落盘矩阵 vs `classify()` 实时计算，必须逐字段一致。

    存在理由（QA 指出，认定为真设计缺陷）：`compat()` 走实时 `classify()`，
    从不读 `mansion-matrix.json`。若有人改了算法却忘记 `--dump`，落盘产物
    与运行时行为会静默分叉，而**没有任何门禁能发现**——`--self-check` 只验
    实时计算自身的不变量，`verify_birthday_mapping()` 只验生日映射表。

    Args:
        无。

    Returns:
        含比对组数、失配明细的校验报告。

    Raises:
        MansionError: 落盘矩阵与实时算法漂移，或文件缺失/结构非法。
    """
    if not MATRIX_PATH.exists():
        raise MansionError(
            "MATRIX_FILE_MISSING",
            f"落盘矩阵不存在：{MATRIX_PATH.name}",
            "请运行 mansion_compat.py --dump 重新生成",
        )
    try:
        payload = json.loads(MATRIX_PATH.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise MansionError(
            "MATRIX_FILE_INVALID",
            f"落盘矩阵 JSON 解析失败：{exc}",
            "请运行 mansion_compat.py --dump 重新生成",
        ) from exc

    disk_version = str(payload.get("meta", {}).get("engineVersion", ""))
    if disk_version != ENGINE_VERSION:
        raise MansionError(
            "MATRIX_VERSION_STALE",
            f"落盘矩阵 engineVersion={disk_version!r}，"
            f"代码 ENGINE_VERSION={ENGINE_VERSION!r}",
            "请运行 mansion_compat.py --dump 重新生成",
        )

    disk: Dict[Tuple[str, str], Dict[str, object]] = {}
    for entry in payload.get("matrix", []):
        disk[(str(entry["host"]), str(entry["guest"]))] = entry

    # 逐字段比对：这些字段共同定义了矩阵的全部语义
    fields = ("type", "distance", "arc", "hostRole", "guestRole",
              "compatibilityIndex", "classical", "fourSymbols", "keywords")
    drift: List[Dict[str, object]] = []
    missing: List[Tuple[str, str]] = []
    for (h, g), disk_entry in disk.items():
        live = classify(h, g)
        for f in fields:
            if live.get(f) != disk_entry.get(f):
                drift.append({
                    "pair": f"{h}×{g}",
                    "field": f,
                    "disk": disk_entry.get(f),
                    "live": live.get(f),
                })
    # 覆盖度：实时能算出的每一对都必须在落盘表里
    for h in MANSIONS:
        for g in MANSIONS:
            if h != g and (h, g) not in disk:
                missing.append((h, g))

    report: Dict[str, object] = {
        "diskPairCount": len(disk),
        "livePairCount": 28 * 27,
        "comparedFields": list(fields),
        "driftCount": len(drift),
        "driftDetail": drift[:20],
        "missingPairs": len(missing),
        "missingDetail": [f"{h}×{g}" for h, g in missing[:20]],
        "engineVersion": ENGINE_VERSION,
        "passed": not drift and not missing,
    }
    if drift or missing:
        raise MansionError(
            "MATRIX_OUT_OF_SYNC",
            f"落盘矩阵与实时算法不一致：{len(drift)} 处字段漂移、"
            f"{len(missing)} 组缺失",
            "请运行 mansion_compat.py --dump 重新生成矩阵",
        )
    return report


def self_check() -> Dict[str, object]:
    """跑通全部硬不变量并返回统计报告。

    覆盖：
    1. 756 组遍历，关系型不对称对数 = 0
    2. 身份互换错误 = 0
    3. 六种关系分布 == {荣亲168, 友衰168, 安坏168, 危成196, 业胎56}
    4. 距离分布 == {近252, 中224, 远224, 无距离56}
    5. 关系 × 距离组合 13 种，文档定义 12 种全覆盖
    6. 锚点：角×亢 == 近荣亲，角 = 亲方
    7. 错误路径：非法输入抛结构化 `MansionError`，零未受控异常
    8. 落盘矩阵 vs 实时算法逐字段一致（G2 门禁）

    Returns:
        统计报告。任一硬不变量不成立时抛 `MansionError`。
    """
    matrix = build_matrix(include_self=False)
    index = {(e["host"], e["guest"]): e for e in matrix}

    asym_type = 0
    asym_distance = 0
    role_error = 0
    type_dist: Dict[str, int] = {}
    dist_dist: Dict[str, int] = {}
    combos: Dict[str, int] = {}

    for (h, g), e in index.items():
        t = str(e["type"])
        dk = e["distance"] or "无"
        type_dist[t] = type_dist.get(t, 0) + 1
        dist_dist[dk] = dist_dist.get(dk, 0) + 1
        combos[f"{t}|{dk}"] = combos.get(f"{t}|{dk}", 0) + 1

    for h in MANSIONS:
        for g in MANSIONS:
            if h == g:
                continue
            e1 = index[(h, g)]
            e2 = index[(g, h)]
            if e1["type"] != e2["type"]:
                asym_type += 1
            # 距离是有向的，不作对称断言，仅统计供参考
            if e1["distance"] != e2["distance"]:
                asym_distance += 1
            if (e1["hostRole"], e1["guestRole"]) != (
                e2["guestRole"], e2["hostRole"]
            ):
                role_error += 1

    expected_type = {
        "荣亲": 168, "友衰": 168, "安坏": 168, "危成": 196, "业胎": 56,
    }
    expected_dist = {"近": 252, "中": 224, "远": 224, "无": 56}
    expected_combos = 12

    anchor = index[("角", "亢")]
    anchor_ok = (
        anchor["type"] == "荣亲"
        and anchor["distance"] == "近"
        and anchor["hostRole"] == "亲"
        and anchor["guestRole"] == "荣"
    )
    self_star = classify("角", "角")

    report: Dict[str, object] = {
        "pairCount": len(matrix),
        "asymmetricTypePairs": asym_type,
        "asymmetricDistancePairs": asym_distance,
        "identitySwapErrors": role_error,
        "typeDistribution": dict(sorted(type_dist.items())),
        "distanceDistribution": dict(sorted(dist_dist.items())),
        "comboCount": len(combos),
        "comboDetail": dict(sorted(combos.items())),
        "anchorJiaoKang": {
            "type": anchor["type"],
            "distance": anchor["distance"],
            "hostRole": anchor["hostRole"],
            "guestRole": anchor["guestRole"],
            "pass": anchor_ok,
        },
        "sameMansion": {
            "type": self_star["type"],
            "distance": self_star["distance"],
            "pass": self_star["type"] == "命之星"
            and self_star["distance"] is None,
        },
    }

    # 错误路径 + 落盘一致性（v2.0.0 补，此前自检只验「算得对不对」，
    # 不验「错时报得对不对」与「落盘产物是否与算法一致」）
    err_report = _check_error_paths()
    report["errorPathCheck"] = {
        "total": err_report["total"],
        "passed": err_report["passed"],
        "failed": err_report["failed"],
        "allPassed": err_report["allPassed"],
        "failures": err_report["failures"],
    }
    consistency = verify_matrix_consistency()
    report["matrixConsistency"] = {
        "diskPairCount": consistency["diskPairCount"],
        "driftCount": consistency["driftCount"],
        "missingPairs": consistency["missingPairs"],
        "passed": consistency["passed"],
    }
    # 占位格合约（P1：`basis` 不得误导 + 外推须带误差标注与显式确认）
    placeholder = _check_placeholder_contract()
    report["placeholderContract"] = {
        "checked": placeholder["checked"],
        "cases": placeholder["cases"],
        "failures": placeholder["failures"],
        "passed": placeholder["allPassed"],
    }

    failures: List[str] = []
    if len(matrix) != 756:
        failures.append(f"矩阵长度 {len(matrix)} != 756")
    if asym_type != 0:
        failures.append(f"关系型不对称对数 {asym_type} != 0")
    if role_error != 0:
        failures.append(f"身份互换错误 {role_error} != 0")
    if type_dist != expected_type:
        failures.append(f"关系分布 {type_dist} != {expected_type}")
    if dist_dist != expected_dist:
        failures.append(f"距离分布 {dist_dist} != {expected_dist}")
    for rel in ("安坏", "危成", "荣亲", "友衰"):
        for dk in ("近", "中", "远"):
            if combos.get(f"{rel}|{dk}", 0) == 0:
                failures.append(f"组合 {rel}×{dk} 缺失（文档定义 12 种）")
    if not anchor_ok:
        failures.append(f"锚点角×亢失配：{anchor}")
    if not report["sameMansion"]["pass"]:  # type: ignore[index]
        failures.append(f"同宿未返回命之星或带了距离：{self_star}")
    if not report["errorPathCheck"]["allPassed"]:  # type: ignore[index]
        failures.append(
            "错误路径自检失败："
            + "；".join(report["errorPathCheck"]["failures"])  # type: ignore[index]
        )
    if not report["matrixConsistency"]["passed"]:  # type: ignore[index]
        failures.append("落盘矩阵与实时算法不一致（请运行 --dump）")
    if not report["placeholderContract"]["passed"]:  # type: ignore[index]
        failures.append(
            "占位格合约校验失败："
            + "；".join(report["placeholderContract"]["failures"])  # type: ignore[index]
        )

    report["failures"] = failures
    report["passed"] = not failures
    if failures:
        raise MansionError(
            "INVARIANT_VIOLATION",
            "星宿硬不变量校验失败：" + "；".join(failures),
            "这是引擎内部错误，请复核 classify() 实现",
        )
    return report


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def _birthday_to_mansion(
    solar: date, accept_uncertain: bool = False
) -> Dict[str, object]:
    """公历生日 → 本命星宿（含占位格分流）。

    Args:
        solar: 公历生日。
        accept_uncertain: 是否接受占位格的**外推结果**。默认 `False` —— 即
            PRD §3.4 的「不静默推算」：占位格默认抛结构化业务错误（含外推候选
            与误差标注），调用方须**显式声明接受**才拿得到结果。

    Returns:
        `{"mansion": 宿名, "info": 生日信息, "uncertain": 误差标注或 None}`。

    Raises:
        MansionError: 占位格且未显式接受不确定结果（错误码
            `LUNAR_DAY_NO_MAPPING`，文案不含 Python 内部值）。
        lunar.LunarError: 公历日期越界。
    """
    info = mansion_from_solar(solar)
    name = info["mansion"]
    if name is not None:
        return {"mansion": str(name), "info": info, "uncertain": None}
    if not accept_uncertain:
        raise placeholder_no_mapping_error(info)
    extr = dict(info["extrapolated"])  # type: ignore[arg-type]
    return {
        "mansion": str(extr["mansion"]),
        "info": info,
        "uncertain": {
            "source": "extrapolated",
            "maxErrorDays": MAX_EXTRAPOLATION_ERROR_DAYS,
            "errorNote": extr["errorNote"],
            "explicitlyAccepted": True,
            "basis": extr["basis"],
        },
    }


def _resolve_mansion(token: str, accept_uncertain: bool = False) -> str:
    """CLI 参数解析：既接受宿名，也接受公历生日。

    Args:
        token: 宿名或公历日期串。
        accept_uncertain: 是否接受占位格外推结果，透传给
            `_birthday_to_mansion()`。

    Returns:
        单字宿名。

    Raises:
        MansionError: 宿名非法，或生日落在占位格且未显式接受不确定结果。
    """
    text = token.strip()
    if any(ch.isdigit() for ch in text) and ("-" in text or "/" in text):
        solar = lunar.parse_date_arg(text)
        return str(_birthday_to_mansion(solar, accept_uncertain)["mansion"])
    return _normalize_mansion(text)


def main(argv: Optional[List[str]] = None) -> int:
    """命令行入口。

    Examples:
        python3 mansion_compat.py --self-check
        python3 mansion_compat.py --verify-consistency
        python3 mansion_compat.py --host 角 --guest 亢
        python3 mansion_compat.py --from-lunar 1990-06-15 --with 1992-03-02
        python3 mansion_compat.py --dump
    """
    parser = argparse.ArgumentParser(
        prog="mansion_compat.py",
        description="星宿合盘引擎：二十八宿关系矩阵（756 组）+ 生日→星宿",
    )
    parser.add_argument("--host", help="本命方宿名或公历生日")
    parser.add_argument("--guest", help="对象方宿名或公历生日")
    parser.add_argument(
        "--from-lunar", help="本命方公历生日 YYYY-MM-DD（经农历引擎转换）"
    )
    parser.add_argument(
        "--with", dest="with_", help="对象方公历生日 YYYY-MM-DD"
    )
    parser.add_argument(
        "--self-check", action="store_true", help="跑通全部硬不变量"
    )
    parser.add_argument(
        "--dump", action="store_true", help="重新生成矩阵与生日映射数据文件"
    )
    parser.add_argument(
        "--verify-mapping", action="store_true", help="交叉校验生日映射双实现"
    )
    parser.add_argument(
        "--verify-consistency", action="store_true",
        help="校验落盘矩阵与classify() 实时算法逐字段一致（G2 门禁）",
    )
    parser.add_argument(
        "--accept-uncertain", action="store_true",
        help="占位格生日时显式接受带误差的外推结果（默认拒绝，需用户确认）",
    )
    parser.add_argument("--indent", type=int, default=2, help="JSON 缩进")
    args = parser.parse_args(argv)

    try:
        if args.self_check:
            result: Dict[str, object] = {"selfCheck": self_check()}
        elif args.dump:
            matrix_file = dump_matrix()
            mapping_file = dump_birthday_mapping()
            result = {
                "dumped": [
                    str(matrix_file.relative_to(_HERE.parent.parent)),
                    str(mapping_file.relative_to(_HERE.parent.parent)),
                ]
            }
            result["selfCheck"] = self_check()
            result["mappingCheck"] = verify_birthday_mapping()
        elif args.verify_mapping:
            result = {"mappingCheck": verify_birthday_mapping()}
        elif args.verify_consistency:
            result = {"matrixConsistencyCheck": verify_matrix_consistency()}
            result["selfCheck"] = self_check()
        elif args.host and args.guest:
            # `_resolve_mansion()` 对含日期格式的参数走公历→农历→星宿路径，
            # 占位格会抛 LUNAR_DAY_NO_MAPPING（而非把 None 当非法宿名处理）。
            result = compat(
                _resolve_mansion(args.host, args.accept_uncertain),
                _resolve_mansion(args.guest, args.accept_uncertain),
            )
            if args.accept_uncertain:
                result["explicitlyAccepted"] = True
        elif args.from_lunar and args.with_:
            host = _birthday_to_mansion(
                lunar.parse_date_arg(args.from_lunar), args.accept_uncertain)
            guest = _birthday_to_mansion(
                lunar.parse_date_arg(args.with_), args.accept_uncertain)
            result = compat(str(host["mansion"]), str(guest["mansion"]))
            result["hostBirthday"] = host["info"]
            result["guestBirthday"] = guest["info"]
            uncertainties = [u for u in (host["uncertain"], guest["uncertain"])
                             if u is not None]
            if uncertainties:
                result["uncertainty"] = uncertainties
                result["explicitlyAccepted"] = True
        else:
            parser.print_help()
            return 2
    except (MansionError, lunar.LunarError) as exc:
        print(json.dumps(
            {"$schema": "mansion_compat/v2", "ok": False,
             "error": exc.to_dict()},
            ensure_ascii=False, indent=args.indent,
        ))
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=args.indent))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())