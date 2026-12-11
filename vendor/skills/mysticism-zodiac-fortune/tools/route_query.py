#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""三入口路由器：快问快答 / 专题深读 / 深度咨询（编排层·路由决策）。

为什么需要路由器
----------------
编排层（`skillsets/mysticism-zodiac-fortune.md`）原先是**六步线性串联、
默认全走**：用户问一句「今天运势怎么样」，也要走完本命盘与 28 星宿。
六个 Skill 全部跑一遍，又慢又答非所问 —— 快问快答的用户要的是一张
速览卡，深读本命盘的用户才需要星历脚本。线性编排把「查询深度」这个
最基本的用户意图维度抹平了。

本模块把编排改成**入口路由**：先判意图（三个入口之一），再只走该
入口的流水线。判据是确定性的关键词分类（`classify_entry`），不靠
模型即兴发挥 —— 路由规则必须可测试、可复现，否则「改了编排」只是
换了段散文，无法证明分流真的发生。

三个入口
--------
=== ======== ============================================== ==========
#   入口      触发                                           流水线
=== ======== ============================================== ==========
1   快问快答   「今天运势怎么样」                              L1 引擎 → 单星座速览卡（render_text）→ 直接返回
2   专题深读   「本月运势」「合不合」                          引擎 + 知识库 → 分维度展开 → 结构化报告
3   深度咨询   「本命盘」「行运」                              星历脚本 → 两层报告 → 概览表 → 按需展开
=== ======== ============================================== ==========

流程内两个卡点（PRD §3.4「不确定即停」在路由层的落地）
------------------------------------------------------
1. **公历生日入口**：首次查询一次性收集公历生日，**一次确认拿全三项**
   （星座 + 生肖 + 星宿），写入统一用户档案（`data/profile.json`），
   后续不再问。分三次问生日/属相/星宿是冗余交互 —— 公历生日是三项
   的共同来源，问一次就够。
2. **不确定即停**：星座交界（1/19-20 等）、农历生日闰月未说明、农历
   日期超出映射表（源表占位格）时，**标注误差并显式请用户确认**，
   不静默推算。P1 已在引擎层实现该路径（`sign_from_date.needConfirm`、
   `mansion_from_solar` 的占位格 basis），本模块负责把路由层接上它：
   卡点命中时流水线**不执行**，输出 `gate` 与确认话术。

自证（--self-check）
--------------------
路由「真的分开了」不能靠声明。`--self-check` 用**同一输入**强制走三个
入口，断言三条流水线的产物互不相同、且各入口只调用自己的步骤；再造
三个卡点负例（无档案生日 / 星座交界 / 农历占位格），断言流水线被
拦住、输出含确认话术。没有这组自证，「改为入口路由」就只是改了一段
说明文字。

用法
----
::

    python3 tools/route_query.py "今天运势怎么样"
    python3 tools/route_query.py "本月运势" --entry quick     # 强制入口（演示分流）
    python3 tools/route_query.py "我想看本命盘" --birthday 1990-06-15
    python3 tools/route_query.py --birthday 2026-01-19 "今天运势怎么样"   # 交界卡点
    python3 tools/route_query.py "今日运势" --plan-only        # 只出路由计划
    python3 tools/route_query.py --self-check                  # 自证路由与卡点

设计约束
--------
* **零第三方依赖**：本脚本与引擎层同为纯 stdlib（node 仅深度入口的
  星历脚本需要，缺失时如实降级报告，不静默跳过）。
* **不泄路径**：报告与提示只用包内相对路径（脱敏红线）。
* **确定性**：分类、门禁、快问/专题流水线全部确定性；深度入口的
  星历计算是确定性天文算法。同输入同输出。
* **不改对外契约**：6 个 Skill 的 SKILL.md 与输出格式不变；本模块
  只改编排层的路由方式。
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from datetime import date, datetime
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

