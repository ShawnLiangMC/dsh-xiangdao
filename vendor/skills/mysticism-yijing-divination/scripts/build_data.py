#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""64 卦全文数据构建管道（P0 · 数据层唯一构建入口）。

输入（build-sources/）：
  yijing.js            一级来源：十三经注疏本《周易》经文（繁体，MIT 快照）
  cyber-hexagrams.json 二级来源：v1 本包 cyber 数据（简体，含彖传）
  structure.json       结构来源：v1 gua HEXAGRAM_DATA（seq/上下卦/八宫/卦符）
  t2s-mapping.json     繁简逐字映射（人工复核版）

输出：
  references/hexagrams-full.json   64 卦全文数据（简体，不存标点）

纪律：
  - 确定性计算走脚本，禁止心算；本脚本纯标准库。
  - 繁简转换只认显式映射表；未覆盖字符原样保留并计入待裁报告。
  - 交叉核对：一级来源（繁）转换结果 vs 二级来源（简），剥离标点后逐字段比对。
  - 每一处差异必须人工裁定（ADJUDICATIONS 表），未裁定即构建失败。
  - 彖传仅取自二级来源，状态如实标注；不拿待核数据充数。

用法：
  python3 build_data.py            # 构建并打印审计报告
  python3 build_data.py --check    # 只跑交叉核对，不写输出
