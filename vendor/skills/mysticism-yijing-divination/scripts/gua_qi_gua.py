#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""易经起卦主驱动引擎（v2.0.0）。

职责：铜钱法起卦，得本卦与变卦，输出完整卦象结构与解卦取辞依据。
数据底座：references/hexagrams-full.json（64 卦全文，448+2 条已核对）。

兼容承诺（v1 入口全部保留）：
  - CLI：python3 qi_gua.py "问题"（位置参数），文本输出结构与 v1 一致（新增内容只追加不改写）
  - 导入 API：qi_gua(question) 返回字典键集合与 v1 一致，仅新增键
  - 常量：HEXAGRAM_DATA、BAGUA、BAGUA_NAMES、LIUSHISI_GUA 保留

新增能力（只增不改）：
  - 互卦计算（本卦 2/3/4 爻为下互卦，3/4/5 爻为上互卦）
  - select_texts()：七种变爻取辞规则代码化
  - --json：统一 JSON 信封输出
  - --seed：可复现起卦（默认仍为问题+时间哈希，行为同 v1）

纯 Python 标准库，python3 运行。
"""

import argparse
import hashlib
import json
import random
import sys
from datetime import datetime
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
DATA_PATH = SCRIPT_DIR.parent / "references" / "hexagrams-full.json"

ENGINE_NAME = "qi_gua"
ENGINE_VERSION = "2.0.0"
SCHEMA_VERSION = "1.0"
DISCLAIMER = "卦象为传统文化参考与自我反思之用，不构成医疗、法律、投资、婚姻等专业建议；重大决策请结合现实理性判断。"

BAGUA = {
    (1, 1, 1): "乾",
    (1, 1, 0): "兑",
    (1, 0, 1): "离",
    (1, 0, 0): "震",
    (0, 1, 1): "巽",
    (0, 1, 0): "坎",
    (0, 0, 1): "艮",
    (0, 0, 0): "坤",
}

BAGUA_NAMES = {
    "乾": "天",
    "兑": "泽",
    "离": "火",
    "震": "雷",
    "巽": "风",
    "坎": "水",
    "艮": "山",
    "坤": "地",
}


def _load_full_data():
    """从数据底座加载 64 卦全文；文件缺失时退化为空表（由 selftest 把关）。"""
    try:
        with open(DATA_PATH, encoding="utf-8") as f:
            payload = json.load(f)
    except (OSError, json.JSONDecodeError):
        return [], {}
    entries = []
    by_key = {}
    for h in payload.get("hexagrams", []):
        entry = {
            "index": f"{h['seq']:02d}",
            "name": h["name"],
            "full_name": h["full_name"],
            "symbol": h.get("unicode_symbol", ""),
            "judgment": h.get("judgment", ""),
            "upper_lower": f"{h['upper_trigram']}上{h['lower_trigram']}下",
            "palace": h.get("palace", ""),
            "upper": h["upper_trigram"],
            "lower": h["lower_trigram"],
            "binary": h.get("binary", ""),
            "daxiang": h.get("daxiang", ""),
            "tuan": h.get("tuan"),
            "yaos": h.get("yaos", []),
            "yongjiu": h.get("yongjiu"),
            "yongliu": h.get("yongliu"),
        }
        entries.append(entry)
        by_key[(entry["upper"], entry["lower"])] = entry
    return entries, by_key


HEXAGRAM_DATA, LIUSHISI_GUA = _load_full_data()


def throw_three_coins(seed):
    random.seed(seed)
    results = []
    for i in range(3):
        coin = random.choice([2, 3])
        results.append(coin)
    return sum(results), results


def get_yao_type(sum_value):
    if sum_value == 6:
        return 0, "老阴(变爻)", True
    elif sum_value == 7:
        return 1, "少阳", False
    elif sum_value == 8:
        return 0, "少阴", False
    elif sum_value == 9:
        return 1, "老阳(变爻)", True
    else:
        return None, "未知", False


def get_gua_from_yao(yao_tuple):
    lower_gua = (yao_tuple[0], yao_tuple[1], yao_tuple[2])
    upper_gua = (yao_tuple[3], yao_tuple[4], yao_tuple[5])

    lower_name = BAGUA.get(lower_gua, "未知")
    upper_name = BAGUA.get(upper_gua, "未知")

    gua_key = (upper_name, lower_name)

    if gua_key in LIUSHISI_GUA:
        return LIUSHISI_GUA[gua_key]

    lower_element = BAGUA_NAMES.get(lower_name, "未知")
    upper_element = BAGUA_NAMES.get(upper_name, "未知")

    full_name = f"{upper_element}{lower_element}"
    return {
        "index": "00",
        "name": f"{upper_name}{lower_name}",
        "full_name": full_name,
        "symbol": "",
        "judgment": "",
        "upper_lower": f"{upper_name}上{lower_name}下",
        "palace": "",
        "upper": upper_name,
        "lower": lower_name,
        "binary": "".join(str(b) for b in yao_tuple),
        "daxiang": "",
        "tuan": None,
        "yaos": [],
        "yongjiu": None,
        "yongliu": None,
    }


def get_hu_gua(yao_tuple):
    """互卦：本卦 2/3/4 爻为下互卦，3/4/5 爻为上互卦（自下而上计）。"""
    lower_hu = (yao_tuple[1], yao_tuple[2], yao_tuple[3])
    upper_hu = (yao_tuple[2], yao_tuple[3], yao_tuple[4])
    return get_gua_from_yao(lower_hu + upper_hu)


def select_texts(gua_info, changing_positions, bian_gua_info=None):
    """七种变爻取辞规则（与 v1 references 规则逐条一致）。

    changing_positions: 动爻爻位列表（1-6，自下而上）
    返回：{rule, rule_name, basis: [{source, label, text}], note}
    """
    positions = sorted(changing_positions)
    count = len(positions)
    gua_name = gua_info.get("full_name", "")
    yaos = gua_info.get("yaos", [])

    def yao_text(pos):
        if 1 <= pos <= 6 and pos <= len(yaos):
            return {"source": f"{gua_name}·{yaos[pos-1]['label']}", "label": yaos[pos - 1]["label"],
                    "text": yaos[pos - 1]["text"]}
        return {"source": f"{gua_name}·第{pos}爻", "label": f"第{pos}爻", "text": ""}

    def gua_ci(g):
        return {"source": f"{g.get('full_name','')}·卦辞", "label": "卦辞", "text": g.get("judgment", "")}

    if count == 0:
        return {"rule": 1, "rule_name": "六爻不变（静卦）", "basis": [gua_ci(gua_info)],
                "note": "静卦以本卦卦辞断之"}
    if count == 1:
        return {"rule": 2, "rule_name": "一爻变", "basis": [yao_text(positions[0])],
                "note": "以该变爻爻辞断之"}
    if count == 2:
        return {"rule": 3, "rule_name": "二爻变", "basis": [yao_text(p) for p in positions],
                "note": "以两个变爻爻辞断之，以上爻为主"}
    if count == 3:
        basis = [gua_ci(gua_info)]
        if bian_gua_info:
            basis.append(gua_ci(bian_gua_info))
        return {"rule": 4, "rule_name": "三爻变", "basis": basis,
                "note": "以本卦卦辞结合变卦卦辞综合解读"}
    if count == 4:
        rest = [p for p in range(1, 7) if p not in positions]
        return {"rule": 5, "rule_name": "四爻变", "basis": [yao_text(p) for p in rest],
                "note": "以两个静爻爻辞断之，以下爻爻辞为主"}
    if count == 5:
        rest = [p for p in range(1, 7) if p not in positions]
        return {"rule": 6, "rule_name": "五爻变", "basis": [yao_text(p) for p in rest],
                "note": "以变卦的静爻爻辞断之"}
    # count == 6
    if gua_info.get("name") == "乾" and gua_info.get("yongjiu"):
        return {"rule": 7, "rule_name": "六爻皆变（乾）", "basis": [
            {"source": "乾为天·用九", "label": "用九", "text": gua_info["yongjiu"]["text"]}],
            "note": "乾卦六爻皆变，用「用九」断之"}
    if gua_info.get("name") == "坤" and gua_info.get("yongliu"):
        return {"rule": 7, "rule_name": "六爻皆变（坤）", "basis": [
            {"source": "坤为地·用六", "label": "用六", "text": gua_info["yongliu"]["text"]}],
            "note": "坤卦六爻皆变，用「用六」断之"}
    basis = []
    if bian_gua_info:
        basis.append(gua_ci(bian_gua_info))
    return {"rule": 7, "rule_name": "六爻皆变", "basis": basis,
            "note": "以变卦卦辞断之"}


def qi_gua(question, seed=None):
    current_time = datetime.now()
    time_str = current_time.strftime("%Y-%m-%d %H:%M:%S")

    if seed is None:
        combined = f"{question}|{time_str}"
        hash_obj = hashlib.md5(combined.encode('utf-8'))
        seed = int(hash_obj.hexdigest(), 16)

    gua_yao = []
    yao_details = []

    for i in range(6):
        current_seed = seed + i
        sum_value, coins = throw_three_coins(current_seed)
        yao_value, yao_name, is_changing = get_yao_type(sum_value)
        gua_yao.append(yao_value)
        yao_details.append({
            "position": i + 1,
            "coins_sum": sum_value,
            "coins": coins,
            "yao_type": yao_name,
            "yao_value": yao_value,
            "is_changing": is_changing
        })

    gua_tuple = tuple(gua_yao)
    gua_info = get_gua_from_yao(gua_tuple)

    bian_gua_yao = []
    for i, yao in enumerate(yao_details):
        if yao["is_changing"]:
            bian_gua_yao.append(1 if yao["yao_value"] == 0 else 0)
        else:
            bian_gua_yao.append(yao["yao_value"])

    bian_gua_tuple = tuple(bian_gua_yao)
    bian_gua_info = get_gua_from_yao(bian_gua_tuple)

    changing_positions = [y["position"] for y in yao_details if y["is_changing"]]
    hu_gua_info = get_hu_gua(gua_tuple)
    texts = select_texts(gua_info, changing_positions, bian_gua_info)

    result = {
        "question": question,
        "time": time_str,
        "gua_info": gua_info,
        "gua_name": gua_info["name"],
        "gua_full_name": gua_info["full_name"],
        "bian_gua_info": bian_gua_info,
        "bian_gua_name": bian_gua_info["name"],
        "bian_gua_full_name": bian_gua_info["full_name"],
        "yao_details": yao_details,
        "binary_sequence": gua_tuple,
        "bian_binary_sequence": bian_gua_tuple,
        # 以下为 v2 新增键（只增不改）
        "hu_gua_info": hu_gua_info,
        "hu_gua_name": hu_gua_info["name"],
        "hu_gua_full_name": hu_gua_info["full_name"],
        "changing_positions": changing_positions,
        "selected_texts": texts,
    }
    return result


def print_gua_info(label, gua_info):
    print(f"【{label}】{gua_info['index']} {gua_info['name']} - {gua_info['full_name']} {gua_info['symbol']}")
    if gua_info["judgment"]:
        print(f"卦辞: {gua_info['judgment']}")
    print(f"上下卦: {gua_info['upper_lower']}")
    if gua_info["palace"]:
        print(f"所属宫: {gua_info['palace']}")


def format_trigram(bits):
    trigram = tuple(bits)
    trigram_name = BAGUA.get(trigram, "未知")
    return f"{trigram_name}({''.join(map(str, trigram))})"


def print_sequence_info(label, yao_tuple):
    lower_bits = yao_tuple[:3]
    upper_bits = yao_tuple[3:]
    six_bits = "".join(map(str, yao_tuple))
    print(f"{label}六爻: {six_bits} (自下而上)")
    print(f"{label}下卦: {format_trigram(lower_bits)}")
    print(f"{label}上卦: {format_trigram(upper_bits)}")


def draw_gua(yao_tuple, title="", yao_details=None):
    print(f"\n{title}")
    print("┌──────┐")
    for i in range(5, -1, -1):
        yao_value = yao_tuple[i]
        if yao_value == 1:
            yao_symbol = "▅▅▅▅▅"
        else:
            yao_symbol = "▅▅ ▅▅"

        change_mark = ""
        if yao_details and yao_details[i]['is_changing']:
            coins_sum = yao_details[i]['coins_sum']
            if coins_sum == 9:
                change_mark = " ○"
            elif coins_sum == 6:
                change_mark = " ×"

        print(f"│{yao_symbol}│{change_mark}")
    print("└──────┘")


def print_selected_texts(texts):
    print(f"\n解卦取辞依据（{texts['rule_name']}）：{texts['note']}")
    print("-" * 60)
    for item in texts["basis"]:
        print(f"  {item['source']}：{item['text']}")


def print_result(result):
    print(f"\n{'='*60}")
    print(f"问题: {result['question']}")
    print(f"起卦时间: {result['time']}")
    print(f"{'='*60}")

    print()
    print_gua_info("本卦", result["gua_info"])
    draw_gua(result['binary_sequence'], "本卦图形", result['yao_details'])

    print(f"\n本卦六爻详情 (从上到下显示):")
    print("-" * 60)
    for yao in reversed(result['yao_details']):
        yao_symbol = "▅▅▅▅▅" if yao['yao_value'] == 1 else "▅▅ ▅▅"
        change_mark = " ← 变" if yao['is_changing'] else ""
        coins_str = "+".join(map(str, yao['coins']))
        print(f"第{yao['position']}爻: {yao_symbol} ({yao['yao_type']}, {coins_str}={yao['coins_sum']}){change_mark}")

    print()
    print_sequence_info("本卦", result["binary_sequence"])

    if result['bian_gua_name'] != result['gua_name']:
        print(f"\n{'='*60}")
        print_gua_info("变卦", result["bian_gua_info"])
        draw_gua(result['bian_binary_sequence'], "变卦图形", result['yao_details'])

        print(f"\n变卦六爻详情 (从上到下显示):")
        print("-" * 60)
        for i in range(5, -1, -1):
            yao = result['yao_details'][i]
            bian_yao_value = result['bian_binary_sequence'][i]
            yao_symbol = "▅▅▅▅▅" if bian_yao_value == 1 else "▅▅ ▅▅"
            change_mark = " ← 变" if yao['is_changing'] else ""
            coins_str = "+".join(map(str, yao['coins']))
            yao_type = "老阳" if yao['coins_sum'] == 9 else ("老阴" if yao['coins_sum'] == 6 else ("少阳" if bian_yao_value == 1 else "少阴"))
            print(f"第{yao['position']}爻: {yao_symbol} ({yao_type}, {coins_str}={yao['coins_sum']}){change_mark}")

        print()
        print_sequence_info("变卦", result["bian_binary_sequence"])
    else:
        print(f"\n{'='*60}")
        print("【变卦】无变卦（无变爻）")

    # v2 新增：互卦与取辞依据（追加在 v1 输出之后，不改写 v1 结构）
    print(f"\n{'='*60}")
    print_gua_info("互卦", result["hu_gua_info"])
    print_selected_texts(result["selected_texts"])

    print(f"{'='*60}\n")


def build_envelope(result):
    return {
        "engine": ENGINE_NAME,
        "engine_version": ENGINE_VERSION,
        "schema_version": SCHEMA_VERSION,
        "question": result["question"],
        "method": "coin-md5",
        "timestamp": result["time"],
        "result": result,
        "disclaimer": DISCLAIMER,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description="易经起卦主驱动引擎：铜钱法起卦，输出本卦/变卦/互卦与取辞依据")
    parser.add_argument("question", nargs="*", help="所问之事（位置参数，兼容 v1）")
    parser.add_argument("--json", action="store_true", help="输出统一 JSON 信封")
    parser.add_argument("--seed", type=int, default=None, help="指定随机种子（可复现）")
    args = parser.parse_args(argv)

    question = " ".join(args.question).strip()
    if not question:
        question = input("请输入你的问题: ")

    result = qi_gua(question, seed=args.seed)

    if args.json:
        print(json.dumps(build_envelope(result), ensure_ascii=False, indent=1))
    else:
        print_result(result)
    return 0


if __name__ == "__main__":
    sys.exit(main())
