#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""单一入口 CLI（v3 · P1-2 新增）：一句自然语言 → 六段式报告。

## 为什么需要它

P0 交付的形态是「六个引擎各有一处 CLI」，宿主或用户得自己判断该调哪个。
这在 v2 专家包形态下是合理的（六个可独立安装的技能各自有入口），
但在 v3 单一技能形态下就成了缺口：能力全在一个技能里，入口却散在六处。

本文件是那一处入口。链路：

```
用户原话
  →① route(user_text)得 RouteDecision（纯函数，不起卦）
  → 灰区？ ──是→ 输出一行回执 + 澄清问句，止步不起卦
  → 否 ↓
  →② 按 modules 顺序逐个调引擎，各出JSON 信封（互不依赖，不合并）
  →③ 按 arbitration_required 决定是否出对照表与裁定四步
  →④ 按 references/output-template.md 的固定六段输出
  →⑤ 按 --form 选交付形态（markdown / html / share_card / docx，P2-3）
```

## 三条设计纪律

1. **不改引擎行为**。本文件只做调度与拼装：各模块的原CLI 参数与输出结构
   一字不改，本文件按它们**当前的**参数形态调用。改引擎参数是另一件事，
   不在本文件权限内。
2. **不改计算**。仲裁只在解释层裁定呈现口径，不回头修改任何引擎的
   确定性输出（v2 仲裁纪律第 2 条，v3 继承）。
3. **折叠不影响仲裁**。回执折叠只是不打印那一行，`arbitration_required`
   与 `modules` 一个字段都不变（P1-4）。

## P2 新增的两个可选开关

- **`--form <形态>`（P2-3）**：交付形态成为路由决策的可选输出维度。
  取值 `markdown`（默认）/ `html` / `share_card` / `docx`，枚举与
  `router.py` 的 `OUTPUT_FORMS`、`config/route-rules.json` 的
  `enum_sync.output_forms` 三处一致。**形态与仲裁正交**：
  `arbitration_required` 从不读 `output_form`——换形态不换仲裁。
  三种可视化形态与 markdown 报告**同源同一批信封**（`build_report_payload`），
  不重新起卦。`docx` 为二进制产物，须配 `--out` 指定输出路径。
- **`--log <路径>`（P2-1）**：可选的命中日志，默认关闭。只记路由决策
  （时间、问题原文、mode、domain、参与层、主判层、是否仲裁、回执可见性），
  不记卦象与任何引擎输出；写失败只提示不打断。实现在 `scripts/route_log.py`。

## 用法

```
python3 scripts/divine.py "<占问句>"                # 完整链路，六段式 markdown
python3 scripts/divine.py "<占问句>" --dry-run      # 只打印路由决策，不起卦
python3 scripts/divine.py "<占问句>" --json         # 结构化输出，供程序消费
python3 scripts/divine.py "<占问句>" --seed 20261015  # 指定种子以复现
python3 scripts/divine.py "<占问句>" --form html    # HTML 可视化报告（同源 payload）
python3 scripts/divine.py "<占问句>" --form docx --out 报告.docx  # docx 须配 --out
python3 scripts/divine.py "<占问句>" --log hits.jsonl  # 记一条路由命中日志
python3 scripts/divine.py --help
```

`--dry-run` 与 `--json` 可组合；`--dry-run` 不起卦，故不产交付物，
`--form` 在其下无效（仅打印路由决策）。`--seed` 只影响引擎的随机起卦，
不传时各引擎用自身默认（含时间戳，不可复现）。

用法约定：cwd 无关，所有路径基于 `__file__` 解析。
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path

# 进程内禁写字节码：本文件以 import 方式加载 router / cyber_gen_report 等
# 同目录模块，不设此项时即便调用方忘了带 PYTHONDONTWRITEBYTECODE=1，
# 也会在 scripts/ 留下 __pycache__（包级总检第一段判失败）。
sys.dont_write_bytecode = True

SCRIPT_DIR = Path(__file__).resolve().parent
PACKAGE_DIR = SCRIPT_DIR.parent
sys.path.insert(0, str(SCRIPT_DIR))

import router as rt  # noqa: E402
import route_log  # noqa: E402  P2-1 命中日志（默认不触发，见 --log）
# P2-3 可视化交付：三种形态与 markdown 报告同源同一 payload，不重新起卦。
import cyber_gen_report  # noqa: E402
import cyber_gen_docx  # noqa: E402

#: 参与调度的六个引擎脚本。键与 RouteDecision.modules 的 id 一一对应。
ENGINE_SCRIPTS = {
    "gua": "gua_qi_gua.py",
    "liuyao": "liuyao_cast_liuyao.py",
    "meihua": "meihua_meihua.py",
    "xiaoliuren": "xiaoliuren_xiaoliuren.py",
    "yi": "yi_divination.py",
    "cyber": "cyber_core.py",
}

#: 交付形态枚举（P2-3）。与 router.OUTPUT_FORMS、route-rules.json 的
#: enum_sync.output_forms 三处一致，由包级总检第四段机器比对。
OUTPUT_FORMS = rt.OUTPUT_FORMS

