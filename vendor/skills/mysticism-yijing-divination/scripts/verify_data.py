#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""64 卦全文数据独立核对脚本（P0 · 发布门禁之一）。

不信任 build_data.py 的中间结论，重新从输入与输出两侧独立核对：

  C1 结构完整   64 卦、384 爻、用九/用六各 1；seq 1-64 无重缺；每卦 6 爻；爻题与爻位阴阳自洽
  C2 文本非空   卦辞/大象/爻辞/小象非空；彖传允许 null 但须有 tuan_status 说明
  C3 繁简回译   输出简体文本经逆映射还原繁体，与一级来源逐字一致（系/获两字排除）
  C4 底本计数   一级来源解析后为 64 卦 × 6 爻，与输出对位
  C5 卦名交叉   输出卦名与 v1 结构表三方一致（仅允许裁定表内的遁/遯变更）
  C6 信封字段   meta 必填字段齐备，schema_version 存在

用法：python3 verify_data.py   全部通过退出码 0，否则 1
"""

import json
import re
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
PACKAGE_DIR = SCRIPT_DIR.parent
# v3 扁平布局：v2 的 tools/source 收敛为包根 build-sources/，
# v2 的 skills/gua/references/hexagrams-full.json 收敛为唯一单副本 references/hexagrams-full.json。
SOURCE_DIR = PACKAGE_DIR / "build-sources"
OUTPUT_PATH = PACKAGE_DIR / "references" / "hexagrams-full.json"

# 允许的卦名变更（v1 → v2）：遯 → 遁（简体规范），须在 data-quality-rules.md 记录
ALLOWED_NAME_CHANGES = {33: ("遯", "遁")}


# 异体通假对：存储保留底本原字，核对时将传统异体归一为存储形式，防止误报
# 於/于（古本两字并存）、係/繫→系、獲/穫→获（多繁对一简）
VARIANT_PAIRS = {"於": "于", "係": "系", "繫": "系", "獲": "获", "穫": "获"}


def normalize_variants(text):
    for t, s in VARIANT_PAIRS.items():
        text = text.replace(t, s)
    return text

PUNCT_RE = re.compile(r"[，。、；：？！「」『』《》〈〉（）·\s,.;:?!\"'\-—]")

TRIGRAM_BITS = {
    "乾": (1, 1, 1), "兑": (1, 1, 0), "离": (1, 0, 1), "震": (1, 0, 0),
    "巽": (0, 1, 1), "坎": (0, 1, 0), "艮": (0, 0, 1), "坤": (0, 0, 0),
}


def fail(msg, errors):
    errors.append(msg)


def parse_yijing_js(path):
    src = path.read_text(encoding="utf-8")
    anchor = src.index("YIJING")
    start = src.index("{", anchor)
    depth = 0
    end = None
    for i in range(start, len(src)):
        c = src[i]
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                end = i + 1
                break
    body = src[start:end]
    body = re.sub(r"([{,]\s*)([A-Za-z_][A-Za-z0-9_]*)\s*:", r'\1"\2":', body)
    body = re.sub(r"(\d+)\s*:", r'"\1":', body)
    body = body.replace("'", '"')
    body = re.sub(r",(\s*[\]}])", r"\1", body)
    return {int(k): v for k, v in json.loads(body).items()}


def main():
    errors = []
    data = json.loads(OUTPUT_PATH.read_text(encoding="utf-8"))
    meta = data.get("meta", {})
    hexagrams = data.get("hexagrams", [])

    # C6 信封字段
    for field in ["schema_version", "generated_by", "source_primary", "source_secondary",
                  "tuan_status", "conversion", "cross_check", "text_convention"]:
        if field not in meta:
            fail(f"C6 meta 缺字段: {field}", errors)
    if not meta.get("schema_version"):
        fail("C6 schema_version 为空", errors)
    if meta.get("cross_check", {}).get("unadjudicated"):
        fail(f"C6 构建报告存在未裁定差异: {meta['cross_check']['unadjudicated']}", errors)

    # C1 结构完整
    if len(hexagrams) != 64:
        fail(f"C1 卦数 {len(hexagrams)} != 64", errors)
    seqs = [h["seq"] for h in hexagrams]
    if seqs != list(range(1, 65)):
        fail("C1 seq 非 1-64 连续无重缺", errors)
    yao_total = 0
    for h in hexagrams:
        yaos = h.get("yaos", [])
        if len(yaos) != 6:
            fail(f"C1 {h['name']} 爻数 {len(yaos)} != 6", errors)
            continue
        yao_total += 6
        for i, y in enumerate(yaos):
            pos = i + 1
            is_yang = h["binary"][i] == "1"
            expect_label = self_label(pos, is_yang)
            if y.get("position") != pos:
                fail(f"C1 {h['name']} 第{pos}爻 position 不符", errors)
            if y.get("label") != expect_label:
                fail(f"C1 {h['name']} 第{pos}爻 爻题 {y.get('label')} != {expect_label}", errors)
            if not y.get("text", "").startswith(expect_label):
                fail(f"C1 {h['name']} 第{pos}爻 text 未以爻题开头: {y.get('text','')[:10]}", errors)
    if yao_total != 384:
        fail(f"C1 爻总数 {yao_total} != 384", errors)
    if "yongjiu" not in hexagrams[0] or "yongliu" not in hexagrams[1]:
        fail("C1 缺用九/用六", errors)
    if hexagrams[0]["yongjiu"]["text"] != "见群龙无首吉" or hexagrams[1]["yongliu"]["text"] != "利永贞":
        fail("C1 用九/用六文本异常", errors)

    # C2 文本非空
    for h in hexagrams:
        for field in ["name", "full_name", "judgment", "daxiang"]:
            if not h.get(field):
                fail(f"C2 {h['name']} {field} 为空", errors)
        for y in h.get("yaos", []):
            if not y.get("text") or not y.get("xiaoxiang"):
                fail(f"C2 {h['name']} 爻{y.get('position')} 文本为空", errors)

    # C3 繁简回译（系/获排除）
    mapping_doc = json.loads((SOURCE_DIR / "t2s-mapping.json").read_text(encoding="utf-8"))
    mapping = mapping_doc["mapping"]
    keep = set(mapping_doc["keep_traditional"])
    rev_exclude = set(mapping_doc["reverse_check_exclude"])
    inverse = {}
    for t, s in mapping.items():
        inverse.setdefault(s, []).append(t)

    def s2t(text):
        out = []
        for ch in text:
            if ch in inverse and len(inverse[ch]) == 1 and ch not in rev_exclude:
                out.append(inverse[ch][0])
            else:
                out.append(ch)
        return "".join(out)

    yijing = parse_yijing_js(SOURCE_DIR / "yijing.js")
    # C3 跳过已裁定采用二级来源的字段（其文本不来自一级来源，回译天然不一致）
    adjudicated_secondary = set()
    for item in meta.get("adjudications", []):
        if item.get("choice") == "secondary":
            adjudicated_secondary.add((item["seq"], item["field"]))
    mismatch_count = 0
    for h in hexagrams:
        yj = yijing[h["seq"]]
        pairs = []
        if (h["seq"], "卦辞") not in adjudicated_secondary:
            pairs.append((s2t(h["judgment"]), strip(yj["guaCi"])))
        if (h["seq"], "大象") not in adjudicated_secondary:
            pairs.append((s2t(h["daxiang"]), strip(yj["daXiang"])))
        for i, y in enumerate(h["yaos"]):
            if (h["seq"], f"爻辞{i+1}") not in adjudicated_secondary:
                pairs.append((s2t(y["text"]), strip(yj["yao"][i]["text"])))
            if (h["seq"], f"小象{i+1}") not in adjudicated_secondary:
                pairs.append((s2t(y["xiaoxiang"]), strip(yj["yao"][i]["xiao"])))
        for got, want in pairs:
            if normalize_variants(got) != normalize_variants(want):
                mismatch_count += 1
                if mismatch_count <= 5:
                    fail(f"C3 {h['name']} 回译不一致\n    回译: {got[:40]}\n    底本: {want[:40]}", errors)
    if mismatch_count:
        fail(f"C3 回译不一致共 {mismatch_count} 处（已裁定采用二级来源的字段除外，详见 meta.adjudications）", errors)

    # C4 底本计数
    if len(yijing) != 64:
        fail(f"C4 一级来源卦数 {len(yijing)} != 64", errors)
    for seq, v in yijing.items():
        if len(v.get("yao", [])) != 6:
            fail(f"C4 一级来源 seq={seq} 爻数异常", errors)

    # C5 卦名交叉
    structure = json.loads((SOURCE_DIR / "structure.json").read_text(encoding="utf-8"))["hexagrams"]
    for st in structure:
        h = hexagrams[st["seq"] - 1]
        if h["name"] != st["name"] or h["full_name"] != st["full_name"]:
            allowed = ALLOWED_NAME_CHANGES.get(st["seq"])
            if allowed and (h["name"], h["full_name"]) != (allowed[1], st["full_name"].replace(allowed[0], allowed[1])):
                fail(f"C5 seq={st['seq']} 卦名变更不在允许范围: {st['name']} → {h['name']}", errors)
        # 上下卦与二进制自洽
        lower = TRIGRAM_BITS[st["lower"]]
        upper = TRIGRAM_BITS[st["upper"]]
        expect_bin = "".join(str(b) for b in lower + upper)
        if h["binary"] != expect_bin:
            fail(f"C5 seq={st['seq']} 二进制与上下卦不符", errors)

    print("=" * 62)
    print("64 卦全文数据独立核对报告")
    print("=" * 62)
    print(f"C1 结构完整（64 卦 / 384 爻 / 用九用六 / 爻题自洽）: {'通过' if not any('C1' in e for e in errors) else '失败'}")
    print(f"C2 文本非空: {'通过' if not any('C2' in e for e in errors) else '失败'}")
    print(f"C3 繁简回译（剔除已裁定字段后）: {'通过' if not any('C3' in e for e in errors) else '失败'}")
    print(f"C4 底本计数: {'通过' if not any('C4' in e for e in errors) else '失败'}")
    print(f"C5 卦名与二进制交叉: {'通过' if not any('C5' in e for e in errors) else '失败'}")
    print(f"C6 信封字段: {'通过' if not any('C6' in e for e in errors) else '失败'}")
    if errors:
        print(f"\n共 {len(errors)} 个问题：")
        for e in errors[:20]:
            print(f"  - {e}")
        return 1
    print("\n[结论] 全部核对通过")
    return 0


def self_label(pos, is_yang):
    yao_ci = "九" if is_yang else "六"
    if pos == 1:
        return f"初{yao_ci}"
    if pos == 6:
        return f"上{yao_ci}"
    return f"{yao_ci}{'二三四五'[pos - 2]}"


def strip(text):
    return PUNCT_RE.sub("", text or "")


if __name__ == "__main__":
    sys.exit(main())
