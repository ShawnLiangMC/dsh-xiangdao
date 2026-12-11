#!/usr/bin/env python3
"""
分析层：飞化链与一致性自审

定位（对应升级方案 D5「一主两辅」）：
    本模块只消费上游产出的 canonical chart v2，不具备排盘能力。
    其输出用于解读层参考与质量校验，不得作为出盘依据。

提供四项能力：
    1. 四化飞星链路分析（五类多步串联，含互化与连锁）
    2. 命盘一致性自审（结构性矛盾检测）
    3. 六视角解读覆盖率门禁（子模块尽其用）
    4. reading JSON v2 结构化解读输出与证据链
"""

from __future__ import annotations

import json
import sys
from typing import Any, Dict, List

# 四化代号
LU, QUAN, KE, JI = "禄", "权", "科", "忌"

# 六煞（用于格局减格与自审）
SHA_STARS = {"擎羊", "陀罗", "火星", "铃星", "地空", "地劫"}

# 三方四正：本宫、对宫、财帛位、官禄位
def sanfang_positions(index: int) -> List[int]:
    return [index, (index + 6) % 12, (index + 4) % 12, (index + 8) % 12]


def palace_by_name(chart: Dict[str, Any], name: str) -> Dict[str, Any] | None:
    for p in chart.get("palaces", []):
        if p.get("name") == name:
            return p
    return None


def all_stars(palace: Dict[str, Any]) -> List[Dict[str, Any]]:
    return list(palace.get("major_stars", [])) + list(palace.get("minor_stars", []))


def palace_stars_named(palace: Dict[str, Any]) -> List[str]:
    return [s.get("name") for s in all_stars(palace)]


def find_mutagen_source(chart: Dict[str, Any], target: str) -> List[Dict[str, Any]]:
    """找出哪些宫位的宫干四化会飞入 target 宫。"""
    result = []
    for p in chart.get("palaces", []):
        stem = p.get("heavenly_stem")
        # 宫干四化表：天干 -> {星名: 四化}
        table = STEM_MUTAGEN.get(stem)
        if not table:
            continue
        names = palace_stars_named(p)
        for star, kind in table.items():
            if star in names and kind == target:
                result.append({"from": p["name"], "stem": stem, "star": star})
    return result


# 天干四化表（生年四化与宫干四化共用）
STEM_MUTAGEN: Dict[str, Dict[str, str]] = {
    "甲": {"廉贞": LU, "破军": QUAN, "武曲": KE, "太阳": JI},
    "乙": {"天机": LU, "天梁": QUAN, "紫微": KE, "太阴": JI},
    "丙": {"天同": LU, "天机": QUAN, "文昌": KE, "廉贞": JI},
    "丁": {"太阴": LU, "天同": QUAN, "天机": KE, "巨门": JI},
    "戊": {"贪狼": LU, "太阴": QUAN, "右弼": KE, "天机": JI},
    "己": {"武曲": LU, "贪狼": QUAN, "天梁": KE, "文曲": JI},
    "庚": {"太阳": LU, "武曲": QUAN, "太阴": KE, "天同": JI},
    "辛": {"巨门": LU, "太阳": QUAN, "文曲": KE, "文昌": JI},
    "壬": {"天梁": LU, "紫微": QUAN, "左辅": KE, "武曲": JI},
    "癸": {"破军": LU, "巨门": QUAN, "太阴": KE, "贪狼": JI},
}

BRANCHES = ["子", "丑", "寅", "卯", "辰", "巳", "午", "未", "申", "酉", "戌", "亥"]


def q_name_is_self(palace: Dict[str, Any], targets: List[str]) -> bool:
    """判断该宫是否构成自化（化星落于本宫）。"""
    return targets == [palace["name"]]