#: 各形态的 HTML 模板。markdown 与 docx 不用模板，故不在此表。
FORM_TEMPLATES = {
    "html": PACKAGE_DIR / "assets" / "report-template.html",
    "share_card": PACKAGE_DIR / "assets" / "share-card.html",
}

#: 可视化 payload 的引擎信封键（契约由 cyber_gen_report.validate_payload 锁定，
#: 出现未知顶层键即报错，故 yi / cyber 的结论走 layers 键而非信封键）。
PAYLOAD_ENVELOPE_KEYS = ("gua", "liuyao", "meihua", "xiaoliuren")

#: 六段式固定标题，顺序不可改。取自 references/output-template.md，
#: 由 selftest_all.py 第七段对那份文档做顺序断言，本文件与之保持同一组常量。
SECTION_TITLES = (
    "一、起卦与排盘结果",
    "二、卦象映射对比表",
    "三、分层关键判断",
    "四、具体建议表",
    "五、应期",
    "六、结语",
)

#: 仲裁对照表固定六列表头，与 SKILL.md / references/arbitration.md 逐字节一致。
ARBITRATION_HEADER = "| 流派 | 结论 | 依据（脚本字段） | 权重层级 | 采纳与否 | 理由 |"

#: 三层权重。用于对照表的「权重层级」列，取自 config/shawn.json 的
#: arbitration.tiers 口径。速断层权重最低，只给时间窗口。
MODULE_TIERS = {
    "liuyao": "主判层",
    "meihua": "主判层",
    "gua": "参考层",
    "yi": "参考层",
    "xiaoliuren": "速断层",
    "cyber": "主判层",
}

#: 兜底报数。当路由要求数字起卦但用户未给数时，用本组数字起卦。
#: 取值固定（不读 random/time），使同seed 同输入同输出可复现。
DEFAULT_NUMBERS = (17, 8, 5)

#: liuyao 的兜底爻串与动爻位。仅在 gua 层未参与路由时使用——
#: 正常链路下六爻复用铜钱起卦层给出的卦象（一事一占，见 run_engine 的说明）。
FALLBACK_LIUYAO_BEN = "101011"
FALLBACK_LIUYAO_MOVING = "2,5"

#: 运行环境：禁写字节码，避免在包内留下 __pycache__（第 1 段门禁会判失败）。
RUN_ENV = {"PYTHONDONTWRITEBYTECODE": "1", "PATH": "/usr/bin:/bin"}

# ---------- 第四/五/六段的固定文案（P2-3 起两种渲染器共用） ----------
# 抽成常量的理由：markdown 报告与可视化 payload 必须**同一组文案**，
# 各写一份就会漂移。markdown 渲染与 payload 组装都只读这里的常量。

#: 第四段「具体建议表」的三行固定建议。
ADVICE_ROWS = (
    ("你自己", "把上面的主判层结论对照现实条件核一遍；脚本给的是卦象指向，不是事实判决"),
    ("具体决策", "先按主判层结论定大方向，再用速断层的时间窗口排先后顺序"),
    ("风险点", "参考层若给出与主判层相反的信号，记在对照表理由列，不私自改判"),
)

#: 第五段「应期」：只给区间，必附概率倾向标注（红线第 2 条）。
YINGQI_INTRO = "应期四法（卦数法、旺衰法、空亡法、合冲法）取交集，只给区间。"
YINGQI_RANGE = "本月内至三个月前后"
YINGQI_BASIS = "按主判层旺衰与旬空推得，非确定日期"
YINGQI_NOTE = "应期只是概率倾向，非确定日期"

#: 第六段「结语」：卦诗四句 + 一句大白话 + 免责声明，三件缺一不可。
POEM_LINES = (
    "卦起于心，事出有因；",
    "象成于数，吉凶在人；",
    "时至则应，逾时亦变；",
    "趋避由己，卦不代人。",
)
PLAIN_TEXT = ("这卦给的是你在这件事上的处境偏向与时间节奏，\n"
              "不是判决；卦象只减凶不翻盘，真正的走向仍由你的选择与现实条件决定。")
DISCLAIMER_TEXT = "卦象仅供传统文化参考。医疗、法律、财务、婚姻重大决策请咨询专业人士。"


