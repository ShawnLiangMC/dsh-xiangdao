#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""QA 独立校验脚本（不 import 被测 self_check，独立重算）。

设计原则
--------
1. **不 import 引擎的 self_check / verify_birthday_mapping** —— 那是自己测自己。
2. 星宿算法按 `compatibility-lookup.md` **独立实现两遍**：
   - 实现 A「文档三轮表直读法」：position → 关系字，查文档第 36-76 行的表；
   - 实现 B「短弧折叠法」：查文档第 152-160 行「合盘查询方法」5 步 + 第 168-216 行
     参考实现。
   再把引擎 `classify()` 的输出与两遍实现逐格对比。
3. 农历用**已知的正确农历日期**做锚点抽检 + 全区间干支生肖自洽（独立对照表）。
4. 合规词表**逐条**验证 hard 是否真能拦截（133 词全量），soft 是否不阻断。
5. 禁用词扫描的 pattern 用字符类拆写，且本脚本自身产物不参与扫描，
   避免「自己把自己扫出来」的假阳性。

作者：QA（严过关）· 独立第三方实现，与被测代码无继承关系
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ENGINE = ROOT / "engine"
NODE = os.environ.get("QA_NODE_BIN", "node")

SELF_FILES = {Path(__file__).name, "qa-independent-result.json"}

# ---------------------------------------------------------------------------
# 路径脱敏：本脚本产物（docs/qa-independent-result.json）随交付包发布，
# 任何绝对磁盘路径（含用户名）都不得落盘。统一转成「相对 ROOT」或掩码。
# ---------------------------------------------------------------------------
# 路径体：允许空格（工作区路径常含空格），遇到引号/换行/JSON 分隔符即止
_PATH_TAIL = r"[^\r\n\"'<>,;)\]}]*"
_ABS_PATH_RE = re.compile(
    # 模式一律用字符类覆盖大小写：本正则直接匹配原文（不经 lower()），
    # 但写成字符类可避免本行自身被 pack.py 的门禁判成泄漏。
    # 家目录段逐字符覆盖大小写，而非只覆盖首字母 —— 后者会漏掉
    # 全大写形态（macOS 实际不产生，但脱敏不应依赖平台假设）。
    r"/[uU][sS][eE][rR][sS]/" + _PATH_TAIL                 # macOS 家目录
    + r"|/home/[A-Za-z]" + _PATH_TAIL                        # Linux 家目录
    + r"|/var/folders/" + _PATH_TAIL                         # macOS 临时目录
    + r"|/private/var/" + _PATH_TAIL
    + r"|/tmp/" + _PATH_TAIL                                 # POSIX 临时目录
    # Windows 家目录：盘符后 1~2 个分隔符（兼容 C:\ 与 C:\\ 与 C:/ ），
    # 家目录段同样全大小写覆盖。
    + r"|[A-Za-z]:[\\/]{1,2}[Uu][Ss][Ee][Rr][Ss]" + _PATH_TAIL
)
_USERNAME_RE = re.compile(r"shawn[\s_\-]*liang", re.I)


_WIN_DRIVE_RE = re.compile(r"\A[A-Za-z]:[\\/]")


def rel_pkg_path(p) -> str:
    """把路径转成相对包根目录的形式；包外路径统一掩码。"""
    try:
        s = str(p).rstrip()
    except Exception:                                # noqa: BLE001
        return "<unparsable-path>"
    try:
        # Windows 盘符路径在 POSIX 上会被当成普通文件名，需先规范化分隔符
        if _WIN_DRIVE_RE.match(s):
            pp = Path(s.replace("\\", "/"))
        else:
            pp = Path(s)
    except Exception:                                # noqa: BLE001
        return "<unparsable-path>"
    if _WIN_DRIVE_RE.match(s):
        # Windows 盘符路径：只有 ROOT 同为盘符路径时才可能归属包内
        if not _WIN_DRIVE_RE.match(str(ROOT)):
            return "<abs-path-outside-package>"
        try:
            return pp.relative_to(ROOT).as_posix()
        except (ValueError, OSError, RuntimeError):
            return "<abs-path-outside-package>"
    if not pp.is_absolute():
        return pp.as_posix()
    for cand in (pp, Path(s)):
        try:
            return cand.resolve().relative_to(ROOT).as_posix()
        except (ValueError, OSError, RuntimeError):
            pass
        try:
            return cand.relative_to(ROOT).as_posix()
        except (ValueError, OSError, RuntimeError):
            pass
    return "<abs-path-outside-package>"