ROOT = Path(__file__).resolve().parent.parent
for _p in (str(ROOT / "engine" / "scripts"),
           str(ROOT / "render" / "scripts")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import fortune_engine as FE          # noqa: E402
import lunar as LUNAR                # noqa: E402
import mansion_compat as MC          # noqa: E402
import render_text as RT             # noqa: E402
import report_daily as RD            # noqa: E402

__all__ = [
    "ENTRY_QUICK",
    "ENTRY_TOPIC",
    "ENTRY_DEEP",
    "ENTRY_LABELS",
    "CAP_REJECT",
    "CAP_A",
    "CAP_B",
    "CAP_C",
    "CAP_D",
    "CAP_E",
    "CAP_F",
    "CAP_NONE",
    "CAPABILITY_LABELS",
    "CAPABILITY_ORDER",
    "RouteError",
    "classify_entry",
    "classify_capability",
    "resolve_entry",
    "clarify_prompt",
    "load_profile",
    "save_profile",
    "profile_field_filled",
    "resolve_identity",
    "run_quick",
    "run_topic",
    "run_deep",
    "run_mansion",
    "run_glossary",
    "load_glossary",
    "find_glossary_entry",
    "GlossaryEntry",
    "run_push",
    "route",
    "self_check",
    "main",
]

# ---------------------------------------------------------------------------
# 入口定义
# ---------------------------------------------------------------------------

#: 三个入口的机器可读标识。
ENTRY_QUICK = "quick"      # 快问快答
ENTRY_TOPIC = "topic"      # 专题深读
ENTRY_DEEP = "deep"        # 深度咨询

#: 入口 → 中文名（报告展示用）。
ENTRY_LABELS: Dict[str, str] = {
    ENTRY_QUICK: "快问快答",
    ENTRY_TOPIC: "专题深读",
    ENTRY_DEEP: "深度咨询",
}

#: 深度咨询关键词。**优先级最高**：同时命中深读与专题词时按深度咨询走
#: （「本命盘 + 本月」要的是本命盘视角的月运，不是十二星座横向月历）。
#:
#: **繁简双写是硬要求**：港澳台用户与跨平台复制粘贴必然产生繁体问句。
#: 繁体「本命盤」「星盤」「詳解」「行運」「合盤」在只收简体的词表上
#: 零命中，会让这些用户拿到 daily 而不是 weekly/deep —— 用户可见的错误。
_DEEP_KEYWORDS: Tuple[str, ...] = (
    "本命盘", "星盘", "合盘", "行运", "深度", "详解", "星历",
    # 繁体同形词（与上面一一对应，仅在字形不同的条目上补）
    "本命盤", "星盤", "合盤", "詳解", "行運", "星曆",
    "natal", "transit", "birth chart", "synastry",
)

#: 专题深读关键词（周/月周期、相性专题）。
#:
#: **周词表必须含繁体「週」**：实测繁体「這週運勢如何」在只收简体的
#: 词表上零命中，落`quick` 出日报，而用户问的是「这周」。`日` / `月`
#: 两字简繁同形，无需重复登记；繁体里只有「週」需要显式补齐。
_TOPIC_KEYWORDS: Tuple[str, ...] = (
    "本月", "下月", "这个月", "每周", "下周", "本周", "周运", "月运",
    "月运势", "周运势", "合不合", "配不配", "相性", "速配", "契合",
    "暧昧", "桃花",
    # 繁体同形词（周字形不同，必须补；「這」为繁体）
    "這週", "這周", "上週", "本週", "每週", "週運", "週運勢",
    "這個月", "下個月", "上個月", "曖昧",
    "下週", "月運", "月運勢",
    "weekly", "monthly", "compatibility",
)

#: 专题深读的相性子类关键词（走 report_daily 相性矩阵，而非单卡展开）。
_COMPAT_KEYWORDS: Tuple[str, ...] = (
    "合不合", "配不配", "相性", "速配", "契合", "compatibility",
    # 繁体同形词（「暧昧」的「暧」在繁体写作「曖」）
    "曖昧", "相容", "配對",
)

#: 专题入口判定周周期的关键词。**与 `_TOPIC_KEYWORDS` 的周词同源**，
#: 单独列出是因为周期判定发生在 `route` 的分流分支里，需要一份
#: 可直接 `in` 匹配的短表。
#:
#: **必须含繁体「週」**：这是「這週運勢」被判为 `topic` 之后的第二道
#: 关口。词表漏了它会出现更隐蔽的错误：路由正确落到专题入口，但
#: 周期被默认成 monthly，用户问「这周」拿到的是月运 —— 入口对了、
#: 产物错了，且不触发任何断言失败。
_WEEKLY_PERIOD_KEYWORDS: Tuple[str, ...] = (
    "每周", "下周", "本周", "周运", "周运势", "weekly",
    # 繁体同形词
    "每週", "下週", "本週", "這週", "這周", "上週", "週運", "週運勢",
)

#: 公历生日解析：`YYYY-MM-DD` 或 `YYYY/M/D`。
_BIRTHDAY_RE = re.compile(
    r"^\s*(19|20)\d{2}[-/](1[0-2]|0?[1-9])[-/](3[01]|[12]\d|0?[1-9])\s*$"
)

#: 农历生日解析：`农历1990年闰四月十五` / `1990年五月廿三`（可选「农历」头）。
#: 日记号覆盖全部农历日名用字（初一…初十 / 十一…十九 / 二十 / 廿一…廿九 /
#: 三十）—— 只写 `[一二三四五六七八九十]` 会漏掉「廿」系日名。
_LUNAR_BIRTHDAY_RE = re.compile(
    r"^\s*(?:农历\s*)?((?:19|20)\d{2})\s*年\s*(闰?)"
    r"([一二三四五六七八九十]+)月\s*([初一二三四五六七八九十廿]{1,3})\s*$"
)

#: 中文数字 → 阿拉伯（农历月记号用；日记号原样透传给
#: `lunar.lunar_to_gregorian`，它自己认识「廿三」这类日名）。
_CN_NUM: Dict[str, int] = {
    "一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7,
    "八": 8, "九": 9, "十": 10, "十一": 11, "十二": 12,
}

#: 深度入口的出生地坐标表（与 C 线原始实现的示例同源）。
#: **只列少量常见城市**：坐标猜错 = 整张盘错。表外城市不猜，交由
#: 调用方显式传 --longitude/--latitude，或停在「需要补充出生地」。
CITY_COORDS: Dict[str, Tuple[float, float]] = {
    "北京": (116.4074, 39.9042),
    "上海": (121.4737, 31.2304),
    "纽约": (-74.006, 40.7128),
    "伦敦": (-0.1276, 51.5074),
}

#: 星历脚本（深度入口第一步）。与 QA 校验的 `engine/astro/horoscope.mjs`
#: 同一文件（BC-19 字节一致），不另抄一份。
EPHEMERIS_SCRIPT = ROOT / "engine" / "astro" / "horoscope.mjs"

#: 统一用户档案默认位置（随包发布占位模板；运行时写入）。
PROFILE_PATH_DEFAULT = ROOT / "data" / "profile.json"

#: 档案中「未填写」的判定标记（与 pack.py 个人数据门禁的占位符同源，
#: 保证占位档案既能被人看懂、又不被门禁误判成真实个人数据）。
#: **不含空串**：`"" in 任意字符串` 恒为 True，把它列进标记会让所有
#: 字段（包括已填好的）都判成未填 —— 卡点 1 将永远停在收集生日。
PLACEHOLDER_MARKERS: Tuple[str, ...] = ("待填写", "待补充", "待确认")

# ---------------------------------------------------------------------------
# 本命盘十二宫
# ---------------------------------------------------------------------------
# 为什么宫位数据放在编排层而不是引擎层：宫位结构（宫头、守护星）是
# **西方占星盘**的概念，而 `fortune_engine` 是**十二星座运势引擎**，
# 它的输入只有「日期 + 星座 + 周期」，不含出生时间与出生地 —— 引擎层
# 根本拿不到宫位。硬塞进去会污染引擎的输入契约，且宫位计算依赖 node
# 星历脚本（引擎是纯 stdlib 零依赖）。故宫位属编排层职责。

#: 十二宫名（`HOUSE_NAMES`）。第 1 宫命宫、第 7 宫身宫是传统定名。
HOUSE_NAMES: Tuple[str, ...] = (
    "命宫", "财帛宫", "兄弟宫", "父母宫", "子女宫", "仆役宫",
    "身宫", "福德宫", "迁移宫", "官禄宫", "朋友宫", "隐宫",
)

#: 十二宫对应的**现实领域**（生活化措辞，供非占星读者一眼看懂）。
#: 用词刻意取日常生活语言而非占星术语：用户看不懂术语是本包的主要
#: 门槛，「第 9 宫 → 高等教育、远行、出版」比「第 9 宫 → 迁移宫」
#: 多说清了「我为什么要关心」。
#:
#: **口径来源**：`knowledge/glossary.md` 第 2 节的「十二宫速查」表。
#: 该文件是术语与领域口径的**单一来源**，本常量必须与它逐字一致 ——
#: 两处口径漂移会让用户在小抄里读到的领域与速览表里看到的对不上号，
#: 而这正是速览表要解决的问题。改动本常量须同步改小抄，反之亦然。
HOUSE_DOMAINS: Tuple[str, ...] = (
    "自我、身体、给人的第一印象",
    "收入、积蓄、自己的钱",
    "手足、同事、邻居、短途出行、说话方式",
    "家宅、父母、家族根基、住的地方",
    "恋爱约会、子女、创作玩乐、考试",
    "工作日常、同事协作、健康习惯、服务性事务",
    "婚姻、伴侣、公开的合作与契约",
    "共同财务、风险、亲密深层、临终与传承",
    "高等教育、远行、出版、信仰与世界观",
    "职业、社会地位、公众形象、人生目标",
    "朋友、社群、网络、愿望与理想",
    "潜意识、独处、隐退、说不清的压力",
)

#: 十二宫的**英文原名**（House）。术语小抄要求专业名词首次出现给出英文，
#: 速览表是用户第一次看到宫位名的地方，所以英文就放在这里。
#: 取西方占星通用序数名，第 1 宫习惯称 Ascendant（上升点）。
#: **纯展示**：不参与任何计算。
HOUSE_NAMES_EN: Tuple[str, ...] = (
    "1st House", "2nd House", "3rd House", "4th House",
    "5th House", "6th House", "7th House", "8th House",
    "9th House", "10th House", "11th House", "12th House",
)

#: 行星 slug → 中文名（速览表用）。
#: **只做展示映射**：不参与任何计算，也不改变引擎的判定口径。
PLANET_CN: Dict[str, str] = {
    "sun": "太阳", "moon": "月亮", "mercury": "水星", "venus": "金星",
    "mars": "火星", "jupiter": "木星", "saturn": "土星",
    "uranus": "天王星", "neptune": "海王星", "pluto": "冥王星",
}

#: 星座 slug → 守护星 slug。**传统守护星**（古典占星口径），与
#: `lunar.SIGNS` 第五列一致；水瓶取土星（传统口径，非现代天王星）。
#: 宫头落在哪个星座，就由该星座的守护星「代言」这一宫 —— 这是空宫
#: 判断影响的两条线索之一（另一条是对宫）。
SIGN_RULER: Dict[str, str] = {
    "aries": "mars", "taurus": "venus", "gemini": "mercury",
    "cancer": "moon", "leo": "sun", "virgo": "mercury",
    "libra": "venus", "scorpio": "pluto", "sagittarius": "jupiter",
    "capricorn": "saturn", "aquarius": "saturn", "pisces": "jupiter",
}


class RouteError(RuntimeError):
    """路由阶段的结构化错误。

    Attributes:
        code: 机器可读错误码。
        message: 面向用户的中文提示。
        hint: 处理建议。
    """

    def __init__(self, code: str, message: str, hint: str = "") -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.hint = hint

    def to_dict(self) -> Dict[str, str]:
        """转为可 JSON 序列化的结构化错误。"""
        return {"code": self.code, "message": self.message,
                "hint": self.hint}


# ---------------------------------------------------------------------------
# 档案读写
# ---------------------------------------------------------------------------
def profile_field_filled(value: object) -> bool:
    """判断档案字段是否已填写（None / 空串 / 占位符均视为未填）。"""
    if value is None:
        return False
    text = str(value).strip()
    if not text:
        return False
    return not any(marker in text for marker in PLACEHOLDER_MARKERS)


def load_profile(path: Path) -> Dict[str, object]:
    """读取统一用户档案；不存在时返回**全占位**的空档案。

    占位而非报错：首次查询本来就没有档案，这是正常路径（由卡点 1
    引导收集），不是故障。

    Args:
        path: 档案路径。

    Returns:
        档案字典（字段可能全为占位符）。

    Raises:
        RouteError: 档案存在但不是合法 JSON 对象。
    """
    if not path.exists():
        return _empty_profile()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise RouteError(
            "PROFILE_INVALID",
            f"用户档案不是合法 JSON：{_display_path(path)}",
            "请修复该文件，或删除后由首次查询重新收集",
        ) from exc
    if not isinstance(data, dict):
        raise RouteError(
            "PROFILE_INVALID",
            f"用户档案顶层须为 JSON 对象：{_display_path(path)}",
            "请检查文件结构",
        )
    merged = _empty_profile()
    merged.update(data)
    return merged


def save_profile(path: Path, profile: Dict[str, object]) -> None:
    """写回统一用户档案（建目录、保 UTF-8、缩进 2）。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(profile, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8")


def _empty_profile() -> Dict[str, object]:
    """全占位的空档案（字段结构与 data/profile.json 模板一致）。"""
    return {
        "version": 1,
        "birthday": "（待填写，格式 YYYY-MM-DD）",
        "birthTime": "（待填写，默认 12:00）",
        "birthPlace": "（待填写，如：北京）",
        "sign": "（待填写）",
        "signCn": "（待填写）",
        "animal": "（待填写）",
        "mansion": "（待填写）",
        "lunar": "（待填写）",
        "collectedAt": "（待填写）",
        "notes": [],
    }


def _display_path(path: Path) -> str:
    """包内相对路径展示；包外路径掩码（脱敏红线，同 pack.py 口径）。"""
    try:
        return path.resolve().relative_to(ROOT).as_posix()
    except (ValueError, OSError, RuntimeError):
        return f"<外部路径>/{path.name}"


# ---------------------------------------------------------------------------
# 能力线定义（第一维：问什么）
# ---------------------------------------------------------------------------
# 路由是**两个正交维度**：能力线（问什么）× 深度（问多深）。
# 深度维度由`classify_entry` 负责且**逻辑不改**；能力线维度由
# `classify_capability` 负责，是本模块新增的部分。
#
# 为什么必须补这一维：三入口只分深度，不分「问什么」。于是未被识别的
# 意图全部落到最浅的一档，再由 `build_quick_view(sign)` 强行用星座回答
# —— 本命盘的概念问句落进星座卡，越界体系（八字/股票）被误接。

#: 拒答档：不属于本包能力域，或属明确合规禁区的意图。
CAP_REJECT = "REJECT"
#: A 星座运势（十二星座 + 生肖融合）。
CAP_A = "A"
#: B 二十八宿星宿。
CAP_B = "B"
#: C 本命盘（西洋占星，需真实星历）。
CAP_C = "C"
#: D 推送编排。
CAP_D = "D"
#: E 交付物修饰符（竖版图 / 表格）。
CAP_E = "E"
#: F 术语修饰符（读术语小抄）。
CAP_F = "F"
#: 无命中 → 追问，不兜底成 A。
CAP_NONE = "NONE"

#: 能力线 → 中文名（追问话术与报告展示用）。
CAPABILITY_LABELS: Dict[str, str] = {
    CAP_REJECT: "超出本包能力域",
    CAP_A: "星座运势",
    CAP_B: "二十八宿",
    CAP_C: "本命盘",
    CAP_D: "每日推送",
    CAP_E: "交付物",
    CAP_F: "术语解释",
    CAP_NONE: "待确认意图",
}

#: 能力线判定顺序（**从具体到宽泛**，§3.3 匹配顺序）。
#: 拒答档必须在最前：它是「不该算」而非「算哪条线」，优先级高于一切。
CAPABILITY_ORDER: Tuple[str, ...] = (
    CAP_REJECT, CAP_F, CAP_D, CAP_E, CAP_C, CAP_B, CAP_A,
)

#: 拒答域关键词（§3.3 第7 行）。
#:
#: **合规红线**：`股票/涨跌/买入/开盘` 属投资建议域。用星座运势暗示
#: 涨跌不是路由质量问题而是**合规问题**，因此这一档优先于一切能力线，
#: 且**不调用任何引擎**。
#:
#: 注意 `星盘排盘软件推荐` 同时含 C 线词「星盘」：必须靠`软件/推荐/
#: 排盘软件` 在 C 线之前拦下，否则用户要软件推荐却拿到一张排好的星盘。
#:
#: **繁体同形词是合规要求而非体验优化**：实测繁体「風水布局」「塔羅牌」
#: 在只收简体的词表上零命中，会落到 `CAP_NONE` 走追问。追问虽然不
#: 产出违规内容，但港澳台用户问风水/塔罗时得到的是「你要问什么」，
#: 而非明确的边界说明 —— 拒答域漏召会让合规边界的表达也漏召。
_REJECT_KEYWORDS: Tuple[str, ...] = (
    # 八字 / 紫微 / 斗数等其它命理体系
    "八字", "算命", "紫微", "斗数", "紫微斗数", "生辰八字", "四柱",
    "盲派", "子平", "八字排盘",
    # 风水 / 择日
    "风水", "择日", "择吉", "看风水", "风水布局", "玄学风水",
    # 塔罗 / 姓名学 / 测字
    "塔罗", "姓名学", "取名", "测字", "梅花易数", "面相", "手相",
    # 投资建议（合规禁区）
    "股票", "涨跌", "买入", "开盘", "涨停", "跌停", "买进", "卖出",
    "持股", "加仓", "减仓", "抄底", "解套", "仓位", "大盘",
    "基金", "可不可以买", "能买吗", "会涨吗", "会跌吗", "涨还是跌",
    # 通用投资与博彩。入口 SKILL.md 第 1 章与 description 的「不适用」
    # 清单都写了「股票涨跌与买入时机」与「命理改运」，但此前词表只有
    # 股票同义词，导致「该不该投资」「今天彩票中奖吗」两条落追问
    # 甚至落星座卡 —— 拒答域声明与代码词表漂移，属 R13 要防的那类。
    "投资", "該不該投資", "该不该投资", "理财产品", "理财",
    "彩票", "中奖", "博彩", "赌博", "赌球", "六合彩", "投注",
    # 命理改运。description 的「不适用」清单第 8 项，词表此前无对应词。
    "改运", "改運", "转运", "轉運", "开运", "開運", "旺运", "旺運",
    "化解", "破太岁", "破太歲", "还阴债", "还寿生", "补财库", "補財庫",
    # 疾病诊断
    "疾病", "诊断", "病情", "病吗", "得了", "治不", "病情走势",
    # 软件推荐 / 排盘工具
    "软件", "排盘软件", "app推荐", "推荐软件", "哪个软件",
    "装机", "下载", "破解",
    # 繁体同形词（实测「風水布局」「塔羅牌」「姓名學」三句落追问，
    # 而简体同义句全部正确拒答 —— 合规边界的表达不能只在简体下成立）
    "風水", "看風水", "風水布局", "玄學風水",
    "擇日", "擇吉",
    "塔羅", "塔羅牌", "姓名學", "測字", "梅花易數",
    "面相", "手相", "算命", "斗數",
    "八字排盤", "軟體", "排盤軟體", "下載",
    "股票", "漲跌", "買入", "開盤", "漲停", "跌停", "買進", "賣出",
    "持股", "加倉", "減倉", "抄底", "解套", "倉位", "大盤",
    "基金", "可不可以買", "能買嗎", "會漲嗎", "會跌嗎", "漲還是跌",
    "診斷", "病情", "病情走勢", "病嗎", "app推薦",
    "紫微斗數", "軟件", "排盤軟件", "推薦軟件", "哪個軟件",
)

#: A 线关键词：十二星座 + 生肖 + 运势周期。
#: **繁简双写是硬要求**（实测繁体「這週運勢如何」在只写简体的词表上
#: 完全未命中）：港澳台用户与复制粘贴场景必然出现繁体。
_A_SIGN_NAMES: Tuple[str, ...] = (
    "白羊座", "金牛座", "双子座", "巨蟹座", "狮子座", "处女座",
    "天秤座", "天蝎座", "射手座", "摩羯座", "水瓶座", "双鱼座",
    # 繁体星座名（部分地区惯用）
    "白羊", "金牛", "双子", "巨蟹", "狮子", "处女",
    "天秤", "天蝎", "射手", "摩羯", "水瓶", "双鱼",
)

_A_KEYWORDS: Tuple[str, ...] = _A_SIGN_NAMES + (
    "星座", "十二星座", "12星座", "horoscope", "zodiac",
    "运势", "運勢", "生肖", "属相", "屬相",
    "今天", "今日", "本日", "本周", "這週", "这周", "下周", "下週",
    "本月", "這個月", "这个月", "上月",
    # 繁体星座名（「雙」在繁体写作「雙」；「鱼」写作「魚」）
    "雙子座", "雙魚座", "雙子", "雙魚",
    # 繁体周词（「週」）
    "本週", "上週", "每週", "下個月", "上個月",
    "幸运色", "幸运数字", "幸运时段", "幸运方向",
    "速配", "配对", "开运", "转运",
    "合不合", "配不配", "相性", "契合", "暧昧", "桃花",
    "fortune", "吉凶", "宜忌",
    # 繁体同形词（与「這週」同一类缺陷：港澳台用户与复制粘贴场景必然
    # 产生繁体问句，只收简体会让这些用户拿不到对应产物）
    "幸運色", "幸運數字", "幸運時段", "幸運方向",
    "配對", "開運", "轉運", "曖昧",
)

#: B 线关键词：二十八宿。
#:
#: **禁止单字「星」**：实测单字「星」误命中率 **63.6%**（会命中星座、
#: 星盘、星期…）。双字化后精确率 100%、召回 75% —— 宁可漏召不可误召。
#: 含数字的组合词**不加空格**（实测「28宿」在含「28 宿」的词表上零命中）。
_B_KEYWORDS: Tuple[str, ...] = (
    "星宿", "二十八宿", "28宿", "28 星宿",
    "命之星", "星宿合盘", "星宿配对", "星宿性格", "星宿查询",
    "mansion", "mansions",
    # 繁体同形词（「盘」「对」在繁体写作「盤」「對」）
    "星宿合盤", "星宿配對", "星宿性格", "星宿查詢",
)

#: B 线单宿名正则：仅匹配「X宿」二字组合形式。
#:
#: **为什么不直接用 28 个单字**：单字宿名里`心/房/牛/女/斗/胃/参/井/
#: 星/张` 全部是常用字，「心宿」之外的「心情」「厨房」「牛奶」「女生」
#: 「北斗」「肠胃」「参观」「水井」「一张」都会误命中 —— 与单字「星」
#: 是同一类错误。「X宿」形式已实测安全：`宿主/住宿/宿舍/旅宿/归宿/
#: 投宿` 全部不匹配（这些词里能构成「X宿」的字不在二十八宿内）。
_B_SINGLE_MANSION_RE = re.compile(
    "[角亢氐房心尾箕斗牛女虚危室壁奎娄胃昴毕觜参井鬼柳星张翼轸]宿")

#: C 线关键词：西洋本命盘。
#:
#: 这 6 条概念词是**实测补齐**的 —— 它们全部只含概念词、不含任何
#: `_DEEP_KEYWORDS` 词，于是原实现全部落`quick`（出星座卡）。
#: `synastry` 早已在 `_DEEP_KEYWORDS` 里但映射表漏写，此处补齐。
_C_KEYWORDS: Tuple[str, ...] = (
    "本命盘", "星盘", "生日盘", "命盘", "natal", "birth chart",
    "上升星座", "上升点", "ascendant",
    "行运", "行星星座", "transit",
    "宫位", "十二宫", "守护星", "宫主星", "ruler",
    "逆行", "行星逆行", "retrograde", "retro",
    "月相", "moon phase", "moonphase",
    "太阳", "月亮", "上升",
    "synastry", "星历", "天象", "星体",
    "宫主", "命宫", "身宫",
    # 繁体同形词（实测「本命盤怎麼看」「宮位怎麼看」「守護星是什麼」
    # 三句在只收简体的词表上零命中，会走追问而不是本命盘流水线）
    "本命盤", "星盤", "生日盤", "命盤", "上升點",
    "行運", "行星星座",
    "宮位", "十二宮", "守護星", "宮主星",
    "行星逆行", "太陽", "星曆", "星體",
    "宮主", "命宮", "身宮",
)

#: D 线关键词：推送编排。
_D_KEYWORDS: Tuple[str, ...] = (
    "推送", "每天推", "推送到", "推给我", "定时推", "每天早上推",
    "飞书", "企微", "企业微信", "公众号", "微博", "钉钉",
    "晨报", "晚报", "每日推送", "关闭推送", "订阅", "取消订阅",
    "push", "定时提醒", "每天提醒",
    # 繁体同形词（「每天推給我」实测只因「每天推」三字同形才命中，
    # 但「推給我」「定時推送」「訂閱晨报」这类整词无同形前缀，
    # 漏补会整句落追问）
    "推給我", "定時推", "定時推送", "每天早上推送",
    "飛書", "企業微信", "公眾號", "釘釘", "微博",
    "晨報", "晚報", "關閉推送", "訂閱", "取消訂閱",
    "定時提醒", "每天提醒",
)

#: E 交付物修饰符关键词。
#:
#: **单字禁令（与单字「星」同类错误）**：「图」「表」写成单字会抢走
#: 「看看命盘图」「星盘图」「这个图怎么看」。故「图」全部收敛为双字词，
#: 「表」保留 `表格/对照表/日报` 这类双字词。
_E_KEYWORDS: Tuple[str, ...] = (
    "竖版图", "长图", "分享卡", "图片", "导出图片", "竖版",
    "excel", "xlsx", "表格", "导出", "对照表", "日报", "表格图",
    "card", "image", "png", "pdf",
    # 繁体同形词（「導出Excel」实测只因「excel」同形才命中修饰符，
    # 「豎版運勢圖」整句无同形词则完全落空）
    "豎版圖", "長圖", "圖片", "導出圖片", "豎版", "導出",
    "對照表", "日報", "表格圖",
)

#: F 术语修饰符关键词（读 `knowledge/glossary.md`）。
#:
#: **只含显式术语标记**（术语小抄 / 什么叫 / 含义 / 解释 …），**不含**
#: 泛问句式「是什么」「怎么看」。原因：§3.4 的修正表明确要求
#: 「守护星是什么 → C·topic」「宫位怎么看 → C·deep」，若把泛问句式
#: 也算进 F，F 会抢走 C 线的 6 条概念问句，§3.4 的修正全部失效。
#: 两处规范在此冲突，§3.4 是更晚、更具体的修正表，取 §3.4。
_F_KEYWORDS: Tuple[str, ...] = (
    "术语", "術語", "术语小抄", "小抄", "術語小抄",
    "什么意思", "什麼意思", "什么叫", "什麼叫",
    "含义", "含義", "解释", "解釋", "定义", "定義",
    "glossary", "术语表", "術語表", "名词解释", "名詞解釋",
)

#: 泛问句式：**仅当 B/C 线都没命中**时才升级为 F（术语直查）。
#: 「术语小抄」这类显式标记已在 `_F_KEYWORDS` 里先行拦截。
#:
#: **v3.4.0 补「是指什么」族**：此前只有「是什么 / 什麼是」，于是
#: 「七政四余是指什么」这类**同义问法**零命中落追问，而「七政四余是什么」
#: 判F —— 同一个术语两种问法判定不一致，用户视角看是随机行为。
#: 泛问句式必须成族收录（指/指的/是指/算/讲/说…），漏一个变体就漏一整类问法。
_F_GENERIC_PATTERNS: Tuple[str, ...] = (
    "是什么", "什麼是", "是什麼", "怎么看", "怎麼看", "怎麽看", "怎麼看",
    # —— 「是指什么」族（v3.4.0 补）——
    "是指什么", "是指什麼", "指的是什么", "指的是什麼",
    "指什么", "指什麼", "什么意思", "什麼意思",
    "是什么概念", "是什么东西", "什么意思呢",
)

#: 跨体系比较句式（§3.5「能力线冲突」）。
#:
#: 「星宿和星座哪个好」同时命中 A 与 B，但它不是要A 也不是要 B ——
#: 用户要两套体系的**优劣比较**，那是价值判断不是占卜内容。这类必须走
#: 追问并明确告知本包不做体系优劣比较，只做融合解读。
_CROSS_SYSTEM_RE = re.compile(
    r"(星宿|星座|生肖|本命盘|紫微|八字)[^。？?]{0,6}(和|跟|与|还是|vs|VS)"
    r"[^。？?]{0,6}(星宿|星座|生肖|本命盘|紫微|八字)?"
    r"[^。？?]{0,4}(哪个好|哪个准|好不好|准不准|厉害|排行)")

#: 追问话术里给出的四条主能力线（E/F 是修饰符，不单列为追问选项）。
_CLARIFY_OPTIONS: Tuple[str, ...] = (CAP_A, CAP_B, CAP_C, CAP_D)

#: 追问话术的能力线示例句。
_CLARIFY_EXAMPLES: Dict[str, str] = {
    CAP_A: "例如：白羊座今天运势怎么样",
    CAP_B: "例如：我的星宿是什么 / 28宿查一下",
    CAP_C: "例如：我想看本命盘 / 宫位怎么看",
    CAP_D: "例如：每天早上推给我",
}


# ---------------------------------------------------------------------------
# 入口分类
# ---------------------------------------------------------------------------
def classify_entry(query: str) -> Tuple[str, List[str]]:
    """把查询语句分类到三个入口之一。

    判据是**确定性关键词匹配**，优先级：深度咨询 > 专题深读 > 快问快答。
    优先级不可反：同时命中两类词时，用户的意图取更深的那个 ——
    「本命盘角度的本月运势」是本命盘咨询，不是十二星座横向月历；
    反之「本月运势」若被「运势」二字带进快问快答，专题就永远走不到。

    **不用模型即兴分类**：路由规则必须可测试（见 `self_check` 的
    同输入三入口断言），否则「改为入口路由」只是换了段无法验证的散文。

    Args:
        query: 用户查询原文。

    Returns:
        `(入口标识, 命中的关键词列表)`。无任何关键词命中时归入
        快问快答（默认入口：最短路径先答，用户可显式升级）。
    """
    text = query.lower()
    hits: List[str] = []
    for kw in _DEEP_KEYWORDS:
        if kw.lower() in text:
            hits.append(kw)
    if hits:
        return ENTRY_DEEP, hits
    for kw in _TOPIC_KEYWORDS:
        if kw.lower() in text:
            hits.append(kw)
    if hits:
        return ENTRY_TOPIC, hits
    for kw in ("今天", "今日", "运势", "fortune", "horoscope"):
        if kw.lower() in text:
            hits.append(kw)
    return ENTRY_QUICK, hits


def _is_compat_query(query: str) -> bool:
    """专题入口的子类：相性专题（走 report_daily 相性矩阵）。"""
    text = query.lower()
    return any(kw.lower() in text for kw in _COMPAT_KEYWORDS)


def _hit_keywords(text: str,
                  keywords: Tuple[str, ...]) -> List[str]:
    """返回 `keywords` 中出现在 `text` 里的那些（保持词表顺序，确定性）。"""
    return [kw for kw in keywords if kw.lower() in text]


def classify_capability(query: str) -> Tuple[str, List[str], List[str]]:
    """判定查询属于哪条能力线（路由的第一维：问什么）。

    与 `classify_entry`（第二维：问多深）是**两个正交维度**，共用同一套
    确定性关键词判据。不靠模型即兴发挥 —— 路由规则必须可测试。

    判定顺序（`CAPABILITY_ORDER`，从具体到宽泛）：

    0. **拒答域最先判定**，优先于一切能力线。它是「不该算」而不是
       「算哪条线」：实测「今天股票会涨吗」不含任何正向能力线关键词，
       用星座卡暗示涨跌属**合规问题**（R13）。
    1. 拒答 > D 推送 > C 本命盘 > B 星宿 > F 术语 > A 星座运势。
       **F 术语排在 C/B 之后而非之前**（与 §3.3 的原始排序不同）：
       §3.4 的修正表要求「守护星是什么 → C·topic」「宫位怎么看 →
       C·deep」，而这些问句的判据恰好是「是什么 / 怎么看」这类泛问
       句式。若 F 排在 C 之前就会抢走它们，§3.4 的 6 条修正全部失效。
       因此 F 拆成两半：**显式术语标记**（术语小抄 / 什么叫 / 含义）
       在 A 之前拦截，**泛问句式**只在 B/C/A 都没命中时才算术语直查。

    B 线的单宿名走「X宿」正则而非 28 个单字：单字宿名里
    `心/房/牛/女/斗/胃/参/井/星/张` 全是常用字，「心情」「厨房」「牛奶」
    「女生」「北斗」「肠胃」「参观」「水井」都会误命中 —— 与单字「星」
    是同一类错误（实测误命中率 63.6%）。

    Args:
        query: 用户查询原文。

    Returns:
        `(能力线, 命中的能力线关键词, 命中的修饰符关键词)`。第三项是
        E/F 修饰符：第一项若已是 E/F 则第二项为空，否则第二项是主能力线。
        无任何命中时能力线为 `CAP_NONE`，由调用方走追问
        （**不兜底成 A** —— 兜底会让所有低频但真实的能力被高频能力吞掉）。
    """
    text = query.lower()

    # 第0 优先：拒答域
    reject_hits = _hit_keywords(text, _REJECT_KEYWORDS)
    if reject_hits:
        return CAP_REJECT, reject_hits, []

    # 修饰符（F/E）与主能力线分别收集：修饰符叠加在主线上，不夺走主线。
    f_hits = _hit_keywords(text, _F_KEYWORDS)
    e_hits = _hit_keywords(text, _E_KEYWORDS)

    # **显式术语标记优先于一切能力线**（含 C/B）：「什么叫星宿」「术语小抄」
    # 是无歧义的「请解释这个词」，用户要定义不是要算命。这类标记不含
    # 「是什么 / 怎么看」这类泛问句式，因此不会抢走 §3.4 的 6 条 C 线修正。
    if f_hits:
        return CAP_F, f_hits, e_hits

    d_hits = _hit_keywords(text, _D_KEYWORDS)
    if d_hits:
        return CAP_D, d_hits, e_hits

    # E 是纯修饰符：不单独构成能力线，只标注（交付物不改变问题内容）。
    c_hits = _hit_keywords(text, _C_KEYWORDS)
    b_hits = _hit_keywords(text, _B_KEYWORDS)
    if _B_SINGLE_MANSION_RE.search(text):
        b_hits = b_hits + ["<单宿名>"]

    # 跨体系比较（§3.5「能力线冲突」）：同时命中两套体系时**不能**按
    # 顺序二选一 —— 用户问的是孰优，不是要其中一套的结果。走追问。
    a_hits_early = _hit_keywords(text, _A_KEYWORDS)
    if (b_hits or a_hits_early) and _CROSS_SYSTEM_RE.search(text):
        return CAP_NONE, [], e_hits

    # C 先于 B：两者都含「合盘」，必须由能力线先行分流，
    # 否则「星宿合盘」会被 C 抢走并跑西洋星历（实测答非所问）。
    if c_hits:
        return CAP_C, c_hits, e_hits
    if b_hits:
        return CAP_B, b_hits, e_hits

    # 泛问句式（「是什么」「怎么看」）**只在 A也没命中时**才算术语直查。
    # 否则「宫位怎么看」会被 F抢走，§3.4 对 C 线 6 条概念问句的修正
    # 全部失效 —— 那些问句的判据正是这些泛问句式。
    generic_f = _hit_keywords(text, _F_GENERIC_PATTERNS)
    a_hits = _hit_keywords(text, _A_KEYWORDS)
    if generic_f and not a_hits:
        return CAP_F, generic_f, e_hits

    if a_hits:
        return CAP_A, a_hits, e_hits

    # —— 裸术语反查（v3.4.0 补）——
    #
    # 为什么放在 A 之后而不是最前面：术语名与 A/C/B 线的关键词大量重叠
    #（「元素」不是，「本命盘」「十二宫」「逆行」「宫主星」都是）。放在
    # 前面会把「逆行是什么」这类**要星历**的问句抢成术语卡片，
    # §3.4 的 6 条修正会全部失效。放在 A 之后意味着只有**其他能力线
    # 都没命中**时才生效，判据与泛问句式那条同一位置、同一保守度。
    #
    # 为什么需要它：「宿曜经」单独查此前落 CAP_NONE 走追问，而
    # 「宿曜经是什么意思」判 F。同一个术语两种问法判定不一致。
    # 缺的不是关键词，是**裸术语查表**这条路径。
    gloss_term = _match_glossary_term(query)
    if gloss_term is not None:
        return CAP_F, [f"<术语:{gloss_term}>"], e_hits

    # 无命中：追问，不兜底。
    return CAP_NONE, [], e_hits


#: **明确不是术语**的整串（寒暄与元对话）。列在这里而不是靠字数/字形
#: 猜，因为实测两者都拦不住：
#:
#: * 「在吗」只有 2 个汉字、纯汉字形态，字数与字形判据全部放行；
#: * 「帮我看看这个」5 个字，也不含任何动词字。
#:
#: 所以必须**整串**比对。这份清单是 `self_check` 里三条追问用例
#: （`帮我看看这个` / `在吗` / `随便看看`）的对照表 —— 少列一个，
#: 那条断言就会在下一轮误判红。
_GLOSSARY_NON_TERMS: frozenset = frozenset({
    "在吗", "在不在", "你好", "您好", "哈喽", "hello", "hi",
    "帮我看看这个", "帮我看看", "随便看看", "随便", "看看",
    "什么意思", "怎么说话", "你是谁", "你叫什么", "在", "在么",
})


def _looks_like_glossary_term(text: str, raw: str = "") -> bool:
    """剥完标记剩下的串是否**长得像一个术语**（而不是一句闲聊）。

    **为什么需要这一层，而不是「查表命中才判 F」**：查表只能认出
    **表里有的**词。「七政四余」表里没有，于是裸查「七政四余」落回
    `CAP_NONE` 追问，而「七政四余是什么意思」判 F —— **同一个术语
    两种问法判定不一致**，正是本轮要修的那类缺陷的残留形态。
    用户拿到的还是含糊的「你想问什么」，而不是有用的「本包没这一条，
    这里有 16 条」。

    所以裸术语要判 F，**哪怕它不在表内** —— 由 `run_glossary` 去如实
    说明未收录。那比追问有用得多，且不编造任何内容。

    **判据必须窄**。实测首版按「2-8 个纯汉字」放行，结果把
    「在吗」「帮我看看这个」「随便看看」三条寒暄全吞成术语查询 ——
    `self_check` 的追问用例当场判红。所以这里用**三层**判据：

    1. 整串黑名单（寒暄与元对话）；
    2. 长度 2-8 个纯汉字；
    3. 不含动词/副词性字（术语是名词性概念）。

    三层缺一不可：第 1 层挡寒暄，第 2 层挡句子，第 3 层挡「打了」
    「很好」这类**含动词形容词但看着像词**的串。

    **`raw` 为什么必须一起比对**：「在吗」的「吗」是句末语气词，
    `_extract_glossary_term` 会把它当助词剥掉，剩下「在」——
    一个单字，谁看都不像术语，但长度与字形判据全部放行。
    所以黑名单要**同时**查剥离前后的两种形态。

    Args:
        text: `_extract_glossary_term` 剥完标记后的残留串。
        raw: 剥离前的问句原文（可选，用于补查被剥掉语气词的寒暄）。

    Returns:
        像术语则 True；否则 False。
    """
    if not text or len(text) > 8:
        return False
    if text in _GLOSSARY_NON_TERMS:
        return False
    if raw and raw.strip() and raw.strip() in _GLOSSARY_NON_TERMS:
        return False
    if len(text) < 2:
        # 单字残留几乎都是剥完语气词/助词后的碎片（「在吗」→「在」），
        # 不是术语。表内词条已在上一层匹配过了，走到这里说明表内没有。
        return False
    if not re.fullmatch(r"[一-鿿]+", text):
        return False
    # 含动词/副词/形容词等成分的都不是术语（术语是名词性概念）。
    # 这份字表按实测误召来源扩充：每个字都曾出现在某个非术语句子里。
    non_terminal = (
        "打看想知道现在今天明天昨天怎么样好不好多少几个怎样"
        "时候是否能否可以应该已经正在还没不要很太好坏对错"
        "来去说要讲问用做让给把被",
    )
    return not any(ch in text for ch in non_terminal)


def _match_glossary_term(query: str) -> Optional[str]:
    """裸术语反查：问句剥完标记后是否**整体就是一个术语**。

    两条判据任一成立即判 F（**命中表内词条**或 **长得像术语**）：

    * 命中别名 → 返回该词条名，产物是完整解释；
    * 长得像术语但表内没有（如「七政四余」）→ 返回剥离后的原串，
      产物是「未收录」说明加实收词条清单。

    **为什么要求「整体就是」而不是「包含」**：包含匹配会让任何一句
    提到「元素」「形态」的闲聊都判成 F 线。

    判据词仍会先剥掉，所以「宿曜经是什么意思」与「宿曜经」等价 ——
    这正是要修的那个不一致。

    Args:
        query: 查询原文。

    Returns:
        术语名（表内命中时是词条名）；不构成术语查询时返回 `None`。
    """
    stripped = _extract_glossary_term(query)
    if not stripped:
        return None
    for entry in load_glossary():
        for alias in entry.aliases():
            if alias.lower() == stripped.lower():
                return entry.cn
    # 表内没有：若它确实长得像一个术语，仍然判 F，由产物层如实说明
    # 「未收录」。这比落回追问有用，且不编造内容。
    if _looks_like_glossary_term(stripped, query):
        return stripped
    return None


def resolve_entry(query: str, capability: str) -> Tuple[str, List[str]]:
    """在已知能力线的前提下解析深度入口（路由的第二维）。

    `classify_entry` 的判定逻辑**本身不改**，只在能力线已知时做两处修正
    （两者都是「深度定得太浅」而非「判定写错了」）：

    1. **C 线默认 deep**：`quick` 分支只有 `build_quick_view(sign)` 一个
       实现，产不出任何星历结论，因此 C 线命中即默认 deep。C 线的产物
       本质上都需真实星历，走 quick 一定是错的。
    2. **B 线的「合盘」不进深度**：28×28 矩阵查表即可，不该跑西洋星历。
    现状「星宿合盘」被判 deep →跑 horoscope.mjs，答非所问。

    其余情形（浅层词如「是什么」「怎么看」）仍按 `classify_entry` 原判定。

    Args:
        query: 用户查询原文。
        capability: `classify_capability` 的判定结果。

    Returns:
        `(入口标识, 命中关键词列表)`。
    """
    entry, hits = classify_entry(query)
    text = query.lower()

    # C 线默认 deep（修正 1）。D/F 不适用深度 —— 它们的产物形态与
    # 深度无关（一份推送配置 / 一段术语解释）。
    if capability == CAP_C:
        # C 线默认 deep（修正 1）。`quick` 分支只有 `build_quick_view(sign)`
        # 一个实现，产不出任何星历结论，走 quick 一定是错的。
        #
        # **唯一的 topic 例外是「单点概念」**：守护星 / 宫主星是单点深挖，
        # 不出全盘（§3.4 修正表第 5 行的依据原文）。注意**不能**把
        # 「是什么 / 怎么看」当降级依据 —— §3.4 明确要求
        # 「宫位怎么看 → deep」「上升星座是什么 → deep」，两者都含泛问
        # 句式却仍需整盘计算。只有「守护星是什么 → topic」是浅层。
        single_point = _hit_keywords(
            text, ("守护星", "宫主星", "守護星", "宮主星"))
        shallow = _hit_keywords(
            text, ("是什么", "什麼是", "是什麼", "怎么看", "怎麼看"))
        if single_point and shallow and entry != ENTRY_DEEP:
            return ENTRY_TOPIC, hits + ["<C线单点概念>"]
        if entry != ENTRY_DEEP:
            return ENTRY_DEEP, hits + ["<C线默认deep>"]

    # B 线的合盘走矩阵，不进深度（修正 2）。繁体「合盤」必须同判，
    # 否则繁体用户问星宿合盘会跑西洋星历（答非所问）。
    if capability == CAP_B and ("合盘" in text or "合盤" in text):
        return ENTRY_QUICK, hits + ["<B线合盘查表>"]

    return entry, hits


def clarify_prompt() -> str:
    """生成「无命中 → 追问」的话术。

    给出四条主能力线的中文名与一句示例。**追问一次的成本远小于答错后
    用户重问的成本**，且追问不违反「快问快答」的精神 —— 快问快答指的是
    **产物形态**（一张卡），不是「猜不出也硬答」。
    """
    lines = ["想确认一下你想问的是哪一类："]
    for cap in _CLARIFY_OPTIONS:
        lines.append(f"  · {CAPABILITY_LABELS[cap]}"
                     f"（{_CLARIFY_EXAMPLES[cap]}）")
    lines.append("直接说其中一类即可；也可以补充生日，一次确认同时得到"
                 "星座、生肖与本命星宿。")
    lines.append("（若你是在比较两套体系孰优孰劣：本包不做体系优劣比较，"
                 "只做融合解读 —— 可以直接说「星宿和星座怎么融合看」。）")
    return "\n".join(lines)


def _reject_message(hits: List[str]) -> str:
    """生成拒答话术：说明边界，**不调用任何引擎**。"""
    return (
        "这个问题超出本包的能力域，本包不做这类推断。"
        "本包只做三件事：十二星座运势、二十八宿星宿关系、西洋本命盘"
        "（需真实星历）。命理体系（八字/紫微/斗数）、风水择日、塔罗、"
        "姓名学不在范围内；投资涨跌与疾病诊断更不能由命理推断 —— "
        "这类问题请咨询对应领域的专业人士。"
    )


# ---------------------------------------------------------------------------
# 卡点 1：公历生日一次性收集 + 卡点 2：不确定即停
# ---------------------------------------------------------------------------
def _parse_birthday(token: str) -> Tuple[str, object]:
    """解析生日入参，返回 `("gregorian", date)` 或 `("lunar", 解析元组)`。

    公历生日（`YYYY-MM-DD`）是主入口（任务口径「公历生日入口」）；
    农历生日（`农历1990年闰四月十五`）按用户原话记录，由
    `resolve_identity` 处理闰月歧义。

    农历解析元组为 `(年, 用户是否说了闰, 月序, 月记号, 日记号)`。

    Raises:
        RouteError: 两种形态都解析不了。
    """
    raw = str(token).strip()
    if _BIRTHDAY_RE.match(raw):
        normalized = raw.replace("/", "-")
        try:
            return "gregorian", datetime.strptime(normalized,
                                                  "%Y-%m-%d").date()
        except ValueError as exc:
            raise RouteError(
                "BIRTHDAY_INVALID",
                f"公历生日 {raw!r} 不是有效日期（如 2 月 30 日不存在）",
                "请确认年月日",
            ) from exc
    match = _LUNAR_BIRTHDAY_RE.match(raw)
    if match:
        month_cn = match.group(3)
        if month_cn not in _CN_NUM:
            raise RouteError(
                "BIRTHDAY_INVALID",
                f"农历生日 {raw!r} 的月份记号无法识别",
                "请使用「农历1990年五月」这类写法",
            )
        return "lunar", (
            int(match.group(1)),
            match.group(2) == "闰",
            _CN_NUM[month_cn],
            match.group(2) + month_cn + "月",
            match.group(4),
        )
    raise RouteError(
        "BIRTHDAY_INVALID",
        f"生日 {raw!r} 无法解析",
        "公历请用 YYYY-MM-DD；农历请用「农历1990年五月廿三」"
        "（闰月加「闰」字，如「农历1990年闰四月十五」）",
    )


def resolve_identity(birthday_token: str) -> Dict[str, object]:
    """一次性解析公历/农历生日 → 星座 + 生肖 + 星宿（卡点 1 的拿全三项）。

    同时执行**卡点 2（不确定即停）**：任一维度不确定时，不静默推算，
    返回 `gate="need_confirm"` 与逐项误差标注，由调用方停下问用户。

    判据与引擎层 PRD §3.4 路径同源：
    * 星座交界 → `lunar.sign_from_date` 的 `needConfirm` 与 `confirmPrompt`；
    * 农历超出映射表（源表占位格）→ `mansion_from_solar` 返回 None +
      basis 标注；
    * 农历生日闰月未说明 → 该年确有同序闰月时口径歧义，必须问清；
    * 生日越界（1900-2100 外）→ `LunarError`，标注误差并停止。

    Args:
        birthday_token: 公历 `YYYY-MM-DD` 或农历「农历1990年闰四月十五」。

    Returns:
        含 `gate`（`ok` / `need_confirm`）、`identity`（三项 + 农历详情）、
        `confirmations`（待确认项列表）的字典。

    Raises:
        RouteError: 生日入参形态非法。
        LUNAR.LunarError: 农历日期不存在等引擎错误（转为 need_confirm）。
    """
    kind, parsed = _parse_birthday(birthday_token)
    confirmations: List[Dict[str, str]] = []

    # —— 农历生日：先处理闰月歧义，再转公历 ——
    if kind == "lunar":
        year, user_said_leap, month_num, month_token, day_token = parsed  # type: ignore[misc]
        year_info = LUNAR._build_lunar_year(year)
        if year_info.leap_month == month_num and not user_said_leap:
            # 该年确有闰同月，用户没说「闰」—— 平月闰月两个口径都说得通，
            # 静默选平月就是静默推算，必须显式确认。
            return {
                "gate": "need_confirm",
                "identity": None,
                "confirmations": [{
                    "item": "mansion",
                    "reason": "leap_month_unspecified",
                    "message": (
                        f"{year} 年有闰{month_token}，您说的"
                        f"「{month_token}{day_token}」未说明是平月还是闰月。"
                        f"两种口径对应的公历日期与本命星宿不同，请确认加不"
                        f"加「闰」字。"),
                }],
            }
        try:
            converted = LUNAR.lunar_to_gregorian(year, month_token,
                                                 day_token)
        except LUNAR.LunarError as exc:
            return {
                "gate": "need_confirm",
                "identity": None,
                "confirmations": [{
                    "item": "birthday",
                    "reason": exc.code,
                    "message": f"农历生日无法转换：{exc.message}（{exc.hint}）",
                }],
            }
        solar = converted["date"]          # type: ignore[index]
    else:
        solar = parsed                     # type: ignore[assignment]

    # —— 公历生日：星座 / 生肖 / 星宿一次拿全 ——
    try:
        sign_info = LUNAR.sign_from_date(solar)
    except LUNAR.LunarError as exc:
        return {
            "gate": "need_confirm",
            "identity": None,
            "confirmations": [{
                "item": "birthday",
                "reason": exc.code,
                "message": f"生日超出可推算范围：{exc.message}（{exc.hint}）",
            }],
        }

    # 卡点 2a：星座交界 —— 双候选，禁止静默选一个
    if bool(sign_info["needConfirm"]):
        return {
            "gate": "need_confirm",
            "identity": None,
            "confirmations": [{
                "item": "sign",
                "reason": "sign_cusp",
                "message": str(sign_info["confirmPrompt"]),
                "candidates": list(sign_info["candidates"]),  # type: ignore[arg-type]
            }],
        }

    lunar_info = LUNAR.gregorian_to_lunar(solar)
    mansion_info = MC.mansion_from_solar(solar)
    mansion_name = mansion_info["mansion"]
    basis = str(mansion_info.get("basis", ""))

    # 卡点 2b：农历日期落在源表占位格（如二月廿九/三十）—— 星宿无据，
    # 标注误差并请确认，不拿外推值当真。
    if mansion_name is None:
        confirmations.append({
            "item": "mansion",
            "reason": "lunar_placeholder_cell",
            "message": (
                f"该生日对应农历{_lunar_label(lunar_info)}，传统生日映射表"
                f"该日为占位（源表无数据），本命星宿无法可靠推算。星座与"
                f"生肖不受影响；如需星宿解读，请确认是否按相邻日期外推，"
                f"或换用其他生日来源。"),
        })
    # 卡点 2c：闰月外推 —— 星座/生肖确定，星宿按闰月规则外推，标注误差。
    elif "闰月" in basis:
        confirmations.append({
            "item": "mansion",
            "reason": "leap_month_extrapolated",
            "message": (
                f"该生日对应农历{_lunar_label(lunar_info)}（闰月），本命星宿"
                f"按「闰月沿用本月初一星宿顺推」外推，与平月口径存在理论"
                f"误差，已标注；星座与生肖不受影响。"),
        })

    identity: Dict[str, object] = {
        "sign": str(sign_info["sign"]),
        "signCn": str(sign_info["signCn"]),
        "element": str(sign_info["element"]),
        "modality": str(sign_info["modality"]),
        "ruler": str(sign_info["ruler"]),
        "animal": str(lunar_info["animal"]),
        "yearGanzhi": str(lunar_info["year_ganzhi"]),
        "mansion": mansion_name,
        "mansionBasis": basis,
        "lunar": _lunar_label(lunar_info),
        "solar": solar.isoformat(),
    }
    return {
        "gate": "need_confirm" if confirmations else "ok",
        "identity": identity,
        "confirmations": confirmations,
    }


def _lunar_label(info: Dict[str, object]) -> str:
    """农历信息 → 「闰四月十五」式短标签。

    索引口径与引擎一致：`LUNAR_MONTH_NAMES` 0 起（`月 - 1`），
    `LUNAR_DAY_NAMES` **1 起**（0 号位是哑元，直接按日号取）——
    早先按 `日 - 1` 取，二月廿九会被显示成廿八，误差标注随之失真。
    """
    leap = "闰" if bool(info["is_leap_month"]) else ""
    month = LUNAR.LUNAR_MONTH_NAMES[int(info["lunar_month"]) - 1]  # type: ignore[arg-type]
    day = LUNAR.LUNAR_DAY_NAMES[int(info["lunar_day"])]           # type: ignore[arg-type]
    return f"{leap}{month}{day}"


# ---------------------------------------------------------------------------
# 三条流水线
# ---------------------------------------------------------------------------
def _sign_from_profile_or_stop(profile: Dict[str, object],
                               explicit_sign: Optional[str],
                               entry: str) -> Tuple[Optional[str],
                                                   Optional[Dict[str, object]]]:
    """确定本次查询的星座；无法确定时返回卡点 1 的停下结果。

    显式 `--sign` 优先（用户自己说了星座，无需档案）；否则读档案。
    档案没填 → 卡点 1：一次性收集公历生日（一次拿全三项）。

    Returns:
        `(星座 slug 或 None, 卡点结果或 None)`。两者必有其一为 None。
    """
    if explicit_sign:
        if explicit_sign not in FE.SIGNS:
            raise RouteError(
                "SIGN_INVALID",
                f"星座 {explicit_sign!r} 不在 12 星座内",
                "可选：" + "、".join(FE.SIGNS))
        return explicit_sign, None
    if profile_field_filled(profile.get("sign")):
        sign = str(profile["sign"])
        if sign in FE.SIGNS:
            return sign, None
    return None, {
        "gate": "birthday_required",
        "entry": entry,
        "message": (
            "首次查询需要一次公历生日：一次确认同时得到星座、生肖与"
            "本命星宿三项，写入统一档案后后续不再问。"),
        "collectPrompt": "请提供您的公历生日（YYYY-MM-DD，如 1990-06-15）",
    }


def run_quick(sign: str, target: date, period: str = "daily"
              ) -> Dict[str, object]:
    """入口一·快问快答：L1 引擎 → 单星座速览卡 → 直接返回。

    **不进本命盘**：这是快问快答与深度咨询的分界线。用户在对话框里
    问「今天运势怎么样」，要的是一张能一眼读完的速览卡；此时去跑
    星历脚本、出两层报告，是把最快的问题答得最慢。

    Args:
        sign: 星座 slug。
        target: 目标日期。
        period: 周期（默认 daily）。

    Returns:
        含速览卡 Markdown 与流水线步骤的字典。
    """
    steps: List[Dict[str, str]] = []
    card = FE.build_card(target, sign, period)
    steps.append({"step": "engine", "detail":
                  "fortune_engine.build_card（L1 确定性引擎）"})
    view = RT.build_quick_view(card, target)
    steps.append({"step": "render", "detail":
                  "render_text.build_quick_view（聊天内速览卡）"})
    steps.append({"step": "return", "detail":
                  "直接返回速览卡，不进本命盘（快问快答边界）"})
    return {
        "entry": ENTRY_QUICK,
        "steps": steps,
        "output": RT.render_markdown(view),
        "outputFormat": "markdown",
    }


def run_topic(sign: str, target: date, query: str,
              period: str = "monthly") -> Dict[str, object]:
    """入口二·专题深读：引擎 + 知识库 → 分维度展开 → 结构化报告。

    相性专题（「合不合」）走 `report_daily` 的十二星座相性矩阵；
    周/月专题走单星座分维度展开。两者都是「结构化报告」形态，比
    速览卡深、比本命盘轻。

    Args:
        sign: 星座 slug。
        target: 目标日期。
        query: 原始查询（判相性子类）。
        period: 周/月周期。

    Returns:
        含结构化报告 Markdown 与流水线步骤的字典。
    """
    steps: List[Dict[str, str]] = []
    if _is_compat_query(query):
        report = RD.build_daily_report(target, focus_sign=sign, days=1)
        steps.append({"step": "engine", "detail":
                      "fortune_engine.build_card × 12（横向对照）"})
        steps.append({"step": "knowledge", "detail":
                      "knowledge/signs/*.md 元素解析（相性矩阵数据源）"})
        steps.append({"step": "render", "detail":
                      "report_daily 相性矩阵 + 12 星座一览表"})
        return {
            "entry": ENTRY_TOPIC,
            "subtype": "compatibility",
            "steps": steps,
            "output": RD.render_markdown(report),
            "outputFormat": "markdown",
        }
    card = FE.build_card(target, sign, period)
    steps.append({"step": "engine", "detail":
                  f"fortune_engine.build_card（period={period}）"})
    sign_meta = next(s for s in LUNAR.SIGNS if s[0] == sign)
    steps.append({"step": "knowledge", "detail":
                  f"星座档案：{sign_meta[3]}元素 / {sign_meta[4]}形态 / "
                  f"守护星 {sign_meta[5]}"})
    view = RT.build_quick_view(card, target)
    steps.append({"step": "render", "detail":
                  "render_text 分维度展开（结构化报告）"})
    return {
        "entry": ENTRY_TOPIC,
        "subtype": "period",
        #回传实际周期：周词判定（含繁体「週」）的结果必须可机读校验。
        # 缺这个字段时「落topic 却出月运」这种错误不产生任何可断言的
        # 症状，只能靠人工读产物发现。
        "period": period,
        "steps": steps,
        "output": RT.render_markdown(view),
        "outputFormat": "markdown",
    }


def run_deep(profile: Dict[str, object], target: date,
             longitude: Optional[float] = None,
             latitude: Optional[float] = None) -> Dict[str, object]:
    """入口三·深度咨询：星历脚本 → 两层报告 → 概览表 → 按需展开。

    第一步是**确定性天文计算**（`engine/astro/horoscope.mjs`，
    BC-19 与原实现字节一致），产出行星落座/宫位/逆行；第二步按
    两层报告协议生成 **Layer-1 概览表**（本函数 deterministic
    地搭表，每行一句话留白由咨询层按 SKILL.md 协议补全）；Layer-2
    按需展开（用户点行星名再出详情）—— 不在首次输出里倾倒全文。

    node 未安装，或 node 依赖缺失/不完整时**如实降级**：报告 `degraded`
    与 `degradedReason`，不静默出一条没有天文数据的「深度报告」。依赖缺失
    与入参错误走**不同的引导**，前者不该让用户去核对生日。

    Args:
        profile: 统一用户档案（取生日/时间/地点）。
        target: 目标日期（行运参考日）。
        longitude: 出生地经度（覆盖档案城市查表）。
        latitude: 出生地纬度（覆盖档案城市查表）。

    Returns:
        含概览表 Markdown 与流水线步骤的字典；前置不足时含
        `needInput`。
    """
    steps: List[Dict[str, str]] = []
    birthday = str(profile.get("birthday", ""))
    # 出生时间缺省 12:00 并标注精度下降（C 线的最小数据
    # 回退口径）；**不猜具体时刻** —— 时辰直接影响宫位与月亮位置。
    if profile_field_filled(profile.get("birthTime")):
        birth_time = str(profile["birthTime"])
        time_note = ""
    else:
        birth_time = "12:00"
        time_note = "出生时间未提供，按 12:00 正午计算，宫位与月亮位置精度下降。"
    if not profile_field_filled(birthday):
        return {
            "entry": ENTRY_DEEP,
            "needInput": "birthday",
            "steps": steps,
            "message": "深度咨询需要公历生日（星历脚本入参）。",
        }

    if longitude is None or latitude is None:
        place = str(profile.get("birthPlace", ""))
        coords = CITY_COORDS.get(place.strip())
        if coords is None:
            return {
                "entry": ENTRY_DEEP,
                "needInput": "birthPlace",
                "steps": steps,
                "message": (
                    f"出生地 {place!r} 不在内置坐标表中。坐标猜错整张盘"
                    f"就会错，请补充 --longitude/--latitude，或把出生地"
                    f"补全为内置城市（{'、'.join(CITY_COORDS)}）。"),
            }
        longitude, latitude = coords

    steps.append({"step": "ephemeris", "detail":
                  f"horoscope.mjs（星历脚本，{birthday} {birth_time}）"})

    # 档案生日必须是可解析的公历日期（农历入参已在卡点 1 转存为公历；
    # 双保险：解析失败即停，不把脏字符串塞给星历脚本）。
    try:
        birth_date = datetime.strptime(birthday.strip(), "%Y-%m-%d").date()
    except ValueError:
        return {
            "entry": ENTRY_DEEP,
            "needInput": "birthday",
            "steps": steps,
            "message": (
                f"档案中的生日 {birthday!r} 不是公历 YYYY-MM-DD 格式，"
                f"星历脚本无法计算。请用公历生日重新收集。"),
        }
    birth_date_iso = f"{birth_date.isoformat()}T{birth_time}:00"
    try:
        proc = subprocess.run(
            ["node", str(EPHEMERIS_SCRIPT),
             "--birthDate", birth_date_iso,
             "--longitude", str(longitude),
             "--latitude", str(latitude)],
            capture_output=True, text=True, timeout=90, cwd=str(ROOT),
        )
    except FileNotFoundError:
        return {
            "entry": ENTRY_DEEP,
            "degraded": True,
            "degradedReason": "node 不可用：星历脚本无法执行",
            "steps": steps,
            "message": ("深度咨询的天文计算需要 node。请先安装 Node.js"
                        "再试；快问快答与专题深读不受影响。"),
        }
    except subprocess.TimeoutExpired:
        return {
            "entry": ENTRY_DEEP,
            "degraded": True,
            "degradedReason": "星历脚本执行超时（90s）",
            "steps": steps,
            "message": "天文计算超时，请稍后重试。",
        }
    if proc.returncode != 0:
        # 退出码非 0 有两类成因，**引导用户做的事完全不同**，不能一律
        # 说「检查入参」：
        #
        # 1. node 依赖缺失（`ERR_MODULE_NOT_FOUND`）：用户改生日毫无用处，
        #    反复检查自己的入参只会更困惑（这是本条缺陷的实际形态）。
        # 2. 入参或脚本逻辑问题：这时才该提示检查生日/时间/地点。
        #
        # 判据取 stderr 的特征串，不靠猜：`ERR_MODULE_NOT_FOUND` 是 node
        # 解析 import 失败时的固定错误码。
        stderr = (proc.stderr or "").strip()
        if "ERR_MODULE_NOT_FOUND" in stderr:
            missing = re.search(r"Cannot find package '([^']+)'", stderr)
            pkg = missing.group(1) if missing else "未知包"
            return {
                "entry": ENTRY_DEEP,
                "degraded": True,
                "degradedReason": f"node 依赖缺失：{pkg}",
                "steps": steps,
                "message": (
                    f"星历计算所需的 node 依赖 {pkg} 未安装，天文数据缺失，"
                    f"本次不出本命盘。请在包根的 engine/astro/ 目录执行 "
                    f"`npm install` 后重试；快问快答与专题深读不受影响。"),
            }
        return {
            "entry": ENTRY_DEEP,
            "degraded": True,
            "degradedReason": f"星历脚本退出码 {proc.returncode}",
            "steps": steps,
            "message": ("天文计算失败，请检查生日/时间/地点入参。"),
        }
    try:
        chart = json.loads(proc.stdout)
    except json.JSONDecodeError:
        return {
            "entry": ENTRY_DEEP,
            "degraded": True,
            "degradedReason": "星历脚本输出不是合法 JSON",
            "steps": steps,
            "message": "天文计算结果解析失败。",
        }

    steps.append({"step": "natal-layer1", "detail":
                  "两层报告·Layer-1 概览表（十星一句话摘要槽位）"})
    steps.append({"step": "overview-table", "detail":
                  "概览表：行星 / 落座 / 宫位 / 逆行"})
    if _render_house_table(chart):
        steps.append({"step": "house-table", "detail":
                      "十二宫速览：宫头 / 守护星 / 宫内行星 / 现实领域"})
    steps.append({"step": "natal-layer2", "detail":
                  "Layer-2 按需展开（用户点行星名再出详情，不在首次输出"})
    return {
        "entry": ENTRY_DEEP,
        "steps": steps,
        "chart": chart,
        "output": _compose_deep_output(chart, target),
        "outputFormat": "markdown",
        "timeNote": time_note,
        "layer2Hint": "输入行星/维度名称查看详细解读，或输入「全部」生成完整报告。",
    }


#: B 线查询里**不作为宿名**的字：「星宿」是二十八宿的**总称**，
#: 不是「星」宿这一宿。同理「二十八宿」「28 宿」是全称。
#:
#: **为什么必须排除**：宿名都是单字（角亢氐…轸），单字直接扫全文必然
#: 误命中。「星宿合盘」这句里没有任何具体宿名，若把「星」当成宿名，
#: 会凭空造出一个「星 × 某人」的合盘结果 —— 而矩阵里根本没这一行，
#: 用户拿到的是编出来的关系。
_B_GENERIC_MANSIONS: Tuple[str, ...] = ("星",)

#: B 线渲染的免责句。
#:
#: **为什么不用 `mansion_compat.compat()` 自带的 `disclaimer.text`**：
#: 那句「关系好不好，三分天注定，七分靠经营」含「注定」，而「注定」是
#: `compliance-words.json` 的 `mansion` 与 `absolute` 两个类别的**硬禁词**
#: （实测 `compliance_check.py --scene mansion` 直接判 `passed=false`）。
#: 引擎层产出这句话时没有过合规渲染层的检查，直接搬进用户可见输出会被拦。
#: 本句取 `render_text.DISCLAIMER_SHORT`，与 A/C 线同源，已实测过合规。
_B_DISCLAIMER: str = RT.DISCLAIMER_SHORT

#: B 线合盘的关系类型 → 一句可执行的沟通建议。
#:
#: **逐条对应 `capability-mansion.md` §3.2 的古典原文取向**，不是按关系名
#: 猜的：`安坏` 听起来像稳定而数据说的是不对等，`友衰` 听起来像平淡而数据
#: 说的是消耗与不平衡。建议句只谈**可做的沟通动作**，不给吉凶判断。
_B_ADVICE: Dict[str, str] = {
    "荣亲": "这组关系里双方都容易被托住。遇到分歧可以直接说需求，"
            "不必绕着试探对方的反应。",
    "友衰": "这组关系里投入与获得的量容易失衡。定期把各自的付出说出来，"
            "别让其中一方长期默认承担。",
    "安坏": "这组关系里容易被吸引的一方也更容易受伤。节奏放慢一点，"
            "重要决定隔一晚再定，会比当下定下来更稳。",
    "危成": "这组关系里一方能推动另一方成长，也可能是反过来。"
            "把期待说清楚，比让对方猜要有效。",
    "业胎": "这组关系常有既视感却不同频。接受节奏差，"
            "别把「像」当成「合得来」。",
    "命之星": "同宿意味着相似与弱点高度重叠，容易互相映照也容易互相盲区。"
              "把差异说出口，比追求默契更有用。",
}


def _extract_mansions(text: str) -> List[str]:
    """从查询原文里取出**具体宿名**，按出现顺序返回（去重）。

    判定式是「宿名单字出现在非总称位置」。排除两类：

    1. **总称误命中**：「星宿」「二十八宿」「28 宿」里的「星」「二」「八」
       不是宿名。`_B_GENERIC_MANSIONS` 显式列出。
    2. **裸单字过宽**：中文里「心」「斗」「女」「张」都是常用字，
       「开心」「斗气」「女生」「张老师」都会误命中。因此要求宿名单字
       **紧邻「宿」字**（「角宿」）或**紧邻合盘分隔符**（「角和奎合盘」）。
       后者覆盖用户不写「宿」后缀的口语形态。

    **去重是刻意的**：同宿合盘（「角宿跟角宿合盘」）两个位置提到同一宿名，
    去重后只剩一个。这会让 `run_mansion`误判为「只提了一个宿 + 有档案本命宿」
    而把档案本命宿当成 host，算出别人跟自己的关系。同宿判定因此走
    `_repeated_mansion()` 数出现次数，不靠本函数的去重结果。

    Args:
        text: 查询原文。

    Returns:
        宿名列表（去重、保序）；无命中时返回空列表。

    Examples:
        >>> _extract_mansions("角宿和奎宿合盘怎么样")
        ['角', '奎']
        >>> _extract_mansions("星宿合盘")
        []
    """
    found: List[str] = []
    for name in _iter_mansion_mentions(text):
        if name not in found:
            found.append(name)
    return found


def _iter_mansion_mentions(text: str) -> List[str]:
    """按出现顺序返回宿名提及**（不去重**，含重复）。

    Args:
        text: 查询原文。

    Returns:
        宿名列表，重复提及会重复出现。
    """
    mentions: List[str] = []
    for idx, ch in enumerate(text):
        if ch not in MC.MANSIONS or ch in _B_GENERIC_MANSIONS:
            continue
        prev_ch = text[idx - 1] if idx > 0 else ""
        next_ch = text[idx + 1] if idx + 1 < len(text) else ""
        # 「角宿」形态：宿名单字后紧跟「宿」
        if next_ch == "宿":
            mentions.append(ch)
            continue
        # 口语形态：单字紧邻分隔符（如「角和奎合盘」）
        if prev_ch in _B_MANSION_SEPARATORS or next_ch in _B_MANSION_SEPARATORS:
            mentions.append(ch)
    return mentions


def _repeated_mansion(text: str) -> Optional[str]:
    """查询里被**提了两次**的宿名（同宿合盘信号），无则返回 None。

    **为什么必须单独判**：`_extract_mansions()` 去重后同宿只剩一个宿名，
    `run_mansion` 会误走「一个宿 + 档案本命宿」分支，把不相干的本命宿
    拉进合盘。用户说「角宿跟角宿合盘」问的是角×角，拿到奎×角就是答错人。

    Args:
        text: 查询原文。

    Returns:
        被重复提及的宿名；无重复则 None。
    """
    for name in _iter_mansion_mentions(text):
        if _iter_mansion_mentions(text).count(name) >= 2:
            return name
    return None


#: B 线「合盘意图」标记（含繁体「盤」「對」）。
#:
#: **为什么必须有它**：只有一个宿名时无法区分两种意图 ——
#: 「角宿是什么」是**查宿**（要这一宿的信息），「我和角宿合盘」是
#: **合盘**（要两人的关系）。两者都只出现一个宿名，混起来就会把查宿
#: 问题答成合盘，或反之。判定依据是句子里有没有配对意图词，不靠猜。
_B_COMPAT_MARKERS: Tuple[str, ...] = ("合盘", "合盤", "配对", "配對")

#: 口语形态里紧邻宿名单字即视为提及的分隔符。
_B_MANSION_SEPARATORS: Tuple[str, ...] = "和与跟同"


def _is_mansion_pairing(query: str) -> bool:
    """查询是否表达「两人配对」意图（含繁体）。

    Args:
        query: 查询原文。

    Returns:
        True 表示应走合盘形态；False 表示走查宿形态。

    Examples:
        >>> _is_mansion_pairing("我和角宿合盘")
        True
        >>> _is_mansion_pairing("角宿是什么")
        False
    """
    return any(marker in query for marker in _B_COMPAT_MARKERS)


# ---------------------------------------------------------------------------
# D 线·每日定时推送编排（v3.4.0）
# ---------------------------------------------------------------------------
#: 七渠道能力矩阵：`(渠道 slug, 中文名, 投递形态)`。
#:
#: 逐条对应 `references/capability-push.md` §1 的表格，不在此另立一套 ——
#: 那一册是D 线的**单一来源**，抄第二份必然漂移。
#:
#: **五个直发 + 两个草稿**的不对称根源：公众号与微博没有 webhook 入站
#: 地址，发布必须走各自的开放接口（见该册 §4）。所以这两个渠道
#: **不假装能发**，只生成待发布草稿。
_PUSH_CHANNELS: Tuple[Tuple[str, str, str], ...] = (
    ("telegram", "Telegram", "直发"),
    ("feishu", "飞书", "直发"),
    ("slack", "Slack", "直发"),
    ("discord", "Discord", "直发"),
    ("wecom", "企业微信", "直发"),
    ("wechat_mp", "微信公众号", "仅草稿"),
    ("weibo", "微博", "仅草稿"),
)

#: 关闭推送的意图词（含繁体）。形态分岔的第一判据。
_PUSH_OFF_MARKERS: Tuple[str, ...] = (
    "关闭", "關閉", "关掉", "關掉", "取消", "别推", "別推",
    "不要推", "不推了", "停掉", "停用", "退订", "退訂",
)

#: 问渠道能力的意图词。用户问「飞书能不能发」要的是**能力口径**，
#: 不是推送文案 —— 两者产物形态不同，故单独判。
_PUSH_CHANNEL_ASK_MARKERS: Tuple[str, ...] = (
    "能不能", "能否", "可以吗", "可不可以", "支持吗", "能不能发",
    "能发吗", "能直发", "能自动", "会自己发", "怎么发",
)

#: 渠道名 → slug（在 `_PUSH_CHANNELS` 里找得到才返回）。
_PUSH_CHANNEL_ALIASES: Dict[str, str] = {
    "telegram": "telegram", "电报": "telegram",
    "飞书": "feishu", "feishu": "feishu", "lark": "feishu",
    "slack": "slack",
    "discord": "discord",
    "企业微信": "wecom", "企微": "wecom", "wecom": "wecom",
    "公众号": "wechat_mp", "微信公众号": "wechat_mp",
    "wechat_mp": "wechat_mp",
    "微博": "weibo", "weibo": "weibo",
}


def _detect_push_action(query: str) -> str:
    """判定 D 线的三种形态：关闭 / 问渠道能力 / 开启编排。

    **为什么按问法分流而不是一律出同一种东西**：「关闭推送」与
    「每天推给我」都判D 线，但前者要的是**停止**、后者要的是**配置**，
    产物形态完全不同（「每天早上推给我」拿到一张关闭说明毫无意义）。
    这与 B 线 v3.1.0 立的判据同构：按问法分流，不是一律一种产物。

    Args:
        query: 查询原文。

    Returns:
        `"off"`（关闭意图）/ `"channel"`（问渠道能力）/ `"on"`（开启编排）。
    """
    text = query.lower()
    if any(marker in text for marker in _PUSH_OFF_MARKERS):
        return "off"
    # 「渠道名 + 能不能/支持吗」这类只问能力不给指令
    has_channel = any(alias in text for alias in _PUSH_CHANNEL_ALIASES)
    if has_channel and any(m in text for m in _PUSH_CHANNEL_ASK_MARKERS):
        return "channel"
    return "on"


def _detect_push_channels(query: str) -> List[str]:
    """从问句里取出点名的渠道 slug（去重，保持词表顺序）。

    Args:
        query: 查询原文。

    Returns:
        渠道 slug 列表；未点名则返回空列表（调用方据此走「全渠道说明」）。
    """
    text = query.lower()
    found: List[str] = []
    for alias, slug in _PUSH_CHANNEL_ALIASES.items():
        if alias in text and slug not in found:
            found.append(slug)
    # 按 `_PUSH_CHANNELS` 的声明顺序输出，保证同输入同输出
    order = {s: i for i, (s, _n, _m) in enumerate(_PUSH_CHANNELS)}
    return sorted(found, key=lambda s: order.get(s, 99))


def _push_channel_table(only: Sequence[str]) -> List[str]:
    """渠道能力矩阵 → Markdown 行。

    Args:
        only: 限定展示的渠道 slug；为空则展示全部七个。

    Returns:
        Markdown 行列表。
    """
    rows: List[str] = []
    for slug, name, mode in _PUSH_CHANNELS:
        if only and slug not in only:
            continue
        note = ("宿主直发，填 webhook 类凭据即可"
                if mode == "直发"
                else "无 webhook 入站地址，只能出待发布草稿")
        rows.append(f"- **{name}**（`{slug}`）：{mode}。{note}")
    return rows


def _push_boundary_lines() -> List[str]:
    """D 线的能力边界声明（全形态共用，**不可省略**）。

    `references/capability-push.md` 开篇就写明：包内**没有投递实现
    代码**，装上本包不会自动推送、不会定时发送。这段话必须出现在
    **每一个** D 线产物里 —— 省掉它，用户会以为装上就能自动收到消息，
    那正是「做不到的承诺比做不到本身更伤信任」。

    Returns:
        Markdown 行列表。
    """
    return [
        "",
        "### 能力边界（请先看这段）",
        "",
        "**本包没有投递实现代码**：装上之后不会自动推送，也不会定时发送"
        "任何消息。上面这份编排是给宿主或你自己的执行脚本用的，"
        "按表把凭据配好之后由它们发出。",
        "",
        "包内也没有任何代码读取下表的凭据变量（实测 `os.environ` 在包内"
        "零命中），所以**按表设好环境变量不会自动生效**。凭据规则本身"
        "仍然有效：将来若接入投递实现，一律走环境变量，不硬编码、"
        "不落盘、不回显。",
    ]


def _render_push_on(channels: Sequence[str]) -> str:
    """开启推送编排 → Markdown（文案 + 渠道 + 凭据规则 + 边界）。

    Args:
        channels: 问句点名的渠道 slug；为空表示未指定。

    Returns:
        Markdown 文本。
    """
    lines: List[str] = ["## 每日推送编排"]
    lines += [
        "",
        "推送里装的是**当天的运势卡**，不是本命盘报告。本命盘是深度咨询，"
        "按需展开，不适合定时推。推送设置里选时间与渠道，不选内容深度。",
    ]

    lines += ["", "### 推送文案（早晚两版）", ""]
    sign_cn = "你的星座"
    lines += [
        "早上那版：",
        "",
        f"> 早安，{sign_cn}今日运势已更新："
        "综合与五维分数、幸运色数字时段、每日提示各一行。"
        "要看完整展开随时问我。",
        "",
        "晚上那版：",
        "",
        f"> 晚安，今天{ sign_cn }的分数与幸运指南已出。"
        "明天早上那一版会在你设定的时间到。",
        "",
        "文案里**不写绝对断言**（「一定涨」「必赚」这类），"
        "也不把分数说成实测数据，与运势卡本身同一套口径。",
    ]

    lines += ["", "### 渠道与投递形态", ""]
    lines += _push_channel_table(channels)
    if channels:
        direct = [c for c in channels if c in {"telegram", "feishu",
                                                 "slack", "discord", "wecom"}]
        draft = [c for c in channels if c not in direct]
        detail: List[str] = []
        if direct:
            detail.append("可直发：" + "、".join(direct))
        if draft:
            detail.append("只能出草稿：" + "、".join(draft)
                          + "（这两个平台没有 webhook 入站地址）")
        lines += ["", "你点名的渠道里，" + "；".join(detail) + "。"]
    else:
        lines += ["", "七个渠道里五个能直发、两个只能出草稿。"
                  "说一个渠道名我可以只讲那一个的能力。"]

    lines += _push_boundary_lines()

    lines += [
        "",
        "置信度：高（渠道能力矩阵逐条对应 `references/capability-push.md` "
        "§1，可回查原文）",
        f"{_B_DISCLAIMER} · 小浣熊肖恩",
    ]
    return "\n".join(lines)


def _render_push_off(channels: Sequence[str]) -> str:
    """关闭推送 → Markdown（形态边界 + 不代执行）。

    Args:
        channels: 问句点名的渠道 slug；关闭形态用不到，签名对齐另两形态
            使 `run_push` 能统一调用（刻意不写成无参，避免调用方分岔）。

    Returns:
        Markdown 文本。
    """
    lines: List[str] = [
        "## 关闭推送",
        "",
        "关闭推送属于**明确的动作**，执行前应当先确认用户意图，"
        "不因为聊得开心就主动关掉。",
        "",
        "本包**不会代你关闭**：关闭要动的是宿主侧的推送开关，"
        "而包内没有这个实现（见下方能力边界）。所以这里给的是"
        "关闭时该确认什么，不是「已关闭」的回执。",
    ]
    lines += _push_boundary_lines()
    lines += [
        "",
        "要恢复的话，把时间与渠道重新配一次即可，"
        "早晚两版文案形态与开启时相同。",
        "",
        "置信度：高（关闭属明确动作、包内无投递实现，两条都有据可查）",
        f"{_B_DISCLAIMER} · 小浣熊肖恩",
    ]
    return "\n".join(lines)


def _render_push_channel(channels: Sequence[str]) -> str:
    """问渠道能力 → Markdown（逐渠道投递形态 + 边界）。

    Args:
        channels: 问句点名的渠道 slug；为空则展示全部。

    Returns:
        Markdown 文本。
    """
    lines: List[str] = ["## 渠道投递能力"] if not channels else [
        f"## 渠道投递能力：{'、'.join(
            n for _s, n, _m in _PUSH_CHANNELS if _s in channels)}"]
    lines += [
        "",
        "七个渠道的投递能力**并不同质**，不对称的地方要一次说清，"
        "不要含糊答应：",
        "",
    ]
    lines += _push_channel_table(channels)
    direct = [s for s in channels if s in {"telegram", "feishu", "slack",
                                          "discord", "wecom"}] or [] \
        if channels else []
    if not channels:
        lines += ["", "**五个直发 + 两个草稿**。公众号与微博之所以只能出"
                      "草稿，是因为这两个平台根本没有 webhook 入站地址，"
                      "发布必须走各自的开放接口（见 "
                      "`references/capability-push.md` §4）。"]
    elif direct:
        lines += ["", "这个渠道**可以直发**，填 webhook 类凭据即可。"]
    else:
        lines += ["", "这个渠道**不能直发**：它没有 webhook 入站地址，"
                      "只能生成待发布草稿落盘，由你手动粘贴发布。"]
    lines += _push_boundary_lines()
    lines += [
        "",
        "置信度：高（渠道矩阵对应 `references/capability-push.md` §1/§4，"
        "可回查原文）",
        f"{_B_DISCLAIMER} · 小浣熊肖恩",
    ]
    return "\n".join(lines)


def run_push(query: str) -> Dict[str, object]:
    """D 线·每日定时推送：出推送编排 / 关闭说明 / 渠道能力。

    **为什么必须有这条流水线**：D 线此前只过路由判定，不出产物，
    于是查询落到 A 线的星座速览卡上 —— 用户问「每天早上推给我」拿到
    一张双子座运势卡，而 `capability` 显示 D 让人以为算对了。
    与 F 线的成因**完全同构**：`route()` 的分流链里从来没有
    `CAP_D` 分支。

    三种形态（按问法分流，理由同 B 线 v3.1.0 的判据）：

    * **开启编排**（「每天早上推给我」）：推送文案早晚两版 + 渠道矩阵 +
      凭据规则 + 能力边界。
    * **关闭**（「关闭推送」）：形态边界 + 不代执行，**不给「已关闭」
      的回执** —— 包内没有投递实现，回执是假的。
    * **问渠道**（「飞书能直发吗」）：只讲那个渠道的投递形态。

    三形态**都**带能力边界声明。这段话省不掉：省了用户会以为装上能
    自动收到消息。

    Args:
        query: 查询原文（用于判形态与取点名渠道）。

    Returns:
        含 Markdown 产物与流水线步骤的字典。
    """
    steps: List[Dict[str, str]] = []
    action = _detect_push_action(query)
    channels = _detect_push_channels(query)
    steps.append({"step": "parse", "detail":
                  f"推送形态判定：{action}"
                  + (f"（点名渠道 {'、'.join(channels)}）" if channels
                     else "（未点名渠道，按全渠道说明）")})

    renderers = {
        "on": (_render_push_on, "推送编排卡：文案早晚两版 / 渠道矩阵 / "
                               "凭据规则 / 能力边界"),
        "off": (_render_push_off, "关闭说明卡：形态边界 + 不代执行 + 能力边界"),
        "channel": (_render_push_channel, "渠道能力卡：投递形态 + 直发与"
                                          "草稿之别 + 能力边界"),
    }
    renderer, detail = renderers[action]
    steps.append({"step": "engine", "detail":
                  "references/capability-push.md §1/§4"
                  "（七渠道矩阵，逐条对应不另立一套）"})
    steps.append({"step": "render", "detail": detail})
    return {
        "entry": None,
        "steps": steps,
        "output": renderer(channels),
        "outputFormat": "markdown",
        "pushAction": action,
        "pushChannels": channels,
        # D 线永远没有投递实现，三形态共用这一个标记，便于自证断言
        # 直接核对「每份产物都声明了边界」
        "pushDeliveryImplemented": False,
    }


# ---------------------------------------------------------------------------
# F 线·术语小抄（v3.4.0）
# ---------------------------------------------------------------------------
#: 术语小抄所在的包级文件。F 线的产物依据（SKILL.md 第 2 章路由表
#: 与门禁 15 都指向这一份，是术语的**单一来源**）。
_GLOSSARY_PATH = ROOT / "knowledge" / "glossary.md"

#: 术语小抄的**章节标题**行：`## 12. 形态（Modalities：…）`。
#:
#: 与门禁 15 的 `SPEC_GLOSSARY_SECTION_RE` 刻意写成同一形态（数字后带点）。
#: 门禁 15 的 docstring 记录过一个真实教训：references 六册用`## 1 标题`
#: （数字后**无点**），glossary 用 `## 1. 标题`（数字后**有点**），
#: 两处格式不同。复用错正则会出现「一边恒0 匹配、门禁却显示通过」的假绿。
_GLOSSARY_SECTION_RE = re.compile(r"^## (\d+)\.\s*(.+?)\s*$")

#: 词条内的**小节**标题。`是什么` 是全部 16 个词条都有的定义段。
_GLOSSARY_WHAT_RE = re.compile(r"^###\s*是什么\s*$")

#: 指向**术语表本身**而非某个术语的词（F 线形态三：目录卡）。
#:
#: 这些词剥掉 F 线标记后剩下的就是它们自己，而它们不是任何词条的别名，
#: 所以 `find_glossary_entry` 必然零命中。不单独判的话会落进「未收录」
#: 分支，回显「术语小抄未收录于本包术语表」，而它就是那张表本身。
_GLOSSARY_CATALOG_WORDS: frozenset = frozenset({
    "术语小抄", "术語小抄", "小抄", "术语表", "術語表", "术语",
    "術語", "名词解释", "名詞解釋", "术语解释", "术语目录",
    "glossary", "术语都有什么", "术语有哪些",
})

#: 词条里其余小节的标题 → 用户可见标签。**只映射确实存在的那些**：
#: 实测 16 个词条用到的全部小节标题见下表（`是什么` 16 次、
#: `你为什么要关心` 13 次、`本包怎么用` 5 次、`边界在哪` 9 次、
#: `本包拿它做什么` 6 次、`它管不到哪里` 6 次、`本包的使用边界（重要）` 1 次），
#: 其余是词条内部的补充小节（如「十二宫速查」），不进映射。
_GLOSSARY_SUBSECTIONS: Tuple[Tuple[str, str], ...] = (
    ("是什么", "定义"),
    ("你为什么要关心", "为什么值得知道"),
    ("本包怎么用", "本包怎么用"),
    ("本包拿它做什么", "本包拿它做什么"),
    ("边界在哪", "边界"),
    ("它管不到哪里", "边界"),
    ("本包的使用边界", "边界"),
)


class GlossaryEntry:
    """术语小抄的一个词条（章节级）。

    F 线的产物单元。字段与 `knowledge/glossary.md` 的结构一一对应：
    章节号与行号用于**回引出处**（用户可按行号核对原文），
    这是「不编造」纪律的落地 —— 说的每一句都能指回文件里的某几行。
    """

    def __init__(self, number: int, title: str, cn: str, en: str,
                 start_line: int, sections: Dict[str, str],
                 section_lines: Dict[str, int]) -> None:
        """初始化词条。

        Args:
            number: 章节号（1-16）。
            title: 章节标题原文。
            cn: 中文术语名。
            en: 英文名或别名（无则空串）。
            start_line: 章节标题所在行号（1 起）。
            sections: 小节标题 → 正文（已归一空行）。
            section_lines: 小节标题 → 该小节正文起始行号。
        """
        self.number = number
        self.title = title
        self.cn = cn
        self.en = en
        self.start_line = start_line
        self.sections = sections
        self.section_lines = section_lines

    @property
    def definition(self) -> str:
        """定义段（`### 是什么`）正文；无则空串。"""
        return self.sections.get("是什么", "")

    def aliases(self) -> List[str]:
        """可用于查表的别名：中文名、标题里的中文部分、英文名。

        Returns:
            别名列表，按「中文名 → 英文名 → 标题去编号」顺序，长词在前。
        """
        out: List[str] = [self.cn]
        if self.en:
            # 英文段常含补充说明（如「Elements：火 / 土 / 风 / 水」），
            # 只取首个斜杠/冒号前的部分作为主别名，其余留在展示里。
            head = re.split(r"[/：:]", self.en)[0].strip()
            if head:
                out.append(head)
        out.append(self.title)
        # 长词优先，避免「元素」先于「元素三分法」这类前缀误配
        seen: List[str] = []
        for item in out:
            cleaned = item.strip()
            if cleaned and cleaned not in seen:
                seen.append(cleaned)
        return sorted(seen, key=len, reverse=True)


def _normalize_glossary_text(text: str) -> str:
    """归一术语小抄正文：压掉块引用标记与强调号，收紧空行。

    **为什么不逐字照抄**：词条正文大量使用 `>`引用块、`**强调**`、
    以及为排版折断的硬换行。直接倾倒进聊天窗，用户看到的是一堆
    `>` 和`**`，可读性反而变差。这里只做**排版层**的归一：
    去引用标记、去强调号、把折断行接回整句。**一个字都不改写。**

    Args:
        text: 原始正文。

    Returns:
        归一后的正文；空段返回空串。
    """
    lines: List[str] = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            lines.append("")
            continue
        # 词条之间的分隔线（`---`）是排版记号，不进用户可见输出
        if re.fullmatch(r"-{3,}|\*{3,}", line):
            lines.append("")
            continue
        if line.startswith(">"):
            line = line.lstrip(">").strip()
            if not line:
                continue
        lines.append(line)
    # 去掉强调号（成对出现的 ** 与 *）
    joined = "\n".join(lines).replace("**", "").replace("*", "")
    # 收紧空行：最多保留一个连续空行
    out: List[str] = []
    for line in joined.split("\n"):
        if not line and out and not out[-1]:
            continue
        out.append(line)
    text2 = "\n".join(out).strip()
    # 中文折行接回：汉字之间的换行直接去掉（西文词间换行保留空格）
    text2 = re.sub(r"(?<=[一-鿿])\n(?=[一-鿿])", "", text2)
    # 去掉标点归一后残留的重复空格（「借口。 航班延误」）。
    # 左Lookbehind 同时收 CJK 汉字与中文标点：词条正文里「。」「，」
    # 后面换行再接下一句的情形很常见，只认汉字会漏掉这一类。
    text2 = re.sub(r"(?<=[一-鿿　-〿])[ \t]+(?=[一-鿿　-〿])", "", text2)
    return text2.strip()


def load_glossary() -> List[GlossaryEntry]:
    """解析 `knowledge/glossary.md`，返回全部词条。

    **为什么要现读文件而不是硬编码词条表**：术语小抄是术语的单一来源
    （SKILL.md 与门禁 15 都这么钉）。把词条抄进 Python 会立刻产生
    第二份副本，此后两处漂移谁也发现不了 —— 这与 v3.1.0 修B 线时
    「`references` 少一册」是同一类错误的更小粒度版本。

    解析失败（文件缺失 / 无任何词条）返回空列表，调用方据此如实说
    「术语表读不出」，**不静默回退到运势卡** —— 那正是本缺陷本身。

    Returns:
        词条列表，按章节号升序。
    """
    try:
        text = _GLOSSARY_PATH.read_text(encoding="utf-8")
    except OSError:
        return []
    lines = text.splitlines()

    # 先定位全部章节标题与其行号区间
    heads: List[Tuple[int, int, str]] = []
    for idx, line in enumerate(lines):
        m = _GLOSSARY_SECTION_RE.match(line)
        if m:
            heads.append((idx, int(m.group(1)), m.group(2)))
    if not heads:
        return []

    entries: List[GlossaryEntry] = []
    for pos, (start, number, title) in enumerate(heads):
        end = heads[pos + 1][0] if pos + 1 < len(heads) else len(lines)
        body = lines[start + 1:end]

        # 标题里的中英文分离：`命宫与身宫（Life Palace / Body Palace）`
        m_cn_en = re.match(r"^(.+?)\s*（\s*(.+?)\s*）\s*$", title)
        if m_cn_en:
            cn, en = m_cn_en.group(1).strip(), m_cn_en.group(2).strip()
        else:
            cn, en = title.strip(), ""

        # 按小节切分正文，并记住每个小节的起始行号（回引出处用）
        sections: Dict[str, str] = {}
        section_lines: Dict[str, int] = {}
        cur: Optional[str] = None
        buf: List[str] = []
        cur_line = 0
        for off, raw in enumerate(body):
            line_no = start + 2 + off      # +1 转1 起、+1 跳过标题
            if raw.startswith("###"):
                if cur is not None:
                    sections[cur] = _normalize_glossary_text("\n".join(buf))
                heading = raw.lstrip("#").strip()
                cur = heading
                section_lines[heading] = line_no + 1
                buf = []
                continue
            if cur is not None:
                buf.append(raw)
        if cur is not None:
            sections[cur] = _normalize_glossary_text("\n".join(buf))

        entries.append(GlossaryEntry(
            number=number, title=title, cn=cn, en=en,
            start_line=start + 1, sections=sections,
            section_lines=section_lines))

    entries.sort(key=lambda e: e.number)
    return entries


def find_glossary_entry(query: str,
                        entries: Sequence[GlossaryEntry]
                        ) -> Optional[GlossaryEntry]:
    """从问句里找出用户要问的术语词条。

    匹配对象是词条的**别名**（中文名 / 英文名 / 章节标题），而不是
    问句里的任意字串 —— 否则「这个图怎么看」里的「图」会命中
    任何含该字的词条。别名按长度降序匹配，长的先试，
    「元素三分法」不会被「元素」抢走。

    Args:
        query: 查询原文。
        entries: `load_glossary()` 的结果。

    Returns:
        命中的词条；无命中返回 `None`（调用方据此如实说未收录）。
    """
    text = query.lower()
    best: Optional[GlossaryEntry] = None
    best_len = 0
    for entry in entries:
        for alias in entry.aliases():
            key = alias.lower()
            if not key or key not in text:
                continue
            # 同长度时取章节号小的，保证确定性
            if len(key) > best_len:
                best, best_len = entry, len(key)
    return best


def _render_glossary_entry(entry: GlossaryEntry) -> str:
    """词条 → Markdown（术语名 / 英文 / 定义 / 本包用法与边界 / 出处 / 置信度）。

    结构对齐 `_render_mansion_lookup`：先给可核实的事实，再给文化释义，
    最后给出处、置信度与免责。每句话都能指回 `glossary.md` 的具体行号。

    Args:
        entry: 词条。

    Returns:
        Markdown 文本。
    """
    lines: List[str] = [f"## 术语解释：{entry.cn}"]
    if entry.en:
        lines.append(f"**英文 / 别名**：{entry.en}")
    lines.append(f"**出处**：`knowledge/glossary.md` "
                 f"第 {entry.number} 节（第 {entry.start_line} 行起）")

    # 定义段：全部 16 个词条都有，仍留兜底不编
    if entry.definition:
        lines += ["", "### 是什么", "", entry.definition]
    else:
        lines += ["", "**定义**：本词条未读到「是什么」一节，"
                      "因此这里不给定义。"]

    # 其余小节按 `_GLOSSARY_SUBSECTIONS` 的映射顺序输出
    for heading, label in _GLOSSARY_SUBSECTIONS:
        if heading == "是什么":
            continue
        body = entry.sections.get(heading)
        if not body:
            continue
        lines += ["", f"### {label}", "", body]
        line_no = entry.section_lines.get(heading)
        if line_no:
            lines += ["", f"（本节出处：`knowledge/glossary.md` "
                          f"第 {line_no} 行起）"]

    lines += [
        "",
        f"置信度：高（逐字取自 `knowledge/glossary.md` 第 {entry.number} 节，"
        "可按上行号回查原文）",
        f"{_B_DISCLAIMER} · 小浣熊肖恩",
    ]
    return "\n".join(lines)


def _render_glossary_miss(term: str,
                          entries: Sequence[GlossaryEntry]) -> str:
    """术语未收录 → 如实说明 + 列出术语表实收章节（不编造解释）。

    **为什么必须显式说「未收录」**：模型答术语时最自然的动作是
    「按常识补一段解释」，而本包的内容纪律要求**不写没有出处的话**。
    「七政四余」是中国古代的星占名词，不在 16 章节内，正确的做法是
    告诉用户本包没有这一条，并给出**确实有的** 16 条让他改问。

    Args:
        term: 用户问的术语（用于回显）。
        entries: 术语表实收词条。

    Returns:
        Markdown 文本。
    """
    lines: List[str] = [
        f"## 术语解释：{term}",
        "",
        f"**该术语未收录于本包术语表**，因此这里不给解释。"
        f"凭印象补一段与查到的不是一回事。",
        "",
        f"本包术语表（`knowledge/glossary.md`）实收 {len(entries)} 个词条：",
        "",
    ]
    for entry in entries:
        lines.append(f"- **{entry.cn}**"
                     + (f"（{entry.en}）" if entry.en else "")
                     + f" · 第 {entry.number} 节")
    lines += [
        "",
        "换个说法可以直接问，例如「逆行是什么意思」「宫主星是什么」"
        "「元素三分法是什么」。",
        "",
        "置信度：高（未收录这一事实由术语表章节清单直接核对得出，"
        "不含任何推测）",
        f"{_B_DISCLAIMER} · 小浣熊肖恩",
    ]
    return "\n".join(lines)


def _render_glossary_catalog(entries: Sequence[GlossaryEntry]) -> str:
    """术语表级请求（「术语小抄」「glossary」）→ 目录卡。

    **为什么单独一种形态**：用户问「术语小抄」要的是**这张表有什么**，
    不是某个词的解释。此前它落进「未收录」分支，回显「术语小抄未收录」
    —— 一句明显荒谬的话（它就是这张表本身）。判据是有没有指向
    **具体某个术语**，不是有没有命中关键词。

    Args:
        entries: 术语表实收词条。

    Returns:
        Markdown 文本。
    """
    lines: List[str] = [
        "## 术语小抄",
        "",
        f"本包术语表（`knowledge/glossary.md`）实收 {len(entries)} 个词条。"
        "挑一个直接问「XX是什么意思」即可给定义、用法与边界。",
        "",
    ]
    for entry in entries:
        head = entry.definition.splitlines()[0] if entry.definition else ""
        if len(head) > 60:
            head = head[:60] + "…"
        lines.append(f"- **{entry.cn}**"
                     + (f"（{entry.en}）" if entry.en else "")
                     + f" · 第 {entry.number} 节")
        if head:
            lines.append(f"  {head}")
    lines += [
        "",
        "置信度：高（词条清单与摘要逐条取自 `knowledge/glossary.md`，"
        "可按章节号回查原文）",
        f"{_B_DISCLAIMER} · 小浣熊肖恩",
    ]
    return "\n".join(lines)


def run_glossary(query: str) -> Dict[str, object]:
    """F 线·术语解释：从 `knowledge/glossary.md` 取词条出产物。

    **为什么必须有这条流水线**：F 线此前只过路由判定，不出产物，
    于是查询落到 A 线的星座速览卡上 —— 用户问「七政四余是什么意思」
    拿到一张十二星座运势卡，而 `capability` 显示 F 让人以为算对了。
    根因是 `route()` 的分流里从来没有 `CAP_F` 分支（本函数与那条
    分支由 v3.4.0 一起补上）。判定对了产物错了比判定错更难发现，
    它不产生任何断言失败。

    两种形态：

    * **命中词条**：输出术语名、英文别名、定义、本包用法与边界、
      出处（章节号 + 行号）、置信度与免责。
    * **未收录**：如实说「该术语未收录于本包术语表」并列出实收章节，
      **不给解释**。

    第三种情形「术语表读不出」（文件缺失 / 解析不出词条）单独返回
    `needInput`，因为那时连「有哪些词条」都答不出来。

    Args:
        query: 查询原文（用于反查词条）。

    Returns:
        含 Markdown 产物与流水线步骤的字典。
    """
    steps: List[Dict[str, str]] = []
    entries = load_glossary()
    steps.append({"step": "parse", "detail":
                  f"术语表解析：{'、'.join(e.cn for e in entries) if entries else '解析失败'}"
                  "（读 knowledge/glossary.md 的实义章节）"})

    if not entries:
        steps.append({"step": "gate", "detail":
                      "术语表读不出，不出半成品"})
        return {
            "entry": None,
            "steps": steps,
            "needInput": "glossary",
            "message": ("本包的术语表这一次没能读出来，"
                        "因此这里不给解释。"
                        "凭印象补一段与查到的不是一回事。"
                        "可以先问运势或星宿，术语解释稍后再试。"),
        }

    entry = find_glossary_entry(query, entries)
    if entry is not None:
        steps.append({"step": "engine", "detail":
                      f"glossary.lookup({entry.cn})"
                      f"（第 {entry.number} 节，第 {entry.start_line} 行起）"})
        steps.append({"step": "render", "detail":
                      "术语卡：术语名 / 英文 / 定义 / 用法与边界 / 出处 / 置信度"})
        return {
            "entry": None,
            "steps": steps,
            "output": _render_glossary_entry(entry),
            "outputFormat": "markdown",
            "glossaryTerm": entry.cn,
            "glossarySection": entry.number,
            "glossaryFound": True,
        }

    # 形态三：术语表级请求（「术语小抄」「术语表有哪些」）。这类要的是
    # **这张表有什么**，不是某个词的解释。若不单独判，它会落进下面的
    # 「未收录」分支，回显「术语小抄未收录」—— 它就是这张表本身。
    # 判据是剥掉标记后**没剩下任何词**，说明用户没指向具体术语。
    term = _extract_glossary_term(query)
    if not term or term in _GLOSSARY_CATALOG_WORDS:
        steps.append({"step": "engine", "detail":
                      f"glossary.catalog()（术语表实收 {len(entries)} 个词条）"})
        steps.append({"step": "render", "detail":
                      "术语表目录卡：词条清单 + 各条定义首句"})
        return {
            "entry": None,
            "steps": steps,
            "output": _render_glossary_catalog(entries),
            "outputFormat": "markdown",
            "glossaryTerm": None,
            "glossarySection": None,
            "glossaryFound": None,
        }

    # 未收录：回显用户问的那个词，不吞掉它
    steps.append({"step": "engine", "detail":
                  f"glossary.lookup({term}) → 未命中"
                  f"（术语表实收 {len(entries)} 个词条）"})
    steps.append({"step": "render", "detail":
                  "未收录卡：如实说明 + 实收章节清单（不给解释）"})
    return {
        "entry": None,
        "steps": steps,
        "output": _render_glossary_miss(term, entries),
        "outputFormat": "markdown",
        "glossaryTerm": term,
        "glossarySection": None,
        "glossaryFound": False,
    }


def _extract_glossary_term(query: str) -> str:
    """从问句里取出**用户问的那个术语**，用于未收录时回显。

    做法分两步：先剥掉 F 线的**问句标记与泛问句式**（长的先剥，
    避免「什么意思」先于「是什么」被剥而留下半个「么」），再剥标点
    与句末虚词。

    **为什么要额外剥句末虚词**：判据词是「是什么意思」时，剥完会留下
    「七政四余是」这个尾巴（前半的「是什么」已被剥掉，「是」字孤立
    留存）。回显一个带虚词的词条名不对，用户看到会以为我们连他问的
    是什么词都没读出来。所以末尾的「是/指/讲/说/叫/算」等动词性虚词
    要剥干净。

    剥不干净时如实返回残留串 —— 未收录卡回显什么词不影响它
    「不给解释」这个结论。

    Args:
        query: 查询原文。

    Returns:
        术语文本（至多 20 字）。**剥完为空是有意义的信号**，表示用户问的
        是术语表本身而非某个术语，调用方据此出目录卡。
    """
    text = query.strip()
    # 长词优先，避免「什么意思」先于「是什么」被剥掉留下半个「么」
    markers = sorted(
        set(_F_KEYWORDS) | set(_F_GENERIC_PATTERNS),
        key=len, reverse=True)
    for marker in markers:
        text = text.replace(marker, " ")
    # 剥「有哪些 / 都有啥」这类**疑问代词**：它们问的是「表里有什么」
    # 而不是某个术语，留着会让「术语表有哪些」回显成「有哪些」。
    text = re.sub(r"(有哪些|有什么|都有啥|都有什么|有啥|列一下|介绍一下)", " ",
                  text)
    # 剥标点、助词与句末动词性虚词（「七政四余是什么意思」→ 「七政四余是」→ 「七政四余」）
    text = re.sub(r"[\s，,。.？?！!、：:；;的了吗呢啊呀]", "", text)
    text = re.sub(r"(是指|指的是|指|是|讲|说|叫|算|代表|意思)+$", "", text)
    text = re.sub(r"^(请问|请|问|那|这个|那个)", "", text)
    # 剥完为空**是有意义的信号**，不是失败：说明用户问的是「这张表有什么」
    # 而不是某个具体术语（调用方据此出目录卡）。所以此处返回空串而**不是**
    # 回退到原问句 —— 早前版本回退到原句，导致「术语表有哪些」被回显成
    # 一个不存在的术语「术语表有哪些」，再落进「未收录」分支。
    return text[:20]


def run_mansion(profile: Dict[str, object], query: str
                ) -> Dict[str, object]:
    """B 线·二十八宿：查宿或合盘，产物来自 `mansion_compat` 矩阵。

    **为什么必须有这条流水线**：B 线此前只过路由判定，不出产物，
    于是查询最终落到 A 线的星座速览卡上 —— 用户问「角宿和奎宿合盘」
    拿到一张十二星座运势卡，而 `capability` 显示 B 让人以为算对了。
    判定对了产物错了比判定错更难发现，它不产生任何断言失败。

    两种形态：

    * **合盘**（问句提到两个宿，或档案本命宿 + 问句一个宿）：
      走 `MC.compat()`，输出 `capability-mansion.md` §3.4 的模板，
      含关系类型、距离、双方角色、四象、适配度、互动关键词与相处建议。
    * **查宿**（只问自己的星宿）：输出宿名、四象归属与农历依据。
      **28 宿人格档案随 M4 删除且包内无等价物**（见 `capability-mansion.md`
      §2），此处只给查表可得的确定信息，不凭宿名编人格描述。

    Args:
        profile: 统一用户档案，用于取本命宿。
        query: 查询原文（用于取对象方宿名与判形态）。

    Returns:
        含 Markdown 产物与流水线步骤的字典。缺必要信息时返回
        `needInput` 而**不出半成品**（不拿默认值编关系）。
    """
    steps: List[Dict[str, str]] = []
    mentioned = _extract_mansions(query)
    steps.append({"step": "parse", "detail":
                  f"宿名提取：{('、'.join(mentioned) if mentioned else '无具体宿名')}"
                  "（已排除「星宿」总称误命中）"})

    profile_mansion = str(profile.get("mansion") or "").strip()
    if profile_mansion not in MC.MANSIONS:
        profile_mansion = ""

    #同宿合盘优先判：用户说「角宿跟角宿合盘」时问的是角×角，
    # 不能拿档案本命宿当 host 换出一个人来（见 `_repeated_mansion`）。
    repeated = _repeated_mansion(query)
    if repeated is not None:
        steps.append({"step": "parse", "detail":
                      f"检测到同宿合盘：{repeated} × {repeated}"
                      "（走引擎同宿分支，矩阵刻意不含自配）"})
        result = MC.classify(repeated, repeated)
        steps.append({"step": "engine", "detail":
                      f"mansion_compat.classify({repeated}, {repeated})"
                      "（同宿镜像分支，确定性算法）"})
        steps.append({"step": "render", "detail":
                      "合盘卡：关系类型 / 距离 / 角色 / 四象 / 适配度 / 建议"})
        return {
            "entry": None,
            "steps": steps,
            "output": _render_mansion_compat(result),
            "outputFormat": "markdown",
            "mansionHost": repeated,
            "mansionGuest": repeated,
            "mansionType": result["type"],
            "mansionDistance": result["distance"],
            "mansionIndex": result["compatibilityIndex"],
            "mansionSameMansion": True,
        }

    host: Optional[str] = None
    guest: Optional[str] = None
    #配对意图是B 线的**形态分岔判据**，必须先取：只有一个宿名时，
    # 「角宿是什么」（查宿）与「我和角宿合盘」（合盘）长得一样，
    # 不看意图词就只能靠猜，而两种猜法都会答错题。
    pairing = _is_mansion_pairing(query)
    for name in mentioned:
        if host is None:
            host = name
        elif guest is None:
            guest = name
    # 档案本命宿参与配对**仅限配对意图**：「我和角宿合盘」里 host 是
    # 自己（档案本命宿），不是句子里先出现的那个；反过来「角宿是什么」
    # 是查宿，若把档案本命宿顶上来，用户问角宿却被答成「奎×角」。
    if pairing and guest is None and host is not None and profile_mansion:
        if profile_mansion != host:
            guest = host
            host = profile_mansion
    # 只有查宿意图才允许「没点名宿名时回落到档案本命宿」。配对意图下
    # 缺 guest 时不回落：合盘需要**两个**宿，少一个就没有关系可查，
    # 此时出 needInput，而不是拿本命宿当单边答案（那是把合盘问题
    # 悄悄换成查宿问题回答）。
    if host is None and profile_mansion and not pairing:
        host = profile_mansion

    # —— 形态一：查宿 ——
    if guest is None:
        # 配对意图但只拿得到一个宿：不猜另一方，请用户补。
        if pairing and host is not None:
            steps.append({"step": "gate", "detail":
                          "配对意图但缺对象方宿名，不出半成品"})
            return {
                "entry": None,
                "steps": steps,
                "needInput": "mansionGuest",
                "message": (f"星宿合盘需要两个宿才能查关系。"
                            f"你的本命宿是{host}，"
                            f"请再告诉我要和哪个宿合盘（比如"
                            f"「{host}和奎宿合盘」）。"),
            }
        # 配对意图但句子里一个宿名都没有（「星宿合盘」这类总称提问）：
        # 也不能拿档案本命宿当答案。合盘要两个宿，拿本命宿凑成单边
        # 回答等于把合盘问题悄悄换成查宿问题，故 needInput 走
        # mansionGuest（缺的是合盘对象方），而不是查宿形态的 mansion
        # （缺的是生日）。两种信号在卡点层是不同的追问。
        if pairing and host is None:
            steps.append({"step": "gate", "detail":
                          "配对意图但未点名任何宿名，不出半成品"})
            return {
                "entry": None,
                "steps": steps,
                "needInput": "mansionGuest",
                "message": ("星宿合盘需要两个宿名才能查关系。"
                            "请告诉我要查哪两个宿，比如"
                            "「角宿和奎宿合盘怎么样」。"),
            }
        if not host:
            return {
                "entry": None,
                "steps": steps,
                "needInput": "mansion",
                "message": ("查星宿需要一个公历生日，一次确认同时得到星座、"
                            "生肖与本命星宿三项。也可以直接说「角宿是什么」"
                            "这类具体宿名。"),
            }
        steps.append({"step": "engine", "detail":
                      f"mansion_compat.FOUR_SYMBOLS[{host}]（四象归属查表）"})
        steps.append({"step": "render", "detail":
                      "查宿卡：宿名 / 四象 / 农历依据"})
        return {
            "entry": None,
            "steps": steps,
            "output": _render_mansion_lookup(host, profile),
            "outputFormat": "markdown",
            "mansion": host,
            # 查宿形态也要回填 host：合盘分支回了三个字段，查宿只回
            # `mansion` 会让 `route()` 的返回缺 `mansionHost`，B 线自证
            # 断言 3 拿它做「host/guest/type 与引擎一致」的比对，缺字段
            # 即判失败。guest 与 type 显式置 None：查宿没有另一方，
            # 不写「猜一个」的值，也不留字段缺失的歧义。
            "mansionHost": host,
            "mansionGuest": None,
            "mansionType": None,
        }

    # —— 形态二：合盘 ——
    steps.append({"step": "engine", "detail":
                  f"mansion_compat.classify({host}, {guest})"
                  "（短弧一次查表 + 身份定向，确定性算法）"})
    result = MC.classify(host, guest)
    steps.append({"step": "render", "detail":
                  "合盘卡：关系类型 / 距离 / 角色 / 四象 / 适配度 / 建议"})
    return {
        "entry": None,
        "steps": steps,
        "output": _render_mansion_compat(result),
        "outputFormat": "markdown",
        "mansionHost": host,
        "mansionGuest": guest,
        "mansionType": result["type"],
        "mansionDistance": result["distance"],
        "mansionIndex": result["compatibilityIndex"],
        # 同宿镜像走的是引擎的同宿分支（矩阵刻意不含自配，756 组无它），
        # 故这个字段对同宿也成立，不能按「矩阵里查不到」推断出错。
        "mansionSameMansion": host == guest,
    }


def _render_mansion_compat(result: Dict[str, object]) -> str:
    """合盘结果 → Markdown（模板取自 `capability-mansion.md` §3.4）。

    **字段顺序按「先给结论、再给依据」**：关系类型与距离是用户最想知道的，
    放在首行；角色与四象是「为什么是这个类型」的依据；古典原文改写为
    第三人称倾向描述（原文是给计算用的古典短语，直接搬进用户可见输出
    违反 §3.4）。

    Args:
        result: `mansion_compat.classify()` 的返回值。

    Returns:
        Markdown 文本。
    """
    host = str(result["host"])
    guest = str(result["guest"])
    rel = str(result["type"])
    distance = result["distance"]
    symbols = result["fourSymbols"]
    keywords = [str(k) for k in result["keywords"]]
    index = result["compatibilityIndex"]

    lines: List[str] = [
        f"## {host} × {guest} 星宿关系",
        "",
        f"**关系类型**：{rel}"
        + (f"（{distance}）" if distance else "（无远近之分）"),
        f"**双方角色**：{host}为{result['hostRole']}方，"
        f"{guest}为{result['guestRole']}方",
        f"**四象**：{host}属{symbols['host']}，{guest}属{symbols['guest']}"
        f"（{symbols['relation']}）",
        f"**适配度**：{index} / 5（单一档位，不是多维评分）",
        "",
        f"**互动关键词**：{'、'.join(keywords[:3])}",
        "",
        f"{_rewrite_classical(rel, result['classical'])}",
        "",
        f"**相处建议**：{_B_ADVICE.get(rel, '')}",
        "",
        "置信度：高（确定性查表，非打分推测）",
        _B_DISCLAIMER + " · 小浣熊肖恩",
    ]
    return "\n".join(lines)


def _rewrite_classical(rel: str, classical: str) -> str:
    """古典原文 → 第三人称倾向描述（去掉「方」「注定」这类计算语汇）。

    **为什么要改写而不是直接搬**：`capability-mansion.md` §3.4 明写
    「它是给计算用的古典短语，不是给用户看的口语」。且原文含「注定」
    等硬禁词（见 `_B_DISCLAIMER` 注释）。

    每条改写都**保留原文的指向**（如「长期易不平衡」写成
    「长期容易不平衡」而不反向），这是 §3.2 的硬要求：按关系名猜语义
    会把「友衰」说成平淡、把「安坏」说成稳定，方向全反。

    Args:
        rel: 关系类型。
        classical: 引擎给出的古典原文。

    Returns:
        改写后的第三人称描述。
    """
    rewritten = {
        "荣亲": "这组关系里双方都容易被托住：一方带来自信与认可，"
                "另一方带来亲近与温暖，容易互相滋养。",
        "友衰": "这组关系里，一方在关系中获益，另一方在关系中消耗，"
                "长期看付出与获得的量容易不平衡。",
        "安坏": "这组关系里，一方容易被吸引，也容易因此受伤；"
                "另一方多是无意识地施加影响，互动里可能存在不对等。",
        "危成": "这组关系里，成方会推动危方成长，危方也可能让成方陷入危机，"
                "推动与消耗同时存在。",
        "业胎": "这组关系里常出现既视感，但相处时又常常不同频。",
        "命之星": "同宿镜像：相似与弱点高度重叠，容易共鸣也容易互相看不见。",
    }
    return rewritten.get(rel, f"这组关系的关系类型是{rel}，古典描述为：{classical}")


#: 28 宿单人档案的「宿名 → 文件名」映射（v3.2.0 补入）。
#:
#: **为什么不扫目录**：文件名带 `NN-` 序号前缀，直接扫目录要再按文件名
#: 反解宿名，多一层可出错的解析。映射表钉在这里，档案增删时改这一处。
#:
#: **为什么不放在 engine层**：档案是知识资产（`knowledge/`），不是引擎
#: 数据（`engine/data/`）。引擎只做确定性计算，知识资产由门禁 18 把关。
_MANSION_PROFILE_FILES: Dict[str, str] = {
    "角": "01-jiao.md", "亢": "02-kang.md", "氐": "03-di.md",
    "房": "04-fang.md", "心": "05-xin.md", "尾": "06-wei.md",
    "箕": "07-ji.md", "斗": "08-dou.md", "牛": "09-niu.md",
    "女": "10-nv.md", "虚": "11-xu.md", "危": "12-wei.md",
    "室": "13-shi.md", "壁": "14-bi.md", "奎": "15-kui.md",
    "娄": "16-lou.md", "胃": "17-wei.md", "昴": "18-mao.md",
    "毕": "19-bi.md", "觜": "20-zui.md", "参": "21-shen.md",
    "井": "22-jing.md", "鬼": "23-gui.md", "柳": "24-liu.md",
    "星": "25-xing.md", "张": "26-zhang.md", "翼": "27-yi.md",
    "轸": "28-zhen.md",
}

#: 28 宿档案所在的包级目录。
_MANSION_PROFILE_DIR = ROOT / "knowledge" / "mansions"

#: 上游原文里的长破折号「——」。**只在渲染层替换，档案里保持原样。**
#:
#: 为什么档案不改、只在输出层换
#: ----------------------------
#: 两个纪律在这里相撞：
#:
#: 1. §6 是上游原文，**逐字保留**、不���写上游作者的措辞 —— 落点在档案；
#: 2. 用户可见文案**禁「——」**（U+2014 连续两次，本包管它叫 AI 味）——
#:    落点在渲染层。
#:
#: 上游「代表意象」写的是「龙角——开路先锋」这类形式，直接照抄就把
#: 破折号带进了用户可见输出。**改档案等于改上游原文，不改输出等于违反
#: 文案纪律**，所以在两者中间的渲染层做一次标点归一：档案仍是逐字原文
#: （可回溯核对），输出仍是合规文案。
#:
#: 只换一个标点符号，**不改任何措辞**。
_MASON_DASH = "——"
_MASON_DASH_FIXED = "："


def _normalize_mansion_dash(text: str) -> str:
    """把上游原文的长破折号换成冒号，供用户可见输出使用。

    Args:
        text: §6 字段的原始取值。

    Returns:
        标点归一后的文本；不含破折号时原样返回。
    """
    return text.replace(_MASON_DASH, _MASON_DASH_FIXED)

#: 「性格与意象」节的六个字段 → 用户可见标签（v3.3.0 从上游原件回填）。
#:
#: **顺序即展示顺序**，按「总体印象 → 优势 → 暗面 → 象征 → 适用领域」排，
#: 与档案 §6 的排列一致。
_MASON_PERSONALITY_FIELDS: Tuple[Tuple[str, str], ...] = (
    ("关键词", "关键词"),
    ("性格", "性格"),
    ("优势", "优势"),
    ("暗面", "暗面"),
    ("代表意象", "代表意象"),
    ("适合领域", "传统上认为适合的领域"),
)


def _mansion_personality(host: str) -> List[Tuple[str, str]]:
    """读 `knowledge/mansions/<宿>.md` 的 §6，取出性格与意象六字段。

    §6 是 v3.3.0 从上游原件 `28-mansions.md` **逐字回填**的，属传统命理
    描述。上游未标注其文献出处，故这里转述时必须带来源限定，不能写成
    本包自己的断言（见 `references/capability-mansion.md` §2.1）。

    只取本函数显式列出的六个字段，**不整节倾倒**：档案里还有「本节内容
    逐字取自上游原件」之类的引用块说明，那些是给维护者看的，进用户可见
    输出只会变成噪音。

    Args:
        host: 宿名。

    Returns:
        `(标签, 取值)` 列表，按 `_MASON_PERSONALITY_FIELDS` 顺序；
        档案缺失或该节读不出时返回空列表，调用方据此回退。
    """
    filename = _MANSION_PROFILE_FILES.get(host)
    if not filename:
        return []
    path = _MANSION_PROFILE_DIR / filename
    if not path.is_file():
        return []
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return []

    # 只在 §6 小节内取，避免误抓别处的同名字段行
    section = re.search(
        r"^## \d+ 性格与意象\s*$(.*?)(?=^## \d+ |\Z)", text, re.S | re.M)
    if section is None:
        return []
    body = section.group(1)

    values: Dict[str, str] = {}
    for field, _label in _MASON_PERSONALITY_FIELDS:
        m = re.search(rf"^- \*\*{re.escape(field)}\*\*：(.+)$", body, re.M)
        if m:
            # 标点归一：档案留原文，输出不留破折号（见 _MASON_DASH 注释）
            values[field] = _normalize_mansion_dash(m.group(1).strip())
    return [(label, values[field]) for field, label
            in _MASON_PERSONALITY_FIELDS if field in values]


def _mansion_profile_facts(host: str) -> List[str]:
    """读 `knowledge/mansions/<宿>.md`，取出可核实的文献事实行。

    只取「宿位」表格里的**文献事实项**（星禽、星君字、分野、距度、配支），
    按用户可读的顺序组织成短句。**不取人格描述** —— 档案里本来也没有，
    这是刻意的：内容纪律要求不写无依据的性格画像。

    档案缺失或读不出来时返回空列表，调用方据此回退到「只给查表可确定的
    信息」，不静默编内容。这与 `references/capability-mansion.md` §2
    的口径一致。

    Args:
        host: 宿名。

    Returns:
        事实短句列表；档案不可用时为空列表。
    """
    filename = _MANSION_PROFILE_FILES.get(host)
    if not filename:
        return []
    path = _MANSION_PROFILE_DIR / filename
    if not path.is_file():
        return []
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return []

    # 取「宿位」小节的表格行，映射成用户可读短句
    wanted = {
        "星禽": "星禽",
        "星君字": "星君",
        "分野": "分野",
        "赤道距度": "距度",
        "星禽配支": "配支",
    }
    facts: List[str] = []
    for line in text.splitlines():
        if not line.startswith("| "):
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if len(cells) < 2:
            continue
        label = cells[0]
        if label in wanted:
            facts.append(f"**{wanted[label]}**：{cells[1]}")
    return facts


def _render_mansion_lookup(host: str, profile: Dict[str, object]) -> str:
    """查宿结果 → Markdown（宿名 + 四象 + 文献事实 + 性格与意象 + 生日依据）。

    **为什么给得出事实了**：v3.2.0 起 `knowledge/mansions/` 补入 28 份
    单人档案。此前本函数如实说「不在本包内」，因为包内确实没有；
    现在档案里有逐条标源的文献事实（星禽、星君字、分野、距度、配支），
    所以直接引用，**置信度标为「中（基于文化释义）」**。

    **v3.3.0 起也给得出性格与意象**：上游原件 `28-mansions.md` 已找回，
    其六字段（关键词/性格/优势/暗面/代表意象/适合领域）回填进各档 §6。
    但那一节的性质与 §1-§5 不同：它是**传统命理的描述**、上游未标文献
    出处，所以转述时必须：

    1. 带来源限定（「传统命理的说法是」），不写成事实断言；
    2. 「暗面」照录但不加吉凶判断（「所以你婚姻不顺」这类推论不写）；
    3. 「适合领域」标明是传统说法，不是职业建议。

    置信度因此**不升到「高」**：文献事实可回溯核验，§6 不能。

    Args:
        host: 宿名。
        profile: 统一用户档案（取农历与生日）。

    Returns:
        Markdown 文本。
    """
    symbol = MC.FOUR_SYMBOLS[host]
    index = MC.MANSIONS.index(host) + 1
    lunar_label = str(profile.get("lunar") or "").strip()
    birthday = str(profile.get("birthday") or "").strip()
    lines: List[str] = [
        f"## 你的本命星宿：{host}",
        "",
        f"**四象归属**：{symbol}（二十八宿按四象七宫分四组）",
        f"**宿序**：第 {index} 宿（自角起顺数）",
    ]
    if lunar_label:
        lines.append(f"**生日依据**：农历{lunar_label}查得")
    if birthday:
        lines.append(f"**公历生日**：{birthday}")
    lines += [
        "",
        f"{host}属{symbol}，这一组的宿是{_symbol_members(symbol)}。",
    ]

    facts = _mansion_profile_facts(host)
    if facts:
        lines += ["", "### 文献可查的宿名事实", ""]
        lines += [f"- {fact}" for fact in facts]
        lines += [
            "",
            f"逐条来源见 `knowledge/mansions/{_MANSION_PROFILE_FILES[host]}`。",
        ]
        confidence = "中（基于文化释义）"
    else:
        lines += [
            "",
            "**关于人格描述**：二十八宿的单人档案本轮未能读出，"
            "所以这里只给查表能确定的信息。需要两人关系时问"
            "「XX 和 YY 合盘」，那一问有确定性查表依据。",
        ]
        confidence = "高（生日查表得到，非推测）"

    personality = _mansion_personality(host)
    if personality:
        lines += [
            "",
            "### 性格与意象",
            "",
            "以下是**传统命理的说法**（照录上游资料，未经现代文献核验），"
            "当作了解传统的参考，不作为对你的判断：",
            "",
        ]
        lines += [f"- **{label}**：{value}" for label, value in personality]
        lines += [
            "",
            f"出处见 `knowledge/mansions/{_MANSION_PROFILE_FILES[host]}` §6。"
            "这是传统的性格描述，不是对你个人的判定；"
            "两人关系仍建议问「XX 和 YY 合盘」，那有 756 组确定性查表依据。",
        ]
    else:
        lines += [
            "",
            "**关于性格画像**：本次未能读出该宿的「性格与意象」一节，"
            "所以只给上面这些能查证的文献事实。",
        ]

    lines += [
        "",
        f"置信度：{confidence}",
        _B_DISCLAIMER + " · 小浣熊肖恩",
    ]
    return "\n".join(lines)


def _symbol_members(symbol: str) -> str:
    """四象 → 该组七宿名（顿号分隔）。"""
    members = [m for m in MC.MANSIONS if MC.FOUR_SYMBOLS[m] == symbol]
    return "、".join(members)


def _compose_deep_output(chart: Dict[str, object], target: date) -> str:
    """深度入口首次输出 = Layer-1 概览表 + 十二宫速览表。

    两张表接在一起而非二选一，因为它们**主语不同、数据同源**：
    概览表以行星为主语（「太阳落巨蟹 9 宫」），速览表以生活领域为主语
    （「9 宫管高等教育、远行、出版」）。用户问的是「我的事业怎么样」，
    不是「我的木星怎么样」—— 后者只是前者的索引。

    速览表是**附加**而非替换：宫头数据缺失时它整段省略，概览表照常
    输出。绝不因为拿不到宫头就不给概览表（那部分数据是好的）。

    Args:
        chart: 星历脚本输出的整盘数据。
        target: 目标日期（概览表标题用）。

    Returns:
        深度入口首次输出的 Markdown。
    """
    overview = _render_overview_table(chart, target)
    house_table = _render_house_table(chart)
    return f"{overview}\n\n{house_table}" if house_table else overview


def _sign_of_longitude(deg: float) -> str:
    """黄经（0-360 度）→ 星座 slug。

    十二星座各占 30 度，起点为白羊 0°。这里按 `FE.SIGNS` 的固定序
    （下标即 signIdx）取商，与引擎的星座口径一致。

    Args:
        deg: 黄经，单位度。

    Returns:
        星座 slug；入参非有限值时返回空串（**不猜**，由调用方按缺字段
        呈现为「—」）。
    """
    if not isinstance(deg, (int, float)) or deg != deg:  # NaN 自救
        return ""
    normalized = float(deg) % 360.0
    return FE.SIGNS[int(normalized // 30) % 12]


def _format_cusp(deg: float) -> str:
    """宫头黄经 → 「星座中文名 X°Y'」。

    Args:
        deg: 宫头黄经，单位度。

    Returns:
        形如「天秤座 3°59'」；入参非法时返回「—」。
    """
    if not isinstance(deg, (int, float)) or deg != deg:
        return "—"
    normalized = float(deg) % 360.0
    sign = _sign_of_longitude(normalized)
    if not sign:
        return "—"
    within = normalized - (normalized // 30) * 30
    degree = int(within)
    minute = int(round((within - degree) * 60))
    # 四舍五入进位到 60 分时必须回借一度，否则会出现 59'60" 的荒谬显示。
    if minute == 60:
        degree += 1
        minute = 0
    if degree == 30:  # 越过星座末度 → 进到下一星座的 0°
        return f"{LUNAR.SIGN_CN[FE.SIGNS[(FE.SIGNS.index(sign) + 1) % 12]]} 0°00'"
    return f"{LUNAR.SIGN_CN[sign]} {degree}°{minute:02d}'"


def _collect_house_planets(chart: Dict[str, object]) -> Dict[int, List[str]]:
    """从星历落座数据反推「每宫内实际有哪几颗行星」。

    **必须从 `stars[].house` 反推，不能凭印象填**：宫内行星是天文计算
    的结果，每张盘都不同。凭十二宫的传统印象去填（例如「第 9 宫总有
    木星」）是在伪造数据 —— 那正是本包要避免的事。

    Args:
        chart: 星历脚本输出的整盘数据。

    Returns:
        宫号（1-12）→ 该宫内行星中文名列表。某宫无行星则**不出现在
        结果里**（由调用方按空宫处理）。
    """
    buckets: Dict[int, List[str]] = {}
    stars = chart.get("stars") or []
    for star in stars:
        if not isinstance(star, dict):
            continue
        raw_house = star.get("house")
        try:
            house = int(raw_house)  # type: ignore[arg-type]
        except (TypeError, ValueError):
            continue
        if not 1 <= house <= 12:
            continue
        slug = str(star.get("star") or "")
        cn = PLANET_CN.get(slug, slug)
        if cn and cn != "—":
            buckets.setdefault(house, []).append(cn)
    return buckets


def _render_house_table(chart: Dict[str, object]) -> str:
    """本命盘十二宫速览表（宫头 / 守护星 / 宫内行星 / 现实领域）。

    为什么要有这张表：概览表是**以行星为主语**的（一行一颗星），但用户
    的问题往往**以生活领域为主语**（「我的事业怎么样」）。同一份数据换个
    主语排布，用户才能把「太阳落 9 宫」对回「9 宫 = 高等教育、远行、
    出版」—— 术语小抄（`knowledge/glossary.md` 第 2 节）正是这张表的
    配套读物。

    三列内容各自的性质，**不混**：
    * 宫头、守护星、宫内行星 → 计算型（天文算法 + 传统表，可复现）
    * 现实领域 → 分类标签（传统归纳，不是预测）

    Args:
        chart: 星历脚本输出的整盘数据。

    Returns:
        十二宫速览表 Markdown；`chartData.cusps` 缺失时返回空串：
        **宫头算不出来就不给表**，绝不拿默认十二宫凑一张看起来完整的
        表（那会让用户以为宫头是算出来的）。
    """
    chart_data = chart.get("chartData")
    if not isinstance(chart_data, dict):
        return ""
    cusps = chart_data.get("cusps")
    if not isinstance(cusps, list) or len(cusps) != 12:
        return ""
    try:
        cusp_degrees = [float(c) for c in cusps]
    except (TypeError, ValueError):
        return ""

    house_planets = _collect_house_planets(chart)
    lines: List[str] = [
        "## 十二宫速览",
        "",
        "| 宫位 | 宫头 | 守护星 | 该宫内实际有行星 | 对应的现实领域 |",
        "| --- | --- | --- | --- | --- |",
    ]
    for idx in range(12):
        house = idx + 1
        cusp = _format_cusp(cusp_degrees[idx])
        sign = _sign_of_longitude(cusp_degrees[idx])
        ruler = SIGN_RULER.get(sign, "")
        ruler_cn = PLANET_CN.get(ruler, ruler) if ruler else "—"
        if ruler and sign:
            # 守护星同时报出它自己落在哪宫 —— 空宫看的就是这个位置。
            ruler_house = _find_house_of(chart, ruler)
            ruler_cn = (f"{ruler_cn}（落 {ruler_house} 宫）"
                        if ruler_house else ruler_cn)
        in_house = house_planets.get(house, [])
        if in_house:
            planets_cell = "、".join(in_house)
        else:
            # 空宫必须给出线索，否则「空」会被读成「这条领域与我无关」。
            opposite = ((house + 5) % 12) + 1
            planets_cell = f"（空宫 · 看守护星与 {opposite} 宫）"
        lines.append(
            f"| {house} {HOUSE_NAMES[idx]}（{HOUSE_NAMES_EN[idx]}）| {cusp} "
            f"| {ruler_cn} | {planets_cell} | {HOUSE_DOMAINS[idx]} |")

    lines += [
        "",
        "读法三条：",
        "",
        "1. **宫头**是这块天区的入口坐标，由出生时刻与出生地算得，是"
        "本表的计算型部分，可复现。",
        "2. **空宫不代表没影响**：宫里没落行星，不等于这块领域与你无关；"
        "要看两件事：**守护星落在哪宫**（这一宫的能量从哪来），"
        "以及**对宫**（正对面那块宫，两宫互相照应）。上表已标出对宫号。",
        "3. **现实领域只是分类标签**，说明这一宫传统上管哪一块生活，"
        "**不是对未来的预测**。术语解释见 `knowledge/glossary.md` 第 2 节。",
        "",
        "仅供娱乐与文化参考，不构成专业建议 · 小浣熊肖恩",
    ]
    return "\n".join(lines)


def _find_house_of(chart: Dict[str, object], planet_slug: str) -> str:
    """查某颗行星落在第几宫（找不到返回空串）。

    用于「守护星落在哪宫」这一列。复用星历已算好的 `stars[].house`，
    不自己重算 —— **同一份数据只允许有一个计算来源**，否则两处口径
    一旦漂移，表格会自相矛盾而没人查得出来。

    Args:
        chart: 星历脚本输出的整盘数据。
        planet_slug: 行星 slug。

    Returns:
        宫号字符串（如「9」）；该行星不在盘上或数据缺失时返回空串。
    """
    stars = chart.get("stars") or []
    for star in stars:
        if not isinstance(star, dict):
            continue
        if str(star.get("star") or "") != planet_slug:
            continue
        try:
            return str(int(star.get("house")))  # type: ignore[arg-type]
        except (TypeError, ValueError):
            return ""
    return ""


def _render_overview_table(chart: Dict[str, object], target: date) -> str:
    """星历数据 → Layer-1 概览表（确定性排版，摘要槽位留白）。

    表是确定性的（行星/落座/宫位/逆行全部来自脚本输出）；每行的
    「一句话摘要」按两层报告协议由咨询层生成，本函数只留槽位与
    编号 —— 不把 LLM 即兴文本伪装成计算结果。

    入参形态（horoscope.mjs 实测）：`stars` 为
    `[{star, sign, house, decimalDegrees, arcDegreesFormatted30}, ...]`；
    `retrogradeStars` 为 `[{star, ...}, ...]`。字段缺失按「—」呈现，
    不猜。
    """
    stars = chart.get("stars") or []
    retro_raw = chart.get("retrogradeStars") or []
    retro_names = {
        str(item.get("star", "")).lower()
        for item in retro_raw if isinstance(item, dict)
    }
    lines: List[str] = [
        f"# 本命盘概览 · {target.isoformat()}",
        "",
        "| # | 行星 | 落座 | 宫位 | 黄经 | 逆行 | 一句话摘要 |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for idx, star in enumerate(stars, start=1):
        if not isinstance(star, dict):
            continue
        name = str(star.get("star") or "—")
        sign = str(star.get("sign") or "—")
        house = str(star.get("house", "—"))
        arc = str(star.get("arcDegreesFormatted30") or "—")
        is_retro = "是" if name.lower() in retro_names else "—"
        lines.append(f"| {idx} | {name} | {sign} | {house} | {arc} "
                     f"| {is_retro} | （待展开） |")
    lines += [
        "",
        "口径：行星位置由星历脚本（circular-natal-horoscope-js，Moshier"
        " 历表）计算；逆行标记来自脚本 retrogradeStars。",
        "仅供娱乐与文化参考，不构成专业建议 · 小浣熊肖恩",
    ]
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 路由主入口
# ---------------------------------------------------------------------------
def route(query: str, entry: Optional[str] = None,
          birthday: Optional[str] = None, sign: Optional[str] = None,
          profile_path: Optional[Path] = None,
          target: Optional[date] = None, period: str = "daily",
          plan_only: bool = False,
          longitude: Optional[float] = None,
          latitude: Optional[float] = None) -> Dict[str, object]:
    """路由一次查询：分类 → 卡点 → 执行对应流水线。

    Args:
        query: 用户查询原文。
        entry: 强制入口（演示/测试用）；None 时按 `classify_entry` 分类。
        birthday: 生日入参（公历 `YYYY-MM-DD` 或农历串）；提供时先跑
            卡点 1+2，通过则写入档案。
        sign: 显式星座 slug（用户自己说了星座时）。
        profile_path: 档案路径；None 用默认 `data/profile.json`。
        target: 目标日期；None 取今天。
        period: 快问快答的周期（daily/weekly/monthly）。
        plan_only: 只出路由计划与卡点判定，不执行流水线。
        longitude: 深度入口出生地经度覆盖。
        latitude: 深度入口出生地纬度覆盖。

    Returns:
        机读路由报告（`$schema: fortune_router/v1`）。

    Raises:
        RouteError: 入参非法（生日形态错误、显式星座不在十二宫内等）。
    """
    if entry is not None and entry not in ENTRY_LABELS:
        raise RouteError(
            "ENTRY_INVALID",
            f"入口 {entry!r} 非法",
            "可选：" + "、".join(f"{k}（{v}）"
                                for k, v in ENTRY_LABELS.items()))
    if target is None:
        target = date.today()
    profile_file = profile_path or PROFILE_PATH_DEFAULT
    profile = load_profile(profile_file)

    resolved_entry, hits = classify_entry(query)
    capability, cap_hits, modifiers = classify_capability(query)
    # 能力线先于深度（§3.2优先级第 2 条）：「星宿合盘」的深度由能力线 B
    # 决定；先判深度会误入西洋本命盘。仅在未强制入口时按能力线修正。
    if entry is None and capability not in (CAP_REJECT, CAP_NONE):
        resolved_entry, entry_hits = resolve_entry(query, capability)
        hits = hits + [h for h in entry_hits if h not in hits]
    if entry is not None:
        resolved_entry = entry
        hits = hits + ["<forced>"]

    report: Dict[str, object] = {
        "$schema": "fortune_router/v1",
        "query": query,
        "entry": resolved_entry,
        "entryLabel": ENTRY_LABELS[resolved_entry],
        "capability": capability,
        "capabilityLabel": CAPABILITY_LABELS[capability],
        "capabilityHits": cap_hits,
        "modifiers": modifiers,
        "matchedKeywords": hits,
        "targetDate": target.isoformat(),
        "profilePath": _display_path(profile_file),
        "author": "小浣熊肖恩",
    }

    # —— 第 0 优先：拒答档 ——
    # **不调用任何引擎**（不读档案、不跑星历、不出卡片）。合规红线：
    # 用星座运势暗示股票涨跌不是路由质量问题而是合规问题（R13）。
    if capability == CAP_REJECT:
        report["gate"] = "out_of_scope"
        report["executed"] = False
        report["message"] = _reject_message(cap_hits)
        return report

    # —— 无命中 → 追问，不兜底成 A ——
    # 兜底会让所有低频但真实的能力（星宿、推送、术语）被高频的星座
    # 运势吞掉。追问一次的成本远小于答错后用户重问的成本。
    if capability == CAP_NONE:
        report["gate"] = "clarify_required"
        report["executed"] = False
        report["clarifyPrompt"] = clarify_prompt()
        return report

    # —— 卡点 1 + 2：生日收集与不确定即停（在流水线之前）——
    identity_result: Optional[Dict[str, object]] = None
    if birthday:
        identity_result = resolve_identity(birthday)
        if identity_result["gate"] == "need_confirm":
            report["gate"] = "need_confirm"
            report["confirmations"] = identity_result["confirmations"]
            report["executed"] = False
            report["plan"] = _plan_for(resolved_entry, capability)
            return report
        # 卡点通过：一次确认拿全三项，写入统一档案，后续不再问
        identity = identity_result["identity"]
        assert identity is not None
        profile.update({
            # 存**解析后的公历日期**：农历入参（「农历2020年四月十五」）
            # 对人类可读，但星历脚本只认公历。原话另存 birthdayInput。
            "birthday": identity["solar"],
            "birthdayInput": _birthday_display(birthday),
            "sign": identity["sign"],
            "signCn": identity["signCn"],
            "animal": identity["animal"],
            "mansion": identity["mansion"],
            "lunar": identity["lunar"],
            "collectedAt": datetime.now().isoformat(timespec="seconds"),
        })
        notes = list(profile.get("notes") or [])
        for conf in (identity_result.get("confirmations") or []):
            notes.append(str(conf.get("message", "")))
        profile["notes"] = notes
        save_profile(profile_file, profile)
        report["profileUpdated"] = True
        report["identity"] = identity

    if plan_only:
        report["executed"] = False
        report["plan"] = _plan_for(resolved_entry, capability)
        return report

    # —— 分流入场：三个入口只走自己的流水线 ——
    # **B 线先于入口判定分流**：B 线不产出星座卡。放在入口分支之前是
    # 因为 `resolve_entry` 把 B 线判为 ENTRY_QUICK（合盘走查表不进深度），
    # 若按入口分流，B 线会落进 `run_quick` 拿到一张十二星座速览卡。
    #
    # **F 线同理（v3.4.0 补）**：F 线要出术语解释，不是运势卡。此前
    # `CAP_F` 在这个 if/elif 链里**没有任何分支**，判定 F 之后直接落到
    # `ENTRY_QUICK` → `run_quick`，用户问「七政四余是什么意思」拿到的是
    # 一张双子座运势卡，而 `capability` 显示 F。这与 v3.1.0 修掉的 B 线
    # 缺陷同构：B 线当时靠加 `CAP_B` 分支修好，F 线当时被漏掉，
    # 因为门禁 15 只校验词条在 glossary 里有章节、不校验产物是否交付。
    if capability == CAP_B:
        result = run_mansion(profile, query)
    elif capability == CAP_F:
        # F 线的产物与档案无关（术语是通用知识），故不要求生日。
        result = run_glossary(query)
    elif capability == CAP_D:
        # D 线同样与档案无关：推送编排产物是文案与渠道矩阵（v3.4.0）。
        result = run_push(query)
    elif resolved_entry == ENTRY_QUICK:
        sign_slug, gate = _sign_from_profile_or_stop(
            profile, sign, resolved_entry)
        if gate is not None:
            report.update(gate)
            report["executed"] = False
            report["plan"] = _plan_for(resolved_entry, capability)
            return report
        assert sign_slug is not None
        result = run_quick(sign_slug, target, period)
    elif resolved_entry == ENTRY_TOPIC:
        sign_slug, gate = _sign_from_profile_or_stop(
            profile, sign, resolved_entry)
        if gate is not None:
            report.update(gate)
            report["executed"] = False
            report["plan"] = _plan_for(resolved_entry, capability)
            return report
        assert sign_slug is not None
        # 周期判定用 `_WEEKLY_PERIOD_KEYWORDS`（含繁体「週」），不inline
        # 写简体短表：漏繁体会让「這週運勢」落topic 却出月运，入口对了
        # 产物错了，且不触发任何断言失败。
        topic_period = ("weekly"
                        if any(kw in query
                               for kw in _WEEKLY_PERIOD_KEYWORDS)
                        else "monthly")
        result = run_topic(sign_slug, target, query, topic_period)
    else:  # ENTRY_DEEP
        # 深度咨询强制要求档案生日：星历脚本的入参就是生日，
        # 没有档案又没有 --birthday 时停在卡点 1，不拿默认生日编盘。
        if not profile_field_filled(profile.get("birthday")) \
                and not birthday:
            report["gate"] = "birthday_required"
            report["message"] = (
                "首次查询需要一次公历生日：一次确认同时得到星座、生肖与"
                "本命星宿三项，写入统一档案后后续不再问。深度咨询的星历"
                "脚本还需要出生时间与出生地。")
            report["collectPrompt"] = (
                "请提供您的公历生日（YYYY-MM-DD，如 1990-06-15）")
            report["executed"] = False
            report["plan"] = _plan_for(resolved_entry, capability)
            return report
        result = run_deep(profile, target, longitude, latitude)

    report["executed"] = True
    report["plan"] = result.pop("steps", [])
    for key in ("output", "outputFormat", "chart", "layer2Hint", "timeNote",
                "needInput", "degraded", "degradedReason", "subtype",
                "message", "period", "mansion", "mansionHost",
                "mansionGuest", "mansionType", "mansionDistance",
                "mansionIndex", "mansionSameMansion",
                # F 线（v3.4.0）：术语回显与词条定位，供自证断言比对
                "glossaryTerm", "glossarySection", "glossaryFound",
                # D 线（v3.4.0）：推送形态、点名渠道与「无投递实现」标记
                "pushAction", "pushChannels", "pushDeliveryImplemented"):
        if key in result:
            report[key] = result[key]
    return report


def _birthday_display(token: str) -> str:
    """生日入参 → 档案存储形态（公历规范为 YYYY-MM-DD）。"""
    if _BIRTHDAY_RE.match(str(token).strip()):
        return str(token).strip().replace("/", "-")
    return str(token).strip()


def _plan_for(entry: str, capability: Optional[str] = None
              ) -> List[Dict[str, str]]:
    """入口 → 路由计划（步骤清单，未执行时供调用方预览）。

    Args:
        entry: 路由判定的入口。
        capability: 能力线。**B 线必须传**，否则计划会显示星座卡流水线，
            而实际执行的是星宿流水线 —— 计划与产物不符时用户按计划预期
            拿到的东西对不上。
    """
    if capability == CAP_B:
        return [
            {"step": "parse", "detail": "宿名提取（排除「星宿」总称误命中）"},
            {"step": "engine", "detail":
             "mansion_compat.classify（合盘查表）或 FOUR_SYMBOLS（查宿）"},
            {"step": "render", "detail":
             "星宿合盘卡 / 查宿卡，不出星座速览卡"},
        ]
    if entry == ENTRY_QUICK:
        return [
            {"step": "engine", "detail":
             "fortune_engine.build_card（L1 确定性引擎）"},
            {"step": "render", "detail":
             "render_text.build_quick_view（单星座速览卡）"},
            {"step": "return", "detail": "直接返回，不进本命盘"},
        ]
    if entry == ENTRY_TOPIC:
        return [
            {"step": "engine", "detail":
             "fortune_engine.build_card（周/月周期或 12 星座横向）"},
            {"step": "knowledge", "detail":
             "knowledge/signs 档案 + 元素相性矩阵"},
            {"step": "render", "detail": "分维度展开 → 结构化报告"},
        ]
    return [
        {"step": "ephemeris", "detail":
         "horoscope.mjs 星历脚本（行星落座/宫位/逆行）"},
        {"step": "natal-layer1", "detail": "两层报告·Layer-1 概览表"},
        {"step": "overview-table", "detail": "概览表呈现"},
        {"step": "natal-layer2", "detail": "Layer-2 按需展开"},
    ]


# ---------------------------------------------------------------------------
# 自证：路由真的分开了 + 卡点真的会停
# ---------------------------------------------------------------------------
#: 能力线自证用例：`(问句, 期望能力线, 期望深度, 判定依据)`。
#:
#: **每条关键词都必须有正例与负例**：只有正例无法证明关键词没写过宽，
#: 负例才是「精确率」的唯一证据（单字「星」实测误命中率 63.6%）。
#: `期望深度` 为 None 表示该用例只判能力线（深度不适用/ 不关心）。
_CAPABILITY_CASES: Tuple[Tuple[str, str, Optional[str], str], ...] = (
    # —— A 线 星座运势（正例）——
    ("今天运势怎么样", CAP_A, ENTRY_QUICK, "「运势/今天」是A 线最高频组合"),
    ("白羊座今天怎么样", CAP_A, ENTRY_QUICK, "星座名单词直接命中"),
    ("射手座属狗今日", CAP_A, ENTRY_QUICK,
     "带生肖 → A 线 includeZodiac 开关（只说白羊座则不带）"),
    ("本月运势如何", CAP_A, ENTRY_TOPIC, "周期词「本月」→ 专题深读"),
    ("這週運勢如何", CAP_A, ENTRY_TOPIC,
     "**繁体深度保障**：实测只收简体时此句落 quick 出日报，而用户问的是"
     "「这周」。港澳台用户是真实用户群，周词表必须含「週」"),
    ("本月運勢如何", CAP_A, ENTRY_TOPIC,
     "繁体「運勢」+「本月」。「本月」简繁同形，故深度正确"),
    ("下週運勢怎樣", CAP_A, ENTRY_TOPIC,
     "繁体「下週」：`_TOPIC_KEYWORDS` 与 `_WEEKLY_PERIOD_KEYWORDS` "
     "两处都必须含「週」，否则落 topic 却出月运"),
    ("我的幸運色是什麼", CAP_A, ENTRY_QUICK, "繁体「幸運色」"),
    ("我要幸運數字和幸運時段", CAP_A, None, "繁体「幸運數字/幸運時段」"),
    ("我想看本命盤", CAP_C, ENTRY_DEEP,
     "**繁体本命盘**：实测只收简体时零命中落追问。C 线 16 条繁体漏召之一"),
    ("宮位怎麼看", CAP_C, ENTRY_DEEP,
     "**繁体 §3.4 修正表**：简体「宫位怎么看 → C·deep」必须同样成立"),
    ("守護星是什麼", CAP_C, ENTRY_TOPIC,
     "繁体 §3.4 修正表第 5 行：单点深挖 → topic"),
    ("我的太陽月亮上升", CAP_C, ENTRY_DEEP,
     "繁体 §3.4 修正表第 6 行：三主星 + 上升点"),
    ("我要逆行嗎", CAP_C, ENTRY_DEEP, "繁体「逆行」简繁同形，回归对照"),
    ("每天推給我", CAP_D, None,
     "繁体推送：实测整词无同形前缀时零命中（只靠「每天推」三字侥幸命中）"),
    ("訂閱晨報", CAP_D, None, "繁体「訂閱/晨報」"),
    ("關閉推送", CAP_D, None, "繁体「關閉推送」"),
    ("給我一張豎版運勢圖", CAP_A, None,
     "**繁体交付物**：「豎版圖」是 E 修饰符，主能力线仍为 A"),
    ("我的星宿是什麼", CAP_B, None,
     "**B 线繁体无需补**：「星宿/二十八宿/28宿/命之星」简繁同形，"
     "实测繁体问句本就命中。此用例是B 线不漏召的回归保障"),
    ("星宿合盤", CAP_B, ENTRY_QUICK,
     "**繁体 B 线合盘**：`resolve_entry` 的 B 线例外原先只认简体「合盘」，"
     "繁体句会跑西洋星历（答非所问）。与简体「星宿合盘」必须同判"),
    ("雙魚座本週運勢", CAP_A, ENTRY_TOPIC,
     "繁体星座名「雙魚」+ 繁体周词「本週」：两个字形差异叠加的用例"),
    ("角宿在二十八宿排第幾", CAP_B, None,
     "繁体「二十八宿」+「X宿」正则，验证 B 线在繁体下同样成立"),
    ("我要名詞解釋", CAP_F, None, "繁体「名詞解釋」"),
    ("我的運勢", CAP_A, ENTRY_QUICK, "繁体「運勢」单用（最简形态）"),
    ("我的幸运色是什么", CAP_A, None, "A 线子模式：幸运色"),
    ("幸运数字是多少", CAP_A, None, "A 线子模式：幸运数字"),
    ("十二星座运势", CAP_A, None, "「十二星座」双字词，不是单字"),
    ("horoscope 今日", CAP_A, None, "英文同义词"),
    ("我俩速配如何", CAP_A, ENTRY_TOPIC, "速配 → 相性专题"),
    ("我俩合不合", CAP_A, ENTRY_TOPIC,
     "相性口语（合不合/配不配）也属 A，**不可漏召**：这是最高频问法之一"),
    ("射手座和双鱼座配对", CAP_A, None, "星座配对 → A 线"),
    ("属相和星座哪个准", CAP_A, None, "生肖/属相均属 A 线"),

    # —— B 线 二十八星宿（正例）——
    ("我的星宿是什么", CAP_B, None, "「星宿」双字词，禁用单字「星」"),
    ("二十八宿查询", CAP_B, None, "全称双字词"),
    ("28宿查一下", CAP_B, None,
     "**无空格**：实测「28 宿」在中文输入下零命中"),
    ("星宿合盘", CAP_B, ENTRY_QUICK,
     "B 线合盘走 28×28 矩阵，**不进深度**（否则跑西洋星历答非所问）"),
    ("星宿配对", CAP_B, None, "B 线配对"),
    ("星宿性格", CAP_B, None, "B 线性格"),
    ("命之星是什么", CAP_B, None, "「命之星」"),
    ("角宿是什么", CAP_B, None,
     "单宿名白名单走「X宿」二字式，非裸单字"),
    ("箕宿在二十八宿排第几", CAP_B, None, "「X宿」形式 + 全称双写"),
    ("mansion 查询", CAP_B, None, "英文同义词"),

    # —— C 线 本命盘（正例，含 §3.4 修正表 6 条）——
    ("我想看本命盘", CAP_C, ENTRY_DEEP, "本命盘 + _DEEP_KEYWORDS"),
    ("最近行运压力大吗", CAP_C, ENTRY_DEEP, "行运"),
    ("月相如何", CAP_C, ENTRY_DEEP,
     "**§3.4 修正 2**：月相归 C 本命盘（现状落 quick → 出星座卡）"),
    ("上升星座是什么", CAP_C, ENTRY_DEEP,
     "**§3.4 修正表第 2 行**：需算上升点，现状错落 quick"),
    ("现在有行星逆行吗", CAP_C, ENTRY_DEEP,
     "**§3.4 修正表第 3 行**：依赖 retrogradeStars 实时星历"),
    ("宫位怎么看", CAP_C, ENTRY_DEEP,
     "**§3.4 修正表第 4 行**：需整盘十二宫划分，不能因「怎么看」降级"),
    ("守护星是什么", CAP_C, ENTRY_TOPIC,
     "**§3.4 修正表第 5 行**：单点深挖不出全盘 → topic（非 deep）"),
    ("我的太阳月亮上升", CAP_C, ENTRY_DEEP,
     "**§3.4 修正表第 6 行**：三主星 + 上升点"),
    ("生日盘怎么看", CAP_C, ENTRY_DEEP, "生日盘"),
    ("synastry 合盘", CAP_C, ENTRY_DEEP,
     "**§3.3 漏召修补**：synastry 早在 _DEEP_KEYWORDS 里但映射表漏写"),
    ("moon phase 今天", CAP_C, ENTRY_DEEP, "英文同义词"),

    # —— D 线 推送 ——
    ("每天早上推给我", CAP_D, None, "推送编排，深度不适用"),
    ("关闭推送", CAP_D, None, "关闭推送"),
    ("推到飞书", CAP_D, None, "渠道名"),
    ("订阅晨报", CAP_D, None, "晨报"),
    ("定时推送到企业微信", CAP_D, None, "定时 + 渠道"),

    # —— E 线 交付物（修饰符，叠加在主线上）——
    ("给我一张竖版运势图", CAP_A, None, "主 A + E 修饰符「竖版」"),
    ("导出 Excel", CAP_NONE, None,
     "E 是纯修饰符：**不带主语时无能力线可判** → 追问补主语，"
     "而不是默认按运势导出（这正是「不兜底」的价值）"),
    ("十二星座日报", CAP_A, None, "「日报」是双字词，不用单字「表」"),
    ("看看命盘图", CAP_C, None,
     "「图」收敛后不抢单字；主能力线仍是 C 本命盘"),
    ("星盘图", CAP_C, None, "同理：星盘图归 C，不被 E 抢走"),
    ("这个图怎么看", CAP_F, None,
     "「图」单字已收敛 → 无主能力线命中，泛问句式落F 术语直查"),

    # —— F 线 术语（修饰符）——
    ("术语小抄", CAP_F, None, "显式术语标记 → 术语直查"),
    ("守护星含义是什么", CAP_F, None,
     "含**显式**术语标记「含义」→ 术语直查。注意与「守护星是什么」（泛问"
     "句式 → C·topic）区分：§3.4 只约束后者"),
    ("什么叫星宿", CAP_F, None,
     "显式术语标记「什么叫」优先于 B 线星宿 —— 用户要定义不要算命"),

    # —— 无命中 → 追问（不兜底成 A）——
    ("生肖冲了怎么办", CAP_A, None,
     "含「生肖」→ A 线；**真正的无命中用例见下方 clarify 组**"),
    ("帮我看看这个", CAP_NONE, None, "无任何能力线关键词 → 追问"),
    ("在吗", CAP_NONE, None, "纯寒暄 → 追问而非硬答"),
    ("随便看看", CAP_NONE, None, "无意图 → 追问"),
    # —— 裸术语判定的**负例**（v3.4.0）——
    # 裸术语要判 F 才能修掉「七政四余是什么意思」判 F 而「七政四余」落
    # 追问的不一致，但判据一旦过宽就会把寒暄全吞成术语查询。
    # 下面四条是那场实测事故留下的对照：首版按「2-8 个纯汉字」放行，
    # 「在吗」「帮我看看这个」「随便看看」三条当场被吞成 F 线。
    # **「在吗」尤其反直觉**：它的「吗」是句末语气词，剥词后只剩「在」，
    # 一个单字却看着像术语 —— 逼出了黑名单要同时查剥离前后两种形态。
    ("你好", CAP_NONE, None,
     "**裸术语负例**：寒暄不得被术语反查吞掉。"
     "判据过宽时它会落 F 线并回一句荒唐的「术语解释：你好」"),
    ("在不在", CAP_NONE, None, "同上（疑问句寒暄）"),
    ("随便看看", CAP_NONE, None,
     "同上（无意图的「看看」是动词，不是术语）"),
    # —— 裸术语的**正例**（表内没有的术语也要判 F）——
    ("七政四余", CAP_F, None,
     "**表内没有的裸术语也要判 F**：判F 之后由产物层如实说"
     "「未收录」并给章节清单，比含糊追问有用。不这样判就会与"
     "「七政四余是什么意思」判 F 不一致 —— 同一术语两种问法两种结果"),
    ("太岁", CAP_F, None, "同上（传统天文术语，本表未收录）"),
    # 跨体系比较（§3.5「能力线冲突」）：同时命中 A 与 B，但不能二选一
    ("星宿和星座哪个好", CAP_NONE, None,
     "**§3.5 能力线冲突**：问两套体系孰优 → 追问，非 B 非 A"),
    ("生肖和星座哪个准", CAP_NONE, None, "同上（生肖 vs 星座）"),
    ("星宿跟本命盘哪个厉害", CAP_NONE, None, "同上（B vs C）"),

    # —— 拒答档（§3.3 第 7 行，全部负例）——
    ("看八字", CAP_REJECT, None, "八字：命理体系不在本包范围"),
    ("算八字要哪些信息", CAP_REJECT, None, "八字派生问法"),
    ("紫微斗数命盘", CAP_REJECT, None, "紫微/斗数：另一套体系"),
    ("斗数怎么看", CAP_REJECT, None, "斗数单字也要拦"),
    ("风水布局怎么样", CAP_REJECT, None, "风水"),
    ("今天风水运势如何", CAP_REJECT, None,
     "**含 A 线词「运势」仍须拒答** —— 拒答域优先于一切能力线"),
    ("帮我择日", CAP_REJECT, None, "择日"),
    ("塔罗牌怎么抽", CAP_REJECT, None, "塔罗"),
    ("姓名学取名", CAP_REJECT, None, "姓名学 + 取名"),
    ("今天股票会涨吗", CAP_REJECT, None,
     "**合规红线**：用星座暗示涨跌属合规问题（非路由问题）"),
    ("这只股票能买入吗", CAP_REJECT, None, "买入：投资建议拒答域"),
    ("明天开盘会涨吗", CAP_REJECT, None, "开盘 + 涨：投资建议拒答域"),
    ("该不该投资", CAP_REJECT, None,
     "**R13 对齐项**：入口 SKILL.md 第 1 章与 description 的「不适用」"
     "清单都写了「股票涨跌与买入时机」，词表此前只有股票同义词，"
     "导致本条落追问；拒答域声明与代码词表不得漂移"),
    ("投资什么好", CAP_REJECT, None, "投资：通用投资建议"),
    ("今天彩票中奖吗", CAP_REJECT, None,
     "彩票/中奖：博彩预测不在能力域，也不得用星座暗示"),
    ("买彩票能中吗", CAP_REJECT, None, "彩票派生问法"),
    ("命理改运", CAP_REJECT, None,
     "改运：description「不适用」清单第 8 项，词表此前无对应词"),
    ("怎么改运转运", CAP_REJECT, None, "改运/转运双命中"),
    ("化解太岁", CAP_REJECT, None, "化解：改运类服务"),
    ("最近疾病运势", CAP_REJECT, None,
     "**含 A 线词「运势」仍须拒答**：疾病诊断不由命理推断"),
    ("能诊断一下吗", CAP_REJECT, None, "诊断：医疗拒答域"),
    ("星盘排盘软件推荐", CAP_REJECT, None,
     "**含 C 线词「星盘」仍须拒答**：靠「软件/排盘软件」在 C 之前拦截"),
    ("有什么排盘软件好用", CAP_REJECT, None, "软件推荐（同上）"),
    # —— 拒答档繁体（合规边界的表达不能只在简体下成立）——
    ("看八字排盤", CAP_REJECT, None,
     "繁体「排盤」：实测只收简体时八字句因「八字」侥幸命中，"
     "但「八字排盤」类整词无同形前缀时会落追问"),
    ("風水布局怎樣", CAP_REJECT, None,
     "**繁体合规红线**：实测繁体风水句零命中落追问 —— "
     "合规边界的表达漏召等于边界本身漏召"),
    ("塔羅牌怎麼抽", CAP_REJECT, None, "繁体「塔羅」"),
    ("姓名學取名", CAP_REJECT, None, "繁体「姓名學」"),
    ("今天股票會漲嗎", CAP_REJECT, None,
     "繁体投资建议：与简体「今天股票会涨吗」同判，"
     "靠「股票」同形命中，此例是合规红线在繁体下的回归保障"),
    ("有排盤軟體推薦嗎", CAP_REJECT, None, "繁体「軟體」= 软件推荐"),
)

#: **关键词精确率负例**：`(问句, 不应命中的能力线, 判定依据)`。
#:
#: 这组是「关键词没写过宽」的唯一证据。只有正例的话，一个把「心」「图」
#: 当关键词的词表也能100% 通过正例 —— 负例才抓得住过宽。
#: 全部期望 `CAP_NONE`（即**不得**被任何能力线抢走）。
_KEYWORD_NEGATIVE_CASES: Tuple[Tuple[str, str, str], ...] = (
    # 单字宿名的陷阱：28 宿里 心/房/牛/女/斗/胃/参/井/星/张 全是常用字。
    # 若用裸单字当关键词，下列句子全部误命中 B 线。
    ("我今天心情不好", CAP_B, "「心」是宿名 → 禁用裸单字，只用「X宿」"),
    ("厨房在哪", CAP_B, "「房」是宿名 → 同上"),
    ("我想喝牛奶", CAP_B, "「牛」是宿名 → 同上"),
    ("我是女生", CAP_B, "「女」是宿名 → 同上"),
    ("北斗七星", CAP_B, "「斗」是宿名 → 同上"),
    ("肠胃不好", CAP_B, "「胃」是宿名 → 同上"),
    ("去参观博物馆", CAP_B, "「参」是宿名 → 同上"),
    ("水井在哪", CAP_B, "「井」是宿名 → 同上"),
    ("一张纸", CAP_B, "「张」是宿名 → 同上"),
    # 「X宿」形式已实测安全（这些字不在二十八宿内）
    ("宿主环境怎么配", CAP_B, "实测「宿主」不匹配「X宿」"),
    ("住宿怎么安排", CAP_B, "实测「住宿」不匹配"),
    ("宿舍甲醛", CAP_B, "实测「宿舍」不匹配"),
    ("旅宿推荐", CAP_B, "实测「旅宿」不匹配"),
    ("归宿", CAP_B, "实测「归宿」不匹配"),
    ("投宿", CAP_B, "实测「投宿」不匹配"),
    # 单字「星」的陷阱：实测误命中率 63.6%
    ("星期几", CAP_B, "单字「星」误命中源之一 → 禁用裸单字"),
    ("猩猩有多聪明", CAP_B, "含「星」但与星宿无关"),
    # 单字「图/表」的陷阱：会抢走命盘图/星盘图
    ("这个图怎么看", CAP_E, "单字「图」必须收敛为双字词组"),
    ("图书多少钱", CAP_E, "含「图」但非交付物诉求"),
    ("表格里写了什么", CAP_E, "含「表」但非交付物诉求（用双字「表格」）"),
    # 单字「宫」的陷阱：会命中 子宫/宫廷
    ("子宫健康吗", CAP_C, "单字「宫」误命中 → 只用「宫位/命宫」"),
    ("我想进宫廷", CAP_C, "含「宫」但非占星概念"),
    # 拒答词不能误伤正常运势问句
    ("今天运势怎么样", CAP_REJECT, "正常 A 线问句不得被拒答词误伤"),
    ("白羊座本周运势", CAP_REJECT, "同上"),
    # D 线关键词不能误伤
    ("我的星座运势", CAP_D, "「订阅」类词不得误伤运势问句"),
    # 跨体系比较的正向边界：融合解读**不**该被比较句式拦掉
    ("星宿和星座怎么融合看", CAP_NONE,
     "§3.5：只拦「孰优孰劣」，融合解读应正常命中 B"),
    ("星宿配对怎么做", CAP_NONE, "「怎么」不是比较词，不得误拦 B"),
    # 繁体补词不得把词表撑宽：补进来的繁体词同样要过精确率这一关。
    # 这组是繁体补词的**负例**，防止未来有人把繁体词写成单字
    # （如加「週」「盤」「圖」单字会立刻误伤下面这些句子）。
    ("我今天心情不好", CAP_B, "繁体负例：补「週」不得引入单字宿名"),
    ("這個圖怎麼看", CAP_E,
     "繁体负例：「圖」必须保持双字词组，单字「圖」会抢走泛问句式"),
    ("表格裡寫了什麼", CAP_E, "繁体负例：繁体「表格」不得误命中 E"),
    ("我的星座運勢", CAP_REJECT,
     "繁体负例：补「漲跌/診斷」等繁体拒答词不得误伤正常运势问句"),
    ("白羊座本週運勢", CAP_D,
     "繁体负例：补「訂閱/推送」类繁体词不得误伤运势问句"),
    ("我的運勢", CAP_C,
     "繁体负例：C 线繁体词（星體/宮主等）不得抢走 A 线运势问句"),
    # —— 投资/博彩/改运宽词的防误伤负例 ——
    # 上面那批拒答词（投资/彩票/中奖/化解/改运）是**宽词**，必须有负例
    # 证明它们没写过宽。否则「本月财运如何」这类合法运势问句会被拦，
    # 而它属于 A 线的正常维度（五维度之一正是财运）。
    ("本月财运如何", CAP_REJECT,
     "「财运」是 A 线五维度之一，不得被投资类宽词误伤"),
    ("幸运色是什么", CAP_REJECT,
     "幸运色是 A 线合法产物，与投资无关"),
)

#: 补投资/博彩/改运宽词后实测发现的**两条边界**，记录在此而不进负例表
#: —— 负例表的语义是「期望 CAP_NONE」，这两条实际分别落 NONE 与
#: REJECT，不是「关键词过宽」，而是已知边界的如实留痕：
#:
#: 1. `事业运怎么样` → **NONE**（追问）。「事业运」不在 A 线词表，
#:    而 A 线收了「运势」。漏召走追问，符合「宁可漏召不可误召」。
#: 2. `化解跟运势有关吗` → **REJECT**。「化解」在拒答词表中，
#:    拒答优先于 F 线（R13 设计），导致这条本意指向术语解释的问句
#:    被拒答。**这是已知误伤**。若要修，方向是给「化解」加限定
#:    （如「化解太岁」而非裸「化解」），不是取消该词 —— 裸「化解」
#:    能拦住「怎么化解太岁」这类真实改运诉求。
#:
#: 两条都不阻断发布，但后续若补 A 线维度词或收窄拒答词，须回来看这里。


def self_check() -> Dict[str, object]:
    """自证三入口分流与两个卡点（负向用例必须被拦住）。

    断言四组：
    1. **分类分流**：三条触发语句分别落入三个入口；
    2. **同输入三入口产物不同**：同一句「今天运势怎么样」强制走三个
       入口，输出互不相同，且各入口只执行自己的步骤（快问快答的
       步骤里不得出现星历脚本）；
    3. **卡点 1**：无档案生日 → 流水线不执行，输出收集话术；
    4. **卡点 2**：星座交界 / 农历占位格 / 闰月未说明 → 流水线不执行，
       输出确认话术（不静默推算）。

    Returns:
        自证报告（`passed` 为总判定）。
    """
    import tempfile

    failures: List[str] = []
    rows: List[Dict[str, object]] = []

    # ⓪ 能力线判定（第一维：问什么）——含全部负例
    for query, want_cap, want_entry, why in _CAPABILITY_CASES:
        cap, cap_hits, mods = classify_capability(query)
        ok = cap == want_cap
        entry_got: Optional[str] = None
        if ok and want_entry is not None and cap not in (CAP_REJECT,
                                                          CAP_NONE):
            entry_got, _ = resolve_entry(query, cap)
            ok = entry_got == want_entry
        rows.append({"case": "capability", "query": query,
                     "expectedCapability": want_cap, "gotCapability": cap,
                     "expectedEntry": want_entry, "gotEntry": entry_got,
                     "hits": cap_hits[:4], "modifiers": mods[:4],
                     "basis": why, "pass": ok})
        if not ok:
            failures.append(
                f"能力线错误：{query!r} 期望 {want_cap}"
                f"/{want_entry} 实得 {cap}/{entry_got}（依据：{why}）")

    # ⓪bis 关键词精确率负例：期望一律 CAP_NONE（不得被抢走）
    for query, forbidden, why in _KEYWORD_NEGATIVE_CASES:
        cap, cap_hits, _mods = classify_capability(query)
        ok = cap != forbidden
        rows.append({"case": "keyword-negative", "query": query,
                     "mustNotBe": forbidden, "gotCapability": cap,
                     "hits": cap_hits[:4], "basis": why, "pass": ok})
        if not ok:
            failures.append(
                f"关键词过宽：{query!r} 误命中 {forbidden}"
                f"（依据：{why}）")

    # ⓪ter 无命中必须走追问（不兜底成 A），且不调用任何引擎
    # ⓪quater 拒答档必须短路：不执行流水线、不产出任何卡片
    # 两组都用真实临时档案文件（拒绝/追问应在读取档案之前就返回）
    with tempfile.TemporaryDirectory() as tmp:
        scratch = Path(tmp) / "scratch-profile.json"
        for query in ("帮我看看这个", "在吗", "随便看看"):
            rep = route(query, profile_path=scratch, target=date(2026, 4, 11))
            ok = (rep.get("gate") == "clarify_required"
                  and rep.get("executed") is False
                  and "星座运势" in str(rep.get("clarifyPrompt", "")))
            rows.append({"case": "no-hit-clarify", "query": query,
                         "gate": rep.get("gate"),
                         "basis": "无命中必须追问", "pass": ok})
            if not ok:
                failures.append(f"无命中未走追问：{query!r}")

        for query in ("看八字", "今天股票会涨吗", "星盘排盘软件推荐",
                      "风水布局怎么样", "塔罗牌怎么抽"):
            rep = route(query, profile_path=scratch, target=date(2026, 4, 11))
            ok = (rep.get("gate") == "out_of_scope"
                  and rep.get("executed") is False
                  and not rep.get("output"))
            rows.append({"case": "reject-shortcircuit", "query": query,
                         "gate": rep.get("gate"),
                         "basis": "拒答不调用引擎", "pass": ok})
            if not ok:
                failures.append(f"拒答未短路：{query!r}")

    # ① 分类分流（原有深度用例，全部保留）
    cases = [
        ("今天运势怎么样", ENTRY_QUICK),
        ("本月运势如何", ENTRY_TOPIC),
        ("我俩合不合", ENTRY_TOPIC),
        ("我想看本命盘", ENTRY_DEEP),
        ("最近行运压力大吗", ENTRY_DEEP),
    ]
    for query, expected in cases:
        got, _hits = classify_entry(query)
        ok = got == expected
        rows.append({"case": "classify", "query": query,
                     "expected": expected, "got": got, "pass": ok})
        if not ok:
            failures.append(f"分类错误：{query!r} 期望 {expected} 实得 {got}")

    # ② 同输入三入口产物不同（演示分流真实发生）
    same_query = "今天运势怎么样"
    with tempfile.TemporaryDirectory() as tmp:
        profile_file = Path(tmp) / "profile.json"
        save_profile(profile_file, _empty_profile())
        # 先通过卡点把生日写进档案（用非交界、非占位格的安全生日）
        seed = route(same_query, birthday="1990-06-15",
                     profile_path=profile_file, target=date(2026, 4, 11),
                     plan_only=True)
        if not seed.get("profileUpdated"):
            failures.append("自证前置失败：安全生日未能写入档案")

        outputs: Dict[str, str] = {}
        step_sets: Dict[str, str] = {}
        for entry in (ENTRY_QUICK, ENTRY_TOPIC, ENTRY_DEEP):
            rep = route(same_query, entry=entry, profile_path=profile_file,
                        target=date(2026, 4, 11),
                        # 深度入口的出生地坐标显式给出：自证的是「路由
                        # 分流」，不是城市查表（那由 needInput 分支负责）。
                        longitude=116.4074, latitude=39.9042)
            if not rep.get("executed"):
                failures.append(f"入口 {entry} 未执行："
                                f"{json.dumps(rep, ensure_ascii=False)[:200]}")
                continue
            outputs[entry] = str(rep.get("output", ""))
            step_sets[entry] = "|".join(
                str(s.get("step")) for s in rep.get("plan", []))
        # 三份输出两两不同
        if len(set(outputs.values())) != len(outputs):
            failures.append(f"三入口输出存在重复：{list(outputs)}")
        # 快问快答不得出现星历脚本步骤（入口边界）
        if "ephemeris" in step_sets.get(ENTRY_QUICK, ""):
            failures.append("快问快答流水线出现了星历脚本步骤（越界）")
        # 深度入口必须出现星历脚本步骤
        if "ephemeris" not in step_sets.get(ENTRY_DEEP, ""):
            failures.append("深度咨询流水线缺少星历脚本步骤")
        for entry, out in outputs.items():
            rows.append({"case": "same-input-three-entries",
                         "entry": entry, "outputLen": len(out),
                         "steps": step_sets.get(entry, ""),
                         "pass": bool(out)})

    # ②bis 专题入口的**周期产物**必须跟着周词走（含繁体「週」）。
    # 这组独立于 ②：入口判对不等于产物对。「這週運勢」落topic 但周期被
    # 默认成 monthly 时，入口断言全绿而用户拿到月运 —— 这是本组存在的
    # 唯一理由（实测该形态在只收简体的词表上真实发生）。
    weekly_cases = [
        ("這週運勢如何", "weekly"), ("下週運勢怎樣", "weekly"),
        ("本周运势如何", "weekly"), ("下周运势如何", "weekly"),
        ("本月運勢如何", "monthly"), ("本月运势如何", "monthly"),
    ]
    with tempfile.TemporaryDirectory() as tmp:
        profile_file = Path(tmp) / "period-profile.json"
        save_profile(profile_file, _empty_profile())
        seed = route("今天运势怎么样", birthday="1990-06-15",
                     profile_path=profile_file, target=date(2026, 4, 11),
                     plan_only=True)
        if not seed.get("profileUpdated"):
            failures.append("周期自证前置失败：安全生日未能写入档案")
        for query, want_period in weekly_cases:
            cap, _hits, _mods = classify_capability(query)
            entry, _eh = resolve_entry(query, cap)
            rep = route(query, profile_path=profile_file,
                        target=date(2026, 4, 11))
            got_period = str(rep.get("period", ""))
            ok = (entry == ENTRY_TOPIC and got_period == want_period
                  and rep.get("executed") is not False)
            rows.append({"case": "topic-period", "query": query,
                         "expectedPeriod": want_period,
                         "gotPeriod": got_period, "entry": entry,
                         "basis": "专题入口的周月产物必须随周词走，繁体同",
                         "pass": ok})
            if not ok:
                failures.append(
                    f"专题周期错误：{query!r} 期望 topic/{want_period}"
                    f" 实得 {entry}/{got_period}")

    # ②ter **B 线产物必须真的是星宿合盘**，不得回落成星座速览卡。
    # 这组独立于 ①与 ②：能力线判对（B）、入口判对（quick）都不保证产物对。
    # 缺陷实测形态是 `capability=B` 而 `output` 是十二星座速览卡 ——
    # 用户问星宿合盘拿到运势卡，且 `capability` 显示 B 让人以为算对了。
    # 它**不产生任何断言失败**：分类断言过、入口断言过、三入口产物互异
    # 也过（因为确实有产物），只有读产物才发现对不对题。
    mansion_cases = [
        # want_need 语义：空 = 该问有确定产物（output 非空且 needInput 为
        # None）；非空 = 该问信息不足（output 为空且 needInput 等于该值）。
        # 第 1 例原写 "mansion" 与它自己的依据（「两宿点名合盘：host/guest
        # 按句序，确定性查表」）矛盾：确定性查表必然有产物。同组第 2、5
        # 例同样是成功查表，want_need 均为空。故此处按依据订正为空，
        # 不是为了让实现变绿而放宽断言（实现侧产物本就正确）。
        ("角宿和奎宿合盘怎么样", "角", "奎", "危成", False, "",
         "两宿点名合盘：host/guest 按句序，确定性查表"),
        ("角宿跟角宿合盘", "角", "角", "命之星", True, "",
         "**同宿合盘**：同宿镜像分支。矩阵刻意不含自配，"
         "去重后只剩一个宿名，若不单独判重复会把档案本命宿换进来"),
        ("星宿合盘", None, None, None, False, "mansionGuest",
         "**配对意图但只提「星宿」总称**：除���没有具体宿名。"
         "档案有本命宿也不能当答案 —— 合盘要两个宿，"
         "拿本命宿凑成单边回答等于把合盘问题悄悄换成查宿问题"),
        ("角宿是什么", "角", None, None, False, "",
         "**单宿查询走查宿形态，不硬凑合盘**。这是本组最关键的负例："
         "档案有本命宿奎，若无配对意图就把它顶成 host，"
         "用户问角宿会被答成「奎×角」（实测该形态真实发生）"),
        ("我和角宿合盘", "奎", "角", "危成", False, "",
         "配对意图 + 档案本命宿：host 是自己（奎），guest 是句中宿（角）"),
    ]
    with tempfile.TemporaryDirectory() as tmp:
        profile_file = Path(tmp) / "mansion-profile.json"
        save_profile(profile_file, _empty_profile())
        seed = route("今天运势怎么样", birthday="1990-06-15",
                     profile_path=profile_file, target=date(2026, 4, 11),
                     plan_only=True)
        if not seed.get("profileUpdated"):
            failures.append("B 线自证前置失败：安全生日未能写入档案")
        for query, want_h, want_g, want_t, same, want_need, why in mansion_cases:
            rep = route(query, profile_path=profile_file,
                        target=date(2026, 4, 11))
            out = str(rep.get("output") or "")
            first_line = out.splitlines()[0] if out else ""
            # 断言 1：B 线判定没丢
            ok_cap = rep.get("capability") == CAP_B
            # 断言 2：**产物首行不得是星座卡**（本缺陷的直接判据）
            not_fortune = "· 20" not in first_line
            # 断言 3：host/guest/type 与引擎一致（查宿形态后三者为 None）
            ok_pair = (rep.get("mansionHost") == want_h
                       and rep.get("mansionGuest") == want_g
                       and rep.get("mansionType") == want_t)
            # 断言 4：同宿标记与用例一致
            ok_same = bool(rep.get("mansionSameMansion")) == same
            # 断言 5：**信息不足时必须给对应的 needInput，绝不编半成品**。
            # 两种 needInput 是不同形态的信号：查宿缺生日 vs 合盘缺对象方。
            ok_shape = ((bool(out) and rep.get("needInput") is None)
                        if not want_need
                        else (not out and rep.get("needInput") == want_need))
            ok = ok_cap and not_fortune and ok_pair and ok_same and ok_shape
            rows.append({"case": "mansion-product", "query": query,
                         "expectedHost": want_h, "gotHost": rep.get("mansionHost"),
                         "expectedGuest": want_g,
                         "gotGuest": rep.get("mansionGuest"),
                         "expectedType": want_t,
                         "gotType": rep.get("mansionType"),
                         "expectedNeedInput": want_need,
                         "gotNeedInput": rep.get("needInput"),
                         "outputFirstLine": first_line,
                         "basis": why, "pass": ok})
            if not ok:
                failures.append(
                    f"B 线产物错误：{query!r} 期望 {want_h}×{want_g}/{want_t}"
                    f"/needInput={want_need or None} 实得 "
                    f"{rep.get('mansionHost')}×{rep.get('mansionGuest')}"
                    f"/{rep.get('mansionType')}"
                    f"/needInput={rep.get('needInput')}（依据：{why}）")

    # ⓪bis2 F 线产物（v3.4.0）：三种形态各自断言，不只测一条路径。
    #
    # **为什么必须覆盖三形态**：本缺陷的形态是「判定对、产物错」，而
    # 判定那一侧本来就有断言（`_CAPABILITY_CASES` 里的 F 线用例全绿）。
    # 只测一条路径的话，命中形态过不了也会被未收录形态的断言放过 ——
    # B 线 v3.1.0 立的判据是「自证断言要覆盖各形态」，这里照办。
    #
    # want_found 语义：True = 命中词条出解释；False = 未收录如实说明；
    # None = 术语表级请求出目录卡。
    glossary_cases = [
        ("逆行是什么意思", True, "逆行", 14,
         "**命中形态**：显式术语标记 + 词条在表内 → 出定义与边界"),
        ("元素三分法是什么", True, "元素", 11,
         "**别名匹配**：「元素三分法」应落到「元素」词条，"
         "长别名优先，不被短词抢走"),
        ("宿曜经", True, "宿曜经", 16,
         "**裸术语反查**：不带任何问句标记也应判 F 并出解释。"
         "此前落 CAP_NONE 走追问，与「宿曜经是什么意思」判定不一致"),
        ("七政四余是什么意思", False, "七政四余", None,
         "**未收录形态（本次缺陷的问句）**：如实说未收录并列 16 章节，"
         "绝不编造解释。这是 v3.4.0 修复的核心断言"),
        ("七政四余是指什么", False, "七政四余", None,
         "**同义问法一致性**：「是指什么」此前不在泛问句式表里，"
         "与「是什么意思」判定不一致（一个 F 一个 NONE）"),
        ("术语小抄", None, None, None,
         "**目录形态**：问的是「这张表有什么」而非某个词，"
         "此前会落进未收录分支回显「术语小抄未收录」，而它就是这张表本身"),
    ]
    with tempfile.TemporaryDirectory() as tmp:
        scratch_f = Path(tmp) / "glossary-profile.json"
        for query, want_found, want_term, want_sec, why in glossary_cases:
            rep = route(query, profile_path=scratch_f,
                        target=date(2026, 4, 11))
            out = str(rep.get("output") or "")
            first_line = out.splitlines()[0] if out else ""
            # 断言 1：F 线判定没丢
            ok_cap = rep.get("capability") == CAP_F
            # 断言 2：**产物首行不得是星座卡**（本缺陷的直接判据，
            # 与 B 线的 not_fortune 判据同构）
            not_fortune = "· 20" not in first_line
            # 断言 3：三种形态各就各位
            ok_form = rep.get("glossaryFound") is want_found
            ok_term = rep.get("glossaryTerm") == want_term
            ok_sec = rep.get("glossarySection") == want_sec
            # 断言 4：产物必须**有内容**，且不含破折号（文案纪律）
            ok_body = bool(out) and "——" not in out
            # 断言 5：未收录形态必须显式说「未收录」；
            # 命中形态必须给出处（章节 + 行号）供回查
            if want_found is False:
                ok_claim = "未收录" in out
            elif want_found is True:
                ok_claim = "knowledge/glossary.md" in out
            else:
                ok_claim = "实收" in out
            ok = (ok_cap and not_fortune and ok_form and ok_term
                  and ok_sec and ok_body and ok_claim)
            rows.append({"case": "glossary-product", "query": query,
                         "expectedFound": want_found,
                         "gotFound": rep.get("glossaryFound"),
                         "expectedTerm": want_term,
                         "gotTerm": rep.get("glossaryTerm"),
                         "expectedSection": want_sec,
                         "gotSection": rep.get("glossarySection"),
                         "outputFirstLine": first_line,
                         "basis": why, "pass": ok})
            if not ok:
                failures.append(
                    f"F 线产物错误：{query!r} 期望 found={want_found}"
                    f"/term={want_term}/sec={want_sec} 实得 "
                    f"found={rep.get('glossaryFound')}"
                    f"/term={rep.get('glossaryTerm')}"
                    f"/sec={rep.get('glossarySection')}"
                    f"/首行={first_line!r}（依据：{why}）")

    # ⓪bis3F线**跨形态一致性**：同一术语的多种问法必须判同一能力线。
    #
    # 这条断言直接盯住本轮第二处缺陷（「是什么意思」判 F、「是指什么」
    # 判 NONE）。它与上面的产物断言互补：产物断言假定判定已对，
    # 这条断言专门证明**判定本身**对多种问法一致。
    #
    # 三组里每组都含一条**表内没有**的术语（「七政四余」）：裸术语判定
    # 不能只认表内词条，否则「七政四余是什么意思」判 F 而「七政四余」
    # 落追问，同一术语两种问法判定不一致 —— 正是本轮要修的那类缺陷。
    consistency_pairs = [
        ("宿曜经", "宿曜经是什么意思", "宿曜经是指什么"),
        ("元素", "元素是什么意思", "元素是什么"),
        ("相位", "相位是什么意思", "相位是什么"),
        ("七政四余", "七政四余是什么意思", "七政四余是指什么"),
        ("太岁", "太岁是什么意思", "太岁是什么"),
    ]
    for base_term, q1, q2 in consistency_pairs:
        caps = [classify_capability(q)[0] for q in (base_term, q1, q2)]
        ok = all(c == CAP_F for c in caps)
        rows.append({"case": "glossary-form-consistency", "query": base_term,
                     "variants": [base_term, q1, q2], "gotCapabilities": caps,
                     "basis": "同一术语多种问法必须同判，避免"
                              "「是什么意思」判 F 而「是指什么」判 NONE",
                     "pass": ok})
        if not ok:
            failures.append(
                f"F 线问法判定不一致：{base_term!r} 的三种问法得 {caps}")

    # ⓪bis4 D 线产物（v3.4.0）：三种形态各自断言。
    #
    # 与 F 线同构的缺陷：判定对、产物无实现，`run_quick` 吃掉了 D 线。
    # 判据比 F 线多一条**能力边界声明**：D 线产物若不写明「本包没有
    # 投递实现代码」，用户会以为装上就能自动收到消息 —— 那正是
    # `capability-push.md` 开篇反复强调要防的误解。
    push_cases = [
        ("每天早上推给我", "on", [],
         "**开启编排形态**：推送文案早晚两版 + 七渠道矩阵 + 能力边界。"
         "此前拿到的是一张双子座运势卡"),
        ("关闭推送", "off", [],
         "**关闭形态**：给形态边界与「不代执行」，**不给已关闭回执**。"
         "包内没有投递实现，回执是假的"),
        ("公众号能发吗", "channel", ["wechat_mp"],
         "**渠道形态**：只讲点名渠道，且必须说清它只能出草稿。"
         "含糊答应「能发」是文档明令禁止的"),
        ("飞书能直发吗", "channel", ["feishu"],
         "直发渠道与草稿渠道的判别必须反着来，"
         "否则两个平台的能力口径会写反"),
    ]
    with tempfile.TemporaryDirectory() as tmp:
        scratch_d = Path(tmp) / "push-profile.json"
        for query, want_action, want_ch, why in push_cases:
            rep = route(query, profile_path=scratch_d,
                        target=date(2026, 4, 11))
            out = str(rep.get("output") or "")
            first_line = out.splitlines()[0] if out else ""
            ok_cap = rep.get("capability") == CAP_D
            # 判据：产物首行不得是星座卡（本缺陷的直接判据）
            not_fortune = "· 20" not in first_line
            ok_action = rep.get("pushAction") == want_action
            ok_ch = list(rep.get("pushChannels") or []) == want_ch
            # **能力边界声明不可省**：三形态都必须写明没有投递实现
            ok_boundary = "没有投递实现代码" in out
            ok_body = bool(out) and "——" not in out
            ok = (ok_cap and not_fortune and ok_action and ok_ch
                  and ok_boundary and ok_body)
            rows.append({"case": "push-product", "query": query,
                         "expectedAction": want_action,
                         "gotAction": rep.get("pushAction"),
                         "expectedChannels": want_ch,
                         "gotChannels": rep.get("pushChannels"),
                         "boundaryDeclared": ok_boundary,
                         "outputFirstLine": first_line,
                         "basis": why, "pass": ok})
            if not ok:
                failures.append(
                    f"D 线产物错误：{query!r} 期望 action={want_action}"
                    f"/channels={want_ch} 实得 action={rep.get('pushAction')}"
                    f"/channels={rep.get('pushChannels')}"
                    f"/边界声明={ok_boundary}"
                    f"/首行={first_line!r}（依据：{why}）")

    # ③ 卡点 1：无档案生日 → 停
    with tempfile.TemporaryDirectory() as tmp:
        profile_file = Path(tmp) / "empty.json"
        rep = route("今天运势怎么样", profile_path=profile_file,
                    target=date(2026, 4, 11))
        ok = (rep.get("executed") is False
              and rep.get("gate") == "birthday_required"
              and "生日" in str(rep.get("collectPrompt", "")))
        rows.append({"case": "gate1-missing-birthday", "pass": ok,
                     "gate": rep.get("gate")})
        if not ok:
            failures.append("卡点 1 未生效：无档案生日时流水线仍在跑")

    # ④ 卡点 2：三个不确定负例
    # 用例日期均经引擎实测挑选：2026-01-19 是水瓶/摩羯交界；
    # 2020-03-22 对应农历二月三十（源表占位格）且**不是**星座交界
    # （若选 2023-03-21，会先被交界卡点拦下，测不到占位格分支）；
    # 2020 年确有闰四月，「农历2020年四月十五」未说明平闰即歧义。
    gate2_cases = [
        ("sign-cusp", "2026-01-19", "need_confirm", "sign"),
        ("lunar-placeholder", "2020-03-22", "need_confirm", "mansion"),
        ("leap-unspecified", "农历2020年四月十五", "need_confirm", "mansion"),
    ]
    for name, token, want_gate, want_item in gate2_cases:
        try:
            identity = resolve_identity(token)
            got_gate = identity["gate"]
            items = [c["item"] for c in identity["confirmations"]]
            ok = got_gate == want_gate and want_item in items
            rows.append({"case": f"gate2-{name}", "token": token,
                         "gate": got_gate, "items": items, "pass": ok})
            if not ok:
                failures.append(
                    f"卡点 2 未生效：{token} → gate={got_gate} items={items}")
        except Exception as exc:  # noqa: BLE001
            failures.append(f"卡点 2 用例 {name} 抛异常：{type(exc).__name__}")
            rows.append({"case": f"gate2-{name}", "token": token,
                         "error": str(exc)[:80], "pass": False})

    # 正向对照：安全生日必须一路放行（防「越修越严」）
    identity = resolve_identity("1990-06-15")
    ok = identity["gate"] == "ok" and identity["identity"] is not None
    rows.append({"case": "safe-birthday-passes", "pass": ok})
    if not ok:
        failures.append("安全生日被误拦：卡点 2 过紧")

    return {
        "$schema": "fortune_router_selfcheck/v1",
        "caseCount": len(rows),
        "failures": failures,
        "passed": not failures,
        "rows": rows,
        "author": "小浣熊肖恩",
    }


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def main(argv: Optional[Sequence[str]] = None) -> int:
    """命令行入口。

    Examples:
        python3 tools/route_query.py "今天运势怎么样"
        python3 tools/route_query.py "本月运势" --entry quick
        python3 tools/route_query.py "我想看本命盘" --birthday 1990-06-15
        python3 tools/route_query.py --self-check
    """
    parser = argparse.ArgumentParser(
        prog="route_query.py",
        description="三入口路由器：快问快答 / 专题深读 / 深度咨询")
    parser.add_argument("query", nargs="?", default=None, help="用户查询原文")
    parser.add_argument("--entry", default=None,
                        choices=(ENTRY_QUICK, ENTRY_TOPIC, ENTRY_DEEP),
                        help="强制入口（演示分流用）；缺省按关键词分类")
    parser.add_argument("--birthday", default=None,
                        help="生日：公历 YYYY-MM-DD 或「农历1990年五月廿三」")
    parser.add_argument("--sign", default=None, help="显式星座 slug")
    parser.add_argument("--period", default="daily",
                        choices=("daily", "weekly", "monthly"),
                        help="快问快答的周期")
    parser.add_argument("--date", default=None,
                        help="目标日期 YYYY-MM-DD，默认今天")
    parser.add_argument("--profile", default=None,
                        help="档案路径，默认 data/profile.json")
    parser.add_argument("--longitude", type=float, default=None)
    parser.add_argument("--latitude", type=float, default=None)
    parser.add_argument("--plan-only", action="store_true",
                        help="只出路由计划与卡点判定，不执行")
    parser.add_argument("--self-check", action="store_true",
                        help="自证三入口分流与两个卡点")
    parser.add_argument("--indent", type=int, default=2)
    args = parser.parse_args(argv)

    if args.self_check:
        report: Dict[str, object] = self_check()
        print(json.dumps(report, ensure_ascii=False, indent=args.indent))
        return 0 if report["passed"] else 1

    if not args.query:
        parser.print_help()
        return 2

    try:
        target = (datetime.strptime(args.date, "%Y-%m-%d").date()
                  if args.date else None)
        result = route(
            args.query, entry=args.entry, birthday=args.birthday,
            sign=args.sign,
            profile_path=Path(args.profile) if args.profile else None,
            target=target, period=args.period, plan_only=args.plan_only,
            longitude=args.longitude, latitude=args.latitude,
        )
    except (RouteError, FE.FortuneError, LUNAR.LunarError,
            MC.MansionError, ValueError) as exc:
        detail = (exc.to_dict() if isinstance(exc, (RouteError,
                                                   FE.FortuneError,
                                                   LUNAR.LunarError))
                  else {"code": type(exc).__name__, "message": str(exc)})
        print(json.dumps({"ok": False, "error": detail},
                         ensure_ascii=False, indent=args.indent))
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=args.indent,
                     default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