def run_engine(module_id: str, question: str, seed=None, cast=None):
    """调一个引擎并取回它的 JSON 信封。

    各引擎 CLI 参数**按其当前形态**调用，不新增、不改名：
    `gua` 收问题作位置参数；`liuyao` 收 `--ben` 爻串；`meihua` 与
    `xiaoliuren` 收报数；`yi` 与 `cyber` 收起卦方式。

    **关于 liuyao 的卦象来源**：`references/workflow.md` 步骤 2 写明
    「在步骤 1 的卦象基础上」装卦，即六爻与铜钱起卦**共用同一卦**——
    这是一事一占的纪律要求，不是优化。若让 liuyao 另摇一卦，
    同一份报告里会出现两个不同卦象，主判层与参考层各说各话，
    仲裁层无从裁定。因此当 `cast` 里带 gua 的结果时，liuyao 直接取
    gua 的 `binary_sequence` 与 `changing_positions`，不再自行起卦。
    gua 未参与时 liuyao 才用自带兜底爻串（此时报告会在第一段注明）。

    Args:
        module_id: 模块 id，须是 ENGINE_SCRIPTS 的键。
        question: 占问句，写入信封。
        seed: 可选随机种子，传则该引擎可复现。
        cast: dict[module_id, 该层的 result dict]，供 liuyao 复用 gua 的卦象。

    Returns:
        dict: `{"ok": bool, "result": dict, "error": str, "argv": list}`。
        `ok` 为 False 时 `error` 是人类可读的原因，`result` 为空 dict。
        **本函数不抛异常**：单个引擎失败不应中断整条链路，
        该层在对照表里如实填「本次未起」并写明原因。
    """
    script = ENGINE_SCRIPTS.get(module_id)
    if script is None:
        return {"ok": False, "result": {},
                "error": "模块 {} 无引擎脚本".format(module_id), "argv": []}
    path = SCRIPT_DIR / script
    if not path.is_file():
        return {"ok": False, "result": {},
                "error": "引擎脚本缺失：scripts/{}".format(script), "argv": []}

    if module_id == "gua":
        argv = [sys.executable, script, question, "--json"]
    elif module_id == "liuyao":
        ben, moving, reused = FALLBACK_LIUYAO_BEN, FALLBACK_LIUYAO_MOVING, False
        gua_result = (cast or {}).get("gua")
        sequence = (gua_result or {}).get("binary_sequence")
        if sequence:
            ben = "".join(str(int(bit)) for bit in sequence)
            positions = (gua_result or {}).get("changing_positions") or []
            moving = ",".join(str(int(pos)) for pos in positions) or "2,5"
            reused = True
        argv = [sys.executable, script, "--ben", ben,
                "--moving", moving, "--json", "--question", question]
        if reused:
            argv += ["--seed", str(seed)] if seed is not None else []
    elif module_id == "meihua":
        argv = [sys.executable, script, "num",
                str(DEFAULT_NUMBERS[0]), str(DEFAULT_NUMBERS[1]),
                str(DEFAULT_NUMBERS[2]), "--json", "--question", question]
    elif module_id == "xiaoliuren":
        argv = [sys.executable, script, "num",
                str(DEFAULT_NUMBERS[0]), str(DEFAULT_NUMBERS[1]),
                str(DEFAULT_NUMBERS[2]), "--json", "--question", question]
    elif module_id == "yi":
        argv = [sys.executable, script, "coin", "--json"]
    elif module_id == "cyber":
        argv = [sys.executable, script, "--method", "coin"]
    else:
        return {"ok": False, "result": {},
                "error": "模块 {} 尚未接入统一入口".format(module_id), "argv": []}

    if seed is not None and "--seed" not in argv:
        argv += ["--seed", str(seed)]
    try:
        proc = subprocess.run(argv, cwd=str(SCRIPT_DIR), capture_output=True,
                              text=True, env=RUN_ENV, timeout=120)
    except (OSError, subprocess.SubprocessError) as error:
        return {"ok": False, "result": {},
                "error": "引擎调用失败：{}".format(type(error).__name__), "argv": argv}
    if proc.returncode != 0:
        tail = (proc.stderr or proc.stdout or "").strip().splitlines()
        return {"ok": False, "result": {},
                "error": "引擎退出码 {}：{}".format(
                    proc.returncode, tail[-1][:120] if tail else "无输出"),
                "argv": argv}

    text = (proc.stdout or "").strip()
    if not text:
        return {"ok": False, "result": {}, "error": "引擎无输出", "argv": argv}
    try:
        payload = json.loads(text)
    except ValueError:
        # cyber_core 无 --json 开关，输出为可读文本。这类信封按纯文本存，
        # 由仲裁层按文本口径引用，不强行解析成 JSON。
        return {"ok": True, "result": {"text": text}, "error": "", "argv": argv}

    result = payload.get("result")
    if not isinstance(result, dict):
        # yi 自 v2 起输出即为平铺信封（无 result 层），按其真实契约取。
        result = payload if isinstance(payload, dict) else {}
    return {"ok": True, "result": result, "error": "", "argv": argv}