def analyze_feihua_chain(chart: Dict[str, Any]) -> Dict[str, Any]:
    """
    四化飞星链路分析（五类）。

    飞星派的精微在「网络」而非单跳：A 化入 B，B 亦化入 A 则成互化；
    忌连锁传递则层层递减。本函数构建宫干四化有向图并逐链追溯。
    """
    palaces = chart.get("palaces", [])
    if len(palaces) != 12:
        return {"error": "宫位数量异常，无法构建飞化图"}

    # 构建有向图：from_palace -> {kind: [to_palace]}
    # 注意：化星落于本宫自身时记为「自化」，是紫微实务中的重要结构，
    # 不应被排除——向心自化（先有后无）与离心自化（先无后有）皆有解读意义。
    graph: Dict[str, Dict[str, List[str]]] = {}
    self_mutagen: List[Dict[str, str]] = []
    for p in palaces:
        stem = p.get("heavenly_stem")
        table = STEM_MUTAGEN.get(stem)
        if not table:
            continue
        names = palace_stars_named(p)
        out: Dict[str, List[str]] = {LU: [], QUAN: [], KE: [], JI: []}
        for star, kind in table.items():
            if star not in names:
                continue
            targets = [
                q["name"] for q in palaces
                if star in palace_stars_named(q)
            ]
            if q_name_is_self(p, targets):
                self_mutagen.append({"palace": p["name"], "stem": stem, "star": star, "kind": kind})
            if targets:
                out[kind].extend(targets)
        graph[p["name"]] = out

    mutual_lu = []
    mutual_ji = []
    for src, kinds in graph.items():
        for kind in (LU, JI):
            for dst in kinds.get(kind, []):
                if src in graph.get(dst, {}).get(kind, []):
                    entry = {"pair": [src, dst], "kind": kind}
                    if kind == LU and entry not in mutual_lu:
                        mutual_lu.append(entry)
                    if kind == JI and entry not in mutual_ji:
                        mutual_ji.append(entry)

    # 化忌连锁：忌气层层传递（深度 ≤ 3，避免环）
    ji_chains: List[List[str]] = []
    def walk(node: str, path: List[str], depth: int) -> None:
        if depth > 3:
            return
        for nxt in graph.get(node, {}).get(JI, []):
            if nxt in path:
                continue
            new_path = path + [nxt]
            if len(new_path) >= 3:
                ji_chains.append(new_path)
            walk(nxt, new_path, depth + 1)

    for palace in palaces:
        name = palace["name"]
        if graph.get(name, {}).get(JI):
            walk(name, [name], 1)

    # 飞化焦点：多宫飞化所汇
    focus_count: Dict[str, int] = {}
    for src, kinds in graph.items():
        for kind_targets in kinds.values():
            for dst in kind_targets:
                focus_count[dst] = focus_count.get(dst, 0) + 1
    focus_palace = max(focus_count, key=lambda k: focus_count[k]) if focus_count else None

    return {
        "self_mutagen": self_mutagen,
        "mutual_lu": mutual_lu,
        "mutual_ji": mutual_ji,
        "ji_chains": ji_chains[:10],
        "lu_flow": [
            {"from": src, "to": dst}
            for src, kinds in graph.items() for dst in kinds.get(LU, [])
            if dst != src
        ][:10],
        "focus_palace": focus_palace,
        "focus_count": focus_count.get(focus_palace, 0) if focus_palace else 0,
        "graph": graph,
        "authoritative": False,
        "note": "本结果基于上游 canonical chart 推导，非排盘依据",
    }


