#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""卦象核验工具（v2.1.0）：反推动爻位。

适用场景：用户直接给出卦象或排盘截图，只知道本卦与变卦（有时还给了互卦），
需要核验动爻在哪几爻。本脚本对任意一组（互卦、变卦）约束，逐位试推找出所有
可能的动爻组合，输出候选与自洽结论。

用法：
  python3 verify_gua.py --gua 101000 --hu 011110 --bian 001000
  python3 verify_gua.py --gua "坤上乾下" --bian 010100
  python3 verify_gua.py --gua 101000 --moving 2,5 --json

约定：
  - 六爻自下而上书写，1 为阳、0 为阴，与 `references/naming-conventions.md` 一致。
  - 互卦由本卦唯一决定（本卦 2/3/4 爻为下互卦，3/4/5 爻为上互卦），
    因此互卦是对本卦的强约束：互卦对不上，说明本卦读错了。
  - 变卦由动爻位唯一决定（动爻阴阳翻转），因此变卦用于反推动爻位。

纯 Python 标准库，零第三方依赖，路径一律相对 __file__ 解析。
"""

import argparse
import itertools
import json
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

import gua_qi_gua as qg  # noqa: E402

ENGINE_NAME = "verify_gua"
ENGINE_VERSION = "2.1.0"
SCHEMA_VERSION = "1.0"
DISCLAIMER = "卦象核验为传统文化参考与自我反思之用，不构成医疗、法律、投资、婚姻等专业建议；重大决策请结合现实理性判断。"

YAO_COUNT = 6


def parse_yao_string(text):
    """把六爻串解析为 6 元整数元组。

    Args:
        text: 六爻串（如 "101000"）或「坤上乾下」形式的卦名描述。

    Returns:
        tuple[int, ...]: 自下而上、1 为阳 0 为阴的 6 元元组。

    Raises:
        ValueError: 输入既不是合法六爻串也不是可识别的卦名。
    """
    raw = text.strip()
    if len(raw) == YAO_COUNT and all(ch in "01" for ch in raw):
        return tuple(int(ch) for ch in raw)
    gua_info = lookup_gua(raw)
    if gua_info is not None:
        return tuple(int(ch) for ch in gua_info["binary"])
    raise ValueError(f"无法解析六爻串或卦名：{text}")


def lookup_gua(text):
    """按卦名、全称或「X上Y下」描述查卦，返回数据底座条目。"""
    raw = text.strip()
    for entry in qg.LIUSHISI_GUA.values():
        if raw in (entry["name"], entry["full_name"], entry["index"]):
            return entry
    # 支持「坤上乾下」「坤上乾」两种写法
    parts = raw.replace(" ", "")
    if "上" in parts:
        upper, lower = parts.split("上", 1)
        if lower.endswith("下"):
            lower = lower[:-1]
        entry = qg.LIUSHISI_GUA.get((upper, lower))
        if entry is not None:
            return entry
    return None


def get_hu_yao(yao_tuple):
    """互卦六爻：2/3/4 爻为下互卦，3/4/5 爻为上互卦（自下而上计）。"""
    lower_hu = (yao_tuple[1], yao_tuple[2], yao_tuple[3])
    upper_hu = (yao_tuple[2], yao_tuple[3], yao_tuple[4])
    return lower_hu + upper_hu


def normalize_moving(moving):
    """把动爻位入参规整为去重升序的整数列表。

    Args:
        moving: None、单个整数、整数序列，或逗号分隔字符串（如 "2,5,6"）。
            字符串中的中文逗号与全角空格一并视为分隔符。

    Returns:
        list[int] | None: None 表示未提供动爻位；否则为非空的去重升序列表。

    Raises:
        ValueError: 含非整数项，或爻位越界（不在 1 至 6 之间）。
    """
    if moving is None:
        return None

    if isinstance(moving, str):
        raw_items = [t for t in moving.replace("，", ",").replace(" ", ",").split(",") if t]
    elif isinstance(moving, bool):
        # bool 是 int 的子类，True/False 不应被当作爻位
        raise ValueError(f"动爻位须为 1 至 6 的整数，收到布尔值：{moving!r}")
    elif isinstance(moving, int):
        raw_items = [moving]
    else:
        try:
            raw_items = list(moving)
        except TypeError:
            raise ValueError(f"动爻位须为 None、整数、整数序列或逗号分隔字符串，收到：{moving!r}")

    if not raw_items:
        return None

    positions = []
    for item in raw_items:
        if isinstance(item, bool):
            raise ValueError(f"动爻位须为 1 至 6 的整数，收到布尔值：{item!r}")
        try:
            pos = int(str(item).strip())
        except (TypeError, ValueError):
            raise ValueError(f"动爻位须为 1 至 6 的整数，无法解析：{item!r}")
        if pos < 1 or pos > YAO_COUNT:
            raise ValueError(f"动爻位须在 1 至 {YAO_COUNT} 之间，收到：{pos}")
        positions.append(pos)

    return sorted(set(positions))


def flip_yao(yao_tuple, positions):
    """按动爻位翻转阴阳，得到变卦六爻。

    Args:
        yao_tuple: 本卦六爻（6 元，1 阳 0 阴）。
        positions: 动爻位；形式同 normalize_moving 的 moving。None 或空表示不翻转。

    Returns:
        tuple[int, ...]: 变卦六爻。

    Raises:
        ValueError: 动爻位含非整数项或越界。
    """
    normalized = normalize_moving(positions)
    out = list(yao_tuple)
    for pos in normalized or []:
        out[pos - 1] = 1 - out[pos - 1]
    return tuple(out)


def gua_label(yao_tuple):
    """返回卦名，未收录时返回六爻串。"""
    entry = qg.get_gua_from_yao(tuple(yao_tuple))
    return entry.get("full_name") or entry.get("name") or "".join(str(b) for b in yao_tuple)


def _as_yao_tuple(value):
    """把入参规整为 6 元 0/1 元组；入参可为六爻串或卦名。"""
    if isinstance(value, str):
        return parse_yao_string(value)
    return tuple(int(b) for b in value)


def verify(base_yao, hu_yao=None, bian_yao=None, moving=None):
    """核验本卦与（可选的）互卦、变卦、动爻位是否自洽。

    Args:
        base_yao: 本卦六爻。可传 6 元序列或六爻串（1 阳 0 阴，自下而上）。
        hu_yao: 目标互卦六爻，可为 None；入参形式同 base_yao。
        bian_yao: 目标变卦六爻，可为 None；入参形式同 base_yao。
        moving: 用户声称的动爻位。可传 None、单个整数（如 3）、整数序列
            （如 (2, 5) 或 [2, 5]）、逗号分隔字符串（如 "2,5,6"，中文逗号亦可）。
            统一规整为去重升序的整数列表。

    Returns:
        dict: 含 base/hu 匹配情况、候选动爻位列表、自洽结论与处置建议。

    Raises:
        ValueError: 六爻长度或取值非法，或动爻位非整数或越界。
    """
    base = _as_yao_tuple(base_yao)
    if len(base) != YAO_COUNT or any(b not in (0, 1) for b in base):
        raise ValueError("本卦六爻必须是 6 位 0/1（自下而上，1 为阳）")
    hu_target = _as_yao_tuple(hu_yao) if hu_yao is not None else None
    bian_target = _as_yao_tuple(bian_yao) if bian_yao is not None else None
    moving_claim = normalize_moving(moving)

    hu_actual = get_hu_yao(base)
    hu_match = None if hu_target is None else (hu_actual == hu_target)

    # 逐位试推：全部 64 种动爻组合，看哪些能同时得到目标变卦
    matched, unmatched = [], []
    for size in range(YAO_COUNT + 1):
        for combo in itertools.combinations(range(1, YAO_COUNT + 1), size):
            positions = list(combo)
            derived = flip_yao(base, positions)
            item = {
                "positions": positions,
                "count": len(positions),
                "derived_bian": "".join(str(b) for b in derived),
                "derived_bian_name": gua_label(derived),
            }
            if bian_target is None or derived == bian_target:
                matched.append(item)
            else:
                unmatched.append(item)

    # 只约束本卦与互卦时，候选为全部组合（动爻少者优先已由枚举顺序保证）
    candidates = [m["positions"] for m in matched]
    unique_flag = (bian_target is not None and hu_match is not False and len(candidates) == 1)
    moving_confirmed = None
    if moving_claim is not None and bian_target is not None:
        moving_confirmed = moving_claim in candidates

    if bian_target is None:
        consistent = hu_match is not False
        verdict = "本卦与互卦自洽；未给变卦，动爻位无法唯一反推" if consistent else "本卦与互卦矛盾，本卦读取有误"
    elif not candidates:
        consistent = False
        verdict = "没有任何动爻组合能得到该变卦，本卦或变卦至少有一处读错"
    elif unique_flag:
        consistent = hu_match is not False
        if hu_match is False:
            verdict = "变卦可对上，但互卦与本卦矛盾，需复核本卦读数"
        elif not candidates[0]:
            verdict = "本卦与变卦相同，为静卦（无动爻），取辞按 rule 1 用本卦卦辞"
        else:
            verdict = "动爻位唯一确定为第 %s 爻" % "、".join(str(p) for p in candidates[0])
    else:
        consistent = hu_match is not False
        head = "、".join("/".join(str(p) for p in c) if c else "静卦" for c in candidates[:6])
        more = "等" if len(candidates) > 6 else ""
        verdict = f"变卦可由多组动爻组合得到（{head}{more}），取辞前须与用户确认动爻标记"

    notes = []
    if hu_match is False:
        notes.append("互卦与本卦不符：按本卦推算的互卦为「%s」，用户所给为「%s」，请复核本卦六爻读取"
                     % (gua_label(hu_actual), gua_label(hu_target)))
    if bian_target is not None and not candidates:
        notes.append("变卦无法由本卦推出：目标变卦「%s」，本卦为「%s」" % (gua_label(bian_target), gua_label(base)))
    if moving_confirmed is False and bian_target is not None:
        notes.append("用户标注的动爻位与变卦不符：所标 %s，候选为 %s"
                     % (moving_claim, candidates))
    if moving_confirmed is True:
        notes.append("用户标注的动爻位与变卦一致，取辞按此动爻位执行")
    notes.append("互卦与变卦为强约束：图上动爻标记有偏移时，以能同时对上互卦与变卦的组合为准")

    return {
        "engine": ENGINE_NAME,
        "engine_version": ENGINE_VERSION,
        "schema_version": SCHEMA_VERSION,
        "base": {
            "binary": "".join(str(b) for b in base),
            "name": gua_label(base),
        },
        "hu": {
            "given": None if hu_target is None else "".join(str(b) for b in hu_target),
            "given_name": None if hu_target is None else gua_label(hu_target),
            "derived": "".join(str(b) for b in hu_actual),
            "derived_name": gua_label(hu_actual),
            "match": hu_match,
        },
        "bian": {
            "given": None if bian_target is None else "".join(str(b) for b in bian_target),
            "given_name": None if bian_target is None else gua_label(bian_target),
        },
        "moving_claimed": moving_claim,
        "moving_confirmed": moving_confirmed,
        "moving_candidates": candidates,
        "candidate_detail": matched,
        "unmatched_count": len(unmatched),
        "unique": unique_flag,
        "consistent": consistent,
        "verdict": verdict,
        "notes": notes,
        "disclaimer": DISCLAIMER,
    }


def render_text(report):
    """把核验报告渲染为文本。"""
    lines = []
    lines.append("【卦象核验】")
    lines.append("=" * 60)
    lines.append(f"本卦：{report['base']['name']}（{report['base']['binary']}）")
    hu = report["hu"]
    if hu["given"] is None:
        lines.append("互卦：未提供（本卦推算为 %s %s）" % (hu["derived_name"], hu["derived"]))
    else:
        flag = "一致" if hu["match"] else "不一致"
        lines.append(f"互卦：用户提供 {hu['given_name']} {hu['given']}；本卦推算 {hu['derived_name']} {hu['derived']}（{flag}）")
    bian = report["bian"]
    if bian["given"] is None:
        lines.append("变卦：未提供")
    else:
        lines.append(f"变卦：用户提供 {bian['given_name']} {bian['given']}")
    if report["moving_claimed"] is None:
        lines.append("用户标注动爻：未提供")
    else:
        lines.append("用户标注动爻：第 %s 爻" % "、".join(str(p) for p in report["moving_claimed"]))
    lines.append("-" * 60)
    lines.append("候选动爻位（动爻少者优先）：")
    if not report["moving_candidates"]:
        lines.append("  无")
    for cand in report["moving_candidates"][:12]:
        desc = "、".join(str(p) for p in cand) if cand else "无动爻（静卦）"
        lines.append(f"  第 {desc} 爻 → 变卦 {report['candidate_detail'][report['moving_candidates'].index(cand)]['derived_bian_name']}")
    if len(report["moving_candidates"]) > 12:
        lines.append(f"  另有 {len(report['moving_candidates']) - 12} 组候选")
    lines.append("-" * 60)
    lines.append(f"自洽：{'是' if report['consistent'] else '否'}")
    lines.append(f"结论：{report['verdict']}")
    if report["notes"]:
        lines.append("处置要点：")
        for note in report["notes"]:
            lines.append(f"  · {note}")
    lines.append("")
    lines.append(report["disclaimer"])
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description="卦象核验：反推动爻位，校验本卦/互卦/变卦自洽性")
    parser.add_argument("--gua", required=True, help="本卦六爻串（自下而上，1 阳 0 阴）或卦名")
    parser.add_argument("--hu", default=None, help="目标互卦六爻串或卦名")
    parser.add_argument("--bian", default=None, help="目标变卦六爻串或卦名")
    parser.add_argument("--moving", default=None,
                        help="用户标注的动爻位，单个数字或逗号分隔，如 3 或 2,5,6")
    parser.add_argument("--json", action="store_true", help="输出 JSON 信封")
    args = parser.parse_args(argv)

    try:
        base = parse_yao_string(args.gua)
        hu = parse_yao_string(args.hu) if args.hu else None
        bian = parse_yao_string(args.bian) if args.bian else None
        report = verify(base, hu, bian, args.moving)
    except (ValueError, KeyError) as exc:
        print(f"[错误] {exc}", file=sys.stderr)
        print("处置：六爻串须为 6 位 0/1（自下而上，1 为阳）；卦名可直接用「乾」「地天泰」或「坤上乾下」。", file=sys.stderr)
        print("      动爻位可传单个数字（3）或逗号分隔（2,5,6），取值须在 1 至 6 之间。", file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=1))
    else:
        print(render_text(report))
    return 0 if report["consistent"] else 1


if __name__ == "__main__":
    sys.exit(main())