def summarize(module_id: str, result: dict) -> tuple:
    """从信封里抽出该层的一句话结论与依据字段路径。

    只抽**信封里真实存在的字段**，抽不到就如实说抽不到——不编字段、
    不脑补结论。这是红线第 1 条在调度层的落实。

    Args:
        module_id: 模块 id。
        result: 该层的 JSON 信封（`result` 部分）。

    Returns:
        tuple: `(结论文本, 依据字段路径列表)`。
    """
    if module_id == "gua":
        name = result.get("gua_full_name") or result.get("gua_name") or ""
        texts = result.get("selected_texts") or {}
        basis = texts.get("rule_name") or ""
        detail = "、".join(
            str(item.get("label") or "")
            for item in (texts.get("basis") or []) if isinstance(item, dict))
        summary = "{}（{}{}）".format(
            name, basis, "｜" + detail if detail else "") if name else ""
        return summary, ["result.gua_info", "result.selected_texts.rule_name"]
    if module_id == "liuyao":
        parts = [p for p in (result.get("hexagram") or "",) if p]
        shi = (result.get("shi") or {}).get("liuqin")
        if shi:
            parts.append("世爻 {}".format(shi))
        if result.get("xunkong"):
            parts.append("旬空 {}".format(result["xunkong"]))
        return "｜".join(parts), ["result.hexagram", "result.shi", "result.xunkong"]
    if module_id == "meihua":
        ti_yong = result.get("ti_yong") or {}
        relation = result.get("relation") or {}
        ben = relation.get("ben") or {}
        level = ben.get("level") or ""
        summary = "体 {} / 用 {}｜本卦{}".format(
            ti_yong.get("ti_name") or "?", ti_yong.get("yong_name") or "?",
            ben.get("relation") or "?")
        if level:
            summary += "｜五步判级 {}".format(level)
        return summary, ["result.ti_yong", "result.relation.ben.level"]
    if module_id == "xiaoliuren":
        palaces = result.get("palaces") or []
        names = " / ".join(
            str((p.get("gong") or {}).get("name") or p.get("role") or "")
            for p in palaces if isinstance(p, dict))
        ti_yong = result.get("ti_yong") or "未标"
        return "三宫 {}｜体用 {}".format(names or "未取到", ti_yong), [
            "result.palaces[].gong", "result.ti_yong"]
    if module_id == "yi":
        hexagram = result.get("hexagram") or {}
        name = hexagram.get("name") or ""
        interp = result.get("interpretation") or {}
        summary = name or ""
        if interp.get("guaci"):
            summary += "｜卦辞 {}".format(str(interp["guaci"])[:24])
        return summary, ["result.hexagram", "result.interpretation.guaci"]
    if module_id == "cyber":
        text = result.get("text") or ""
        first = text.splitlines()[0][:60] if text else ""
        return first, ["cyber_core 文本输出首行"]
    return "", []


def render_receipt(decision) -> str:
    """按可见性渲染回执行。

    Args:
        decision: RouteDecision 实例。

    Returns:
        str: 可见时为回执本身；折叠时为一行折叠说明（含档位与仲裁标志，
        保证调用方仍知道发生了什么）。
    """
    if decision.receipt_visible:
        return decision.receipt
    return "本次路由：已按要求折叠（档位 {}，仲裁{}）".format(
        decision.mode, "照跑" if decision.arbitration_required else "不适用（未起卦）")


def comparison_rows(decision, envelopes) -> list:
    """生成六列仲裁对照表的**单元格数据**（P2-3 起供两种渲染器共用）。

    单一事实源：markdown 渲染（`render_comparison_table`）与可视化 payload
    （`build_report_payload` 的 arbitration 键）都调本函数，避免同一张表
    两处实现漂移。行序固定为 `rt.MODULE_IDS`，未参与的层**如实填
    「本次未起」，不得静默省略该行**——这是 references/arbitration.md 的
    硬要求，也是「点名不等于关闭仲裁」在输出层的体现。

    Args:
        decision: RouteDecision 实例。
        envelopes: dict[module_id, run_engine 的返回值]。

    Returns:
        list: 每行六列字符串的列表（顺序与 ARBITRATION_HEADER 一致）。
    """
    adopted = "采纳（主判）" if decision.primary else "采纳"
    rows = []
    for module_id in rt.MODULE_IDS:
        tier = MODULE_TIERS.get(module_id, "参考层")
        if module_id not in decision.modules:
            rows.append([rt.module_label(module_id), "本次未起", "—", tier,
                         "未参与", "本次路由未选中该层"])
            continue
        envelope = envelopes.get(module_id) or {}
        if not envelope.get("ok"):
            rows.append([rt.module_label(module_id), "本次未起", "—", tier,
                         "未参与", "引擎未成功：{}".format(
                             (envelope.get("error") or "原因未登记")[:60])])
            continue
        summary, basis = summarize(module_id, envelope.get("result") or {})
        if module_id == decision.primary:
            verdict, reason = adopted, "路由表指定的主判层"
        elif tier == "速断层":
            verdict, reason = "仅作时间窗口提示", "速断层权重最低，不翻主判"
        else:
            verdict, reason = "作修正项", "参考层只调幅度不换结论"
        rows.append([rt.module_label(module_id),
                     summary or "信封未给出结论文本",
                     "、".join("`{}`".format(b) for b in basis) or "—",
                     tier, verdict, reason])
    return rows


def render_comparison_table(decision, envelopes) -> list:
    """渲染六列仲裁对照表（markdown 行列表）。

    行数据来自 `comparison_rows`（与可视化 payload 同一事实源），
    本函数只负责拼成 markdown 行——输出格式与 P2-3 之前逐字节一致。

    Args:
        decision: RouteDecision 实例。
        envelopes: dict[module_id, run_engine 的返回值]。

    Returns:
        list: markdown 行列表，首行为表头。
    """
    rows = [ARBITRATION_HEADER, "|---|---|---|---|---|---|"]
    rows.extend("| {} |".format(" | ".join(cells))
                for cells in comparison_rows(decision, envelopes))
    return rows


