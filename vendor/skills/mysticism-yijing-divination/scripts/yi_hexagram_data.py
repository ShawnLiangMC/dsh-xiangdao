#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""六十四卦数据兼容垫层（v2.0.0，作者：小浣熊肖恩，许可：MIT-0）。

职责：继续导出 v1 同名对象 `HEXAGRAMS` 与 `BAGUA`，保持 v1 导入方
（`divination.py` 及任何 `from hexagram_data import HEXAGRAMS` 的下游）
无需改动即可工作；文本内容改为从 64 卦全文数据底座读取。

数据来源（按优先级，均相对 __file__ 解析，不含绝对路径）：
  1. 本技能 `references/hexagrams-full.json`（随包发布的副本）
  2. 专家包 `references/hexagrams-full.json`（主数据底座）

字段口径：
  - 卦辞取 `judgment`，大象取 `daxiang`，彖传取 `tuan`，爻辞取 `yaos[].text`。
  - 数据底座原文不存标点；爻辞按「爻位名：正文」呈现，句读由呈现层添加，不改字。
  - 底座未提供的文本（如 v1 的 `meaning` 现代义释）一律不写入本模块，
    由调用方的默认值兜底，绝不编造文本。

纯 Python 标准库，python3 运行。
"""

import json
from pathlib import Path

__version__ = "2.0.0"
__author__ = "小浣熊肖恩"
__license__ = "MIT-0"

# 候选数据底座路径（相对本文件解析）
_HERE = Path(__file__).resolve().parent
_DATA_CANDIDATES = (
    _HERE.parent / "references" / "hexagrams-full.json",
    _HERE.parent.parent / "gua" / "references" / "hexagrams-full.json",
)

# 八卦基础属性（v1 原样保留：先天卦象属性，非经文，属传统基础资料）
BAGUA = {
    "乾": {"symbol": "☰", "lines": [1, 1, 1], "nature": "天", "attribute": "刚健", "wuxing": "金", "direction": "西北"},
    "坤": {"symbol": "☷", "lines": [0, 0, 0], "nature": "地", "attribute": "柔顺", "wuxing": "土", "direction": "西南"},
    "震": {"symbol": "☳", "lines": [0, 0, 1], "nature": "雷", "attribute": "动", "wuxing": "木", "direction": "东"},
    "巽": {"symbol": "☴", "lines": [1, 0, 0], "nature": "风", "attribute": "入", "wuxing": "木", "direction": "东南"},
    "坎": {"symbol": "☵", "lines": [0, 1, 0], "nature": "水", "attribute": "险", "wuxing": "水", "direction": "北"},
    "离": {"symbol": "☲", "lines": [1, 0, 1], "nature": "火", "attribute": "丽", "wuxing": "火", "direction": "南"},
    "艮": {"symbol": "☶", "lines": [1, 0, 0], "nature": "山", "attribute": "止", "wuxing": "土", "direction": "东北"},
    "兑": {"symbol": "☱", "lines": [1, 1, 0], "nature": "泽", "attribute": "悦", "wuxing": "金", "direction": "西"},
}


def _load_data_base():
    """定位并加载 64 卦全文数据底座，返回 {seq: {...}} 映射。

    优先用本技能副本，回退到 gua 主底座；两者都缺失时返回空映射，
    由调用方按 v1 行为走默认值，不编造任何文本。
    """
    for candidate in _DATA_CANDIDATES:
        if not candidate.is_file():
            continue
        with open(candidate, "r", encoding="utf-8") as handle:
            payload = json.load(handle)
        return {int(item["seq"]): item for item in payload.get("hexagrams", [])}
    return {}


def _format_yao_text(yao):
    """把底座爻辞条目整理为 v1 形态的「爻位名：正文」。

    底座 `text` 形如「初九潜龙勿用」，首部为爻位名；此处按 label 切分，
    只做断句与标点添加，不改动正文字符。缺任一要素时原样返回 text。
    """
    text = yao.get("text") or ""
    label = yao.get("label") or ""
    if label and text.startswith(label):
        return "{}：{}".format(label, text[len(label):])
    return text


def _build_hexagrams(raw):
    """把数据底座条目转成 v1 兼容结构。

    仅在底座确有该字段时才写入键，缺失字段一律不出现，
    使调用方的 `.get(key, default)` 仍能取到 v1 的默认值。
    """
    result = {}
    for seq, item in raw.items():
        entry = {
            "name": item.get("name"),
            "full_name": item.get("full_name"),
            "upper": item.get("upper_trigram"),
            "lower": item.get("lower_trigram"),
        }

        judgment = item.get("judgment")
        if judgment:
            entry["guaci"] = judgment

        daxiang = item.get("daxiang")
        if daxiang:
            entry["xiang"] = daxiang

        tuan = item.get("tuan")
        if tuan:
            entry["tuan"] = tuan

        yaos = item.get("yaos") or []
        if len(yaos) == 6:
            entry["yaoci"] = [_format_yao_text(yao) for yao in yaos]

        yong = item.get("yongjiu") or item.get("yongliu")
        if yong and yong.get("text"):
            entry["yong"] = "{}：{}".format(yong.get("label", ""), yong["text"]).lstrip("：")

        result[seq] = entry
    return result


_RAW = _load_data_base()

# 六十四卦：键为 1-64 的卦序，值含 name/full_name/upper/lower 及底座实有文本
HEXAGRAMS = _build_hexagrams(_RAW)

# 数据底座命中情况（供自检与排错使用，不参与业务逻辑）
DATA_SOURCE_AVAILABLE = bool(HEXAGRAMS)