"""

import json
import hashlib
import re
import sys
from datetime import datetime
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
PACKAGE_DIR = SCRIPT_DIR.parent
SOURCE_DIR = PACKAGE_DIR / "tools" / "source"
OUTPUT_PATH = PACKAGE_DIR / "skills" / "gua" / "references" / "hexagrams-full.json"

# 随包副本：gua 为主副本，另三个子技能各带一份，以便独立安装。
# 不变量：四份由本脚本一次构建产出，必须逐字节一致；手工改动副本会被包级总检判失败。
# liuyao-yijing 与 xiaoliuren 运行时不需要该数据文件（各有自有数据表），不配副本。
BUNDLED_COPIES = (
    PACKAGE_DIR / "skills" / "meihua-yishu-divination" / "references" / "hexagrams-full.json",
    PACKAGE_DIR / "skills" / "yi" / "references" / "hexagrams-full.json",
    PACKAGE_DIR / "skills" / "cyber-iching-master" / "references" / "hexagrams-full.json",
)

# 用九 / 用六：通行本《周易》附辞（公有领域，无版本争议）
YONGJIU = {"label": "用九", "text": "见群龙无首吉"}
YONGLIU = {"label": "用六", "text": "利永贞"}

# 彖传抽核样本（基于模型对通行彖传文本的独立比对，非权威底本，结论如实标注）
TUAN_SPOT_CHECK = {
    1: "大哉乾元万物资始乃统天云行雨施品物流形大明终始六位时成时乘六龙以御天乾道变化各正性命保合太和乃利贞首出庶物万国咸宁",
    2: "至哉坤元万物资生乃顺承天坤厚载物德合无疆含弘光大品物咸亨牝马地类行地无疆柔顺利贞君子攸行先迷失道后顺得常西南得朋乃与类行东北丧朋乃终有庆安贞之吉应地无疆",
    11: "泰小往大来吉亨则是天地交而万物通也上下交而其志同也内阳而外阴内健而外顺内君子而外小人君子道长小人道消也",
    12: "否之匪人不利君子贞大往小来则是天地不交而万物不通也上下不交而天下无邦也内阴而外阳内柔而外刚内小人而外君子小人道长君子道消也",
    15: "谦亨天道下济而光明地道卑而上行天道亏盈而益谦地道变盈而流谦鬼神害盈而福谦人道恶盈而好谦谦尊而光卑而不可逾君子之终也",
    24: "复亨刚反动而以顺行是以出入无疾朋来无咎反复其道七日来复天行也利有攸往刚长也复其见天地之心乎",
}

# 差异裁定表：每一处交叉核对不一致都必须在此裁定，未列出即构建失败。
# choice: primary=采用一级来源（繁转简）; secondary=采用二级来源（简体）
# 裁定原则：一级来源（十三经注疏本）优先；能确定一级来源该处有误或不全时采用二级。
ADJUDICATIONS = {
    (5, "小象2"): {"choice": "secondary", "reason": "二级作「以吉终也」，与注疏及《周易本义》合；一级该句有倒文"},
    (6, "小象2"): {"choice": "secondary", "reason": "二级作「归逋窜也」，与注疏合；一级「归而逋也」为异文"},
    (7, "小象5"): {"choice": "secondary", "reason": "二级作「弟子舆尸」，与六五爻辞「弟子舆尸」互证；一级「舆师」为讹字"},
    (10, "大象"): {"choice": "secondary", "reason": "二级作「定民志」，与注疏合；一级「安民志」为异文"},
    (11, "大象"): {"choice": "secondary", "reason": "二级作「财成」，注疏原文作财成（财通裁）"},
    (28, "卦辞"): {"choice": "secondary", "reason": "二级作「栋桡」，桡（弯曲）为正字；一级「栋挠」为常见讹变"},
    (28, "爻辞3"): {"choice": "secondary", "reason": "同上，桡为正字"},
    (28, "小象3"): {"choice": "secondary", "reason": "同上，桡为正字"},
    (28, "小象4"): {"choice": "secondary", "reason": "同上，桡为正字"},
    (61, "小象5"): {"choice": "secondary", "reason": "二级作「位正当也」，与中孚九五合；一级「不独富也」错抄小畜九五小象"},
    (63, "小象2"): {"choice": "secondary", "reason": "二级作「七日得以中道也」，文从字顺；一级「七日得中以为主也」为讹文"},
    (63, "小象5"): {"choice": "secondary", "reason": "二级小象全文「东邻杀牛不如西邻之时也实受其福吉大来也」，一级疑有截断；采用二级并标注存疑"},
    (63, "大象"): {"choice": "secondary", "reason": "二级作「思患而豫防之」，象传古典用法（豫=预先）；一级「预防」为现代通用词形"},
    (62, "小象4"): {"choice": "secondary", "reason": "二级小象全文「位不当也往厉必戒终不可长也」与注疏合；一级疑有截断"},
    (33, "卦名"): {"choice": "primary", "reason": "简体规范卦名作遁；v1 结构表作遯，以一级来源转换结果为准"},
    (2, "小象1"): {"choice": "primary", "reason": "二级在彖前赘引爻辞（履霜坚冰至），一级只收小象本文，体例更正"},
    (2, "小象4"): {"choice": "primary", "reason": "同上，二级赘引爻辞"},
    (2, "小象5"): {"choice": "primary", "reason": "同上，二级赘引爻辞"},
    (2, "小象6"): {"choice": "primary", "reason": "同上，二级赘引爻辞"},
    (8, "爻辞1"): {"choice": "primary", "reason": "一级作「有他吉」，与注疏合；二级「它吉」为讹变"},
    (8, "小象1"): {"choice": "primary", "reason": "同上，他为正字"},
    (14, "小象4"): {"choice": "primary", "reason": "一级作「明辨晢也」，晢（明也）为正字；二级「皙」为讹变"},
    (14, "爻辞6"): {"choice": "primary", "reason": "一级作「自天祐之」，祐为正字；二级「佑」为通用讹变"},
    (14, "小象6"): {"choice": "primary", "reason": "同上，祐为正字"},
    (21, "大象"): {"choice": "primary", "reason": "一级作「明罚敕法」，敕为正字；二级「勅」为异体"},
    (21, "爻辞4"): {"choice": "primary", "reason": "一级作「噬乾胏」，乾（干肉）与注疏合；二级「干」为后起通用写法"},
    (21, "爻辞5"): {"choice": "primary", "reason": "同上"},
    (34, "小象6"): {"choice": "primary", "reason": "一级作「不详也」，详（详审）为正字；二级「祥」为讹变"},
    (35, "小象2"): {"choice": "primary", "reason": "一级作「受兹介福」，与注疏合；二级「受之」为讹文"},
    (40, "小象3"): {"choice": "primary", "reason": "一级作「自我致寇」，与爻辞「致寇」互证；二级「致戎」为讹变"},
    (41, "爻辞1"): {"choice": "primary", "reason": "一级作「巳事遄往」，巳（终止）为正字；二级「已」为常见讹变"},
    (41, "小象1"): {"choice": "primary", "reason": "同上，巳为正字"},
    (41, "小象5"): {"choice": "primary", "reason": "一级作「自上祐也」，祐为正字；二级「佑」为讹变"},
    (49, "卦辞"): {"choice": "primary", "reason": "一级作「巳日乃孚」，巳为正字；二级「己」为常见讹变"},
    (49, "爻辞2"): {"choice": "primary", "reason": "同上，巳为正字"},
    (49, "小象2"): {"choice": "primary", "reason": "同上，巳为正字"},
    (55, "爻辞3"): {"choice": "primary", "reason": "一级作「日中见沬」，沬（小星）为正字；二级「沫」为讹变"},
    (61, "爻辞2"): {"choice": "primary", "reason": "一级作「鸣鹤在阴」，与注疏合；二级「鹤鸣在阴」为倒文"},
    (64, "爻辞6"): {"choice": "primary", "reason": "一级作「有孚于饮酒无咎濡其首有孚失是」，与未济上六合；二级「濡其首厉」错抄既济上六"},
    (64, "小象6"): {"choice": "primary", "reason": "一级作「饮酒濡首亦不知节也」，与未济合；二级错抄既济上六小象"},
}


# 异体通假对：存储保留底本原字，核对时将传统异体归一为存储形式，防止误报
# 於/于、後/后、幹/干（底本两形并存）、係/繫→系、獲/穫→获（多繁对一简）
VARIANT_PAIRS = {"於": "于", "後": "后", "幹": "干", "係": "系", "繫": "系", "獲": "获", "穫": "获"}


def normalize_variants(text):
    for t, s in VARIANT_PAIRS.items():
        text = text.replace(t, s)
    return text

PUNCT_RE = re.compile(r"[，。、；：？！「」『』《》〈〉（）·\s,.;:?!\"'\-—]")

TRIGRAM_BITS = {
    "乾": (1, 1, 1), "兑": (1, 1, 0), "离": (1, 0, 1), "震": (1, 0, 0),
    "巽": (0, 1, 1), "坎": (0, 1, 0), "艮": (0, 0, 1), "坤": (0, 0, 0),
}


def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def md5_of_text(path):
    return hashlib.md5(Path(path).read_text(encoding="utf-8").encode("utf-8")).hexdigest()


def _atomic_write_text(path, text):
    """先写同目录临时文件再原子替换，避免中途失败留下半份文件。"""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp-build")
    try:
        tmp.write_text(text, encoding="utf-8")
        tmp.replace(path)
    finally:
        if tmp.exists():
            tmp.unlink()


def parse_yijing_js(path):
    """把 yijing.js 的 JS 对象字面量解析为 dict（仅依赖标准库）。"""
    src = path.read_text(encoding="utf-8")
    anchor = src.index("YIJING")
    start = src.index("{", anchor)
    # 花括号配对找对象结尾（底本文本不含花括号，计数安全；避开文件末尾的 export 代码）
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
    if end is None:
        raise SystemExit("未找到 YIJING 对象的结尾花括号")
    body = src[start:end]
    if "\\" in body:
        raise SystemExit("底本含反斜杠转义，解析器不支持，请人工检查")
    # 数字键与标识符键加引号，单引号改双引号，清除尾逗号
    body = re.sub(r"([{,]\s*)([A-Za-z_][A-Za-z0-9_]*)\s*:", r'\1"\2":', body)
    body = re.sub(r"(\d+)\s*:", r'"\1":', body)
    body = body.replace("'", '"')
    body = re.sub(r",(\s*[\]}])", r"\1", body)
    data = json.loads(body)
    return {int(k): v for k, v in data.items()}


def load_mapping(path):
    m = load_json(path)
    return (m["mapping"], set(m["keep_traditional"]), set(m["reverse_check_exclude"]),
            set(m.get("shared_chars", [])), m)


def t2s(text, mapping, keep, shared):
    out = []
    unmapped = set()
    for ch in text:
        if ch in mapping:
            out.append(mapping[ch])
        else:
            out.append(ch)
            if "\u4e00" <= ch <= "\u9fff" and ch not in keep and ch not in shared:
                unmapped.add(ch)
    return "".join(out), unmapped


def strip_punct(text):
    return PUNCT_RE.sub("", text or "")


def binary_of(st):
    """由上下卦得六爻二进制（1=阳 0=阴，自下而上）。"""
    lower = TRIGRAM_BITS[st["lower"]]
    upper = TRIGRAM_BITS[st["upper"]]
    return "".join(str(b) for b in lower + upper)


def cyber_key_to_standard(key):
    """cyber 数据键为反向二进制（0=阳），转为标准约定（1=阳，自下而上）。"""
    return "".join("1" if c == "0" else "0" for c in key)


def main():
    check_only = "--check" in sys.argv

    yijing = parse_yijing_js(SOURCE_DIR / "yijing.js")
    cyber_raw = load_json(SOURCE_DIR / "cyber-hexagrams.json")
    structure = load_json(SOURCE_DIR / "structure.json")["hexagrams"]
    mapping, keep, rev_exclude, shared, mapping_meta = load_mapping(SOURCE_DIR / "t2s-mapping.json")

    cyber = {}
    for key, val in cyber_raw.items():
        cyber[cyber_key_to_standard(key)] = val

    if sorted(yijing.keys()) != list(range(1, 65)):
        raise SystemExit("一级来源卦数或卦序异常")
    if len(cyber) != 64 or len(structure) != 64:
        raise SystemExit("二级来源或结构表卦数异常")

    report = []
    stats = {"compared": 0, "matched": 0, "mismatch": []}
    adjudicated = []
    unadjudicated = []
    unmapped_all = set()
    hexagrams = []
    name_diffs = []

    for st in structure:
        seq = st["seq"]
        yj = yijing[seq]
        binstr = binary_of(st)
        cy = cyber.get(binstr)
        if cy is None:
            raise SystemExit(f"seq={seq} 在二级来源中找不到对应二进制 {binstr}")

        # 卦名以一级来源转换结果为准（简体规范），短名按构词规则推导
        full_name, _ = t2s(yj["name"], mapping, keep, shared)
        name = full_name.split("为")[0] if "为" in full_name else full_name[2:]
        if name != st["name"] or full_name != st["full_name"]:
            name_diffs.append({"seq": seq, "v2_name": name, "v1_name": st["name"],
                               "v2_full": full_name, "v1_full": st["full_name"]})

        judgment, u1 = t2s(yj["guaCi"], mapping, keep, shared)
        daxiang, u2 = t2s(yj["daXiang"], mapping, keep, shared)
        unmapped_all |= u1 | u2

        yaos = []
        for i, y in enumerate(yj["yao"]):
            text, u = t2s(y["text"], mapping, keep, shared)
            xiao, u2b = t2s(y["xiao"], mapping, keep, shared)
            unmapped_all |= u | u2b
            yaos.append({"position": i + 1, "label": text[:2], "text": text, "xiaoxiang": xiao})

        cy_yaos = cy.get("yaos", {})
        if isinstance(cy_yaos, dict):
            cy_yaos = [cy_yaos[str(i)] for i in range(1, 7)]

        # 字段容器：key -> (当前值, 二级值, 写入回调)
        fields = {
            "卦辞": (judgment, cy.get("gua_ci", "")),
            "大象": (daxiang, cy.get("xiang", "")),
            "卦名": (full_name, st["full_name"]),
        }
        for i, y in enumerate(yaos):
            fields[f"爻辞{i+1}"] = (y["text"][2:], cy_yaos[i].get("ci", "") if i < len(cy_yaos) else "")
            fields[f"小象{i+1}"] = (y["xiaoxiang"], cy_yaos[i].get("xiang", "") if i < len(cy_yaos) else "")

        for field, (primary_val, secondary_val) in fields.items():
            stats["compared"] += 1
            if normalize_variants(strip_punct(primary_val)) == normalize_variants(strip_punct(secondary_val)):
                stats["matched"] += 1
                continue
            key = (seq, field)
            rule = ADJUDICATIONS.get(key)
            if rule is None:
                unadjudicated.append({"seq": seq, "name": st["name"], "field": field,
                                      "primary": strip_punct(primary_val), "secondary": strip_punct(secondary_val)})
                continue
            adjudicated.append({"seq": seq, "name": st["name"], "field": field, "choice": rule["choice"],
                                "reason": rule["reason"]})
            if rule["choice"] == "secondary":
                new_val = strip_punct(secondary_val)
                if field == "卦辞":
                    judgment = new_val
                elif field == "大象":
                    daxiang = new_val
                elif field == "卦名":
                    full_name = new_val
                    name = full_name.split("为")[0] if "为" in full_name else full_name[2:]
                elif field.startswith("爻辞"):
                    idx = int(field[2:]) - 1
                    yaos[idx]["text"] = yaos[idx]["label"] + new_val
                elif field.startswith("小象"):
                    idx = int(field[2:]) - 1
                    yaos[idx]["xiaoxiang"] = new_val

        entry = {
            "seq": seq,
            "name": name,
            "full_name": full_name,
            "upper_trigram": st["upper"],
            "lower_trigram": st["lower"],
            "palace": st["palace"],
            "binary": binstr,
            "unicode_symbol": st["symbol"],
            "judgment": judgment,
            "daxiang": daxiang,
            "yaos": yaos,
            "tuan": cy.get("tuan"),
        }
        if seq == 1:
            entry["yongjiu"] = YONGJIU
        if seq == 2:
            entry["yongliu"] = YONGLIU
        hexagrams.append(entry)

    # 彖传抽核
    tuan_results = []
    for seq, expected in TUAN_SPOT_CHECK.items():
        actual = strip_punct(cyber[binary_of(structure[seq - 1])].get("tuan", ""))
        ok = actual == expected
        tuan_results.append({"seq": seq, "name": structure[seq - 1]["name"], "match": ok})
        if not ok:
            report.append(f"[彖传抽核不一致] {structure[seq-1]['name']}(seq={seq})")
    tuan_status = "spot_checked" if all(r["match"] for r in tuan_results) else "secondary_unverified"

    meta = {
        "schema_version": "1.0",
        "generated_by": "build_data.py",
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "source_primary": {
            "file": "build-sources/yijing.js",
            "basis": "十三经注疏本《周易》经文（繁体）",
            "license": "MIT（快照来源：梅占 meizhan-meihuayishu，底层文本为公有领域经典）",
            "coverage": "卦辞/大象传/爻辞/小象传（无彖传）",
            "verified": "447/448（已知差异为临卦标点与卦名前缀，非内容错误；本包不存标点，差异自然消解）",
        },
        "source_secondary": {
            "file": "build-sources/cyber-hexagrams.json",
            "basis": "v1 本包 cyber 子技能数据（简体，含彖传）",
            "status": "secondary_unverified",
            "usage": "繁简交叉核对 + 彖传唯一来源",
        },
        "source_structure": {
            "file": "build-sources/structure.json",
            "basis": "v1 gua HEXAGRAM_DATA（本包自有资产，古典公共知识）",
        },
        "tuan_status": tuan_status,
        "tuan_spot_check": tuan_results,
        "conversion": {
            "mapping_file": "build-sources/t2s-mapping.json",
            "mapping_version": mapping_meta["version"],
            "generated_by": mapping_meta["generated_by"],
            "entries": len(mapping),
            "keep_traditional": sorted(keep),
            "reverse_check_exclude": sorted(rev_exclude),
        },
        "cross_check": {
            "fields_compared": stats["compared"],
            "matched": stats["matched"],
            "mismatched": len(adjudicated) + len(unadjudicated),
            "adjudicated": len(adjudicated),
            "unadjudicated": len(unadjudicated),
        },
        "adjudications": adjudicated,
        "name_changes": name_diffs,
        "yongjiu_yongliu": "通行本《周易》附辞（公有领域）",
        "text_convention": "底本原文，不存标点；引用时由呈现层按文句添加句读，不得改字",
    }

    print("=" * 62)
    print("64 卦全文数据构建报告")
    print("=" * 62)
    print(f"交叉核对字段总数: {stats['compared']}")
    print(f"一致: {stats['matched']}  不一致: {len(adjudicated) + len(unadjudicated)}（已裁定 {len(adjudicated)}，未裁定 {len(unadjudicated)}）")
    for item in unadjudicated:
        print(f"  [未裁定] seq={item['seq']} {item['name']} {item['field']}")
        print(f"    一级(繁转简): {item['primary'][:60]}")
        print(f"    二级(简体)  : {item['secondary'][:60]}")
    print(f"卦名变更（v1 → v2）: {[(d['seq'], d['v1_name'], d['v2_name']) for d in name_diffs]}")
    print(f"未映射汉字（保留原样）: {sorted(unmapped_all) if unmapped_all else '无'}")
    print(f"彖传抽核: {tuan_status}")
    for r in tuan_results:
        print(f"  {r['name']}(seq={r['seq']}): {'一致' if r['match'] else '不一致'}")

    if unadjudicated or unmapped_all:
        print("\n[结论] 存在未裁定差异或待裁字，构建中止")
        if not check_only:
            return 1
        return 1

    if check_only:
        print("\n--check 模式，不写输出")
        return 0

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps({"meta": meta, "hexagrams": hexagrams}, ensure_ascii=False, indent=1)
    _atomic_write_text(OUTPUT_PATH, payload)
    print(f"\n输出: {OUTPUT_PATH}")
    print(f"卦数: {len(hexagrams)}  爻数: {sum(len(h['yaos']) for h in hexagrams)}")

    # 分发随包副本：不变量「四份副本由本脚本一次构建产出，必须逐字节一致」。
    # 手工改动副本会被包级总检的数据副本一致性检查判失败。
    print("\n随包副本分发：")
    dist_errors = []
    for target in BUNDLED_COPIES:
        try:
            _atomic_write_text(target, payload)
            print(f"  已同步 {target}")
        except OSError as exc:
            dist_errors.append((target, str(exc)))
            print(f"  [失败] {target}：{exc}")
    print("四份数据副本 md5（应完全一致）：")
    for path in (OUTPUT_PATH, *BUNDLED_COPIES):
        try:
            print(f"  {md5_of_text(path)}  {path.relative_to(PACKAGE_DIR)}")
        except OSError as exc:
            print(f"  读取失败  {path.relative_to(PACKAGE_DIR)}：{exc}")

    if dist_errors:
        print("\n[结论] 构建成功但副本分发失败，请检查上述路径；发布前必须修复")
        return 1

    print("\n[结论] 构建通过：全部差异已裁定，无待裁字，四份副本已同步")
    return 0


if __name__ == "__main__":
    sys.exit(main())