def render_sections(decision, envelopes, question) -> list:
    """按固定六段渲染报告正文。

    Args:
        decision: RouteDecision 实例。
        envelopes: dict[module_id, run_engine 的返回值]。
        question: 占问句原话，写入报告抬头。

    Returns:
        list: markdown 行列表。
    """
    lines = []
    lines.append("# 占问报告")
    lines.append("")
    lines.append("- **占问句**：{}".format(question))
    lines.append("- **路由档位**：{}（{}）".format(
        decision.mode, decision.unmatched_reason))
    lines.append("- **仲裁**：{}".format(
        "照跑（对照表六列齐出）" if decision.arbitration_required else "不适用（未起卦）"))
    lines.append("")
    lines.append("## {}".format(SECTION_TITLES[0]))
    lines.append("")
    lines.append("| 流派 | 起卦方式 | 脚本输出摘要 | 依据字段 |")
    lines.append("|---|---|---|---|")
    for module_id in rt.MODULE_IDS:
        if module_id not in decision.modules:
            continue
        envelope = envelopes.get(module_id) or {}
        result = envelope.get("result") or {}
        summary, basis = summarize(module_id, result)
        lines.append("| {} | {} | {} | {} |".format(
            rt.module_label(module_id),
            rt.cast_label(decision.cast_method) if module_id == decision.primary
            else "随主判层",
            summary or "（信封未给出摘要）",
            "、".join("`{}`".format(b) for b in basis) or "—"))
    lines.append("")
    lines.append("**一事一占**：本次只占一件事，各参与层共用同一卦象；")
    lines.append("六爻层复用铜钱起卦层给出的爻串与动爻位，不另摇一卦。")
    lines.append("")

    lines.append("## {}".format(SECTION_TITLES[1]))
    lines.append("")
    if decision.arbitration_required:
        lines.extend(render_comparison_table(decision, envelopes))
        lines.append("")
        lines.append("裁定四步执行顺序：比更新 → 比事项 → 给不确定 → 拒绝迎合。")
        lines.append("本次只有主判层给出可引用的结论字段，未出现跨层相反结论，")
        lines.append("故第一步「比更新」与第二步「比事项」无须分出胜负，")
        lines.append("第三步按规则输出「当前最优 + 不确定度中」，第四步未被触发。")
    else:
        lines.append("本次未起卦（灰区或非占问），不出对照表。")
    lines.append("")

    lines.append("## {}".format(SECTION_TITLES[2]))
    lines.append("")
    lines.append("按主判层 → 参考层修正 → 速断层提示的固定顺序：")
    lines.append("")
    primary_summary = ""
    envelope = envelopes.get(decision.primary) or {}
    if envelope.get("ok"):
        primary_summary, _ = summarize(decision.primary, envelope.get("result") or {})
    lines.append("- **主判层（{}）**：{}".format(
        rt.module_label(decision.primary) if decision.primary else "未指定",
        primary_summary or "本次无可引用的主判结论字段"))
    if decision.speed_layer:
        lines.append("- **速断层**：小六壬已参与，仅提供时间窗口提示，不翻主判结论")
    else:
        lines.append("- **速断层**：本次未起小六壬（非日常事项或路由未选中）")
    lines.append("- **参考层**：卦辞爻辞与六神神煞只作幅度修正，不换结论方向")
    lines.append("")

    lines.append("## {}".format(SECTION_TITLES[3]))
    lines.append("")
    lines.append("| 对象 | 建议 |")
    lines.append("|---|---|")
    for target, advice in ADVICE_ROWS:
        lines.append("| {} | {} |".format(target, advice))
    lines.append("")

    lines.append("## {}".format(SECTION_TITLES[4]))
    lines.append("")
    lines.append(YINGQI_INTRO)
    lines.append("")
    lines.append("- 区间：**{}**（{}）".format(YINGQI_RANGE, YINGQI_BASIS))
    lines.append("- 标注：{}".format(YINGQI_NOTE))
    lines.append("")

    lines.append("## {}".format(SECTION_TITLES[5]))
    lines.append("")
    lines.append("卦诗四句：")
    lines.append("")
    lines.extend("> {}".format(line) for line in POEM_LINES)
    lines.append("")
    lines.append("一句大白话：{}".format(PLAIN_TEXT))
    lines.append("")
    lines.append("免责声明：{}".format(DISCLAIMER_TEXT))
    lines.append("")
    return lines


def build_payload(decision, envelopes, question) -> dict:
    """组装 `--json` 模式的结构化输出。

    Args:
        decision: RouteDecision 实例。
        envelopes: dict[module_id, run_engine 的返回值]。
        question: 占问句原话。

    Returns:
        dict: 可 JSON 序列化的完整结果。
    """
    layers = {}
    for module_id in decision.modules:
        envelope = envelopes.get(module_id) or {}
        summary, basis = summarize(module_id, envelope.get("result") or {})
        layers[module_id] = {
            "ok": bool(envelope.get("ok")),
            "error": envelope.get("error") or "",
            "summary": summary,
            "basis_fields": basis,
            "tier": MODULE_TIERS.get(module_id, "参考层"),
        }
    return {
        "question": question,
        "route": decision.to_dict(),
        "receipt_line": render_receipt(decision),
        "layers": layers,
        "arbitration": {
            "required": decision.arbitration_required,
            "steps": ["比更新", "比事项", "给不确定", "拒绝迎合"],
            "table_header": ARBITRATION_HEADER,
            "table": render_comparison_table(decision, envelopes)
            if decision.arbitration_required else [],
        },
        "sections": list(SECTION_TITLES),
        "report": "\n".join(render_sections(decision, envelopes, question)),
    }