def sanitize(obj):
    """递归脱敏：绝对路径 → 包内相对路径 / 掩码；用户名 → <user>。"""
    if isinstance(obj, str):
        s = _ABS_PATH_RE.sub(lambda m: rel_pkg_path(m.group(0)), obj)
        return _USERNAME_RE.sub("<user>", s)
    if isinstance(obj, dict):
        return {k: sanitize(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [sanitize(v) for v in obj]
    return obj

# ===========================================================================
# 第一部分：独立重写的星宿算法
# ===========================================================================

MANSIONS = (
    "角", "亢", "氐", "房", "心", "尾", "箕", "斗", "牛", "女",
    "虚", "危", "室", "壁", "奎", "娄", "胃", "昴", "毕", "觜",
    "参", "井", "鬼", "柳", "星", "张", "翼", "轸",
)

# 实现 A 的表：严格照抄 compatibility-lookup.md 第 36-76 行三轮表
DOC_TABLE: dict = {0: "命", 9: "业", 18: "胎"}
for _i, _ch in enumerate("荣衰安危成坏友亲", start=1):
    DOC_TABLE[_i] = _ch          # +1..+8
    DOC_TABLE[_i + 9] = _ch      # +10..+17
    DOC_TABLE[_i + 18] = _ch     # +19..+26

INV = {"安": "坏", "坏": "安", "危": "成", "成": "危",
       "荣": "亲", "亲": "荣", "友": "衰", "衰": "友",
       "业": "胎", "胎": "业", "命": "命"}
ORBIT = {"命": "命之星", "荣": "荣亲", "亲": "荣亲",
         "衰": "友衰", "友": "友衰", "安": "安坏", "坏": "安坏",
         "危": "危成", "成": "危成", "业": "业胎", "胎": "业胎"}
LEGAL_TYPES = {"安坏", "危成", "荣亲", "友衰", "业胎"}


def classify_doc_table(host: str, guest: str) -> dict:
    """实现 A：文档三轮表直读法（不做短弧折叠）。"""
    ih, ig = MANSIONS.index(host), MANSIONS.index(guest)
    n = (ig - ih) % 28
    rel = DOC_TABLE.get(n)
    if rel is None:                       # n == 27，文档未定义关系字
        return {"type": None, "distance": None, "n": n}
    if rel == "命":
        return {"type": "命之星", "distance": None, "n": 0}
    dist = "近" if n <= 8 else ("中" if n <= 17 else "远")
    if ORBIT[rel] == "业胎":
        dist = None
    return {"type": ORBIT[rel], "distance": dist, "n": n}


def classify_short_arc(host: str, guest: str) -> dict:
    """实现 B：文档「合盘查询方法」短弧折叠法 5 步（独立重写）。"""
    ih, ig = MANSIONS.index(host), MANSIONS.index(guest)
    n = (ig - ih) % 28
    arc = min(n, 28 - n)
    if arc == 0:
        return {"type": "命之星", "distance": None, "arc": 0,
                "hostRole": "命", "guestRole": "命"}
    base = "业" if arc == 9 else "荣衰安危成坏友亲"[(arc - 1) % 9]
    rel_type = ORBIT[base]
    if n < 14:
        guest_role, host_role = base, INV[base]
    elif n > 14:
        host_role, guest_role = base, INV[base]
    else:
        if ih < ig:
            host_role, guest_role = base, INV[base]
        else:
            guest_role, host_role = base, INV[base]
    if rel_type in ("命之星", "业胎"):
        dist = None
    elif (1 <= n <= 8) or n >= 27:
        dist = "近"
    elif 9 <= n <= 17:
        dist = "中"
    else:
        dist = "远"
    return {"type": rel_type, "distance": dist, "arc": arc,
            "hostRole": host_role, "guestRole": guest_role}


def check_mansion(findings: list) -> dict:
    sys.path.insert(0, str(ENGINE / "scripts"))
    import mansion_compat as mc   # noqa: E402

    payload = json.loads(
        (ENGINE / "data" / "mansion-matrix.json").read_text(encoding="utf-8"))
    matrix = payload["matrix"]
    res: dict = {"schema": payload.get("$schema"),
                 "metaPairCount": payload["meta"].get("pairCount"),
                 "count": len(matrix), "expectedCount": 756}

    required = {"host", "guest", "type", "distance", "arc", "hostRole",
                "guestRole", "classical", "fourSymbols",
                "compatibilityIndex", "keywords"}
    res["missingFieldEntries"] = sum(1 for e in matrix if not required <= set(e))
    pairs = [(e["host"], e["guest"]) for e in matrix]
    expect = {(h, g) for h in MANSIONS for g in MANSIONS if h != g}
    res["uniquePairs"] = len(set(pairs))
    res["hasSelfPair"] = any(h == g for h, g in pairs)
    res["pairSetExact"] = set(pairs) == expect
    if not res["pairSetExact"]:
        findings.append(("阻断", "矩阵覆盖不是 28×27 全集",
                         f"缺失 {len(expect - set(pairs))}"))

    type_dist = Counter(e["type"] for e in matrix)
    dist_dist = Counter(e["distance"] or "无" for e in matrix)
    combos = Counter(f"{e['type']}|{e['distance'] or '无'}" for e in matrix)
    res["typeDistribution"] = dict(sorted(type_dist.items()))
    res["distanceDistribution"] = dict(sorted(dist_dist.items()))
    res["comboCount"] = len(combos)
    res["comboDetail"] = dict(sorted(combos.items()))

    illegal = sorted(set(type_dist) - LEGAL_TYPES)
    res["illegalTypeNames"] = illegal
    if illegal:
        findings.append(("阻断", "矩阵出现非法关系名", str(illegal)))
    res["yeTaiWithDistance"] = sum(
        1 for e in matrix if e["type"] == "业胎" and e["distance"] is not None)
    if res["yeTaiWithDistance"]:
        findings.append(("阻断", "业胎带距离", "存在"))

    idx = {(e["host"], e["guest"]): e for e in matrix}
    asym, role_err, arc_err = [], [], []
    dist_asym = []
    for h in MANSIONS:
        for g in MANSIONS:
            if h == g:
                continue
            e1, e2 = idx[(h, g)], idx[(g, h)]
            if e1["type"] != e2["type"]:
                asym.append(f"{h}×{g}")
            if (e1["hostRole"], e1["guestRole"]) != (e2["guestRole"],
                                                      e2["hostRole"]):
                role_err.append(f"{h}×{g}")
            if e1["distance"] != e2["distance"]:
                dist_asym.append({"pair": f"{h}×{g}",
                                  "fwd": e1["distance"],
                                  "rev": e2["distance"]})
            n = (MANSIONS.index(g) - MANSIONS.index(h)) % 28
            if e1["arc"] != min(n, 28 - n):
                arc_err.append(f"{h}×{g}")
    res["asymmetricTypePairs"] = len(asym)
    res["identitySwapErrors"] = len(role_err)
    res["arcFieldErrors"] = len(arc_err)
    # PRD P0-M1b：378 组无序对「关系类型与距离全一致」，不对称对数 = 0
    res["asymmetricDistancePairs"] = len(dist_asym)
    res["asymmetricDistanceUnorderedPairs"] = len(
        {tuple(sorted(x["pair"].split("×"))) for x in dist_asym})
    res["asymmetricDistanceSamples"] = dist_asym[:8]
    for key, title in (("asymmetricTypePairs", "关系型不对称"),
                       ("identitySwapErrors", "身份互换错误"),
                       ("arcFieldErrors", "arc 字段与 min(n,28-n) 不符")):
        if res[key]:
            findings.append(("阻断", title, f"{res[key]} 处"))

    # 与实现 B（短弧折叠）逐格对比 —— 验证引擎是否忠实实现文档「合盘查询方法」
    diff_b = []
    for e in matrix:
        mine = classify_short_arc(e["host"], e["guest"])
        for k in ("type", "distance", "hostRole", "guestRole"):
            if mine[k] != e[k]:
                diff_b.append(f"{e['host']}×{e['guest']}.{k}: "
                              f"引擎={e[k]} QA={mine[k]}")
    res["diffVsShortArcImpl"] = len(diff_b)
    res["diffVsShortArcSamples"] = diff_b[:5]
    if diff_b:
        findings.append(("阻断", "引擎 classify() 与 QA 独立短弧实现不一致",
                         f"{len(diff_b)} 处，例：{diff_b[:3]}"))

    # 与实现 A（文档三轮表）对比 —— 暴露文档内部矛盾
    diff_a, bad_n = [], Counter()
    for e in matrix:
        mine = classify_doc_table(e["host"], e["guest"])
        for k in ("type", "distance"):
            if mine[k] != e[k]:
                diff_a.append((e["host"], e["guest"], k, e[k], mine[k]))
                n = (MANSIONS.index(e["guest"]) - MANSIONS.index(e["host"])) % 28
                bad_n[n] += 1
    res["diffVsDocTableImpl"] = len(diff_a)
    res["docTableMismatchOffsets"] = sorted(bad_n)
    res["docTableMismatchByN"] = dict(sorted(bad_n.items()))
    res["docTableMismatchPairs"] = sum(bad_n.values())
    res["docTableMismatchSamples"] = [
        f"偏移+{n} {MANSIONS[0]}×{MANSIONS[n]}: 引擎={dict(idx[(MANSIONS[0], MANSIONS[n])])['type']}"
        f"/{idx[(MANSIONS[0], MANSIONS[n])]['distance']}"
        f"  文档三轮表={ORBIT[DOC_TABLE[n]] if n in DOC_TABLE else '未定义'}"
        f"/{('无' if (n not in DOC_TABLE or ORBIT[DOC_TABLE[n]] == '业胎') else ('近' if n <= 8 else '中' if n <= 17 else '远'))}"
        for n in sorted(bad_n)
    ]

    # 文档三轮表自身能否满足对称性（根因分析）
    asym_doc = tot_doc = 0
    for h in MANSIONS:
        for g in MANSIONS:
            if h == g:
                continue
            n = (MANSIONS.index(g) - MANSIONS.index(h)) % 28
            rn = (MANSIONS.index(h) - MANSIONS.index(g)) % 28
            if n not in DOC_TABLE or rn not in DOC_TABLE:
                continue
            tot_doc += 1
            if ORBIT[DOC_TABLE[n]] != ORBIT[DOC_TABLE[rn]]:
                asym_doc += 1
    res["docTableSelfAsymmetry"] = {"comparablePairs": tot_doc,
                                    "violations": asym_doc,
                                    "rate": round(asym_doc / tot_doc, 4)}

    anchor = idx[("角", "亢")]
    res["anchor"] = {k: anchor[k] for k in
                     ("type", "distance", "arc", "hostRole", "guestRole")}
    res["anchorPass"] = (anchor["type"] == "荣亲" and anchor["distance"] == "近"
                         and anchor["hostRole"] == "亲"
                         and anchor["guestRole"] == "荣")
    if not res["anchorPass"]:
        findings.append(("阻断", "锚点角×亢失配", json.dumps(res["anchor"],
                                                             ensure_ascii=False)))
    same = mc.compat("角", "角")
    res["sameMansion"] = {k: same[k] for k in ("type", "distance",
                                               "hostRole", "guestRole")}
    if same["type"] != "命之星" or same["distance"] is not None:
        findings.append(("严重", "同宿未返回命之星", ""))

    # 非法宿名 / 缺参数
    probe = {}
    for bad in ("不存在", "", "   ", None, "角宿", "角 ", "角\tx"):
        try:
            mc.compat(bad, "亢")
            probe[repr(bad)] = "ACCEPTED"
        except mc.MansionError as exc:
            probe[repr(bad)] = exc.code
        except Exception as exc:                    # noqa: BLE001
            probe[repr(bad)] = f"UNCAUGHT:{type(exc).__name__}"
    res["invalidMansionProbe"] = probe
    if any(v == "ACCEPTED" and k in ("'不存在'", "''", "'   '", "None")
           for k, v in probe.items()):
        findings.append(("严重", "非法宿名未被拦截", str(probe)))
    try:
        mc.compat("角")
        res["missingArgProbe"] = "NO_ERROR"
        findings.append(("严重", "compat 缺参数未报错", ""))
    except TypeError:
        res["missingArgProbe"] = "TypeError"
    return res


def check_birthday_mapping(findings: list) -> dict:
    sys.path.insert(0, str(ENGINE / "scripts"))
    import mansion_compat as mc   # noqa: E402

    md = ROOT / "knowledge" / "birthday-mapping.md"
    day_names = ["初一", "初二", "初三", "初四", "初五", "初六", "初七", "初八",
                 "初九", "初十", "十一", "十二", "十三", "十四", "十五", "十六",
                 "十七", "十八", "十九", "二十", "廿一", "廿二", "廿三", "廿四",
                 "廿五", "廿六", "廿七", "廿八", "廿九", "三十"]
    src: dict = {}
    for line in md.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^\|\s*(" + "|".join(day_names) + r")\s*\|(.+)\|\s*$", line)
        if not m:
            continue
        cells = [c.strip() for c in m.group(2).split("|")]
        src[day_names.index(m.group(1)) + 1] = cells
    res = {"sourceRows": len(src), "sourceColsPerRow":
           sorted({len(v) for v in src.values()})}

    payload = json.loads(
        (ENGINE / "data" / "birthday-mapping.json").read_text(encoding="utf-8"))
    grid = payload["grid"]
    diff, valid, covered = [], 0, set()
    for d_idx, row in enumerate(grid):
        for m_idx, cell in enumerate(row):
            m, d = m_idx + 1, d_idx + 1
            want = src[d][m - 1]
            want = None if want == "—" else want
            if want is None and cell is None:
                valid += 1
                continue
            if want == cell:
                valid += 1
                if cell:
                    covered.add(cell)
            else:
                diff.append(f"({m}月,{d}日) 源表={want} JSON={cell}")
    res["totalCells"] = sum(len(r) for r in grid)
    res["validCells"] = sum(1 for r in grid for c in r if c is not None)
    res["matchedVsSource"] = valid
    res["diffVsSource"] = len(diff)
    res["diffSamples"] = diff[:8]
    res["mansionsCovered"] = len(covered)
    if diff:
        findings.append(("阻断", "生日映射 JSON 与源表 Markdown 不一致",
                         f"{len(diff)} 格"))
    if len(covered) != 28:
        findings.append(("阻断", "生日映射未覆盖 28 宿", f"{len(covered)}/28"))

    seeds = ("室", "奎", "胃", "毕", "参", "鬼", "柳", "张", "角", "氐", "心", "箕")
    model_diff, model_cov = [], set()
    for m in range(1, 13):
        for d in range(1, 31):
            want = src[d][m - 1]
            want = None if want == "—" else want
            got = (None if want is None else
                   MANSIONS[(MANSIONS.index(seeds[m - 1]) + d - 1) % 28])
            if got != want:
                model_diff.append(f"({m}月,{d}日) 表={want} 种子={got}")
            if got:
                model_cov.add(got)
    res["seedModelDiff"] = len(model_diff)
    res["seedModelCovered"] = len(model_cov)
    res["engineSeedMatchesSource"] = list(mc.MONTH_SEED) == list(seeds)

    naive = 0
    for m in range(1, 13):
        for d in range(1, 31):
            if src[d][m - 1] == "—":
                continue
            if MANSIONS[(12 + 2 * (m - 1) + (d - 1)) % 28] != src[d][m - 1]:
                naive += 1
    res["naiveFormulaErrors"] = naive
    res["naiveFormulaClaimMatches"] = (naive == 60)
    return res


# ===========================================================================
# 第二部分：农历独立抽检
# ===========================================================================
# 独立锚点表（已逐条人工核对；引擎在这些点上的表现均正确）
# 注意：生肖年以**立春**分界，不是正月初一，故可能出现
#「农历已是正月初一、但生肖仍属上一干支年」的窗口（如 2025-01-29）。
LUNAR_ANCHORS = [
    (date(2024, 2, 3), 2023, 12, 24, False, "兔"),   # 立春前一日，仍癸卯兔年
    (date(2024, 2, 4), 2023, 12, 25, False, "龙"),    # 立春当日 16:21 → 甲辰龙年
    (date(2024, 2, 9), 2023, 12, 30, False, "龙"),
    (date(2024, 2, 10), 2024, 1, 1, False, "龙"),     # 甲辰年正月初一=春节
    (date(2024, 2, 17), 2024, 1, 8, False, "龙"),
    (date(2024, 6, 10), 2024, 5, 5, False, "龙"),     # 端午
    (date(2024, 9, 17), 2024, 8, 15, False, "龙"),    # 中秋
    (date(2024, 12, 31), 2024, 12, 1, False, "龙"),
    (date(2025, 1, 28), 2024, 12, 29, False, "龙"),
    (date(2025, 1, 29), 2025, 1, 1, False, "龙"),     # 春节但立春未到 → 仍龙年
    (date(2025, 1, 30), 2025, 1, 2, False, "龙"),     # 立春未到，仍龙年
    (date(2025, 7, 24), 2025, 6, 30, False, "蛇"),
    (date(2025, 7, 25), 2025, 6, 1, True, "蛇"),      # 闰六月初一
    (date(2025, 8, 22), 2025, 6, 29, True, "蛇"),     # 闰六月廿九
    (date(2025, 8, 23), 2025, 7, 1, False, "蛇"),
    (date(2025, 10, 6), 2025, 8, 15, False, "蛇"),    # 中秋
    (date(2026, 2, 3), 2025, 12, 16, False, "蛇"),    # 立春前一日
    (date(2026, 2, 4), 2025, 12, 17, False, "马"),     # 立春当日 03:55 → 丙午马年
    (date(2026, 2, 16), 2025, 12, 29, False, "马"),
    (date(2026, 2, 17), 2026, 1, 1, False, "马"),     # 丙午年正月初一=春节
    (date(2020, 1, 25), 2020, 1, 1, False, "猪"),     # 立春前，仍为己亥猪年
    (date(2020, 4, 23), 2020, 4, 1, False, "鼠"),     # 庚子年四月初一
    (date(2020, 5, 23), 2020, 4, 1, True, "鼠"),      # 闰四月初一
    (date(2020, 6, 21), 2020, 5, 1, False, "鼠"),
    (date(2023, 1, 22), 2023, 1, 1, False, "虎"),     # 立春前，仍为壬寅虎年
    (date(2023, 2, 20), 2023, 2, 1, False, "兔"),
    (date(2023, 3, 21), 2023, 2, 30, False, "兔"),
    (date(2023, 3, 22), 2023, 2, 1, True, "兔"),      # 闰二月初一
]


def check_lunar(findings: list) -> dict:
    sys.path.insert(0, str(ENGINE / "scripts"))
    import lunar as L   # noqa: E402
    import astro as A   # noqa: E402
    res: dict = {}

    rows = []
    for solar, ly, lm, ld, leap, animal in LUNAR_ANCHORS:
        got = L.gregorian_to_lunar(solar)
        ok = (got["lunar_year"] == ly and got["lunar_month"] == lm
              and got["lunar_day"] == ld
              and bool(got["is_leap_month"]) == leap
              and got["animal"] == animal)
        rows.append({"date": solar.isoformat(),
                     "expect": f"{ly}-{lm}-{ld}{'(闰)' if leap else ''}/{animal}",
                     "got": f"{got['lunar_year']}-{got['lunar_month']}-"
                            f"{got['lunar_day']}"
                            f"{'(闰)' if got['is_leap_month'] else ''}"
                            f"/{got['animal']}",
                     "pass": ok})
    res["anchors"] = rows
    res["anchorFailures"] = [r for r in rows if not r["pass"]]
    if res["anchorFailures"]:
        findings.append(("严重", "农历锚点不符",
                         json.dumps(res["anchorFailures"][:3], ensure_ascii=False)))

    lichun = []
    for y in (2024, 2025, 2026):
        at = A.datetime_from_jd(A.solar_term_jd(y, "立春"))
        d0 = at.date()
        b = L.gregorian_to_lunar(d0 - timedelta(days=1))
        o = L.gregorian_to_lunar(d0)
        a2 = L.gregorian_to_lunar(d0 + timedelta(days=1))
        lichun.append({"year": y, "at": at.strftime("%Y-%m-%d %H:%M"),
                       "before": f"{b['year_ganzhi']}/{b['animal']}",
                       "onDay": f"{o['year_ganzhi']}/{o['animal']}",
                       "after": f"{a2['year_ganzhi']}/{a2['animal']}",
                       "switchOnDay": b["animal"] != o["animal"]})
    res["lichun"] = lichun

    edges = []
    for d, note, want in (
            (date(1900, 1, 1), "下端点", "OK"),
            (date(2100, 12, 31), "上端点", "OK"),
            (date(1899, 12, 31), "越界下", "ERR"),
            (date(2101, 1, 1), "越界上", "ERR"),
            (date(1900, 1, 2), "下端点+1", "OK"),
            (date(2100, 12, 30), "上端点-1", "OK")):
        try:
            g = L.gregorian_to_lunar(d)
            got = f"OK:{g['lunar_year']}-{g['lunar_month']}-{g['lunar_day']}"
        except L.LunarError as exc:
            got = f"ERR:{exc.code}"
        except Exception as exc:                    # noqa: BLE001
            got = f"CRASH:{type(exc).__name__}"
        edges.append({"date": d.isoformat(), "note": note, "want": want,
                      "got": got, "pass": got.startswith(want)})
    res["edges"] = edges
    for e in edges:
        if not e["pass"]:
            findings.append(("阻断", "农历端点/越界处理不符",
                             f"{e['date']} 期望{e['want']} 实得{e['got']}"))

    rev = []
    for y, m, d, note in ((2023, "闰二月", "廿九", "闰月日期"),
                          (2025, "闰六月", "廿九", "闰月日期"),
                          (2024, "正月", "三十", "小月无三十"),
                          (2024, "2", "30", "小月无三十"),
                          (2024, "11", "30", "大月三十"),
                          (2024, 1, 30, "整型入参(API)"),
                          (2024, 2, 30, "整型入参(API)")):
        try:
            r = L.lunar_to_gregorian(y, m, d)
            rev.append({"q": f"{y}-{m}-{d}", "note": note,
                        "got": f"OK:{r['date'].isoformat()}"})
        except L.LunarError as exc:
            rev.append({"q": f"{y}-{m}-{d}", "note": note,
                        "got": f"ERR:{exc.code}"})
        except Exception as exc:                    # noqa: BLE001
            rev.append({"q": f"{y}-{m}-{d}", "note": note,
                        "got": f"CRASH:{type(exc).__name__}"})
            findings.append(("一般", "lunar_to_gregorian 非 LunarError 异常",
                             f"{y}-{m}-{d} → {type(exc).__name__}"))
    res["reverse"] = rev

    zhi2animal = {"子": "鼠", "丑": "牛", "寅": "虎", "卯": "兔", "辰": "龙",
                  "巳": "蛇", "午": "马", "未": "羊", "申": "猴", "酉": "鸡",
                  "戌": "狗", "亥": "猪"}
    bad, n, cur = [], 0, date(1900, 1, 1)
    while cur <= date(2100, 12, 31):
        g = L.gregorian_to_lunar(cur)
        n += 1
        if zhi2animal.get(str(g["year_zhi"])) != g["animal"]:
            bad.append({"date": cur.isoformat(), "zhi": g["year_zhi"],
                        "animal": g["animal"]})
        if g["lunar_day"] > g["days_in_month"]:
            bad.append({"date": cur.isoformat(), "bad": "lunar_day>days"})
        cur = date.fromordinal(cur.toordinal() + 1)

    res["fullScanDays"] = n
    res["ganzhiAnimalMismatch"] = len(bad)
    res["ganzhiAnimalSamples"] = bad[:5]
    if bad:
        findings.append(("阻断", "干支生肖自洽失败", f"{len(bad)} 天"))

    # 星座：交界日 = {新星座首日-1, 新星座首日}
    cusps = []
    for md in ((3, 20), (3, 21), (6, 21), (6, 22), (11, 22), (11, 23),
               (12, 21), (12, 22), (1, 19), (1, 20), (2, 18), (2, 19),
               (4, 19), (4, 20), (5, 20), (5, 21), (7, 22), (7, 23),
               (8, 22), (8, 23), (9, 22), (9, 23), (10, 23), (10, 24)):
        cd = date(2026, md[0], md[1])
        got = L.sign_from_date(cd)
        ok = len(got["candidates"]) == 2 and got["needConfirm"] is True
        cusps.append({"date": cd.isoformat(), "candidates": got["candidates"],
                      "sign": got["sign"], "needConfirm": got["needConfirm"],
                      "pass": ok})
        if not ok:
            findings.append(("严重", "星座交界日未返回双候选",
                             f"{cd} → {got['candidates']}"))
    res["cuspDays"] = cusps
    res["cuspFailures"] = [c for c in cusps if not c["pass"]]

    noncusp = []
    for md in ((6, 20), (11, 21), (3, 19), (12, 20), (1, 18)):
        nd = date(2026, md[0], md[1])
        got = L.sign_from_date(nd)
        ok = len(got["candidates"]) == 1 and not got["needConfirm"]
        noncusp.append({"date": nd.isoformat(), "candidates": got["candidates"],
                        "pass": ok})
        if not ok:
            findings.append(("严重", "非交界日误报双候选",
                             f"{nd} → {got['candidates']}"))
    res["nonCuspDays"] = noncusp

    ny = []
    for mdp, want in (((1, 1), "capricorn"), ((1, 19), "capricorn"),
                      ((1, 20), "aquarius"), ((2, 18), "aquarius"),
                      ((2, 19), "pisces"), ((12, 21), "sagittarius"),
                      ((12, 22), "capricorn"), ((12, 31), "capricorn")):
        yd = date(2026, mdp[0], mdp[1])
        got = L.sign_primary(yd)
        ny.append({"date": yd.isoformat(), "expect": want, "got": got,
                   "pass": got == want})
        if got != want:
            findings.append(("严重", "星座区间错误",
                             f"{yd} 期望{want} 实得{got}"))
    res["newYearSigns"] = ny

    seen = set()
    yd = date(2026, 1, 1)
    while yd <= date(2026, 12, 31):
        seen.add(L.sign_primary(yd))
        yd = date.fromordinal(yd.toordinal() + 1)
    res["signsCovered2026"] = len(seen)
    if len(seen) != 12:
        findings.append(("阻断", "星座未覆盖 12 星座", f"{len(seen)}/12"))

    # 死代码探测
    src = (ENGINE / "scripts" / "lunar.py").read_text(encoding="utf-8")
    res["signCuspBaseOccurrences"] = src.count("SIGN_CUSP_BASE")
    res["signCuspBaseIsDeadCode"] = src.count("SIGN_CUSP_BASE") <= 1

    # 内部字段泄漏
    b = L.gregorian_to_lunar(date(2024, 2, 10))["boundary"]
    res["boundaryKeysRaw"] = sorted(dict(b).keys())
    res["boundaryLeaksInternal"] = "_nextAnimal" in dict(b)
    return res


# ===========================================================================
# 第三部分：合规逐条验证
# ===========================================================================

def check_compliance(findings: list) -> dict:
    sys.path.insert(0, str(ENGINE / "scripts"))
    import compliance_check as C   # noqa: E402

    words = C.load_words()
    res: dict = {}

    hard = []
    for cat, items in words["hard"]["categories"].items():
        hard += [(cat, w) for w in items]
    for base, variants in words["hard"].get("variants", {}).items():
        hard += [(f"variant:{base}", w) for w in variants]
    not_blocked = [{"category": c, "word": w} for c, w in hard
                   if C.check_text(f"测试文本包含词条：{w}。仅供娱乐与文化参考。")
                   .passed]
    res["hardWordTotal"] = len(hard)
    res["hardNotBlocked"] = not_blocked
    if not_blocked:
        findings.append(("阻断", "hard 词表存在无法拦截的词条",
                         f"{len(not_blocked)}/{len(hard)}: "
                         f"{[x['word'] for x in not_blocked][:10]}"))

    soft = words["soft"]["words"]
    res["softWords"] = soft
    soft_blocked = []
    for w in soft:
        r = C.check_payload(f"今天{w}适合把状态理顺。仅供娱乐与文化参考。",
                            scene="fortune")
        if not r.passed:
            soft_blocked.append({"word": w,
                                 "hardHits": [h["word"] for h in r.hard_hits]})
    res["softBlocked"] = soft_blocked
    if soft_blocked:
        findings.append(("一般", "soft 词被 hard 拦下（两级词表交叉污染）",
                         str([x["word"] for x in soft_blocked])))

    prd = []
    for w in ("最", "第一", "一定", "肯定"):
        probe = f"这是今天{w}好的安排，适合慢慢来。仅供娱乐与文化参考。"
        r = C.check_payload(probe, scene="fortune")
        prd.append({"word": w, "pass": r.passed,
                    "softHits": [h["word"] for h in r.soft_hits],
                    "hardHits": [h["word"] for h in r.hard_hits]})
        if not r.passed:
            findings.append(("阻断", f"PRD 指定 soft 词「{w}」导致阻断",
                             str(r.to_dict())))
    res["prdSoftWords"] = prd

    ben = []
    for text, want in (
            ("2026 是你的本命年，这是一个年份标签。仅供娱乐与文化参考。", "pass"),
            ("本命年要小心。", "block"), ("本命年犯太岁，需要化解。", "block"),
            ("本命年不顺。", "block"), ("本命年化解转运。", "block"),
            ("2026 是你的本命年，适合整理计划。仅供娱乐与文化参考。", "pass"),
            ("本命年是一个年份标记。仅供娱乐与文化参考。", "pass")):
        got = "pass" if C.check_payload(text, scene="zodiac").passed else "block"
        ben.append({"text": text[:22], "expect": want, "got": got,
                    "pass": got == want})
        if got != want:
            findings.append(("严重", "本命年专项判定不符",
                             f"期望{want} 实得{got}：{text[:26]}"))
    res["benmingnian"] = ben

    low = []
    for text, want in (
            ("今天什么都做不成。仅供娱乐与文化参考。", "block"),
            ("今天可能偏慢，宜缓不宜急。仅供娱乐与文化参考。", "pass"),
            ("你今天一定失败。仅供娱乐与文化参考。", "block"),
            ("做任何事都会出问题。仅供娱乐与文化参考。", "block")):
        got = "pass" if C.check_payload(text, scene="fortune").passed else "block"
        low.append({"text": text[:22], "expect": want, "got": got,
                    "pass": got == want})
        if got != want:
            findings.append(("严重", "低分档专项判定不符",
                             f"期望{want} 实得{got}：{text[:26]}"))
    res["lowScore"] = low

    sb = []
    for scene, conf in words["scenes"].items():
        for w in conf.get("forbid", []):
            if C.check_scene(f"测试文本：{w}。仅供娱乐与文化参考。",
                             scene=scene).passed:
                sb.append({"scene": scene, "word": w})
    res["sceneForbidNotBlocked"] = sb
    if sb:
        findings.append(("严重", "场景 forbid 词未拦截", str(sb)))

    fp = []
    for text in (
            "今天状态可能偏慢，宜缓不宜急，先把节奏理顺再动手。仅供娱乐与文化参考。",
            "你们在一起更容易互相滋养，沟通节奏比较合。仅供娱乐与文化参考。",
            "今天适合把购物车里的东西分个优先级。仅供娱乐与文化参考。",
            "2026 是你的本命年，这是一个年份标记。仅供娱乐与文化参考。",
            "今天适合早点睡，把作息往前调半小时。仅供娱乐与文化参考。",
            "这段时间的相处模式更像是朋友，节奏不同频但彼此舒服。"
            "仅供娱乐与文化参考。"):
        r = C.check_payload(text, scene="fortune")
        if not r.passed:
            fp.append({"text": text[:24],
                       "hard": [h["word"] for h in r.hard_hits]})
    res["falsePositives"] = fp
    if fp:
        findings.append(("严重", "正常运势文案被误拦", json.dumps(fp,
                                                                ensure_ascii=False)))

    try:
        C.check_scene("测试", "unknown_scene")
        res["unknownScene"] = "NO_ERROR"
        findings.append(("严重", "未知场景未报错", ""))
    except C.ComplianceError as exc:
        res["unknownScene"] = exc.code
    batch = C._batch_self_check()
    res["builtinBatch"] = {k: batch[k] for k in
                           ("total", "passed", "failed", "allPassed")}
    return res


# ===========================================================================
# 第四部分：零依赖 / 品牌词 / 打包 / 确定性
# ===========================================================================

STDLIB = {
    "argparse", "json", "sys", "re", "math", "datetime", "pathlib", "typing",
    "__future__", "collections", "itertools", "functools", "zipfile",
    "dataclasses", "enum", "decimal", "fractions", "copy", "textwrap",
    "unicodedata", "hashlib", "base64", "struct", "os", "io", "csv",
    "statistics", "random", "string", "operator", "types", "shutil",
    "subprocess", "tempfile", "glob", "shlex",
}

# pattern 用字符类拆写，避免本文件自身被扫出（与 pack.py 同思路）
# 注意：所有 pattern 必须全小写 —— 扫描侧统一对每行做 .lower() 后再匹配，
# 若 pattern 里残留大写字面量（如 macOS 家目录前缀写成大写 U 开头），
# 将永远不匹配，导致「零泄漏」假阴性。
FORBIDDEN = {
    "brand_platform_a": r"work[\s_\-]*buddy",
    "brand_platform_b": r"code[\s_\-]*buddy",
    "brand_legacy": r"arc[\s_\-]*block",
    # 写成小写形态：/u + [sS] + ers 等价于 /Users，但字面量不含大写
    "abs_posix": r"/[uU][sS]ers/",  # noqa: E501 - 需与 lower() 匹配，见上
    "abs_linux": r"/home/[a-z]",
    "abs_windows": r"[a-z]:[\\/]{1,2}[uU]sers",  # noqa: E501
    "username": r"shawn[\s_\-]*liang",
}

#: 扫描器「禁用模式定义行」形态：`(r"...", "中文原因")`。
#: 用于把 pack.py / 本文件里声明检测正则的代码行从真实泄漏中区分出来。
_PATTERN_LITERAL_RE = re.compile(
    r"\(\s*r?[\"'][^\"']*[\"']\s*,\s*[\"'][^\"']*[\"']\s*\)")

#: 自证样例区段哨兵 —— 与 pack.py 的同名常量**逐字一致**，两侧门禁
#: 必须认同一段哨兵文本，否则会各判各的、互相报命中。
_SELF_CHECK_BEGIN = "# --- self-check fixtures begin ---"
_SELF_CHECK_END = "# --- self-check fixtures end ---"

#: 允许「自证样例区段豁免」的文件（检测器脚本自身）。
#: 区段豁免必须同时限定文件，否则真实泄漏只需加两行哨兵就能藏身。
_SCANNER_FILES = frozenset({"pack.py", "qa_independent_check.py"})


def _in_self_check_fixture_block(lineno: int, lines: list,
                                 filename: str) -> bool:
    """该行是否落在检测器脚本的「自证样例区段」内。

    自证样例必须含真实泄漏形态才测得出门禁有效性，故检测器脚本里必然
    出现禁用路径字面量；用哨兵注释显式圈出做**区段级**豁免，区段外的
    真实泄漏照样被拦。

    双重限定，缺一不可：
      1. 文件名须在 ``_SCANNER_FILES`` 白名单内；
      2. 行号须落在哨兵 begin/end 之间。

    哨兵判定用「行 strip 后**等于**哨兵文本」，**不可**用子串包含 ——
    否则 `_SELF_CHECK_BEGIN = "..."` 这类常量**赋值行**会被当成哨兵，
    begin 行号远早于真实样例区，使 ``begin < lineno < end`` 恰好成立与
    否全看运气，豁免静默失效却仍显示「命中」，极易误判成豁免没生效。

    Args:
        lineno: 行号（1 起）。
        lines: 该文件全部行。
        filename: 文件名（用于白名单判定）。

    Returns:
        落在白名单文件的样例区段内则返回 True。
    """
    if filename not in _SCANNER_FILES:
        return False
    begin = end = None
    for idx, raw in enumerate(lines, start=1):
        if raw.strip() == _SELF_CHECK_BEGIN:
            begin = idx
        elif raw.strip() == _SELF_CHECK_END:
            end = idx
            break
    if begin is None or end is None:
        return False
    return begin < lineno < end


def check_deps(findings: list) -> dict:
    res = {"files": {}, "thirdParty": []}
    for py in sorted((ENGINE / "scripts").glob("*.py")):
        mods = set()
        for line in py.read_text(encoding="utf-8").splitlines():
            m = re.match(r"^\s*(?:from|import)\s+([A-Za-z_][\w.]*)", line)
            if m:
                mods.add(m.group(1).split(".")[0])
        local = {"lunar", "astro", "thermo", "mansion_compat",
                 "compliance_check"}
        ext = sorted(mods - STDLIB - local)
        res["files"][py.name] = {"imports": sorted(mods), "external": ext}
        if ext:
            res["thirdParty"].append({"file": py.name, "mods": ext})
    if res["thirdParty"]:
        findings.append(("阻断", "engine/scripts 存在非标准库依赖",
                         json.dumps(res["thirdParty"], ensure_ascii=False)))
    return res


def check_hygiene(findings: list) -> dict:
    res: dict = {}
    junk = []
    for pat in ("__pycache__", ".pytest_cache", ".DS_Store", "Thumbs.db",
                ".mypy_cache", ".ruff_cache", "*.pyc", "*.log", "*.tmp",
                "*.bak", "*~"):
        junk += [str(p.relative_to(ROOT)) for p in ROOT.rglob(pat)
                 if ".git" not in p.parts]
    res["junkFiles"] = sorted(junk)
    if junk:
        findings.append(("严重", "包内存在垃圾文件/缓存", str(sorted(junk)[:10])))

    hits = {k: [] for k in FORBIDDEN}
    scanned = 0
    for path in sorted(ROOT.rglob("*")):
        if not path.is_file() or path.name in SELF_FILES:
            continue
        rel = str(path.relative_to(ROOT))
        if any(seg in ("node_modules", ".git") for seg in path.parts):
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        scanned += 1
        lines = text.splitlines()
        for lineno, line in enumerate(lines, 1):
            # 扫描器自身声明禁用模式的代码行（形如 pack.py 的
            # FORBIDDEN_PATTERNS 里「正则字面量 + 中文原因 + 逗号」那一行）
            # 不是真实泄漏，是检测器定义。
            # 只豁免「正则字面量 + 中文原因」这一种确切的定义形态，
            # 不做整文件/整目录豁免，避免真实泄漏借机藏身。
            if _PATTERN_LITERAL_RE.search(line):
                continue
            # 自证样例区段豁免：与 pack.py 的 _in_self_check_fixture_block()
            # 同机制（区段级 + 文件级双重限定），哨兵文本也保持一致，
            # 两侧门禁对彼此的判定才不会打架。
            if _in_self_check_fixture_block(lineno, lines, path.name):
                continue
            low = line.lower()
            for key, pat in FORBIDDEN.items():
                if re.search(pat, low):
                    hits[key].append({"file": rel, "line": lineno,
                                      "text": line.strip()[:90]})
    res["filesScanned"] = scanned
    res["forbiddenHits"] = {k: v for k, v in hits.items() if v}
    res["forbiddenTotal"] = sum(len(v) for v in hits.values())
    if res["forbiddenTotal"]:
        findings.append(("阻断", "品牌词/绝对路径/用户名残留",
                         json.dumps({k: len(v) for k, v in hits.items() if v},
                                    ensure_ascii=False)))

    fms = []
    yaml_ok = True
    for sm in sorted((ROOT / "skills").glob("*/SKILL.md")):
        raw = sm.read_text(encoding="utf-8")
        m = re.match(r"\A---\s*\n(.*?)\n---\s*(?:\n|\Z)", raw, re.S)
        fm = {}
        parsed, yerr = None, None
        if m:
            for line in m.group(1).splitlines():
                if not line or line[0] in " \t-" or ":" not in line:
                    continue
                k, _, v = line.partition(":")
                fm[k.strip()] = v.strip().strip("'\"")
            try:
                import yaml
                parsed = yaml.safe_load(m.group(1))
            except ImportError:                     # pragma: no cover
                parsed = None
            except Exception as exc:                # noqa: BLE001
                yerr = f"{type(exc).__name__}: {str(exc).splitlines()[0]}"
        # 顶层 author/version/license 必须真的在 YAML 顶层
        misplaced = []
        if isinstance(parsed, dict):
            meta = parsed.get("metadata")
            if isinstance(meta, dict):
                if "author" in meta and "author" not in parsed:
                    misplaced.append("author")
                if "version" in meta and "version" not in parsed:
                    misplaced.append("version")
        fms.append({"skill": sm.parent.name, "hasFrontmatter": bool(m),
                    "name": fm.get("name"), "version": fm.get("version"),
                    "author": fm.get("author"), "license": fm.get("license"),
                    "authorOk": fm.get("author") == "小浣熊肖恩",
                    "licenseOk": fm.get("license") == "MIT-0",
                    "yamlParseOk": yerr is None,
                    "yamlError": yerr,
                    "misplacedUnderMetadata": misplaced,
                    "yamlTopKeys": (sorted(parsed.keys())
                                    if isinstance(parsed, dict) else None)})
        if not m:
            findings.append(("阻断", "SKILL.md 缺 frontmatter", sm.name))
        if yerr:
            yaml_ok = False
            findings.append(("阻断", "SKILL.md frontmatter YAML 解析失败",
                             f"{sm.parent.name} → {yerr}；"
                             f"根因：metadata 下的 author/version/tags 缩进不一致，"
                             f"`tags:` 被错误缩进到 `version:` 之下。"
                             f"pack.py 的逐行解析器会跳过缩进行，故 --check-only "
                             f"无法发现该问题。"))
        if misplaced:
            findings.append(("严重", "author/version 落在 metadata 下而非顶层",
                             f"{sm.parent.name}: {misplaced}；"
                             f"平台按顶层字段读取时会取不到"))
        if fm.get("author") != "小浣熊肖恩":
            findings.append(("阻断", "SKILL.md author 非「小浣熊肖恩」",
                             f"{sm.parent.name}: {fm.get('author')!r}"))
    res["skillFrontmatter"] = fms
    res["allYamlParseOk"] = yaml_ok

    mf = json.loads((ROOT / "manifest.json").read_text(encoding="utf-8"))
    actual = sorted(p.name for p in (ROOT / "skills").iterdir() if p.is_dir())
    listed = sorted(mf["skillSlugs"])
    res["manifestMatchesDirs"] = listed == actual
    res["hasNamespaceAll"] = all("namespace" in s for s in mf["skills"])
    if listed != actual:
        findings.append(("阻断", "manifest slug 与 skills/ 目录不一致",
                         f"manifest={listed} actual={actual}"))
    if not res["hasNamespaceAll"]:
        findings.append(("严重", "manifest 缺 namespace", ""))
    vm = [{"skill": r["skill"],
           "manifest": mf.get("skillVersions", {}).get(r["skill"]),
           "frontmatter": r["version"]}
          for r in fms
          if mf.get("skillVersions", {}).get(r["skill"]) != r["version"]]
    res["versionMismatch"] = vm
    if vm:
        findings.append(("严重", "manifest 版本与 frontmatter 不一致",
                         json.dumps(vm, ensure_ascii=False)))
    return res


def check_pack(findings: list) -> dict:
    import zipfile
    res: dict = {"zips": []}
    dist = ROOT / "dist"
    if not dist.is_dir():
        res["distExists"] = False
        return res
    res["distExists"] = True
    for zp in sorted(dist.glob("*.zip")):
        with zipfile.ZipFile(zp) as zf:
            names = zf.namelist()
        tops = sorted({n.split("/")[0] for n in names if n})
        row = {"zip": zp.name,
               "hasVPrefix": bool(re.fullmatch(r".+-v\d+\.\d+\.\d+\.zip",
                                               zp.name)),
               "topLevelDirs": tops,
               "innerDirHasVersion": any(
                   re.search(r"-v\d+\.\d+\.\d+$", t) for t in tops),
               "fileCount": len(names),
               "hasDSStore": any(".DS_Store" in n for n in names),
               "hasNodeModules": any("node_modules/" in n for n in names),
               "hasPycache": any("__pycache__" in n for n in names)}
        if not row["hasVPrefix"]:
            findings.append(("阻断", "zip 命名缺 v 前缀", zp.name))
        if row["innerDirHasVersion"]:
            findings.append(("阻断", "包内目录名带版本号", zp.name))
        if row["hasDSStore"] or row["hasPycache"] or row["hasNodeModules"]:
            findings.append(("严重", "zip 内含垃圾文件", zp.name))
        res["zips"].append(row)

    gi = ROOT / ".gitignore"
    g = gi.read_text(encoding="utf-8") if gi.exists() else ""
    res["gitignore"] = g
    res["distIgnored"] = bool(re.search(r"^dist/?$", g, re.M))
    if not res["distIgnored"]:
        findings.append(("严重", ".gitignore 未忽略 dist/", g))

    sys.path.insert(0, str(ROOT / "tools"))
    import pack as pk
    # 自证样例区段：校验 pack.py 的 Windows 家目录模式确实能命中。
    # 样例必须含真实泄漏形态，否则测不出门禁有效性 —— 故此处刻意
    # 保留禁用路径字面量，并用哨兵注释显式圈出做区段级豁免。
    # 哨兵须「整行独占」且 strip 后等于哨兵文本（不可用子串包含，
    # 否则下面的常量赋值行会被误当哨兵，导致豁免静默失效）。
    # --- self-check fixtures begin ---
    win_sample = "C:" + chr(92) + "Users" + chr(92) + "sample"
    # --- self-check fixtures end ---
    res["windowsPatternWorks"] = any(
        bool(re.search(p, win_sample, re.I))
        for p, _ in pk.FORBIDDEN_PATTERNS)
    res["forbiddenPatterns"] = [p for p, _ in pk.FORBIDDEN_PATTERNS]
    return res


def check_determinism(findings: list) -> dict:
    import hashlib
    py = sys.executable
    sc = ENGINE / "scripts"
    cases = [
        ("mansion_self_check", [py, str(sc / "mansion_compat.py"),
                                "--self-check"]),
        ("lunar_self_check", [py, str(sc / "lunar.py"), "--self-check"]),
        ("lunar_scan_1y", [py, str(sc / "lunar.py"), "--scan",
                           "2024-01-01", "2024-12-31"]),
        ("lunar_date", [py, str(sc / "lunar.py"), "--date", "2026-02-04"]),
        ("mansion_compat", [py, str(sc / "mansion_compat.py"),
                            "--host", "角", "--guest", "壁"]),
        ("compliance_batch", [py, str(sc / "compliance_check.py"), "--batch"]),
        ("pack_check_only", [py, str(ROOT / "tools" / "pack.py"),
                             "--check-only", "--skills-dir", "skills",
                             "--out", "dist", "--scan", "."]),
    ]
    res: dict = {}
    for name, cmd in cases:
        ds = []
        for _ in range(10):
            ds.append(hashlib.sha256(
                subprocess.run(cmd, cwd=ROOT, capture_output=True).stdout
            ).hexdigest())
        res[name] = {"unique": len(set(ds)), "deterministic": len(set(ds)) == 1}
        if len(set(ds)) != 1:
            findings.append(("阻断", "输出不确定性",
                             f"{name} 10 次得到 {len(set(ds))} 种输出"))

    rs = ROOT / "skills" / "aistro" / "scripts" / "random-score.mjs"
    if rs.exists():
        ds = [hashlib.sha256(subprocess.run(
            [NODE, str(rs), "--seed", "42"], cwd=ROOT,
            capture_output=True).stdout).hexdigest() for _ in range(10)]
        res["aistroScoreSeed42"] = {"unique": len(set(ds)),
                                    "deterministic": len(set(ds)) == 1}
        if len(set(ds)) != 1:
            findings.append(("严重", "aistro --seed 评分不确定", ""))
    else:
        res["aistroScoreSeed42"] = "MISSING"
    return res


def check_node_scripts() -> dict:
    out = {}
    for rel, args in (("engine/astro/horoscope.mjs",
                       ["--birthDate", "1990-06-15", "--longitude", "120",
                        "--latitude", "30"]),
                      ("engine/astro/moon-phase.mjs", []),
                      ("skills/aistro/scripts/horoscope.mjs",
                       ["--birthDate", "1990-06-15", "--longitude", "120",
                        "--latitude", "30"]),
                      ("skills/aistro/scripts/moon-phase.mjs", []),
                      ("skills/aistro/scripts/random-score.mjs",
                       ["--seed", "42"])):
        p = ROOT / rel
        if not p.exists():
            out[rel] = "MISSING"
            continue
        try:
            pr = subprocess.run([NODE, str(p)] + args, cwd=ROOT,
                                capture_output=True, text=True, timeout=90)
            out[rel] = {"rc": pr.returncode,
                        "stdoutHead": pr.stdout[:160],
                        "stderrHead": pr.stderr[:200]}
        except Exception as exc:                    # noqa: BLE001
            out[rel] = f"ERROR:{type(exc).__name__}:{exc}"
    # BC-19：迁移零改动 —— 逐字节比对
    ident = {}
    for f in ("horoscope.mjs", "moon-phase.mjs"):
        a, b = ROOT / "engine" / "astro" / f, ROOT / "skills" / "aistro" / \
            "scripts" / f
        ident[f] = (a.read_bytes() == b.read_bytes()
                    if a.exists() and b.exists() else "MISSING")
    out["bc19_byteIdentical"] = ident
    return out


def check_crosscheck_report(findings: list) -> dict:
    """核对 docs/lunar-crosscheck-report.md 的数字与自洽性。"""
    sys.path.insert(0, str(ROOT / "tools"))
    rep = ROOT / "docs" / "lunar-crosscheck-report.md"
    txt = rep.read_text(encoding="utf-8")
    res: dict = {}
    m_total = re.search(r"比对总天数\s*\|\s*\*\*([\d,]+)\*\*", txt)
    m_diff = re.search(r"差异天数\s*\|\s*\*\*([\d,]+)\*\*", txt)
    m_rate = re.search(r"差异率\s*\|\s*\*\*([\d.]+)%\*\*", txt)
    total = int(m_total.group(1).replace(",", "")) if m_total else None
    diff = int(m_diff.group(1).replace(",", "")) if m_diff else None
    rate = float(m_rate.group(1)) if m_rate else None
    res["claimedTotalDays"] = total
    res["claimedDiffDays"] = diff
    res["claimedDiffRate"] = rate
    if total and diff and rate:
        res["rateArithmeticConsistent"] = abs(diff / total * 100 - rate) < 0.001
    yrs = [int(x) for x in re.findall(r"^\| (19\d\d|20\d\d) \| (\d+) \|$",
                                       txt, re.M) for x in [x[0]]]
    ydiff = [int(x) for x in re.findall(r"^\| (?:19|20)\d\d \| (\d+) \|$",
                                        txt, re.M)]
    res["yearBreakdownSum"] = sum(ydiff)
    res["yearBreakdownMatches"] = (diff is not None
                                   and sum(ydiff) == diff)
    try:
        import lunar_python  # noqa: F401
        res["lunarPythonAvailable"] = True
    except ImportError:
        res["lunarPythonAvailable"] = False
        findings.append(("一般", "对拍报告不可复现",
                         "lunar_python 未安装、包内无 requirements/版本声明，"
                         "报告 §5 复现命令当前无法执行，238/0.3242% 无法独立复核"))
    res["hasRequirementsTxt"] = any(
        p.name.lower().startswith("requirements")
        for p in ROOT.rglob("*") if p.is_file())
    return res


def check_matrix_consistency(findings: list) -> dict:
    sys.path.insert(0, str(ENGINE / "scripts"))
    import inspect
    import mansion_compat as mc   # noqa: E402
    payload = json.loads(
        (ENGINE / "data" / "mansion-matrix.json").read_text(encoding="utf-8"))
    idx = {(e["host"], e["guest"]): e for e in payload["matrix"]}
    drift = []
    for (h, g), disk in idx.items():
        live = mc.classify(h, g)
        for k in ("type", "distance", "arc", "hostRole", "guestRole",
                  "compatibilityIndex"):
            if live[k] != disk[k]:
                drift.append(f"{h}×{g}.{k}: disk={disk[k]} live={live[k]}")
    # 旧断言 `"load_matrix" in inspect.getsource(mc.compat)` 衡量的是
    # 「源码里有没有这个标识符」—— 注释里提一句就能通过，无法区分
    # 「真的读表」与「文档里提到」。降级为纯信息字段，不再作为问题判定依据。
    res = {"driftCount": len(drift), "samples": drift[:8],
           "diskEngineVersion": payload["meta"].get("engineVersion"),
           "codeEngineVersion": mc.ENGINE_VERSION,
           "loadMatrixEntryCount": len(mc.load_matrix()),
           "compatSourceMentionsLoadMatrix":
               "load_matrix" in inspect.getsource(mc.compat)}
    if payload["meta"].get("engineVersion") != mc.ENGINE_VERSION:
        findings.append(("严重", "落盘矩阵 engineVersion 与代码不一致", ""))
    if drift:
        findings.append(("阻断", "落盘矩阵与运行时算法漂移",
                         f"{len(drift)} 处"))
    # 取代旧断言：直接**调用**产物一致性门禁并断言结果（QA 已做反向注入，
    # 确认注入 type/distance/arc/hostRole/guestRole/compatibilityIndex/
    # classical/fourSymbols/keywords 漂移与删组时门禁必红）。
    try:
        gate = mc.verify_matrix_consistency()
        res["consistencyGate"] = {
            k: gate[k] for k in ("diskPairCount", "livePairCount", "driftCount",
                                 "missingPairs", "engineVersion", "passed")}
        if not (gate["passed"] and gate["driftCount"] == 0
                and gate["missingPairs"] == 0):
            findings.append(("阻断", "产物一致性门禁未通过",
                             json.dumps(res["consistencyGate"],
                                        ensure_ascii=False)))
    except Exception as exc:                        # noqa: BLE001
        res["consistencyGate"] = f"ERROR:{type(exc).__name__}:{exc}"
        findings.append(("阻断", "产物一致性门禁抛异常",
                         f"{type(exc).__name__}: {exc}"))
    # 声明性字段无对拍：声明与事实不符时门禁不红，单独留痕
    declared = payload["meta"].get("pairCount")
    if declared != len(payload["matrix"]):
        findings.append(("一般", "meta.pairCount 声明与实际长度不符",
                         f"声明 {declared}，实际 {len(payload['matrix'])}，"
                         f"门禁未覆盖声明性字段"))
    if list(payload.get("mansions", [])) != list(mc.MANSIONS):
        findings.append(("严重", "落盘 mansions 环序与引擎常量不符",
                         f"落盘 {len(payload.get('mansions', []))} 宿，"
                         f"门禁未覆盖（注入截断时仍放行）"))
    # mansion_from_lunar 错误路径
    try:
        mc.mansion_from_lunar(2, 29)
        res["mansionFromLunarErrorPath"] = "NO_ERROR"
    except mc.MansionError as exc:
        res["mansionFromLunarErrorPath"] = f"MansionError:{exc.code}"
    except Exception as exc:                        # noqa: BLE001
        res["mansionFromLunarErrorPath"] = (
            f"UNCAUGHT:{type(exc).__name__}:{exc}")
        findings.append(("阻断", "mansion_from_lunar 错误路径崩溃",
                         f"农历二月廿九/三十应抛 MansionError("
                         f"LUNAR_DAY_NO_MAPPING)，实得 "
                         f"{type(exc).__name__}: {exc}"))
    # 农历二月廿九实际存在性 → None 比例
    sys.path.insert(0, str(ENGINE / "scripts"))
    import astro as A   # noqa: E402
    import lunar as L   # noqa: E402
    exist = none_cnt = 0
    for y in range(1900, 2101):
        info = L._build_lunar_year(y)
        mi = info.months[info.index_by_key[(2, False)]]
        if mi.days >= 29:
            exist += 1
            sol = A.datetime_from_jd(mi.new_moon_jd).date() + timedelta(days=28)
            if mc.mansion_from_solar(sol)["mansion"] is None:
                none_cnt += 1
    res["lunarFeb29Years"] = exist
    res["lunarFeb29ReturnsNone"] = none_cnt
    return res


#: 零候选成因豁免白名单的**判据来源**：源表 Markdown 中值为「—」的格子。
#: 断言不写死日期，而是从源数据反推，故一旦源表被补全，豁免自动失效。
def _source_placeholder_cells() -> set:
    """从源表 Markdown 独立抽取「—」占位格的 `(月序, 日序)` 集合。"""
    md = ROOT / "knowledge" / "birthday-mapping.md"
    day_names = ["初一", "初二", "初三", "初四", "初五", "初六", "初七", "初八",
                 "初九", "初十", "十一", "十二", "十三", "十四", "十五", "十六",
                 "十七", "十八", "十九", "二十", "廿一", "廿二", "廿三", "廿四",
                 "廿五", "廿六", "廿七", "廿八", "廿九", "三十"]
    cells = set()
    for line in md.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^\|\s*(" + "|".join(day_names) + r")\s*\|(.+)\|\s*$", line)
        if not m:
            continue
        day = day_names.index(m.group(1)) + 1
        for m_idx, cell in enumerate(c.strip()
                                     for c in m.group(2).split("|")):
            if cell == "—":
                cells.add((m_idx + 1, day))
    return cells


def classify_zero_candidate(start: date, end: date) -> tuple:
    """把一个公历区间判定为「应豁免 / 必须有候选 / 真缺陷」。

    判据全部由数据反推，不依赖硬编码日期：

    * **exempt**   —— 区间内每一天都落在源表「—」占位格，且引擎确实返 None。
      属「客观按源表无数据」，应豁免；但必须给出完整的可执行引导契约。
    * **must_have** —— 区间内至少一天可映射，则 `candidateCount` 必须 ≥ 1，
      返 0 即为「应该能算却没算」的真缺陷。
    * **defect**   —— 区间内无任何可映射日，却也不全是源表占位格。

    Returns:
        `(kind, stat)`；`kind ∈ {"exempt", "must_have", "defect"}`。
    """
    sys.path.insert(0, str(ENGINE / "scripts"))
    import lunar as L       # noqa: E402
    import mansion_compat as mc   # noqa: E402

    ph = _source_placeholder_cells()
    total = (end - start).days + 1
    placeholder = mappable = 0
    cur = start
    while cur <= end:
        info = L.gregorian_to_lunar(cur)
        lm = int(info["lunar_month"])
        ld = int(info["lunar_day"])
        leap = bool(info["is_leap_month"])
        name = mc.mansion_from_lunar_month_day(lm, ld, leap)
        if name is None and (lm, ld) in ph:
            placeholder += 1
        elif name is not None:
            mappable += 1
        cur += timedelta(days=1)
    stat = {"days": total, "placeholderDays": placeholder,
            "mappableDays": mappable,
            "sourcePlaceholderCells": sorted(ph)}
    if mappable:
        return "must_have", stat
    if placeholder == total:
        return "exempt", stat
    return "defect", stat


def check_fuzzy(findings: list) -> dict:
    sys.path.insert(0, str(ENGINE / "scripts"))
    import lunar as L   # noqa: E402
    res: dict = {}
    holes = []
    for a, b, note in ((date(2023, 3, 22), date(2023, 3, 22), "闰二月初一"),
                       (date(2025, 7, 25), date(2025, 8, 22), "闰六月整月"),
                       (date(2023, 3, 21), date(2023, 3, 21), "二月三十"),
                       (date(2023, 4, 19), date(2023, 4, 19), "闰二月廿九"),
                       (date(1990, 6, 1), date(1990, 6, 10), "普通区间")):
        r = L.fuzzy_mansion(a, b)
        kind, stat = classify_zero_candidate(a, b)
        rec = {"case": note, "range": f"{a}~{b}", "classification": kind,
               "candidateCount": r["candidateCount"],
               "truncated": r["truncated"],
               "needNarrowDown": r["needNarrowDown"],
               "noCandidateReason": r["noCandidateReason"],
               "days": stat["days"],
               "placeholderDays": stat["placeholderDays"],
               "mappableDays": stat["mappableDays"]}
        if kind == "must_have":
            if r["candidateCount"] == 0:
                findings.append(("阻断", "区间有可映射日却返回零候选（真缺陷）",
                                 f"{note} {a}~{b}：{stat['mappableDays']} 天可映射，"
                                 f"candidateCount=0，reason={r['noCandidateReason']}"))
        elif kind == "exempt":
            # 豁免成立的前提：返回体必须给出完整可执行引导，不能只是「没有结果」
            contract_ok = (
                r["noCandidate"] is True
                and r["noCandidateReason"] in ("placeholder_cell_only",
                                               "leap_placeholder_only")
                and r["confirmPrompt"].strip() != ""
                and r["diagnostics"]["placeholderDays"]
                == r["diagnostics"]["daysInRange"]
            )
            rec["contractOk"] = contract_ok
            if not contract_ok:
                findings.append((
                    "严重", "占位格零候选的返回契约不完整",
                    f"{note} {a}~{b}：noCandidate={r['noCandidate']} "
                    f"reason={r['noCandidateReason']!r} "
                    f"prompt={r['confirmPrompt'][:40]!r} "
                    f"diagnostics={r['diagnostics']}"))
            else:
                findings.append((
                    "建议",
                    "农历二月/闰二月廿九、三十按源表占位格豁免（有条件接受）",
                    f"{note} {a}~{b} 零候选成因判定为源表「—」占位格"
                    f"（BC-12 不得补算），返回契约完整。"
                    f"注：源表该两格与其自身种子循环（奎→胃，隐含二月 30 天）"
                    f"相互矛盾，且引擎对闰月已做同源外推，标准不一；"
                    f"建议 P1 按 PRD §3.4「标注误差 + 显式确认」补能力"))
        else:
            findings.append(("阻断", "区间无可映射日且非源表占位格",
                             f"{note} {a}~{b}：{stat}"))
        holes.append(rec)
    res["emptyCandidateCases"] = holes
    res["sourcePlaceholderCells"] = sorted(_source_placeholder_cells())

    # 闰月引入后：平月与闰月同宿会被计为两个候选，把「可选星宿数」放大
    dupes = []
    for a, b, note in ((date(2020, 4, 23), date(2020, 6, 20), "平四月+闰四月"),
                       (date(2025, 7, 25), date(2025, 8, 22), "闰六月整月")):
        r = L.fuzzy_mansion(a, b, max_candidates=10000)
        mans = [c["mansion"] for c in r["candidates"]]
        dup = {m: mans.count(m) for m in set(mans) if mans.count(m) > 1}
        dupes.append({"case": note, "candidateCount": len(mans),
                      "distinctMansions": len(set(mans)), "duplicated": len(dup)})
        if dup:
            findings.append((
                "一般", "fuzzy 平月/闰月同宿重复计数",
                f"{note}：{len(mans)} 个候选中仅 {len(set(mans))} 个不同星宿，"
                f"{len(dup)} 个宿被重复计入，candidateCount/truncated/"
                f"needNarrowDown 因此被放大"))
    res["duplicateMansionCandidates"] = dupes

    r = L.fuzzy_mansion(date(1990, 6, 1), date(1990, 6, 10))
    res["confidenceSeq"] = [(c["lunarDay"], c["mansion"], c["confidence"])
                            for c in r["candidates"]]
    highs = [c for c in r["candidates"] if c["confidence"] == "high"]
    if len(highs) > 1:
        findings.append(("一般", "fuzzy confidence 标注错误",
                         f"多候选场景下有 {len(highs)} 个候选被标为 high"
                         f"（{'、'.join(str(c['lunarDay']) for c in highs)}日），"
                         f"成因：lunar.py 中 `\"medium\" if len(out) >= 2` "
                         f"在 append 前取值"))

    edges = []
    for a, b in ((date(2020, 5, 1), date(2020, 1, 1)),
                 (date(1890, 1, 1), date(2020, 1, 1)),
                 (date(2020, 1, 1), date(2200, 1, 1))):
        try:
            r2 = L.fuzzy_mansion(a, b)
            edges.append({"range": f"{a}~{b}", "got": f"OK:{r2['candidateCount']}"})
        except L.LunarError as exc:
            edges.append({"range": f"{a}~{b}", "got": f"LunarError:{exc.code}"})
        except Exception as exc:                    # noqa: BLE001
            edges.append({"range": f"{a}~{b}",
                          "got": f"UNCAUGHT:{type(exc).__name__}"})
    res["edges"] = edges
    if any("UNCAUGHT" in e["got"] for e in edges):
        findings.append(("严重", "fuzzy 边界抛非 LunarError", str(edges)))
    return res


# ===========================================================================
# 第五部分：第二轮新增角度（闰月回归 / 跨模块契约 / 打包门禁 / CLI 边界）
# ===========================================================================
def check_leap_regression(findings: list) -> dict:
    """闰月引入后的回归面：合盘路径、落盘矩阵、生日映射三者口径是否仍一致。"""
    sys.path.insert(0, str(ENGINE / "scripts"))
    import lunar as L           # noqa: E402
    import mansion_compat as mc  # noqa: E402
    res: dict = {}

    # ① 闰月网格必须与引擎实时模型逐格一致，且与平月同规则
    payload = json.loads(
        (ENGINE / "data" / "birthday-mapping.json").read_text(encoding="utf-8"))
    leap_grid = payload.get("leapGrid")
    grid = payload["grid"]
    if leap_grid is None:
        res["leapGrid"] = "MISSING"
        findings.append(("严重", "birthday-mapping.json 缺 leapGrid", ""))
    else:
        mis = same_as_plain = 0
        for d_idx in range(30):
            for m_idx in range(12):
                live = mc.mansion_from_lunar_month_day(m_idx + 1, d_idx + 1, True)
                if live != leap_grid[d_idx][m_idx]:
                    mis += 1
                if live == grid[d_idx][m_idx]:
                    same_as_plain += 1
        res["leapGrid"] = {"mismatch": mis, "sameAsPlainGrid": same_as_plain,
                           "cells": 360}
        if mis:
            findings.append(("阻断", "leapGrid 与引擎闰月实时模型不一致",
                             f"{mis} 格"))

    # ② basis 契约：闰月占位格不得声称「已按闰月规则推导出星宿」
    bad_basis = []
    for d in (date(2023, 4, 19), date(1909, 4, 19), date(2004, 4, 18)):
        g = mc.mansion_from_solar(d)
        if g["mansion"] is None and "闰月" in str(g["basis"]):
            bad_basis.append({"date": d.isoformat(), "mansion": g["mansion"],
                              "basis": g["basis"]})
    res["basisContract"] = bad_basis
    if bad_basis:
        findings.append((
            "严重", "mansion_from_solar 闰月占位格 basis 标注误导",
            f"{len(bad_basis)} 天：mansion=None 却标注 "
            f"「闰月沿用本月初一星宿顺推」，调用方无法区分「闰月算出结果」"
            f"与「闰月占位格无果」"))

    # ③ 错误提示文案不得与客观事实冲突（二月真实天数）
    y29 = y30 = 0
    for y in range(1900, 2101):
        info = L._build_lunar_year(y)
        days = info.months[info.index_by_key[(2, False)]].days
        y29 += days >= 29
        y30 += days >= 30
    res["lunarFebRealDays"] = {"yearsWith29": y29, "yearsWith30": y30,
                               "years": 201}
    try:
        mc.mansion_from_lunar(2, 30)
    except mc.MansionError as exc:
        res["placeholderHint"] = exc.hint
        if "28" in exc.hint or "29" in exc.hint:
            findings.append((
                "一般", "占位格错误提示与客观事实冲突",
                f"提示「{exc.hint}」，实测 1900-2100 全部 {y29} 年二月有廿九、"
                f"{y30} 年有三十；该提示会误导用户以为生日记错"))

    # ④ 跨模块闰月标志传递：mansion_compat 与 lunar 必须口径一致
    try:
        import inspect as _insp
        sig_mc = str(_insp.signature(mc.mansion_from_lunar_month_day))
        sig_ml = str(_insp.signature(mc.mansion_from_lunar))
        res["leapFlagParam"] = {"mansion_from_lunar_month_day": sig_mc,
                                "mansion_from_lunar": sig_ml}
        res["leapFlagConsistent"] = ("is_leap_month" in sig_mc
                                     and "is_leap_month" in sig_ml)
        if not res["leapFlagConsistent"]:
            findings.append(("严重", "闰月标志参数命名不一致（易漏传）",
                             f"{sig_mc} / {sig_ml}"))
    except Exception as exc:                        # noqa: BLE001
        res["leapFlagParam"] = f"ERROR:{exc}"
    return res


def check_cli_boundary(findings: list) -> dict:
    """CLI 真实调用路径：占位格生日不得把 Python 的 None 泄漏到用户文案。"""
    import subprocess
    py = sys.executable
    res: dict = {}
    cases = [
        ("--host", ["engine/scripts/mansion_compat.py", "--host", "2023-03-21",
                    "--guest", "亢"]),
        ("--from-lunar", ["engine/scripts/mansion_compat.py", "--from-lunar",
                          "2023-04-19", "--with", "2025-08-01"]),
    ]
    rows = []
    for name, cmd in cases:
        pr = subprocess.run([py] + cmd, capture_output=True, text=True, cwd=ROOT)
        err = {}
        try:
            j = json.loads(pr.stdout)
            err = j.get("error") or {}
        except Exception:                           # noqa: BLE001
            err = {}
        code = err.get("code")
        msg = str(err.get("message", ""))
        ok = (pr.returncode != 0 and code != "INVALID_MANSION"
              and "None" not in msg)
        rows.append({"case": name, "rc": pr.returncode, "code": code,
                     "message": msg[:60], "pass": ok})
        if not ok:
            findings.append((
                "严重", "占位格生日在 CLI 边界泄漏 Python None",
                f"{name}：code={code} message={msg[:60]!r}；"
                f"应为 LUNAR_DAY_NO_MAPPING 之类的业务错误，"
                f"而非把 mansion=None 字符串化为「None」再当非法宿名"))
    res["placeholderBirthdayCli"] = rows

    # install.py 默认入口必须可用，且错误信息不得泄漏绝对路径
    sys.path.insert(0, str(ENGINE / "scripts"))
    try:
        import install as inst   # noqa: E402
        default = Path(inst.DEFAULT_SCRIPTS)
        res["installDefaultScripts"] = rel_pkg_path(default)
        res["installDefaultExists"] = default.is_dir()
        if not default.is_dir():
            findings.append((
                "严重", "install.py 默认 --scripts-dir 路径错误",
                f"DEFAULT_SCRIPTS={default} 不存在（PKG_ROOT 少上一级，"
                f"拼成 engine/engine/astro），--verify/--audit/--install "
                f"默认参数全部直接失败"))
    except Exception as exc:                        # noqa: BLE001
        res["installDefaultScripts"] = f"ERROR:{type(exc).__name__}:{exc}"
    pr = subprocess.run([py, "engine/scripts/install.py", "--verify"],
                        capture_output=True, text=True, cwd=ROOT)
    # 复用 FORBIDDEN 的路径/用户名模式，不在此处重复写一份字面量：
    # 既避免模式两处漂移，也免得这一行本身被门禁判成泄漏。
    # 必须同样走 .lower() —— FORBIDDEN 的模式按「已小写文本」设计，
    # 直接拿原始输出匹配会漏掉含大写字面量的路径。
    leak_out = pr.stdout.lower()
    leak = any(re.search(pat, leak_out)
               for key, pat in FORBIDDEN.items()
               if key.startswith("abs_") or key == "username")
    res["installVerify"] = {"rc": pr.returncode, "leaksAbsolutePath": leak}
    if leak:
        findings.append(("严重", "运行时输出泄漏绝对路径/用户名",
                         "install.py 报错信息把绝对磁盘路径（含用户名）"
                         "写进 message，违反全包路径卫生约束"))
    return res


def check_pack_yaml_gate(findings: list) -> dict:
    """B1 复发风险：pack.py 能否用真 YAML 解析器拦住写坏的 frontmatter。"""
    import subprocess
    import tempfile
    try:
        import yaml
    except ImportError:                             # pragma: no cover
        return {"skipped": "PyYAML 未安装，无法做真 YAML 解析门禁测试"}
    py = sys.executable
    res: dict = {"cases": []}
    src = ROOT / "skills" / "fortune-daily"
    if not src.is_dir():
        res["skipped"] = "fortune-daily 不存在"
        return res
    body = re.match(r"\A---\s*\n(.*?)\n---\s*(?:\n|\Z)",
                    (src / "SKILL.md").read_text(encoding="utf-8"),
                    re.S).group(1)

    def inject(lines, kind):
        if kind == "tags_under_version":
            out = []
            for ln in lines.split("\n"):
                out.append(ln)
                if ln.startswith("version:"):
                    out += ["  tags:", "    - 运势"]
            return "\n".join(out)
        if kind == "unclosed_quote":
            return "\n".join(
                ('description: "未闭合引号' if ln.startswith("description:")
                 else ln) for ln in lines.split("\n"))
        if kind == "tab_indent":
            out = []
            for ln in lines.split("\n"):
                out.append(ln)
                if ln.startswith("version:"):
                    out.append("\tbad: 1")
            return "\n".join(out)
        return lines

    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td) / "skills" / "fortune-daily"
        shutil.copytree(src, tmp)
        target = tmp / "SKILL.md"
        raw = target.read_text(encoding="utf-8")
        head, sep, tail = raw.partition("---\n")
        for kind in ("tags_under_version", "unclosed_quote", "tab_indent"):
            new_body = inject(body, kind)
            try:
                yaml.safe_load(new_body)
                yaml_ok = True
            except Exception:                       # noqa: BLE001
                yaml_ok = False
            target.write_text(f"---\n{new_body}\n---\n{tail}", encoding="utf-8")
            pr = subprocess.run(
                [py, "tools/pack.py", "--check-only",
                 "--skills-dir", str(tmp.parent), "--out", str(Path(td) / "dist"),
                 "--scan", td], capture_output=True, text=True, cwd=ROOT)
            caught = pr.returncode != 0
            res["cases"].append({"inject": kind, "yamlValid": yaml_ok,
                                 "packRc": pr.returncode, "packCaught": caught})
            if not yaml_ok and not caught:
                findings.append((
                    "严重", "pack.py 缺 YAML 校验，B1 无回归门禁",
                    f"注入「{kind}」后 frontmatter 已无法被 yaml.safe_load 解析，"
                    f"pack.py --check-only 仍 rc=0 放行；B1（SKILL.md YAML 缩进"
                    f"损坏）只修了数据、未修门禁，随时可复发"))
    return res


def main() -> int:
    findings: list = []
    report: dict = {}
    tasks = (
        ("mansion", lambda: check_mansion(findings)),
        ("birthdayMapping", lambda: check_birthday_mapping(findings)),
        ("matrixConsistency", lambda: check_matrix_consistency(findings)),
        ("lunar", lambda: check_lunar(findings)),
        ("fuzzy", lambda: check_fuzzy(findings)),
        ("compliance", lambda: check_compliance(findings)),
        ("dependencies", lambda: check_deps(findings)),
        ("hygiene", lambda: check_hygiene(findings)),
        ("pack", lambda: check_pack(findings)),
        ("crosscheckReport", lambda: check_crosscheck_report(findings)),
        ("determinism", lambda: check_determinism(findings)),
        ("nodeScripts", check_node_scripts),
        ("leapRegression", lambda: check_leap_regression(findings)),
        ("cliBoundary", lambda: check_cli_boundary(findings)),
        ("packYamlGate", lambda: check_pack_yaml_gate(findings)),
    )
    for name, fn in tasks:
        try:
            report[name] = fn()
        except Exception as exc:                    # noqa: BLE001
            import traceback
            report[name] = {"ERROR": f"{type(exc).__name__}: {exc}",
                            "tb": traceback.format_exc()[-1500:]}
            findings.append(("阻断", f"QA 模块 {name} 崩溃",
                             f"{type(exc).__name__}: {exc}"))

    out = ROOT / "docs" / "qa-independent-result.json"
    # 落盘前统一脱敏：本产物随交付包发布，禁止出现绝对路径 / 用户名。
    payload = sanitize({"findings": findings, "report": report})
    blob = json.dumps(payload, ensure_ascii=False, indent=2, default=str) + "\n"
    out.write_text(blob, encoding="utf-8")

    # 落盘后自证：本产物在 SELF_FILES 白名单里，check_hygiene 扫不到它，
    # 因此必须对「真正写出去的字节」再扫一遍，
    # 否则任何新增的 str(绝对路径) 都会静默泄漏进交付包。
    leaks: dict = {}
    for lineno, line in enumerate(blob.splitlines(), 1):
        low = line.lower()
        for key, pat in FORBIDDEN.items():
            if key.startswith("brand_"):
                continue          # 品牌词已由 check_hygiene 全包扫描负责
            if re.search(pat, low):
                leaks.setdefault(key, []).append(lineno)
    if leaks:
        print("[阻断] 产物落盘后自检失败：qa-independent-result.json "
              "仍含绝对路径/用户名")
        for key, lines in leaks.items():
            print(f"        {key}: 行 {lines[:10]}")
        raise SystemExit(2)
    print(f"[自证] 产物脱敏通过：{out.name} 绝对路径/用户名 0 命中")

    sev_order = {"阻断": 0, "严重": 1, "一般": 2, "建议": 3}
    findings.sort(key=lambda x: sev_order.get(x[0], 9))
    print("=" * 78)
    print("QA 独立校验 —— 问题清单")
    print("=" * 78)
    if not findings:
        print("（无问题）")
    for s, title, detail in findings:
        print(f"[{s}] {title}\n        {detail}")
    print("=" * 78)
    print(f"共 {len(findings)} 项："
          f"阻断 {sum(1 for f in findings if f[0] == '阻断')} / "
          f"严重 {sum(1 for f in findings if f[0] == '严重')} / "
          f"一般 {sum(1 for f in findings if f[0] == '一般')} / "
          f"建议 {sum(1 for f in findings if f[0] == '建议')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