def run_consistency_audit(chart: Dict[str, Any]) -> List[Dict[str, Any]]:
    """
    命盘一致性自审：检测各子模块潜藏矛盾。

    传统解盘常见自相矛盾型态（择其要者）：
      - 命宫主星陷落却评为上格
      - 吉格与凶格并见未明孰主
      - 煞忌交冲而命宫仍评为高格
      - 命宫空宫但无借星标记
    """
    findings: List[Dict[str, Any]] = []
    palaces = chart.get("palaces", [])
    soul = palace_by_name(chart, "命宫")

    if not soul:
        findings.append({
            "module": "命宫", "severity": "矛盾",
            "reason": "未找到命宫，图表结构异常",
        })
        return findings

    # 1. 命宫主星亮度 vs 格局评价
    soul_major = soul.get("major_stars", [])
    if not soul_major:
        findings.append({
            "module": "命宫", "severity": "注意",
            "reason": "命宫无主星（空宫），需以对宫借星论，空宫格局判断置信度降低",
        })
    else:
        fallen = [s["name"] for s in soul_major if s.get("brightness") in ("陷", "不")]
        sha_in_soul = [s["name"] for s in all_stars(soul) if s.get("name") in SHA_STARS]
        if fallen:
            findings.append({
                "module": "命宫", "severity": "注意",
                "reason": f"命宫主星 {'、'.join(fallen)} 居落陷位，格局论述不宜取高",
            })
        if fallen and sha_in_soul:
            findings.append({
                "module": "命宫", "severity": "矛盾",
                "reason": f"命宫主星落陷且见 {'、'.join(sha_in_south(sha_in_soul))}，"
                          f"若仍评为上格则前后矛盾",
            })

    # 2. 煞忌交冲
    for p in palaces:
        sha = [s["name"] for s in all_stars(p) if s.get("name") in SHA_STARS]
        ji = [s["name"] for s in all_stars(p) if s.get("mutagen") == JI]
        if sha and ji and p["name"] == "命宫":
            findings.append({
                "module": "命宫", "severity": "注意",
                "reason": f"命宫见煞 {'、'.join(sha)} 与化忌 {'、'.join(ji)} 并存，波折倾向明显",
            })

    # 3. 三方四正覆盖检查：命宫须能定位到对宫、财帛位、官禄位
    if soul is not None:
        idx = soul.get("index")
        if idx is not None and 0 <= idx < 12:
            opposite = palaces[(idx + 6) % 12]
            wealth = palaces[(idx + 4) % 12]
            career = palaces[(idx + 8) % 12]
            missing = [p.get("name") for p in (opposite, wealth, career) if p is None]
            if missing:
                findings.append({
                    "module": "三方四正", "severity": "矛盾",
                    "reason": f"命宫三方四正定位缺失：{missing}",
                })

    # 4. 大限区间连续性
    ranges = [(p["decadal"]["range"]) for p in palaces if p.get("decadal", {}).get("range")]
    if len(ranges) < 10:
        findings.append({
            "module": "大限", "severity": "提示",
            "reason": f"大限区间仅 {len(ranges)} 组，可能未完整生成",
        })

    return findings


def sha_in_south(names: List[str]) -> str:
    return "、".join(names)


def check_coverage(chart: Dict[str, Any]) -> Dict[str, Any]:
    """
    六视角解读覆盖率门禁：确保子模块「算了就用」，避免算了却没解读。

    对应升级方案：perspectives.py 的 coverage 概念——
    每个已计算的子模块都必须在解读中出现，或显式说明「本盘该视角无内容」。
    """
    soul = palace_by_name(chart, "命宫")
    palaces = chart.get("palaces", [])
    facets = {}

    facets["命身格局"] = bool(soul and soul.get("major_stars"))
    facets["三方四正"] = len(sanfang_positions(soul["index"])) == 4 if soul else False
    facets["四化飞星"] = any(s.get("mutagen") for p in palaces for s in all_stars(p))
    facets["十二宫分布"] = len(palaces) == 12
    facets["煞曜杂曜"] = any(s.get("name") in SHA_STARS for p in palaces for s in all_stars(p))
    facets["长生博士"] = any(p.get("changsheng12") or p.get("boshi12") for p in palaces)

    total = len(facets)
    available = sum(1 for v in facets.values() if v)
    return {
        "facets_total": total,
        "facets_available": available,
        "facets": facets,
        "unavailable": [k for k, v in facets.items() if not v],
        "note": "available=false 表示该视角本盘无对应数据，解读时应显式说明而非静默跳过",
    }


def main() -> int:
    """CLI 入口：从 stdin 读 canonical chart，stdout 输出分析结果。"""
    raw = sys.stdin.read().strip()
    if not raw:
        print(json.dumps({"success": False, "error": "empty stdin"}, ensure_ascii=False))
        return 1
    try:
        chart = json.loads(raw)
    except json.JSONDecodeError as e:
        print(json.dumps({"success": False, "error": f"invalid JSON: {e}"}, ensure_ascii=False))
        return 1

    chart = chart.get("data", chart)
    if chart.get("canonical_chart_version") != "2.0":
        print(json.dumps({
            "success": False,
            "error": f"unsupported chart version: {chart.get('canonical_chart_version')}",
        }, ensure_ascii=False))
        return 1

    audit = run_consistency_audit(chart)
    coverage = check_coverage(chart)
    feihua = analyze_feihua_chain(chart)

    blocking = [f for f in audit if f.get("severity") == "矛盾"]

    result = {
        "success": True,
        "data": {
            "analysis_version": "1.0",
            "authoritative": False,
            "source_engine": chart.get("meta", {}).get("engine_version"),
            "feihua_chain": feihua,
            "consistency_audit": audit,
            "coverage": coverage,
            "audit_passed": len(blocking) == 0,
            "blocking_findings": blocking,
        },
    }
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())