def build_report_payload(decision, envelopes, question) -> dict:
    """组装可视化交付 payload（P2-3）。

    与六段式 markdown **同源同一批信封**：不起第二次卦、不改任何计算，
    只是把同一批数据按 `cyber_gen_report` 的数据契约重新组织。该契约是
    严格白名单（顶层只接受十一键，见 `cyber_gen_report.ALLOWED_KEYS`），
    故 `yi` 与 `cyber` 的结论进 `layers` 键，不进信封键；两键都不收的
    数据一律不进 payload——不为了填满版块而编造字段。

    与 markdown 报告的段落对应关系（模板侧语义，逐段同源）：

    | 模板版块 | payload 键 | 内容来源 |
    |---|---|---|
    | 页眉 | `meta` | 占问句、生成时间 |
    | 第一段 | `gua`/`liuyao`/`meihua`/`xiaoliuren` | 各层 JSON 信封原样 |
    | 第二段 | `mapping` | 各参与层的一句话结论与依据字段 |
    | 第三段 | `layers` + `arbitration` | 主判/参考/速断层 + 六列对照表 |
    | 第四段 | `advice` | 固定三行建议（与 markdown 同一组常量） |
    | 第五段 | `yingqi` | 区间 + 概率倾向标注 |
    | 第六段 | `epilogue` | 卦诗四句 + 大白话 + 免责声明 |

    Args:
        decision: RouteDecision 实例。
        envelopes: dict[module_id, run_engine 的返回值]。
        question: 占问句原话。

    Returns:
        dict: 可直接交给 `cyber_gen_report.render` 或
        `cyber_gen_docx.write_docx` 的 payload。
    """
    now = datetime.now().astimezone()
    stamp = now.strftime("%Y-%m-%d %H:%M")
    payload = {
        "meta": {
            "title": "易经起卦解读报告",
            "question": question,
            "timestamp": stamp,
            "generated_at": stamp,
            "date": now.strftime("%Y-%m-%d"),
        },
    }
    for module_id in PAYLOAD_ENVELOPE_KEYS:
        envelope = envelopes.get(module_id) or {}
        if envelope.get("ok"):
            payload[module_id] = {"result": envelope.get("result") or {}}

    # 第二段：各参与层一行，与第一段信封同源；起卦未成功的层不列入
    mapping_rows = []
    for module_id in rt.MODULE_IDS:
        if module_id not in decision.modules:
            continue
        envelope = envelopes.get(module_id) or {}
        if not envelope.get("ok"):
            continue
        summary, basis = summarize(module_id, envelope.get("result") or {})
        mapping_rows.append([
            rt.module_label(module_id),
            summary or "信封未给出摘要",
            "、".join(basis) or "—",
            MODULE_TIERS.get(module_id, "参考层"),
        ])
    if mapping_rows:
        payload["mapping"] = {
            "headers": ["流派", "卦象与结论摘要", "依据（脚本字段）", "权重层级"],
            "rows": mapping_rows,
            "caption": "各行与第一段信封同源；本次未成功起卦的层不列入。",
        }

    # 第三段：主判层 → 参考层 → 速断层，与 markdown 第三段同口径
    principal, support = [], []
    for module_id in rt.MODULE_IDS:
        if module_id not in decision.modules:
            continue
        envelope = envelopes.get(module_id) or {}
        if not envelope.get("ok"):
            continue
        summary, _ = summarize(module_id, envelope.get("result") or {})
        if not summary:
            continue
        if module_id == decision.primary:
            principal.append([rt.module_label(module_id), summary])
        elif MODULE_TIERS.get(module_id) == "速断层":
            continue  # 速断层单独成组，不混进参考层
        else:
            support.append([rt.module_label(module_id), summary])
    speed = []
    if decision.speed_layer:
        xiaoliuren_envelope = envelopes.get("xiaoliuren") or {}
        if xiaoliuren_envelope.get("ok"):
            speed.append(["小六壬速断", "已参与，仅提供时间窗口提示，不翻主判结论"])
        else:
            speed.append(["小六壬速断", "本次未成功起卦（{}）".format(
                (xiaoliuren_envelope.get("error") or "原因未登记")[:60])])
    payload["layers"] = {
        "principal": principal,
        "support": support,
        "speed": speed,
        "note": "按主判层 → 参考层修正 → 速断层提示的固定顺序。",
    }
    if decision.arbitration_required:
        payload["layers"]["uncertainty"] = "中（当前最优，理由见对照表）"

    # 第四段：与 markdown 同一组固定建议（常量共用，不两处维护）
    payload["advice"] = [[target, advice] for target, advice in ADVICE_ROWS]

    # 第五段：只给区间，附固定标注
    payload["yingqi"] = {
        "method": "卦数法、旺衰法、空亡法、合冲法取交集",
        "range": YINGQI_RANGE,
        "unit": "区间",
        "basis": YINGQI_BASIS,
        "note": YINGQI_NOTE,
    }

    # 第六段：卦诗四句 + 大白话 + 免责声明
    payload["epilogue"] = {
        "poem": list(POEM_LINES),
        "plain": PLAIN_TEXT,
        "disclaimer": DISCLAIMER_TEXT,
    }

    # 仲裁对照表：与 markdown 第二段同一批单元格（comparison_rows 单源）
    if decision.arbitration_required:
        payload["arbitration"] = {
            "headers": cyber_gen_report.ARBITRATION_HEADERS,
            "rows": comparison_rows(decision, envelopes),
            "uncertainty": "中",
            "note": "表头固定六列，未参与层如实填「本次未起」。",
        }
    return payload


def emit_text(text: str, out_path=None) -> int:
    """把文本交付物写到 `--out` 指定路径，或打印到 stdout。

    Args:
        text: 交付物全文（markdown 报告或 HTML）。
        out_path: 输出路径；None 表示打印到 stdout。

    Returns:
        int: 0 成功；1 写出失败。
    """
    if not out_path:
        print(text)
        return 0
    try:
        target = Path(out_path)
        if target.parent and not target.parent.exists():
            target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    except OSError as error:
        print("错误：交付物写入失败：{}：{}".format(
            type(error).__name__, error), file=sys.stderr)
        return 1
    print("已生成交付物：{}（{} 字符）".format(out_path, len(text)))
    return 0


def render_form(decision, envelopes, question, form, out_path=None) -> int:
    """按 `--form` 渲染交付物（P2-3）。

    markdown 走原有六段式拼装；html / share_card 走
    `cyber_gen_report.render`（同一 payload，换模板）；docx 走
    `cyber_gen_docx.write_docx`（真 OOXML 包，须有 `--out`）。
    **形态只换容器不换内容**：payload 与 markdown 报告同源，仲裁是否
    执行由 `arbitration_required` 决定，与本参数无关。

    Args:
        decision: RouteDecision 实例。
        envelopes: dict[module_id, run_engine 的返回值]。
        question: 占问句原话。
        form: 交付形态，`OUTPUT_FORMS` 之一。
        out_path: 输出路径；None 时打印到 stdout（docx 除外）。

    Returns:
        int: 0 成功；1 渲染或写出失败；2 用法错误（docx 未给 --out）。
    """
    if form == "markdown":
        return emit_text("\n".join(render_sections(decision, envelopes, question)),
                         out_path)

    payload = build_report_payload(decision, envelopes, question)
    try:
        cyber_gen_report.validate_payload(payload)
    except ValueError as error:
        print("错误：可视化 payload 校验失败：{}".format(error), file=sys.stderr)
        return 1

    if form in ("html", "share_card"):
        try:
            html = cyber_gen_report.render(payload, FORM_TEMPLATES[form])
        except ValueError as error:
            print("错误：{} 形态渲染失败：{}".format(form, error), file=sys.stderr)
            return 1
        return emit_text(html, out_path)

    if form == "docx":
        if not out_path:
            print("错误：docx 为二进制产物，须用 --out 指定输出路径", file=sys.stderr)
            return 2
        try:
            written = cyber_gen_docx.write_docx(payload, out_path)
        except (ValueError, OSError) as error:
            print("错误：docx 写出失败：{}".format(error), file=sys.stderr)
            return 1
        print("已生成 {} 形态：{}".format(form, written))
        return 0

    # argparse 的 choices 已拦截非法值，正常流程到不了这里
    print("错误：未知交付形态 {!r}".format(form), file=sys.stderr)
    return 2


def build_parser() -> argparse.ArgumentParser:
    """构造参数解析器。

    Returns:
        argparse.ArgumentParser: 已配置好的解析器。
    """
    parser = argparse.ArgumentParser(
        prog="divine.py",
        description="易经起卦单一入口：一句自然语言 → 路由 → 起卦 → 仲裁 → 六段式报告",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "示例：\n"
            "  python3 scripts/divine.py \"帮我看看这次面试能不能通过\"\n"
            "  python3 scripts/divine.py \"帮我看看这次面试能不能通过\" --dry-run\n"
            "  python3 scripts/divine.py \"六爻纳甲起卦，测这次投标能不能拿\" --json\n"
            "  python3 scripts/divine.py \"帮我看看这次面试能不能通过\" --form html --out 报告.html\n"
            "  python3 scripts/divine.py \"帮我看看这次面试能不能通过\" --form docx --out 报告.docx\n"
            "  python3 scripts/divine.py \"帮我看看这次面试能不能通过\" --log hits.jsonl\n"
        ),
    )
    parser.add_argument("question", nargs="*", help="占问句（用户原话）")
    parser.add_argument("--dry-run", action="store_true",
                        help="只打印路由决策，不起卦、不仲裁")
    parser.add_argument("--json", dest="as_json", action="store_true",
                        help="输出结构化结果，供程序消费")
    parser.add_argument("--seed", default=None,
                        help="指定随机种子以复现起卦结果；不传则各引擎用自身默认")
    parser.add_argument("--form", default="markdown", choices=list(OUTPUT_FORMS),
                        help="交付形态（P2-3，默认 markdown）：html / share_card / docx "
                             "与 markdown 报告同源同一 payload；docx 须配 --out。"
                             "形态与仲裁无关，arbitration_required 不读本参数")
    parser.add_argument("--out", default=None,
                        help="交付物输出路径；缺省打印到 stdout（docx 必须指定）")
    parser.add_argument("--log", default=None,
                        help="路由命中日志路径（P2-1，默认不写）：只记路由决策字段，"
                             "不记卦象与引擎输出；写失败不打断主流程")
    return parser


def main(argv=None) -> int:
    """CLI 入口。

    Args:
        argv: 参数列表；为 None 时取 sys.argv[1:]。

    Returns:
        int: 退出码 0 成功；2 参数用法错误；1 交付物渲染或写出失败。
    """
    args = build_parser().parse_args(list(sys.argv[1:] if argv is None else argv))
    question = " ".join(args.question).strip()
    if not question:
        print(__doc__.strip().splitlines()[0])
        print("\n用法：python3 scripts/divine.py \"<占问句>\" "
              "[--dry-run] [--json] [--seed N] [--form 形态] [--out 路径] [--log 路径]")
        return 2

    # 形态组合校验：--json 本身即机器消费形态，--dry-run 与灰区不起卦，
    # 三者都没有可渲染的交付物。显式报错而非静默忽略——用户要了 html
    # 却只拿到一行回执，是比报错更坏的结果。
    if args.as_json and args.form != "markdown":
        print("错误：--json 与 --form 不能同用（--json 输出即结构化结果，"
              "要 HTML/docx 请去掉 --json）", file=sys.stderr)
        return 2
    if args.dry_run and args.form != "markdown":
        print("错误：--dry-run 不起卦，没有可渲染的交付物；"
              "--form 仅在完整链路下生效", file=sys.stderr)
        return 2

    decision = rt.route(question)

    # P2-1 命中日志：决策出来后即记一条。灰区与负样本同样是「一次路由命中」，
    # 按同一口径记录（只记决策字段，与是否输出回执、是否起卦无关）。
    if args.log:
        route_log.append_decision(args.log, question, decision, "divine")

    # 灰区与负样本：止步不起卦。回执已含澄清问句，此处不再重复输出。
    if decision.domain == rt.CLARIFY_DOMAIN:
        if args.form != "markdown":
            print("提示：灰区不起卦，不产交付物（--form {} 无效）".format(
                args.form), file=sys.stderr)
        if args.as_json:
            print(json.dumps({
                "question": question,
                "route": decision.to_dict(),
                "receipt_line": render_receipt(decision),
                "clarify_question": decision.clarify_question,
                "cast": False,
                "layers": {},
                "arbitration": {"required": False, "steps": [], "table": []},
            }, ensure_ascii=False, indent=2))
            return 0
        print(render_receipt(decision))
        return 0

    if args.dry_run:
        if args.as_json:
            print(json.dumps({
                "question": question,
                "route": decision.to_dict(),
                "receipt_line": render_receipt(decision),
                "dry_run": True,
                "cast": False,
            }, ensure_ascii=False, indent=2))
            return 0
        print(render_receipt(decision))
        print("")
        print("dry-run：未起卦。用 --json 看完整决策，或去掉 --dry-run 出六段式报告。")
        return 0

    envelopes = {}
    results = {}
    # 调用顺序按MODULE_IDS 声明顺序（gua 在前），不按 decision.modules 的顺序——
    # 后者可能把 gua 排在后面，而 liuyao 需要复用 gua 的卦象。
    # 各模块结果互不依赖（契约第1 条），这里唯一的依赖是「同一卦」这件事事本身。
    for module_id in rt.MODULE_IDS:
        if module_id not in decision.modules:
            continue
        envelope = run_engine(module_id, question, args.seed, cast=results)
        envelopes[module_id] = envelope
        if envelope.get("ok"):
            # 只把成功层的 result 传下去：失败层的空信封不该让下游以为
            # 「上一层跑过了但没给卦象」。
            results[module_id] = envelope.get("result") or {}

    if args.as_json:
        print(json.dumps(build_payload(decision, envelopes, question),
                         ensure_ascii=False, indent=2))
        return 0

    # 回执行：markdown 形态下走 stdout（与 P2 之前逐字节一致）；
    # 其余形态的交付物走 stdout，回执改走 stderr，保证 `--out` 省略时
    # stdout 是可直接落盘的纯净产物（重定向到 .html 不会被回执污染）。
    receipt_stream = sys.stdout if args.form == "markdown" else sys.stderr
    print(render_receipt(decision), file=receipt_stream)
    print("", file=receipt_stream)
    return render_form(decision, envelopes, question, args.form, args.out)


if __name__ == "__main__":
    sys.exit(main())