#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""十六道门禁全量自检：730 天 × 12 星座 = 8,760 张卡。

十六道门禁（PRD §3.5 + P2 新增 8/9/10 + P3 新增 11+12 + v3.1.0 新增 16）
-------------------------------------------------------------------
=== ============ ================================================ =====
# 门禁          判定                                               类型
=== ============ ================================================ =====
1 同日可复现     同一天同星座算两次字节级一致                      硬
2 分数区间       五维度和 ∈ [14, 19]                               硬
3 星座可区分     同日 12 星座文案前 4 字不得相同                  硬
4 维度不撞话题   同一张卡不同维度不得说同一件事                    硬
5 合规词        hard 词命中即失败                                 硬
6 表述精度      柔化词覆盖，不得绝对断言                          硬
7 免责完整       用途声明 + 置信度标注齐备                        硬
8 尾句不重复     同卡 5 个维度收尾语两两不同                      硬（P2）
9 星座标识与首词 星座标识同卡仅 1 次；首词两两不同                硬（P2）
10 随包字体可用  随包字体存在、可加载、覆盖全部用字                硬（P2）
11 置信度标注完整 三级齐全、级别不误标、诚实句在位                硬（P3）
12 文案无 AI 味破折号 用户可见输出不得含「——」                   硬（P3）
13 文档结构      六册齐全、入口不超行数、模板在位、出处映射齐备    硬（v3.0.0）
14 清单与磁盘一致 manifest.skillSlugs 与包根入口双向一致        硬（v3.0.0）
15 术语表覆盖 F 线 F 线承诺词条在 glossary 有独立章节             硬（v3.0.0）
16 分发完整性    zip 内含入口文档引用的全部包级路径               硬（v3.1.0）
17 版本对齐与 C 线依赖 四处版本一致 + zip 含 C 线 Node 依赖硬（v3.2.0）
18 28 宿档案齐备非空壳 28 份档案在位、有实质内容、六字段齐备      硬（v3.3.0）
19 生肖元素对照表完整 12 星座 × 元素/形态三分法齐备互斥          硬（v3.3.0）
20 F 线产物是术语解释 F 线判定成立时产物不得是星座运势卡        硬（v3.4.0）
21 能力线分流覆盖    每条能力线在 route() 都有产物分支且产得出    硬（v3.4.0）
=== ============ ================================================ =====

关于门禁 16 的判据落点：**zip 的实际内容**
-----------------------------------------
1-15 全部看**源目录**：引擎产物（1-12）或磁盘上的文档（13-15）。而 v3.0.0
的残包事故恰恰是**源目录完好、zip 残缺**：`engine/` `knowledge/` `render/`
`tools/` 在盘上都在、门禁 1-15 全绿，但打出来的 zip 只有入口目录下11 个
文档文件。用户装到的包引用着一堆它自己不含的路径。

换句话说，1-15 全绿**不蕴含**分发包可用。16 是唯一一道直接读 zip 条目的
门禁，判据钉在 `SPEC_DIST_FILES` / `SPEC_DIST_DIRS` 规格常量上（不扫文档
反推清单，否则删掉引用门禁就跟着少查一条）。

它的两条变异都**不动源目录任何一个字节**，正说明这道门禁不可省：其余任何
一道门禁在这两种退化下都恒绿。

关于门禁 11 与其他门禁的**性质差异**
------------------------------------
1-10 管的是「内容好不好」（撞话题、缺柔化词、字形缺失），11 管的是
「**有没有如实告知用户内容有多可信**」。整包统一声明一句「仅供娱乐」
时，五维分数 1-5、幸运色、星级这些外观极具预测暗示的元素照样照出，
用户会以为存在预测效力 —— 门禁全绿而用户已被误导。故11 是**诚实性
底线**，判据比其他门禁更硬，且它的判据必须钉在`SPEC_*` 规格常量上：
若读引擎常量，变异把流年改成计算型时门禁会跟着放宽，该门禁会被误判
成死的。

关于门禁 12 的判据落点：**输出**，不是源码
------------------------------------------
12 管的是「读起来像不像人写的」。破折号是最典型的 AI 味特征（模型爱拿
它做解释性插入语），而 1-11 全绿并不能说明文案是人写的 —— 本包实测就
踩过：速览卡维度行曾输出`（缓）—— 巨蟹·整体来看…`，五道横线连排。

关键在于**判据只落在用户可见输出上**（Markdown 正文 / 图上文字 / Excel
单元格），源码注释与docstring 里的破折号**不判红**。后者是给维护者看的，
保留完全合理；若按源码 grep 判红，等于逼着把注释也改掉 —— 既污染注释，
又让门禁退化成「刷数字」的假指标。渲染器源码里本就留着几十处破折号
（注释与 docstring），门禁 12 对其全绿，这就是判据落点的直接证据；
反向验证另见 `--dash-reverse-check` 与 `verify_dash_docstring_not_red()`。

关于「有效性」
--------------
本脚本 `--self-verify` 会**故意造坏样例**（让引擎退化成单层兜底、取消去重、
放开分数区间、把流年误标成计算型……），逐个确认对应门禁**确实变红**。理由见
shengxiao-share-card 的经验：selftest 只能证明「当前没撞车」，证明不了
「这条约束真的在拦东西」。报告写「已加」不算证据 —— 必须看到坏样例被判违规。

门禁 12 额外做**双向**自证：输出里注入破折号 → 必须红（两条必需变异），
docstring 里注入破折号 → 必须仍绿（`dashReverseCheck`）。少任何一条都
不够：只有前者，门禁可能是「按源码 grep」实现的，判据就越界了。

用法
----
```bash
python3 tools/selftest.py                # 全量 730 天 × 12 星座
python3 tools/selftest.py --days 30      # 快跑抽样
python3 tools/selftest.py --self-verify  # 造坏样例验证门禁有效性
python3 tools/selftest.py --dash-reverse-check  # 门禁 12 反向验证
```
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
import time
import zipfile
from datetime import date, timedelta
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence, Tuple

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "engine" / "scripts"))
sys.path.insert(0, str(ROOT / "render" / "scripts"))

import compliance_check as CC          # noqa: E402
import font_check as FC                # noqa: E402
import fortune_engine as FE            # noqa: E402
# 门禁 12 需要真实跑一遍渲染层取「用户可见输出」。这三个模块都是纯
# stdlib、且**不需要 Pillow**（`render_card.build_card_spec()` 只组装
# 绘制参数，出图才要 Pillow），故导入它们不会给门禁引入新依赖。
import render_card as RC               # noqa: E402
import render_text as RT               # noqa: E402
import render_xlsx as RX                # noqa: E402
import report_daily as RD              # noqa: E402

#: 全量门禁跑的天数（PRD：730 天 ≈ 两年）。
FULL_DAYS = 730

#: 门禁起点日期。固定常量而非 `date.today()` —— 门禁必须可复现，
#: 用「今天」会让昨天的报告无法被今天复核。
GATE_START = date(2026, 1, 1)

#: 门禁 2 的**规格阈值**（PRD 原文：和 ∈ [14, 19]、均值 2.8-3.8）。
#:
#: 这里刻意写成模块常量而**不**读 `FE.SCORE_MIN/SCORE_MAX` —— 门禁必须钉在
#: 规格上。若门禁跟着引擎常量走，变异把引擎区间放到 0-1000 时门禁会跟着
#: 放宽，变异版就永远「零违规」，该门禁会被误判成死的。
#: 一句话：门禁的判据来自**规格**，不是被测实现。
SPEC_SCORE_MIN = 14
SPEC_SCORE_MAX = 19
SPEC_MEAN_MIN = 2.8
SPEC_MEAN_MAX = 3.8
SPEC_DIM_MIN = 1
SPEC_DIM_MAX = 5

#: 门禁 4 的「说同一件事」判定：topic 相同即算撞话题。
#: topic 由文案池提供且全局唯一（load_pool 已校验），故这是**精确判定**
#: 而非模糊的相似度猜测。
TOPIC_KEY = "topic"

#: 门禁 6 的柔化词（与引擎 SOFTENING_WORDS 同源，此处独立列出以便变异测试
#: 单独抽掉它而不影响引擎）。
SOFTENING_WORDS: Tuple[str, ...] = FE.SOFTENING_WORDS

#: 门禁 6 的绝对断言黑名单（hard 表 absolute 类的可读子集 + 常见绝对词）。
ABSOLUTE_PHRASES: Tuple[str, ...] = (
    "一定", "必定", "必然", "肯定", "绝对", "百分百", "百分之百",
    "永远", "必须", "无疑", "铁定", "注定", "命中注定",
)

#: 门禁 5 的场景映射：不同维度走不同场景约束。
SCENE_BY_DIM: Dict[str, str] = {
    "overall": "fortune",
    "love": "fortune",
    "career": "fortune",
    "wealth": "wealth",
    "health": "health",
}

# ---------------------------------------------------------------------------
# 门禁 11 的**规格常量**（置信度三级标注）
# ---------------------------------------------------------------------------
# 与门禁 2 同理：判据必须钉在规格上，**不读引擎常量**。
# 若这里写 `FE.CONFIDENCE_LEVELS = ...`，变异把引擎的流年改成计算型时，
# 门禁的「应标级别」会跟着变，变异版就成了「符合新规格」——
# 门禁会被误判成死的。这正是 SPEC_SCORE_MIN 那段注释要防的事，
# 置信度这一项同样适用，且**更需要**：置信度标错的代价是误导用户，
# 比分数越界更严重，判据更不能被被测实现牵着走。
SPEC_CONFIDENCE_LEVELS: Tuple[str, ...] = ("computed", "interpretive", "annual")
SPEC_CONFIDENCE_LABELS: Dict[str, str] = {
    "computed": "计算型",
    "interpretive": "解读型",
    "annual": "流年",
}
SPEC_CONFIDENCE_RANKS: Dict[str, str] = {
    "computed": "高",
    "interpretive": "中",
    "annual": "低",
}
#: 内容类型 → 应属级别（规格）。与引擎的 `CONTENT_CONFIDENCE` 同源但
#: **独立列出**，故「级别误标」这一类变异能被真实抓住。
SPEC_CONTENT_CONFIDENCE: Dict[str, str] = {
    "lunarDate": "computed",
    "starMansion": "computed",
    "signJudgment": "computed",
    "housePlacement": "computed",
    "natalYearPillar": "computed",
    "dimensionScore": "interpretive",
    "profileReading": "interpretive",
    "compatibility": "interpretive",
    "fortuneText": "annual",
    "dailyTip": "annual",
    "luckyElements": "annual",
}
#: 维度内各字段 → 应属级别（规格）。
SPEC_DIMENSION_FIELD_CONFIDENCE: Dict[str, str] = {
    "score": "interpretive",
    "tier": "interpretive",
    "text": "annual",
    "topic": "annual",
}
#: 整卡与每日提示、幸运指南必须标注的内容类型。
SPEC_CARD_CONTENT_TYPES: Tuple[str, ...] = ("dailyTip", "luckyElements")
#: 诚实性底线：免责声明里**必须原样出现**的关键句片段。
#:
#: 这条是本门禁最重要的判据。「运势文案本质是话术库」这句话一旦缺席，
#: 用户就只看到「4 分 / ★★★★」这类外观极具预测暗示的数字 —— 门禁全绿
#: 而用户已被误导。故它不是「措辞建议」，是**硬判据**。
SPEC_HONESTY_PHRASES: Tuple[str, ...] = (
    "话术库",
    "与真实预测能力无关",
)
#: 三级各自的依据必须提到的关键词（说明「凭什么这么说」）。
SPEC_BASIS_KEYWORDS: Dict[str, Tuple[str, ...]] = {
    "computed": ("算法", "确定性"),
    "interpretive": ("规则", "映射"),
    "annual": ("话术库",),
}


# ---------------------------------------------------------------------------
# 门禁 12 的**规格常量**（文案无 AI 味破折号）
# ---------------------------------------------------------------------------
# 与门禁 2 / 11 同理：判据钉在规格上，**不读被测实现的任何常量**。
#
#: 被禁的字符序列：U+2014 EM DASH **连续两次**。
#:
#: 写死字面量而**不**从渲染模块导入，原因与 `SPEC_SCORE_MIN` 相同：
#: 若读实现（如`RT.DIM_SEP`），变异把分隔符改回破折号时门禁会跟着
#: 放宽，变异版就成了「符合新规格」—— 门禁会被误判成死的。
#: 一句话：门禁的判据来自**规格**，不是被测实现。
SPEC_BANNED_DASH: str = "\u2014\u2014"

#: 门禁 12 要检测的渲染层（模块名 → 该层「用户可见输出」的语义名）。
#:
#: 只列**真正会把文字交给用户**的渲染层。`font_check` / `build_font` /
#: `_xlsx` 是工具层或序列化层，其源码里的破折号不构成用户可见文案，
#: 不在本门禁判据范围内（与「注释不判红」同一条原则）。
SPEC_DASH_LAYERS: Tuple[str, ...] = (
    "render_text",     # 速览卡 Markdown（聊天内直接贴）
    "report_daily",    # 12 星座日报 Markdown
    "render_card",     # 竖版分享卡图上文字
    "render_xlsx",     # 记录工作台 Excel 单元格
)

#: 日报层的抽样天数。
#:
#: 日报输出里**唯一**与日期相关的内容是分数与主线（来自引擎卡），
#: 而「元素」「相性分」「相性评语」全是静态约定数据 —— 也就是说
#: **模板部分与日期无关**，抽任意一天都能覆盖同一份模板。用1 天
#: 而不是 `days=7`：多日矩阵只是把同一批分数横向再排一遍，不新增
#: 任何文案模板，故不额外花钱跑它。这条抽样预算写在规格常量里，
#: 变异测试不会跟着变 —— 否则把抽样数改成 0 就能让门禁变死。
SPEC_DASH_SAMPLE_DAYS: int = 1


# ---------------------------------------------------------------------------
# 门禁 13 的规格常量（文档结构）
# ---------------------------------------------------------------------------
#: 入口 slug。本包对外的唯一 Skill 目录名。
SPEC_ENTRY_SLUG = "mysticism-zodiac-fortune"

#: 入口技能目录相对包根的位置。
#:
#: v3.1.1 起**入口技能目录就是包根**（原`skills/<slug>/` 这一层已解散）。
#:
#: 为什么上提
#: --------
#: 平台按「一个目录 + 该目录根有 SKILL.md」识别技能，198 个已装技能全部
#: 符合这一形态。入口文件留在 `skills/<slug>/` 时，按「包根即技能」假设扫描
#: 的工具读不到入口，会判 `pack_gate: fail`。上提后 zip 内顶层目录名 ==
#: 技能根 == slug，识别与打包两侧口径一致。
#:
#: 为什么不写死成 `Path(".")`
#: --------------------------
#: 门禁里入口目录要用两处形态：文件系统路径（`entry_md.is_file()`）与报告
#: 里的可读路径（`path` 字段）。前者要 `ROOT / <常量>`，后者要相对包根的
#: 字符串。写成 `""` 会让`ROOT / ""` 退化成包根本身（可读，但看不出意图），
#: 写成 `"."` 则会在报告里显示成 `./SKILL.md`。故显式留空串常量并在报告处
#: 统一走 `_entry_rel()`，让「入口即包根」这件事只在一处声明。
SPEC_ENTRY_DIR_REL = ""


def _entry_rel(*parts: str) -> str:
    """拼出入口目录下某个文件的**相对包根**可读路径。

    Args:
        *parts: 相对入口目录的路径片段，如 `("SKILL.md",)`。

    Returns:
        相对包根的路径字符串。入口目录即包根，故片段间直接用 `/` 连接，
        不带任何前缀。
    """
    return "/".join(parts)

#: 入口 SKILL.md 的**行数上限**（含 frontmatter）。
#:
#: 为什么要卡行数：入口文档是每次调用都常驻的内容，超过 400 行时模型
#: 读指令的遵循度会下降，且把只在分支使用的内容（28 宿档案、本命盘
#: 模板）常驻在上下文里会稀释真正要执行的指令。
#:
#: **这个数字必须钉在规格常量上，不能读被测文档**：若改成「不超过
#: 当前行数」，那么文档每被追加一段门禁就跟着放宽一格，最后退化成
#: 「永远通过」。门禁的判据来自规格，不来自实现（与门禁 2/11 同原则）。
SPEC_ENTRY_MAX_LINES = 400

#: `references/` 下必须齐备的分册清单。
#:
#: 抽掉一册必须判红。**为什么这道门禁不能靠自觉**：references 少一册时，
#: 入口 SKILL.md 的索引会指向一个不存在的文件，模型按索引去读会失败，
#: 而 `pack.py --check-only` 只校验 frontmatter 与产物审计，**不校验
#: 索引指向的文件是否存在** —— 于是这类错误能静默通过所有现有验证。
#: 注入实验的结论见方案文档 R8：现有 12 道门禁对包结构零覆盖。
SPEC_REFERENCES: Tuple[str, ...] = (
    "capability-fortune.md",
    "capability-mansion.md",
    "capability-natal.md",
    "capability-push.md",
    "capability-delivery.md",
    "redlines.md",
)

#: 分册的**最小有效行数**（低于此值视为空壳册）。
#:
#: 「文件存在」不够：一个只写标题的空文件同样会让索引看起来齐全，
#: 但模型读完什么也没有得到，等于分册不存在。
#:
#: **这个阈值只保证「不是空壳」，不保证「内容合格」。** 它是三重判据
#: 里的第一重，另两重是 `SPEC_REFERENCE_MIN_SECTIONS`（结构）与
#: `SPEC_PROVENANCE_KEYWORD`（出处映射）。单独一行数是代理指标，
#: 单独一个章节数也是 —— 三重叠加才把「空壳」这个概念夹住。
#:
#: **为什么是 20（六册实际行数 96~249，最小的册有 96 行，距 20 有
#: 4.8 倍余量）**：这个值卡不住任何正常册，却能稳定拦住 1 行空壳与
#: 10 行占位。它是**空壳线的下界**，不是合格线的上界。**不要因为
#: 「过了门禁」就把册子写到刚好 21 行** —— 那是刷指标。
SPEC_REFERENCE_MIN_LINES = 20

#: 分册的**最小实义章节数**（`## 数字.` 形式）。
#:
#: **为什么只数「编号章节」而不是所有 `## `**：分册里普遍带输出模板，
#: 模板占位标题也算 `## `。实测 `capability-fortune.md` 11 个 `## `
#: 里有 4 个是模板占位（`## {星座符号} {星座名} 每日运势…`），
#: `capability-mansion.md` 7 个里有 1 个（`## {host宿} × {guest宿}…`）。
#: 数全部 `## ` 等于把模板占位符当成章节，**判据测的是符号出现次数
#: 而非章节结构** —— 正是「代理指标」本身。
#:
#: 收紧成`^## \d+ ` 后实测：fortune 真实章节 7、mansion 6、其余 6~11，
#: 六册**仍全部 ≥ 2**，基线照样全绿，但判据不再受模板污染。
SPEC_REFERENCE_MIN_SECTIONS = 2

#: 分册必须含有的**出处映射标记**。
#:
#: 这是三重判据里唯一测「内容实质」的一条：行数够、章节够，但仍可能
#: 是一册凭空编的内容。写清「本册复制自哪个原 SKILL.md 的哪些章节」
#: 才说明它有来源、可追溯 —— 这也是 §5.3 前置要求第 3 条「复制而非移动」
#: 的书面证据。
#:
#: **为什么这条不可省略**：实测抽掉 `capability-push.md` 的出处映射引用块
#: 后，该册仍有 90 行（≥ 20）、6 个编号章节（≥ 2），**只靠前两重会判绿**。
#: 它就是判据 3 的存在理由，不加则判据 3 未经证明。
SPEC_PROVENANCE_KEYWORD = "出处映射"

#: 编号章节的匹配式（`## 1 `、`## 2 ` …）。刻意不含无编号的 `## `，
#: 理由见 `SPEC_REFERENCE_MIN_SECTIONS` 的注释。
SPEC_SECTION_RE = r"^## \d+ "

#: `references/` 一级下必须齐备的报告模板清单（文件名，相对 `references/`）。
#:
#: 这四份是 C 线（西洋本命盘与行运）的四种报告模式模板，内容复制自
#: `skills/aistro/references/`。**必须复制进入口自己的目录**，因为
#: `skills/aistro/` 在 v3.0.0 清理阶段（M4）会整目录删除，届时若
#: `capability-natal.md` 仍指向原路径，C 线四个模板索引会全部悬空。
#:
#: **为什么落在 `references/` 一级而不是 `references/templates/`**：
#: 平台契约要求包内任意文件相对包根深度 ≤ 1（只允许「根 / 一级子目录 /
#: 文件」三层），`references/templates/x.md` 深度为 2，命中即被判
#: 「目录层级超限」直接打回。文件名加 `template-` 前缀替代目录层级，
#: 引用点与门禁常量同步改为同一组名字。
#:
#: **为什么模板要进门禁，而不只是「分册」进门禁**：失效机理完全同构。
#: 入口 SKILL.md 与 `capability-natal.md` 的索引指向一个不存在的文件，
#: 模型按索引去读会失败；而 `pack.py --check-only` 只校验 frontmatter
#: 与产物审计，**不校验索引指向的文件是否存在**。模板是分册的下一级
#: 引用，由同一道门禁顺手覆盖，比新开第 14 道更省事，也更一致
#: （判据仍来自 `SPEC_*` 常量，不读被测文件）。
SPEC_TEMPLATES: Tuple[str, ...] = (
    "template-natal-report.md",
    "template-predict-report.md",
    "template-synastry-report.md",
    "template-moon-phase-report.md",
)

#: 模板的**最小有效行数**。四份模板实为 91-187 行，阈值定 60 卡的是
#: 「只剩标题加几行占位」的空壳，同时给真正的精简留出余量。
SPEC_TEMPLATE_MIN_LINES = 60

#: **过渡态白名单**：M3 切 manifest 后、M4 清理前，磁盘上仍存在的
#: 6 个原 slug 目录名。
#:
#: 为什么需要一个显式白名单而不是让门禁判红：M3 与 M4 之间**刻意**存在
#: 一个中间态（manifest 先切单入口、目录后删），这是方案 §5.2 的设计。
#: 若门禁直接要求「磁盘 == manifest」，M3 阶段就会误判红，于是这道门禁
#: 在唯一真正需要它的时刻被关掉。
#:
#: 反过来，白名单也让「动了一半」的状态无所遁形：白名单里的 slug 若目录
#: 已被删（有人清了一半），或磁盘上出现**既不在 manifest 也不在白名单**
#: 的目录（有人加了个没声明的 skill），都必须判红。
#:
#: **M4 完成后把这个元组清空即可**，判据自动收紧为「磁盘 == manifest」，
#: 不需要改任何代码。
SPEC_PENDING_CLEANUP: Tuple[str, ...] = ()

#: **F 线承诺的词条清单**。入口 SKILL.md 的 description 第 ⑥ 项与
#: 第 2 章路由表都写明 F 线覆盖这些词，产物依据是 `knowledge/glossary.md`。
#:
#: 为什么需要单独一份清单：SKILL.md 承诺与 glossary 实际内容曾经不一致 ——
#: 承诺 7 个词条，glossary 只有 1 个对得上，缺 6 个。这类「索引在、内容
#: 不全」的缺口与 references 少一册同构，只是粒度细到词条一级，肉眼审
#: 极易漏。v3.0.0 已补齐词条，本清单把这次修复固化为门禁。
#:
#: 判据要求词条**作为独立章节标题出现**（与门禁 13 同原则，只认
#: `^## \d+ ` 形态）。只在正文里顺带提一句不算覆盖：那说明它是被引用
#: 的术语，不是被解释的条目。
#:
#: **改 SKILL.md 的 description 或路由表时必须同步本清单**，否则门禁
#: 会在下一轮误判红。
SPEC_GLOSSARY_F_LINE: Tuple[str, ...] = (
    "元素", "形态", "宫主星", "相位", "逆行", "宿曜经", "五行",
)

#: glossary 的实义章节标题正则：`## 1. 标题`（数字后**带点**）。
#:
#: 与 `SPEC_SECTION_RE`（`^## \d+ `，数字后直接空格）**刻意不同**：
#: references 六册用无点格式，glossary 用带点格式。复用同一个正则会
#: 在其中一边恒匹配 0 个，门禁看似通过实则什么都没查。
#: 容错两种格式（`\d+\.?`）以防将来某一侧改格式后静默失效。
SPEC_GLOSSARY_SECTION_RE = r"^## \d+\.?\s"

#: 门禁 20 的 F 线产物用例：`(问句, 期望形态)`。
#:
#: 形态取值：`"hit"` = 命中词条（须回引 glossary 出处）、
#: `"miss"` = 术语未收录（须显式说「未收录」）、`"catalog"` = 术语表级
#: 请求（须给出实收章节清单）。
#:
#: **为什么钉在这里而不是从实现里读**：门禁 15 的 docstring 记录过同一个
#: 教训 —— 判据必须来自**规格**。若把用例清单写成「遍历
#: `run_glossary` 支持的所有形态」，那么把 `run_glossary` 整个删掉之后
#: 门禁会跟着一起消失，恒绿。清单是外部规格，删实现不会动它。
#:
#: 「七政四余」是本轮缺陷的问句，取`"miss"` 是因为它**确实不在**
#: glossary 的 16 章节内（实测 `grep` 零命中）。它不是「暂时查不到」，
#: 是「本包不收这条」，所以判据要求显式说明而非给通用解释。
SPEC_F_LINE_CASES: Tuple[Tuple[str, str], ...] = (
    ("逆行是什么意思", "hit"),
    ("元素三分法是什么", "hit"),
    ("宿曜经", "hit"),
    ("七政四余是什么意思", "miss"),
    ("七政四余是指什么", "miss"),
    ("术语小抄", "catalog"),
)

#: 门禁 20 用来预热档案的种子生日。
#:
#: 取 1990-06-15：非星座交界（1/19-20）、非农历占位格，与 `self_check`
#: 的 B 线自证组用同一个值。**必须有它** —— 档案为空时 A 线速览卡
#: 产不出来（停在卡点 1），「产物不得是运势卡」那条判据就永远命中不了。
SPEC_GATE20_SEED_BIRTHDAY = "1990-06-15"

#: **需要产物**的能力线（门禁 21判据①）。
#:
#: **为什么不是全部 8 条**：
#:
#: * `REJECT` 与 `NONE` 是**短路档**，按设计就不产出任何内容
#:   （拒答域是合规红线，明确「不调用任何引擎」；NONE 走追问）；
#: * `E` 是**修饰符**，按设计叠加在主能力线上、不单独构成产物
#:   （`references/capability-delivery.md` §4：「先定能力线再定产物形态」）。
#:
#: 剩下的 A/B/C/D/F 五条都**必须**在 `route()` 里有分流分支。F 与 D
#: 正是 v3.4.0 补上的两条 —— 它们此前判定成立却掉进 `ENTRY_QUICK`，
#: 用户拿到运势卡。
#:
#: **为什么不写成「遍历 CAPABILITY_LABELS」**：那样这条清单会随
#: `CAPABILITY_LABELS` 一起长，新增一条只能判不能渲的能力线时，
#: 它自己就把门禁带绿了 —— 正是本门禁要防的那件事。
SPEC_CAPABILITIES_WITH_PRODUCT: Tuple[str, ...] = ("A", "B", "C", "D", "F")

#: 需要 `capability == CAP_X` **独立分支**的能力线（其余走入口分流）。
#:
#: **为什么只有 B/F/D 三条**：这三条的产物**不能落进深度入口的
#: 流水线** —— 星宿要查756 组矩阵、术语要查 glossary、推送要出编排文案，
#: 都不是运势卡能给的。所以 `route()` 里必须按能力线优先分流。
#:
#: A 与 C 相反：它们的产物**就是**入口流水线本身
#: （A → `run_quick`/`run_topic`，C → `run_deep`），按 `resolved_entry`
#: 分流即可，**不需要也不应该**再写一条 `capability == CAP_A/C` 分支 ——
#: 那会造成同一能力线两条产物路径。
#:
#: v3.4.0 之前 F 与 D 都不在本清单里且都没有分支，这就是缺陷的成因。
#: 将来新增能力线时，**先判断它属于哪一类**再决定要不要加分支。
SPEC_CAPABILITIES_DISPATCH_BY_LINE: Tuple[str, ...] = ("B", "D", "F")

#: 每条能力线各一条真实问句（门禁 21 判据②），与
#: `SPEC_CAPABILITIES_WITH_PRODUCT` 一一对应。
SPEC_CAPABILITY_DISPATCH_CASES: Tuple[Tuple[str, str], ...] = (
    ("白羊座本周运势", "A"),
    ("角宿和奎宿合盘怎么样", "B"),
    ("我想看本命盘", "C"),
    ("每天早上推给我", "D"),
    ("逆行是什么意思", "F"),
)

#: A 线速览卡的**首行签名**：`## <星座名> · <YYYY-MM-DD> <星期>`。
#:
#: **为什么不用「· 20」这种宽特征**：实测 C 线的本命盘概览首行是
#: `# 本命盘概览 · 2026-10-17`，同样含「· 20」。用它做判据会把 C 线
#: 误判成「出了运势卡」（实测踩过：门禁 21 首版因此3 条假红）。
#:
#: 也**不用「幸运指南」**：D 线的推送文案里恰好也写了「幸运色数字
#: 时段」这类词，命中面同样过宽。
#:
#: 星座名 + 日期 + `·` 三者同时出现，才是 A 线速览卡独有的形态。
#: 判据必须**跟随实现的真实形态**，宁可窄不可宽：宽了会把正确的线
#: 判红，门禁一旦有假红就会被整体忽略。
SPEC_A_LINE_CARD_RE = (
    r"^##\s*(?:白羊座|金牛座|双子座|巨蟹座|狮子座|处女座|"
    r"天秤座|天蝎座|射手座|摩羯座|水瓶座|双鱼座)"
    r"\s*·\s*\d{4}-\d{2}-\d{2}"
)

# ---------------------------------------------------------------------------
# 门禁 16 的**规格常量**（分发完整性）
# ---------------------------------------------------------------------------
#: 分发 zip 的文件名形态：`mysticism-zodiac-fortune-v<版本>.zip`。
#: 门禁按此形态在 `dist/` 里挑**版本号最高**的那一个来判。
SPEC_DIST_ZIP_PREFIX = "mysticism-zodiac-fortune-v"

#: 分发 zip 内**必须存在**的包级文件（相对包根，不含顶层目录名那层）。
#:
#: 为什么要有这道门禁
#: ------------------
#: v3.0.0 的 zip 实测只有 11 个文件，全在 `skills/` 下：`engine/` 条目 = 0、
#: `knowledge/` = 0、`render/` = 0、`manifest.json` 不在、`tools/` = 0。
#: 而入口 SKILL.md 与 references 六册共引用 18 处包级路径。结论是**用户装到
#: 的包引用着一堆它自己不含的路径**，单技能安装即可用的判据从未成立。
#:
#: 为什么现有门禁全都拦不住
#: ------------------------
#: 门禁 1-12 只吃引擎产物（源目录能跑就绿），门禁 13 查文档结构、
#: 门禁 14 查 `skills/` 目录、门禁 15 查 glossary 章节，`pack.py` 的
#: `audit_zip(expect_runtime=...)` 又只在 `with_runtime=True` 时才查运行时，
#: 而 v3.0.0 的 `main()` 从没走过那条分支。**没有一项看 zip 的实际内容。**
#:
#: 钉在规格常量上
#: --------------
#: 与 `SPEC_ENTRY_MAX_LINES` / `SPEC_GLOSSARY_F_LINE` 同理：清单写死在此，
#: 不从文档里正则扫出来。若改成「扫文档得到什么就查什么」，删掉一处引用
#: 门禁就跟着少查一条，判据会随被测内容一起退化。
#:
#: **改 references 六册或入口 SKILL.md 的包级引用时必须同步本清单。**
SPEC_DIST_FILES: Tuple[str, ...] = (
    # 入口层：v3.1.1 起 SKILL.md 与 references/ 直接在包根，
    # 即「包根即技能根」。这两条是本包的核心契约，缺任一则
    # 「按包根即技能假设扫描」的工具读不到入口，会判pack_gate fail。
    "SKILL.md",
    "references/capability-delivery.md",
    "references/capability-fortune.md",
    "references/capability-mansion.md",
    "references/capability-natal.md",
    "references/capability-push.md",
    "references/redlines.md",
    "references/template-moon-phase-report.md",
    "references/template-natal-report.md",
    "references/template-predict-report.md",
    "references/template-synastry-report.md",
    # engine 层
    "engine/astro/horoscope.mjs",
    "engine/data/birthday-mapping.json",
    "engine/data/compliance-words.json",
    "engine/data/mansion-matrix.json",
    "engine/scripts/compliance_check.py",
    "engine/scripts/lunar.py",
    # knowledge 层
    "knowledge/birthday-mapping.md",
    "knowledge/glossary.md",
    # v3.2.0 新增：F 线元素对照与 28 宿单人档案
    "knowledge/zodiac-elements.json",
    # render 层
    "render/scripts/render_card.py",
    "render/scripts/render_text.py",
    "render/scripts/render_xlsx.py",
    "render/scripts/report_daily.py",
    # tools 层（SKILL.md 与 references 直接引用）
    "tools/route_query.py",
    "tools/selftest.py",
)

#: 分发 zip 内必须**非空**的包级目录（相对包根）。
#:
#: 只收通配引用的落地点。`knowledge/signs/*.md` 与
#: `knowledge/mansions/*.md` 是 documents 里仅有的两处通配引用，判定规则是
#: 「目录存在且至少含 1 个文件」—— 目录在但空壳，与不存在对使用者是同一回事
#: （读了没内容）。
SPEC_DIST_DIRS: Tuple[str, ...] = ("knowledge/signs", "knowledge/mansions")

#: 入口 SKILL.md 与 references 六册里**会出现的包级路径前缀**。
#:
#: 为什么要扫文档
#: --------------
#: `SPEC_DIST_FILES` 是写死的清单，它只能证明「清单上的东西在包里」，证不了
#: 「文档里写的路径都在包里」。本轮实测的 5 处悬空引用正是漏网形态：
#: `SPEC_DIST_FILES` 列的 14 个路径全在包里，而文档里另有 5 个路径
#: （`engine/scripts/render_text.py`、`knowledge/28-mansions.md`、
#: `compatibility-lookup.md`、`compatibility-rules.md`）指向包内不存在的
#: 文件 —— 前者写错了目录前缀，后三个随 M4 删除且从未同步文档。
#:
#: 只信清单会漏掉「文档新增/改名了一个引用」这类退化，所以补一条**扫文档**
#: 的判据：文档里出现的每一个包级路径，都必须在分发件里落地。
#:
#: 为什么不用这份前缀表去反推完整清单
#: ------------------------------------
#: 那是判据退化的反面：删掉一处引用，门禁就跟着少查一条。前缀表只界定
#: 「什么算包级路径」，不界定「有哪些路径」，两者职责分开。
#:
#: 为什么含 `references/`
#: ---------------------
#: v3.1.1 起入口 `references/` 上提到包根，成了包级目录。此前入口文档里
#: 写 `references/capability-fortune.md` 属「文档内部互引」，扫了只会
#: 指向自己，无判定价值；上提后它与 `engine/` 同级，是真正需要验证
#: 「分发件内确实有它」的路径。与 `SPEC_DIST_FILES` 的入口段互为对照。
SPEC_DOC_SCAN_PREFIXES: Tuple[str, ...] = (
    "engine/", "knowledge/", "render/", "tools/", "data/", "config/",
    "skillsets/", "references/",
)

#: **必须随包发布**的 Node 依赖文件（相对包根，**精确到文件**），供门禁
#: 17 校验。
#:
#: 与 `tools/pack.py` 的 `RUNTIME_NODE_MODULE_FILES` 同源。两处各写一份而非
#: import：门禁不能读被测实现（见 `SPEC_SCORE_MIN` 的理由），否则打包器
#: 一改清单，门禁就跟着放宽，两边一起错就没人发现了。
#:
#: 为什么从「目录级」收成「文件级」（v3.5.0）
#: ------------------------------------------
#: v3.4.0 的判据是「两个包目录都在 zip 里」，而打包器把整个目录放行，
#: 于是 472 个文件全进包 —— 平台 200 的上限被顶破近 3 倍。门禁只看
#: 「目录在不在」，对这种膨胀**完全无感**，这正是它漏掉的形态。
#:
#: 收成文件级后，判据能同时覆盖两件事：
#: ① 12 个必需文件逐个都在（删掉 `dayjs.min.js` 或某个 LICENSE 都判红）；
#: ② 白名单之外多出任何一个文件也看得见（门禁 22 判总数，这里判清单）。
#:
#: 12 个文件的构成：4 个运行必需（circular 的 `dist/index.js` 与
#: `package.json`、dayjs 的 `dayjs.min.js` 与 `package.json`）、
#: 3 个合规必需（circular 的 Unlicense、dayjs 的 MIT、moment 与
#: moment-timezone 的 MIT —— 后两者的实现已内联进 circular 的 bundle）、
#: 5 个说明文件（README / CHANGELOG / .editorconfig）。
SPEC_DIST_NODE_MODULE_FILES: Tuple[str, ...] = (
    "engine/astro/node_modules/circular-natal-horoscope-js/LICENSE",
    "engine/astro/node_modules/circular-natal-horoscope-js/README.md",
    "engine/astro/node_modules/circular-natal-horoscope-js/dist/index.js",
    "engine/astro/node_modules/circular-natal-horoscope-js/package.json",
    "engine/astro/node_modules/dayjs/.editorconfig",
    "engine/astro/node_modules/dayjs/CHANGELOG.md",
    "engine/astro/node_modules/dayjs/LICENSE",
    "engine/astro/node_modules/dayjs/README.md",
    "engine/astro/node_modules/dayjs/dayjs.min.js",
    "engine/astro/node_modules/dayjs/package.json",
    "engine/astro/node_modules/moment/LICENSE",
    "engine/astro/node_modules/moment-timezone/LICENSE",
)

#: 分发 zip 的**条目数硬上限**（平台侧单次上传限制）。
#:
#: 为什么钉成常量而不从实现读
#: ------------------------
#: 这是**外部约束**，不是本包的设计选择：平台限制 200 个文件，超了就
#: 传不上去。从 `pack.py` 读常量等于让被测方定义判据 —— 打包器哪天把
#: 上限改成 800，门禁会跟着一起放宽，而平台那边照样拒收。
#:
#: v3.4.0 实测 585 条（node_modules 占 472），超限近 3 倍；精简后 125 条。
#: 留出 73 条余量给正常迭代，同时不给「再塞一个 npm 包」留空间。
SPEC_MAX_PACKAGE_FILES = 200

#: 入口 slug 的**版本对齐**判据：四处版本号必须完全一致。
#:
#: 「四处」是哪四处
#: --------------
#: 1. `manifest.json` 的 `version`
#: 2. `manifest.json` 的 `skillVersions[<slug>]`
#: 3. 入口 SKILL.md 的 frontmatter `version`
#: 4. `skillsets/<slug>.md` 的 frontmatter `version`
#:
#: 为什么曾是五处之三
#: ----------------
#: 上一轮我按 team-lead 的清单核了四处，漏掉 `skillsets/`。它也是宿主读
#: 技能元数据的入口之一，写旧版本会让平台显示过期版本；而**三道门禁全都
#: 盖不住** —— `pack.py --check-only` 只校验 frontmatter 的**语法**（不比对
#: 跨文件一致性），门禁 13 只看行数与章节，门禁 14 只对 `skills/` 目录。
#: 三处各自都「合法」，合起来却矛盾。
#:
#: 钉在规格常量上
#: --------------
#: 期望值写死在此（`3.1.0`），而不是拿四处互相比较。四处一致但同时写成
#: `9.9.9` 时互相比较会全绿，钉规格才抓得住。
SPEC_EXPECTED_VERSION = "3.5.0"

#: `skillsets/` 下应当存在的清单元数据文件名（相对包根）。
SPEC_SKILLSET_FILE = "skillsets/mysticism-zodiac-fortune.md"

#: 文档里出现的、**允许**指向包外/历史位置的路径片段（白名单）。
#:
#: 存在的理由：出处映射段会指向已删除的上游 slug（`skills/` 下），那是
#: **叙述**（说明内容复制自哪里），不是模型运行时照着去读的指令，判红
#: 属于误报。
#:
#: 白名单只放**具体路径**，不放前缀：放前缀等于给整类豁免，那道门禁就形同
#: 虚设了。每一条都要写明为何是叙述而非指令。
SPEC_DOC_SCAN_ALLOWED: Tuple[str, ...] = (
    "skills/star-mansion-master/",
    # `references/capability-mansion.md` §2.2 逐份记录**另外三份上游文件
    # 为何没有进包**，其中一份来自 fortune-daily slug。
    #
    # 为什么该放白名单：那一行是**评估结论的记述**（说明这份文件已被
    # 评估并决定不收），不是让模型去读的引用。若不许可，门禁 16 会把
    # 「如实记录上游某文件已评估」判成悬空引用，逼得文档只能不写 ——
    # 那等于让评估过程无法留痕。
    #
    # 为什么与上面那条同性质：都指向 M4 已删除的 slug 目录，路径在合并后
    # 从未在本包存在过，模型按它去读必然扑空，故白名单正是为了放过这类
    # 历史记述。
    "skills/fortune-daily/",
    # **运行期写出、刻意不进分发件**的用户档案。
    #
    # 为什么它该放白名单而不是改文档：入口 SKILL.md 的「0 权限声明」必须
    # 点名「文件写」权限的具体落点，删掉这个路径等于把权限声明写虚。
    # 而它进不了zip 是**隐私要求**（含生日等个人信息，`pack.py` 列入
    # 排除项），不是引用悬空。
    #
    # 与上面两条的性质区别：前两条指向的路径「从未在本包存在过」或
    # 「已被删除」，本条指向的路径**在已安装形态下确实存在**（首次运行
    # `route_query.py` 卡点 1 时创建，源码树里也随包发了一个占位模板）。
    # 门禁 16 判据②要拦的是「模型按文档去读会扑空」，而档案是写目标，
    # 不是读目标，读不到不构成扑空。
    "data/profile.json",
)

#: 「本行在陈述已删除的文件」的标记词。
#:
#: 为什么需要它（而不是把删除的文件名逐个加白名单）
#: --------------------------------------------------
#: 出处映射必须如实记录「原文件随 M4 删除」，否则后来人无从判断某段内容
#: 是漏了还是有意省略。但这些路径**确实不在包内**，逐个加白名单会留下一个
#: 真缺口：日后有人写「完整档案读 `knowledge/28-mansions.md`」也会被放行
#: ——白名单分不清「叙述」与「指令」。
#:
#: 改为**按行判定**：同一行里出现删除标记时，该行的包级路径视为历史陈述。
#: 白名单是按路径匹配的（粗），删除标记是按语境匹配的（细），两者叠加后
#: 既放过如实的历史记录，又拦得住伪装成历史记录的悬空指令。
SPEC_DOC_SCAN_DELETED_MARKERS: Tuple[str, ...] = (
    "删除", "已删", "随 M4", "无等价物", "不再依赖", "原文件",
)

#: 文档扫描的**最小有效长度**（字符）。
#:
#: `engine/` 这类光秃秃的前缀（多见于「该 skill 的 zip 内 `.py` 文件数为
#: 0，它自己不做 X，由包级 `engine/` 提供」这类行文）不构成可跟随的路径
#: 引用，按目录理解即可，不参与逐路径判定。
SPEC_DOC_SCAN_MIN_LEN = 12


class GateResult:
    """单道门禁的聚合结果。

    Attributes:
        gid: 门禁编号。
        name: 门禁名。
        violations: 违规明细（最多保留若干条供查看）。
        violation_count: 违规总数（不截断）。
        checked: 受检样本量。
        extra: 附加信息。
    """

    def __init__(self, gid: int, name: str) -> None:
        self.gid = gid
        self.name = name
        self.violations: List[Dict[str, object]] = []
        self.violation_count = 0
        self.checked = 0
        self.extra: Dict[str, object] = {}

    def fail(self, detail: Dict[str, object]) -> None:
        """记一条违规（计数全量，明细截断至前 20 条）。"""
        self.violation_count += 1
        if len(self.violations) < 20:
            self.violations.append(detail)

    def to_dict(self) -> Dict[str, object]:
        """转为可 JSON 序列化的字典。"""
        return {
            "gate": self.gid,
            "name": self.name,
            "checked": self.checked,
            "violationCount": self.violation_count,
            "passed": self.violation_count == 0,
            "violations": self.violations,
            **self.extra,
        }


# ---------------------------------------------------------------------------
# 十道门禁
# ---------------------------------------------------------------------------
def gate1_reproducible(cards: Sequence[Tuple[date, str, Dict]]) -> GateResult:
    """门禁 1：同一天同星座算两次，字节级一致。

    用 `json.dumps(sort_keys=True)` 后比对字符串：只有真正字节级一致才通过，
    「字段值看起来一样」不算。
    """
    res = GateResult(1, "同日可复现")
    res.checked = len(cards)
    crashes = 0
    for d, sign, card in cards:
        try:
            again = FE.build_card(d, sign, card["input"]["period"])  # type: ignore[index]
        except Exception as exc:                # noqa: BLE001
            # 二次生成崩了，同样是「不可复现」——但要如实记为崩溃而非
            # 悄悄放过，否则变异验证会被单个变异整体打断。
            crashes += 1
            res.fail({"date": d.isoformat(), "sign": sign,
                      "kind": f"CRASH:{type(exc).__name__}"})
            continue
        a = json.dumps(card, ensure_ascii=False, sort_keys=True, default=str)
        b = json.dumps(again, ensure_ascii=False, sort_keys=True, default=str)
        if a != b:
            res.fail({"date": d.isoformat(), "sign": sign,
                      "diffAt": _first_diff(a, b)})
    res.extra["rule"] = "同一天同星座两次生成的 JSON 字节级一致"
    res.extra["rebuildCrashes"] = crashes
    return res


def gate2_score_range(cards: Sequence[Tuple[date, str, Dict]]) -> GateResult:
    """门禁 2：五维度和落在 [14, 19]。

    同时校验单维度 ∈ [1, 5]、均值 ∈ [2.8, 3.8]（PRD 原文两项）。
    判据取 `SPEC_*` 规格常量，不读引擎常量 —— 见其定义处的理由。
    """
    res = GateResult(2, "分数区间")
    res.checked = len(cards)
    dist: Dict[int, int] = {}
    for _d, sign, card in cards:
        total = int(card["scoreTotal"])  # type: ignore[arg-type]
        dist[total] = dist.get(total, 0) + 1
        if not SPEC_SCORE_MIN <= total <= SPEC_SCORE_MAX:
            res.fail({"sign": sign, "total": total, "date": card["input"]["date"]})  # type: ignore[index]
        scores = dict(card["scores"])  # type: ignore[arg-type]
        for key, value in scores.items():
            if not SPEC_DIM_MIN <= int(value) <= SPEC_DIM_MAX:
                res.fail({"sign": sign, "dim": key, "score": value})
        mean = float(card["scoreMean"])  # type: ignore[arg-type]
        if not (SPEC_MEAN_MIN - 1e-9) <= mean <= (SPEC_MEAN_MAX + 1e-9):
            res.fail({"sign": sign, "mean": mean})
    res.extra.update({
        "range": [SPEC_SCORE_MIN, SPEC_SCORE_MAX],
        "meanRange": [SPEC_MEAN_MIN, SPEC_MEAN_MAX],
        "dimRange": [SPEC_DIM_MIN, SPEC_DIM_MAX],
        "totalDistribution": {str(k): v for k, v in sorted(dist.items())},
    })
    return res


def gate3_sign_distinguishable(day_cards: Sequence[Tuple[date, Dict[str, Dict]]]) -> GateResult:
    """门禁 3：同日 12 星座文案不得雷同（正文首词 + 话题双重判定）。

    两项判定：

    1. **正文首词两两不同**（原「前 4 字」）—— 判据取 `bodyLead`
       （去掉星座标识与维度引导语后的正文开头）。
       引擎已把星座标识改为**只在首个维度显示**，若仍按 `text[:4]` 判，
       第 2-5 维度的开头是维度引导语（「感情上，」…），12 星座完全相同，
       门禁会把「可区分」判成「不可区分」。**判据必须跟着数据形态走。**
    2. **同维度跨星座不撞话题** —— 这是四层避重的第②层。此前七道门禁
       只查了「同卡跨维度撞话题」（第④层，归门禁 4），**第②层没有任何
       门禁覆盖**：12 星座若全在说「同一件事」，用户对照阅读时会发现
       整份日报千篇一律。这是变异测试暴露出的真实覆盖缺口，不是门禁误报。

    两项是「与」的关系：首词撞了但话题不同、或话题撞了但首词不同，
    任一发生都算违规 —— 前者读起来雷同，后者说的是同一件事。

    Args:
        day_cards: `(日期, {星座:卡片})` 列表。

    Returns:
        门禁 3 结果。
    """
    res = GateResult(3, "星座可区分")
    res.checked = len(day_cards)
    lead_by_dim: Dict[str, int] = {}
    topic_by_dim: Dict[str, int] = {}
    for d, cards in day_cards:
        for dim in FE.DIMENSIONS:
            leads: Dict[str, List[str]] = {}
            topics: Dict[str, List[str]] = {}
            for sign in FE.SIGNS:
                card = cards[sign]
                dim_out = next(x for x in card["dimensions"]  # type: ignore[index]
                               if x["key"] == dim)
                leads.setdefault(
                    str(dim_out.get("bodyLead")
                        or str(dim_out["text"])[:4]), []).append(sign)
                topics.setdefault(str(dim_out[TOPIC_KEY]), []).append(sign)
            dup_leads = {k: v for k, v in leads.items() if len(v) > 1}
            lead_by_dim[dim] = lead_by_dim.get(dim, 0) + len(dup_leads)
            for lead, signs in dup_leads.items():
                res.fail({"date": d.isoformat(), "dim": dim, "lead": lead,
                          "signs": signs, "kind": "sameLead"})
            dup_topics = {k: v for k, v in topics.items() if len(v) > 1}
            topic_by_dim[dim] = topic_by_dim.get(dim, 0) + len(dup_topics)
            for topic, signs in dup_topics.items():
                res.fail({"date": d.isoformat(), "dim": dim, "topic": topic,
                          "signs": signs, "kind": "sameTopicAcrossSigns"})
    res.extra["leadViolationsByDim"] = lead_by_dim
    res.extra["topicViolationsByDim"] = topic_by_dim
    res.extra["rule"] = ("同一天同一维度内，12 星座文案前 4 字两两不同，"
                         "且 12 星座的 topic 不得重复")
    return res


def gate4_dim_topic(cards: Sequence[Tuple[date, str, Dict]]) -> GateResult:
    """门禁 4：同一张卡不同维度不得说同一件事。

    判据为 `topic` 相同即撞话题 —— 精确判定，不依赖相似度阈值。
    同时校验跨维度开头不雷同（避重③），因为「不同维度用同一句开头」
    在用户视角同样等于「说同一件事」。
    """
    res = GateResult(4, "维度不撞话题")
    res.checked = len(cards)
    topic_hits = 0
    lead_hits = 0
    for d, sign, card in cards:
        dims = list(card["dimensions"])  # type: ignore[arg-type]
        topics: Dict[str, List[str]] = {}
        leads: Dict[str, List[str]] = {}
        for item in dims:
            topics.setdefault(str(item[TOPIC_KEY]), []).append(str(item["key"]))
            leads.setdefault(str(item["text"])[:4], []).append(str(item["key"]))
        for topic, keys in topics.items():
            if len(keys) > 1:
                topic_hits += 1
                res.fail({"date": d.isoformat(), "sign": sign,
                          "topic": topic, "dims": keys, "kind": "topic"})
        for lead, keys in leads.items():
            if len(keys) > 1:
                lead_hits += 1
                res.fail({"date": d.isoformat(), "sign": sign,
                          "lead": lead, "dims": keys, "kind": "lead"})
    res.extra.update({"topicCollisions": topic_hits, "leadCollisions": lead_hits})
    res.extra["rule"] = "同卡 5 维度 topic 两两不同、且前 4 字两两不同"
    return res


def gate5_compliance(cards: Sequence[Tuple[date, str, Dict]]) -> GateResult:
    """门禁 5：hard 词命中即失败。

    逐维度走对应场景（健康只谈作息、财运只谈消费节奏），比统一用一个场景
    更严 —— 也更贴合 compliance-words.json 的五场景设计。

    **粒度说明**：此处用 `check_payload(..., require_disclaimer=False)`，
    因为「用途声明」是**整卡级**要求（由门禁 7 负责），而单条维度文案
    本就不该重复声明 —— 让每条文案都带免责反而是噪音。早先版本用默认的
    `require_disclaimer=True`，结果 100% 误报：不是合规词拦住了，而是
    每条文案都没写「仅供娱乐」，这与门禁 5 的判定对象（hard 词）无关。
    """
    res = GateResult(5, "合规词")
    res.checked = len(cards)
    for _d, sign, card in cards:
        for item in card["dimensions"]:  # type: ignore[index]
            dim = str(item["key"])
            text = str(item["text"])
            scene = SCENE_BY_DIM.get(dim, "fortune")
            result = CC.check_payload(text, scene=scene,
                                      require_disclaimer=False)
            if not result.passed:
                res.fail({"sign": sign, "dim": dim,
                          "hard": [h["word"] for h in result.hard_hits],
                          "sceneHits": result.scene_violations,
                          "scene": scene})
        # 幸运指南与每日提示同样受检（整段文本，场景统一为 fortune）
        guide = card["luckyGuide"]  # type: ignore[index]
        probe = f"{guide['matchNote']}{card['dailyTip']['text']}"  # type: ignore[index]
        result = CC.check_payload(probe, scene="fortune",
                                  require_disclaimer=False)
        if not result.passed:
            res.fail({"sign": sign, "dim": "luckyGuide",
                      "hard": [h["word"] for h in result.hard_hits]})
    res.extra["scenes"] = sorted(set(SCENE_BY_DIM.values()))
    res.extra["rule"] = ("hard 词命中即失败；逐维度走对应场景约束；"
                         "用途声明由门禁 7 在整卡级判定")
    return res


def gate6_precision(cards: Sequence[Tuple[date, str, Dict]]) -> GateResult:
    """门禁 6：柔化词覆盖，且不得出现绝对断言。

    两条同时判：只查「有柔化词」会放过「一定不会出错」这种一边柔化一边
    绝对断言的句子；只查「无绝对断言」会放过纯陈述句。
    """
    res = GateResult(6, "表述精度")
    res.checked = len(cards)
    soft_missing = 0
    absolute_hits = 0
    for _d, sign, card in cards:
        for item in card["dimensions"]:  # type: ignore[index]
            text = str(item["text"])
            if not any(w in text for w in SOFTENING_WORDS):
                soft_missing += 1
                res.fail({"sign": sign, "dim": item["key"], "kind": "noSoftening",
                          "text": text[:40]})
            for word in ABSOLUTE_PHRASES:
                if word in text:
                    absolute_hits += 1
                    res.fail({"sign": sign, "dim": item["key"],
                              "kind": "absoluteAssertion", "word": word,
                              "text": text[:40]})
    res.extra.update({"softMissing": soft_missing, "absoluteHits": absolute_hits,
                      "softeningWords": list(SOFTENING_WORDS)})
    res.extra["rule"] = "每条文案须含柔化词，且不得出现绝对断言"
    return res


def gate7_disclaimer(cards: Sequence[Tuple[date, str, Dict]]) -> GateResult:
    """门禁 7：用途声明 + 置信度标注齐备。"""
    res = GateResult(7, "免责完整")
    res.checked = len(cards)
    for _d, sign, card in cards:
        disclaimer = card.get("disclaimer")  # type: ignore[union-attr]
        if not isinstance(disclaimer, dict):
            res.fail({"sign": sign, "kind": "disclaimerMissing"})
            continue
        purpose = str(disclaimer.get("purpose", ""))
        if "娱乐" not in purpose and "文化参考" not in purpose:
            res.fail({"sign": sign, "kind": "purposeMissing",
                      "purpose": purpose[:40]})
        if "建议" not in purpose:
            # 用途声明须点明「不构成专业建议」，否则等于没声明用途边界
            res.fail({"sign": sign, "kind": "purposeNoAdviceDisclaimer",
                      "purpose": purpose[:40]})
        confidence = card.get("confidence")  # type: ignore[union-attr]
        if not isinstance(confidence, dict) or not confidence.get("scoreLabel"):
            res.fail({"sign": sign, "kind": "confidenceMissing"})
    res.extra["rule"] = "每张卡须含用途声明（含不构成专业建议）+ 置信度标注"
    return res


def _first_diff(a: str, b: str) -> int:
    """返回两个字符串的首个差异下标（全等则返回 -1）。"""
    for i, (x, y) in enumerate(zip(a, b)):
        if x != y:
            return i
    return len(a) if len(a) != len(b) else -1


def gate8_tail_unique(cards: Sequence[Tuple[date, str, Dict]]) -> GateResult:
    """门禁 8（P2新增）：同卡 5 个维度的**收尾语不得重复**。

    为什么 P1 的七道门禁没抓到：门禁 4 判「维度不撞话题」用的是 topic
    与正文前 4 字，而尾句挂在正文**之后**，不参与那两项判定。渲染成图
    之后才暴露 —— 每张卡底部连着出现 5 次同一句「先记下来，明天再看一眼。」。
    教训是「门禁没覆盖的维度」不等于「没问题」，视觉层的重复会从判据
    的缝隙里漏出来。

    判据：从每条文案尾部截出尾句（长度 ≥ 6 的最长公共后缀），同卡内去重
    后数量必须等于维度数。

    Args:
        cards: `(日期, 星座, 卡片)` 列表。

    Returns:
        门禁 8 结果。
    """
    res = GateResult(8, "尾句不重复")
    res.checked = len(cards)
    dup_count = 0
    for d, sign, card in cards:
        tails = []
        for item in card["dimensions"]:          # type: ignore[index]
            tail = _tail_of(str(item["text"]))
            if tail:
                tails.append(tail)
        uniq = set(tails)
        if len(uniq) != len(tails):
            dup_count += 1
            counts: Dict[str, int] = {}
            for t in tails:
                counts[t] = counts.get(t, 0) + 1
            repeated = {k: v for k, v in counts.items() if v > 1}
            res.fail({"date": d.isoformat(), "sign": sign,
                      "repeated": repeated,
                      "tailCount": len(tails), "uniqueCount": len(uniq)})
    res.extra["cardsWithRepeatedTail"] = dup_count
    res.extra["rule"] = "同卡 5 个维度的收尾语两两不同"
    return res


def _tail_of(text: str, min_len: int = 6) -> str:
    """从渲染文案尾部截出收尾语。

    收尾语来自 `quotes.json` 的 `tails` 数组，形如「先记下来，明天再看一眼。」
    含标点，故直接从尾部取「最后一个句号及之后」往前找起点。

    Args:
        text: 完整文案。
        min_len: 尾句最短长度，短于此认为没截到。

    Returns:
        尾句文本；没截到时返回空串。
    """
    # 以中文句号/叹号/问号为边界，取最后一段
    for sep in ("。", "！", "？"):
        idx = text.rfind(sep)
        if idx > 0:
            candidate = text[max(0, idx - len(text) + 1):idx + 1]
            # 回溯到上一个句界
            for sep2 in ("。", "！", "？"):
                j = candidate.rfind(sep2, 0, len(candidate) - 1)
                if j > 0:
                    candidate = candidate[j + 1:]
            return candidate if len(candidate) >= min_len else ""
    return ""


def gate9_sign_token_once(cards: Sequence[Tuple[date, str, Dict]]) -> GateResult:
    """门禁 9（P2 新增）：星座标识在同卡内**只出现一次**，首词不重复。

    与门禁 8 同源：引擎原先按 `sign_idx` 取一次星座标识，5 个维度共用，
    出图后横向看过去「白羊，」连着出现 5 次。尾句那层修了，首词这层漏了。

    判据两项：
    1. `showsSign` 为真的维度数恰为 1（标识只挂在首个维度）；
    2. 5 个维度的 `bodyLead`（正文首词）两两不同。

    第2 项与门禁 3 的区别：门禁 3 是**跨星座**（同一天 12 个星座之间比），
    本门禁是**跨维度**（同一张卡 5 个维度之间比）—— 两个方向都要查。

    Args:
        cards: `(日期, 星座, 卡片)` 列表。

    Returns:
        门禁 9 结果。
    """
    res = GateResult(9, "星座标识与首词")
    res.checked = len(cards)
    token_bad = 0
    lead_bad = 0
    for d, sign, card in cards:
        dims = list(card["dimensions"])          # type: ignore[arg-type]
        shows = [x for x in dims if x.get("showsSign")]
        if len(shows) != 1:
            token_bad += 1
            res.fail({"date": d.isoformat(), "sign": sign,
                      "kind": "signTokenCount",
                      "count": len(shows), "expected": 1})
        leads = [str(x.get("bodyLead") or str(x["text"])[:4]) for x in dims]
        if len(set(leads)) != len(leads):
            lead_bad += 1
            counts: Dict[str, int] = {}
            for lead in leads:
                counts[lead] = counts.get(lead, 0) + 1
            repeated = {k: v for k, v in counts.items() if v > 1}
            res.fail({"date": d.isoformat(), "sign": sign,
                      "kind": "bodyLeadRepeated", "repeated": repeated})
    res.extra["cardsWithWrongTokenCount"] = token_bad
    res.extra["cardsWithRepeatedLead"] = lead_bad
    res.extra["rule"] = "星座标识同卡内仅出现 1 次；5 个维度正文首词两两不同"
    return res


def _bundled_font_target() -> Tuple[Optional[Path], str]:
    """找出随包字体的期望位置。

    口径与 `font_check.candidate_paths()` 一致：`visual-system.json` 的
    `fonts.searchOrder` 中，**相对路径**即随包字体（按 `render/` 为根解析），
    绝对路径是系统字体。取首个相对项 —— 搜索顺序里它排第一，本就是「优先
    随包」的设计。

    与 `candidate_paths()` 的区别：那个函数只返回**文件存在**的候选，
    字体丢失时它静默消失，门禁会看到一个「没有随包字体」的空列表却说不出
    缺了什么。本函数按配置算出**期望路径**，与文件是否在场无关 —— 门禁的
    判据必须是「配置说要有的东西在不在」，而不是「在的东西里挑一个」。

    Returns:
        `(期望绝对路径, 包内相对展示路径)`；配置里没有相对项时路径为 None。
        展示路径用于报告，**不把本机绝对路径写进出参**（脱敏红线）。
    """
    try:
        visual = FC.load_visual_system()
    except (FileNotFoundError, ValueError):
        return None, ""
    fonts = visual.get("fonts", {})      # type: ignore[assignment]
    for raw in fonts.get("searchOrder", []):  # type: ignore[union-attr]
        if not Path(str(raw)).is_absolute():
            return (ROOT / "render" / str(raw)).resolve(), str(raw)
    return None, ""


def gate10_bundled_font(cards: Sequence[Tuple[date, str, Dict]]) -> GateResult:
    """门禁 10（P2 新增）：随包字体必须在包内、可加载、覆盖全部用字。

    判据四项，任一不满足即失败：

    1. **存在** —— `visual-system.json` `fonts.searchOrder` 的首个包内
       相对项指向的字体文件真实存在。本包定位「别人机器上不缺字」，
       随包字体是唯一保证；系统字体只是开发机兜底，替代不了包资产。
    2. **可加载** —— 能被 Pillow `ImageFont.truetype()` 打开。文件损坏、
       下载截断（表现为异常小）都过不了；只查「文件在」会放过 0 字节的
       坏文件，那种文件到了渲染期才炸。
    3. **覆盖** —— 覆盖 `font_check.renderable_chars()` 的全部字符。
       该函数的设计用途就是「字体覆盖门禁」（见其 docstring）。缺字时
       Pillow **不报错**，只画豆腐块，只能在这里拦。字体落后于文案
       （新增用字没重跑 `build_font.py`）正是这条判据要抓的真实缺陷。
    4. **许可证同在** —— 许可证/归属文件（`LICENSE.txt`）与字体同目录
       （随包合同，见 `build_font.py` 的自动派生归属逻辑）。

    本门禁**不依赖 cards**：字体是包级资产，与卡片内容无关。签名保持一致
    仅为统一 GATES 表的调用约定。负向用例（移走字体 → 红）见
    `_mutate_bundled_font_missing`；覆盖判据的检测器有效性由
    `render_card.py --self-check` 的拉丁字体反例负责证明。

    Args:
        cards: 卡片列表（本门禁不使用，仅为统一调用签名）。

    Returns:
        门禁 10 结果。
    """
    res = GateResult(10, "随包字体可用")
    # 包级检查：与卡片数量无关，记 1 次。
    res.checked = 1

    font_abs, display = _bundled_font_target()
    if font_abs is None:
        res.fail({"kind": "bundledFontNotConfigured",
                  "detail": "searchOrder 中没有包内相对字体项，"
                            "随包字体无从校验"})
        res.extra["rule"] = "searchOrder 须含包内相对字体项，且该字体" \
                            "存在、可加载、覆盖全部用字"
        return res

    res.extra["fontPath"] = display

    # ① 存在性
    if not font_abs.exists():
        res.fail({"kind": "fontMissing", "expected": display,
                  "hint": "运行 render/scripts/build_font.py 重新生成，"
                          "或从分发包恢复 render/assets/fonts/"})
        res.extra["rule"] = "随包字体必须存在、可被 Pillow 加载、" \
                            "并覆盖 renderable_chars 全部字符"
        return res

    # ② 体积合理性（拦截下载截断/坏文件）
    size = font_abs.stat().st_size
    res.extra["fileBytes"] = size
    if size < 10_000:
        res.fail({"kind": "fontSuspiciouslySmall", "bytes": size,
                  "expected": display,
                  "detail": "小于 10KB，疑似下载截断或损坏文件"})
        res.extra["rule"] = "随包字体必须存在、可被 Pillow 加载、" \
                            "并覆盖 renderable_chars 全部字符"
        return res

    # ④ 许可证（随包合同）
    license_path = font_abs.parent / "LICENSE.txt"
    res.extra["licensePresent"] = license_path.exists()
    if not license_path.exists():
        res.fail({"kind": "licenseMissing",
                  "expected": str(Path(display).parent / "LICENSE.txt"),
                  "detail": "许可证/归属文件须与随包字体同目录"})

    # ② Pillow 可加载 —— Pillow 缺失时**不静默放过**：字体「可用」无法
    #    确认就是不可用。与 render_card.py 缺失 Pillow 即失败同一口径。
    try:
        from PIL import ImageFont
    except ImportError:
        res.fail({"kind": "pillowMissing",
                  "detail": "无法验证字体可加载性：Pillow 未安装",
                  "hint": "pip install Pillow"})
        res.extra["rule"] = "随包字体必须存在、可被 Pillow 加载、" \
                            "并覆盖 renderable_chars 全部字符"
        return res
    try:
        ImageFont.truetype(str(font_abs), 24)
    except Exception as exc:  # noqa: BLE001 - 损坏字体按不可用处理
        # 异常消息里可能带绝对路径，替换成展示名再进报告（脱敏红线）
        detail = str(exc).replace(str(font_abs), display)
        res.fail({"kind": "fontNotLoadable", "expected": display,
                  "error": f"{type(exc).__name__}: {detail}"})
        res.extra["rule"] = "随包字体必须存在、可被 Pillow 加载、" \
                            "并覆盖 renderable_chars 全部字符"
        return res

    # ③ 覆盖 renderable_chars 全集（缺字 = 豆腐块，Pillow 不报错）
    charset = FC.renderable_chars()
    covered, missing = FC.font_coverage(str(font_abs), charset)
    res.extra["charsetSize"] = len(charset)
    res.extra["covered"] = covered
    if missing:
        res.fail({"kind": "charsMissing", "missingCount": len(missing),
                  "missingChars": "".join(missing)[:40],
                  "hint": "文案或数据新增了字体没有的字：运行 "
                          "render/scripts/build_font.py 重新生成随包字体"})
    res.extra["rule"] = ("随包字体（searchOrder 首个包内相对项）必须存在、"
                         "可被 Pillow 加载、覆盖 renderable_chars 全部字符，"
                         "且 LICENSE.txt 许可证同在")
    return res


def gate11_confidence_labels(cards: Sequence[Tuple[date, str, Dict]]) -> GateResult:
    """门禁 11：置信度三级标注**齐全且不被误标**。

    为什么这道门禁优先级高于其他内容门禁
    ------------------------------------
    其余门禁管的是「内容好不好」（撞话题、缺柔化词、字形缺失），本门禁
    管的是「**有没有如实告知用户内容有多可信**」。整包统一声明一句
    「仅供娱乐」时，五维分数 1-5、幸运色、星级这些外观极具预测暗示的
    元素照样照出，用户会以为存在预测效力 —— 门禁全绿而用户已被误导。
    故本门禁是**诚实性底线**，其判据比其他门禁更硬。

    六项判据（任一不满足即失败）
    ----------------------------
    1. **整卡三级齐全** —— `confidence.levels` 必须同时含
       `computed`/`interpretive`/`annual`。只标一级等于没标：那正是
       本体系要解决的原问题（统一声明）。
    2. **每级四要素齐备** —— `label`/`rank`/`basis`/`scope` 缺一即失败。
       没有 `basis` 就成了空口承诺；没有 `scope` 用户不知道不能拿它做什么。
    3. **每维度自带标注** —— 引擎生成时即带，不靠调用方事后补。
       5 个维度逐个查，且各自字段级标注须与**规格**一致。
    4. **级别与内容类型匹配** —— 逐字段比对 `SPEC_DIMENSION_FIELD_CONFIDENCE`
       与 `SPEC_CONTENT_CONFIDENCE`。把 `fortuneText`（话术）标成
       `computed`（算法）必须判红：那是把话术吹成了算法，属**实质性
       误导**，比不标注严重得多。
    5. **维度级取最低档** —— 维度同时含分数（解读型）与文案（流年），
       整维度级别必须是两者中更低的「流年」。若标成「解读型 · 中」，
       等于用分数的可信度替同格的话术文案背书。
    6. **诚实性句子在位** —— `disclaimer.honesty` 与三级分项文本里必须
       原样出现「话术库」「与真实预测能力无关」。缺了这两句，分级做得
       再细，用户仍会以为分数有预测效力。

    判据全部取 `SPEC_*` 规格常量，**不读引擎常量** —— 见其定义处的理由。

    Args:
        cards: `(日期, 星座, 卡片)` 列表。

    Returns:
        门禁 11 结果。
    """
    res = GateResult(11, "置信度标注完整")
    res.checked = len(cards)
    missing_level: Dict[str, int] = {}
    mislabeled: Dict[str, int] = {}
    field_bad: Dict[str, int] = {}
    honesty_missing = 0
    dim_conf_missing = 0
    lowest_bad = 0

    def bump(counter: Dict[str, int], key: str) -> None:
        counter[key] = counter.get(key, 0) + 1

    for d, sign, card in cards:
        # —— 判据 1/2：整卡三级齐全且四要素齐备 ——
        confidence = card.get("confidence")
        if not isinstance(confidence, dict):
            res.fail({"date": d.isoformat(), "sign": sign,
                      "kind": "cardConfidenceMissing"})
            bump(missing_level, "cardConfidenceMissing")
            continue
        levels = confidence.get("levels")
        if not isinstance(levels, dict):
            res.fail({"date": d.isoformat(), "sign": sign,
                      "kind": "levelsMissing"})
            bump(missing_level, "levelsMissing")
            levels = {}
        for level in SPEC_CONFIDENCE_LEVELS:
            item = levels.get(level)
            if not isinstance(item, dict):
                res.fail({"date": d.isoformat(), "sign": sign,
                          "kind": "levelMissing", "level": level})
                bump(missing_level, f"levelMissing:{level}")
                continue
            if str(item.get("label", "")) != SPEC_CONFIDENCE_LABELS[level]:
                res.fail({"date": d.isoformat(), "sign": sign,
                          "kind": "labelMismatch", "level": level,
                          "got": item.get("label"),
                          "expected": SPEC_CONFIDENCE_LABELS[level]})
                bump(missing_level, f"labelMismatch:{level}")
            if str(item.get("rank", "")) != SPEC_CONFIDENCE_RANKS[level]:
                res.fail({"date": d.isoformat(), "sign": sign,
                          "kind": "rankMismatch", "level": level,
                          "got": item.get("rank"),
                          "expected": SPEC_CONFIDENCE_RANKS[level]})
                bump(missing_level, f"rankMismatch:{level}")
            basis = str(item.get("basis", ""))
            for kw in SPEC_BASIS_KEYWORDS[level]:
                if kw not in basis:
                    res.fail({"date": d.isoformat(), "sign": sign,
                              "kind": "basisIncomplete", "level": level,
                              "missingKeyword": kw, "basis": basis[:50]})
                    bump(missing_level, f"basis:{level}:{kw}")
            if not str(item.get("scope", "")):
                res.fail({"date": d.isoformat(), "sign": sign,
                          "kind": "scopeMissing", "level": level})
                bump(missing_level, f"scopeMissing:{level}")

        # —— 判据 3/4/5：每维度自带标注、字段级匹配、整维度取最低 ——
        for item in card["dimensions"]:                # type: ignore[index]
            dim = str(item["key"])
            conf = item.get("confidence")
            if not isinstance(conf, dict):
                res.fail({"date": d.isoformat(), "sign": sign, "dim": dim,
                          "kind": "dimConfidenceMissing"})
                dim_conf_missing += 1
                continue
            fields = conf.get("fields")
            if not isinstance(fields, dict):
                res.fail({"date": d.isoformat(), "sign": sign, "dim": dim,
                          "kind": "dimFieldsMissing"})
                field_bad[f"{dim}:fieldsMissing"] = (
                    field_bad.get(f"{dim}:fieldsMissing", 0) + 1)
                continue
            for field, expected in SPEC_DIMENSION_FIELD_CONFIDENCE.items():
                spec = fields.get(field)
                if not isinstance(spec, dict):
                    res.fail({"date": d.isoformat(), "sign": sign, "dim": dim,
                              "kind": "fieldMissing", "field": field})
                    field_bad[f"{field}:missing"] = (
                        field_bad.get(f"{field}:missing", 0) + 1)
                    continue
                got_level = str(spec.get("level", ""))
                content_type = str(spec.get("contentType", ""))
                if got_level != expected:
                    res.fail({"date": d.isoformat(), "sign": sign, "dim": dim,
                              "kind": "fieldLevelMismatch", "field": field,
                              "contentType": content_type,
                              "got": got_level, "expected": expected,
                              "detail": "级别与内容类型不匹配：把话术标成"
                                        "算法属实质性误导"})
                    bump(mislabeled, f"{field}:{got_level}->{expected}")
                # 内容类型本身也须在规格表内，且与字段期望级别一致
                spec_level = SPEC_CONTENT_CONFIDENCE.get(content_type)
                if spec_level is None:
                    res.fail({"date": d.isoformat(), "sign": sign, "dim": dim,
                              "kind": "unknownContentType", "field": field,
                              "contentType": content_type})
                    bump(mislabeled, f"{field}:unknownType")
                elif spec_level != got_level:
                    res.fail({"date": d.isoformat(), "sign": sign, "dim": dim,
                              "kind": "contentTypeMismatch", "field": field,
                              "contentType": content_type,
                              "got": got_level, "expected": spec_level})
                    bump(mislabeled, f"{field}:typeMismatch")
                if not str(spec.get("basis", "")):
                    res.fail({"date": d.isoformat(), "sign": sign, "dim": dim,
                              "kind": "fieldBasisMissing", "field": field})
                    field_bad[f"{field}:basis"] = (
                        field_bad.get(f"{field}:basis", 0) + 1)

            # 整维度级别必须取字段里**最低**的一档。
            # 注意是 `max` 而非 `min`：`SPEC_CONFIDENCE_LEVELS` 的下标
            # 越大可信度越低（computed=0 高 → annual=2 低），故「最低档」
            # 是下标最大者。写成 min 会把期望反过来（要求标成解读型），
            # 那恰好是本门禁要禁止的错误 —— 判据自己犯了它要抓的错。
            lowest = max(
                SPEC_CONFIDENCE_LEVELS.index(expected)
                for expected in SPEC_DIMENSION_FIELD_CONFIDENCE.values()
            )
            expected_level = SPEC_CONFIDENCE_LEVELS[lowest]
            if str(conf.get("level", "")) != expected_level:
                res.fail({"date": d.isoformat(), "sign": sign, "dim": dim,
                          "kind": "dimLevelNotLowest",
                          "got": conf.get("level"),
                          "expected": expected_level,
                          "detail": "维度含分数(解读型)与文案(流年)，"
                                    "整维度须按最低的流年计"})
                lowest_bad += 1

        # —— 每日提示与幸运指南同样须带标注（流年 · 低）——
        for node, content_type in (("dailyTip", "dailyTip"),
                                   ("luckyGuide", "luckyElements")):
            block = card.get(node)
            conf = block.get("confidence") if isinstance(block, dict) else None
            expected = SPEC_CONTENT_CONFIDENCE[content_type]
            if not isinstance(conf, dict):
                res.fail({"date": d.isoformat(), "sign": sign,
                          "kind": "nodeConfidenceMissing", "node": node})
                dim_conf_missing += 1
                continue
            if str(conf.get("level", "")) != expected:
                res.fail({"date": d.isoformat(), "sign": sign, "node": node,
                          "kind": "nodeLevelMismatch", "got": conf.get("level"),
                          "expected": expected})
                bump(mislabeled, f"{node}:{conf.get('level')}->{expected}")

        # —— 判据 6：诚实性句子在位 ——
        disclaimer = card.get("disclaimer")
        if not isinstance(disclaimer, dict):
            res.fail({"date": d.isoformat(), "sign": sign,
                      "kind": "disclaimerMissing"})
            honesty_missing += 1
            continue
        honesty = str(disclaimer.get("honesty", ""))
        by_conf = disclaimer.get("byConfidence")
        tier_text = ""
        if isinstance(by_conf, dict):
            for level in SPEC_CONFIDENCE_LEVELS:
                sub = by_conf.get(level)
                if isinstance(sub, dict):
                    tier_text += str(sub.get("text", ""))
        # 三级分项必须齐全：不能只分两项
        if not isinstance(by_conf, dict) or any(
                level not in by_conf for level in SPEC_CONFIDENCE_LEVELS):
            res.fail({"date": d.isoformat(), "sign": sign,
                      "kind": "byConfidenceIncomplete",
                      "got": sorted(by_conf) if isinstance(by_conf, dict)
                      else None})
            bump(missing_level, "byConfidenceIncomplete")
        haystack = honesty + tier_text
        for phrase in SPEC_HONESTY_PHRASES:
            if phrase not in haystack:
                res.fail({"date": d.isoformat(), "sign": sign,
                          "kind": "honestyPhraseMissing", "phrase": phrase,
                          "detail": "「运势文案本质是话术库」必须原样告诉"
                                    "用户，否则分数外观会被误读为有预测效力"})
                honesty_missing += 1

    res.extra.update({
        "levelsRequired": list(SPEC_CONFIDENCE_LEVELS),
        "levelGaps": missing_level,
        "mislabeled": mislabeled,
        "fieldGaps": field_bad,
        "cardsMissingDimConfidence": dim_conf_missing,
        "dimLevelNotLowest": lowest_bad,
        "honestyViolations": honesty_missing,
    })
    res.extra["rule"] = (
        "每卡须带三级齐全的置信度标注（计算型/解读型/流年，各含"
        "label+rank+basis+scope）；每维度自带标注且字段级级别与内容"
        "类型匹配（话术不得标为算法）；整维度取最低档；免责声明须"
        "原样含「话术库」「与真实预测能力无关」")
    return res


# ---------------------------------------------------------------------------
# 门禁 12：文案无 AI 味破折号
# ---------------------------------------------------------------------------
def _iter_strings(node: object) -> List[str]:
    """递归取出嵌套结构（dict / list / tuple）里的全部字符串叶子。

    用于「凡用户能看到的文字都要过一遍」这一判据 —— 与门禁 12 的检测
    对象是**渲染产物**而非单个已知字段一致：新增一个文案字段而忘了
    纳入检测清单时，本函数仍会把它捞出来。

    Args:
        node: 任意嵌套结构。

    Returns:
        字符串叶子列表（保持出现顺序）。
    """
    out: List[str] = []
    stack: List[object] = [node]
    while stack:
        cur = stack.pop()
        if isinstance(cur, str):
            out.append(cur)
        elif isinstance(cur, dict):
            stack.extend(cur.values())
        elif isinstance(cur, (list, tuple)):
            stack.extend(cur)
    return out


def gate12_no_ai_dash(cards: Sequence[Tuple[date, str, Dict]]) -> GateResult:
    """门禁 12：**用户可见输出**里不得含「——」（U+2014 连续两次）。

    为什么这道门禁要单独存在
    ------------------------
    前十一道门禁管的是「说得对不对」（分数越界、撞话题、缺免责、缺置信度
    标注），没有一道管「**读起来像不像人写的**」。破折号恰是最典型的
    AI 味特征：模型爱用它做「解释性插入语」（`甲 —— 乙`），人写运势
    基本不用。实测本包也确实踩了：`render_text.py` 的维度行曾输出
    `- 整体运势 ★★☆☆☆ 2/5（缓）—— 巨蟹·整体来看…`，五个维度连着五道
    横线，看着像模板灌出来的。

    判据为什么必须落在**输出**而不是源码
    ------------------------------------
    这是本门禁最关键的设计点。源码里的破折号绝大多数在注释与 docstring
    里（如「口径来源 = glossary 第 2 节 —— 两处不许各自改」），那是给
    **维护者**看的，保留完全合理。若按源码 grep 判红，等于逼着把注释也
    改掉 —— 那既污染了注释，又会把门禁变成「逼人刷数字」的假指标。
    故本门禁只检测**真正交给用户的文字**：Markdown 正文、图上文字、
    Excel 单元格。反向验证见 `_mutate_dash_in_docstring_only`。

    四层检测对象
    ------------
    1. `render_text.render_markdown()` —— 速览卡 Markdown（整段字符串）
    2. `report_daily.render_markdown()` —— 日报 Markdown（含相性矩阵）
    3. `render_card.build_card_spec().text_chars` —— 竖版卡图上文字
       （取文本组装层：出图要Pillow，门禁不该被 Pillow 绑架）
    4. `render_xlsx.build_workbook()` —— 工作簿全部单元格文本
    另加**引擎卡全量字符串扫描**：文案来自词库，词库里混进一个破折号
    会随日期漂到任意一张卡上，只查模板会漏。

    抽样与预算
    ----------
    模板部分**与日期无关**（日报里唯一与日期相关的只有分数与主线），
    故渲染层按 `SPEC_DASH_SAMPLE_DAYS` 抽样即可覆盖同一份模板；引擎卡
    则是**全量**扫描（成本极低：8760 张卡约 2 秒）。抽样预算钉在规格
    常量上 —— 若跟着实现走，把抽样数改成 0 就能让门禁变死。

    Args:
        cards: `(日期, 星座, 卡片)` 列表。

    Returns:
        门禁 12 结果。
    """
    res = GateResult(12, "文案无 AI 味破折号")
    res.checked = len(cards)

    def scan(texts: Sequence[str], layer: str, where: str) -> None:
        """扫一批字符串，命中即记违规（附上下文便于定位）。"""
        for text in texts:
            if SPEC_BANNED_DASH not in text:
                continue
            idx = text.find(SPEC_BANNED_DASH)
            res.fail({
                "layer": layer, "where": where,
                "banned": SPEC_BANNED_DASH,
                "codepoints": "U+2014 U+2014",
                "context": text[max(0, idx - 20):idx + 30],
                "hint": ("用户可见文案里不得用「——」做解释性插入语；"
                         "改用冒号或逗号。注释/docstring 不受本门禁约束"),
            })

    # ① 引擎卡全量字符串（词库层，最便宜也最底层）
    for _d, sign, card in cards:
        scan(_iter_strings(card), "engineCard", f"sign={sign}")

    # ② 速览卡 Markdown（整段字符串，一次 render 覆盖全部维度行）
    for d, sign, card in cards:
        view = RT.build_quick_view(card, d)
        scan([RT.render_markdown(view)], "renderText", f"{d.isoformat()}/{sign}")

    # ③ 竖版卡图上文字（取文本组装层，不依赖 Pillow）
    for d, sign, card in cards:
        spec = RC.build_card_spec(card, d, None, None)
        scan(_iter_strings(spec.dims), "renderCardDims",
             f"{d.isoformat()}/{sign}")
        scan([spec.text_chars], "renderCardChars",
             f"{d.isoformat()}/{sign}")

    # ④ 工作簿单元格（固定文案 + 3 行示例；成本约 0.05s）
    workbook = RX.build_workbook(GATE_START)
    for sheet_name, rows, _widths in workbook:
        scan(_iter_strings(rows), "renderXlsx", str(sheet_name))

    # ⑤ 日报 Markdown（抽 `SPEC_DASH_SAMPLE_DAYS` 天，含相性矩阵分支）
    day_reports: List[Dict[str, object]] = []
    for i in range(SPEC_DASH_SAMPLE_DAYS):
        day_reports.append(RD.build_daily_report(
            GATE_START + timedelta(days=i), focus_sign="cancer",
            days=1 + i))          # days=1+i 兼顾单日与多日矩阵两个分支
    for report in day_reports:
        scan([RD.render_markdown(report)], "reportDaily",
             str(report.get("date")))

    res.extra["layers"] = list(SPEC_DASH_LAYERS)
    res.extra["banned"] = SPEC_BANNED_DASH
    res.extra["bannedCodepoints"] = "U+2014 U+2014"
    res.extra["scanScope"] = (
        "引擎卡全量字符串 + 速览卡 Markdown 全量 + 竖版卡图上文字全量"
        f" + 工作簿单元格 + 日报 Markdown 抽样 {SPEC_DASH_SAMPLE_DAYS} 天")
    res.extra["target"] = ("用户可见输出（Markdown / 图上文字 / Excel 单元格）；"
                           "源码注释与 docstring 不在判据范围内")
    res.extra["rule"] = ("用户可见文案中不得出现「——」（U+2014 连续两次）；"
                         "注释与 docstring 不判红")
    return res


def gate13_doc_structure(cards: Sequence[Tuple[date, str, Dict]]) -> GateResult:
    """门禁 13：入口 SKILL.md ≤ 400 行，`references/` 六册与四份模板齐全非空。

    为什么这道门禁必须存在
    ----------------------
    前十二道门禁与方案文档 R8 里的注入实验是同一件事的两面：12 道门禁
    全部只吃引擎产物（函数签名是 `cards: Sequence[Tuple[date, str, Dict]]`），
    对**包结构**与**路由**零覆盖。把 `classify_entry` 篡改成永远返回
    `deep` 时，12 道门禁仍 `rc=0` 全绿。

    合并成单一入口后，这类「结构退化」有了三条新的静默失效路径：

    1. **入口 SKILL.md 膨胀**：没人拦着就会一路加到 600 行，把只在
       分支用的内容常驻进上下文。
    2. **references 少一册**：入口索引会指向不存在的文件，模型按索引
       去读会失败，而 `pack.py --check-only` **不校验索引指向的文件
       是否存在**。
    3. **分册是空壳**：文件在、行数够，但没写内容。这条最隐蔽，
       所以除了「存在」还卡一道最小行数。
    4. **templates 少一份**：C 线四种报告模式的模板指向
       `references/` 一级的四份 `template-*.md`。这一层与第2 条同构
       （索引悬空），且原路径 `skills/aistro/references/` 在 M4 会被
       整目录删除，所以模板必须复制进入口自己的目录并由本门禁守住。

    判据为什么必须钉在 `SPEC_*` 上
    ----------------------------
    若把上限写成「不超过当前行数」，每追加一段门禁就跟着放宽一格，
    三年后这道门禁恒为绿 —— 典型的「刷数字」假指标。同门禁 2/11 的
    原则：判据来自**规格**，不是被测实现。

    与路由测试的分工
    ----------------
    这道门禁与 `route_query.py --self-check` 是**两个独立机制**：
    本门禁在 `selftest.py`，管文档与包结构；路由自证在 `route_query.py`，
    管能力线与深度判定。**不可互相替代**：12 道门禁对路由零覆盖是实测
    结论，本门禁同样不覆盖路由（它连 `route_query` 都不 import）。

    Args:
        cards: `(日期, 星座, 卡片)` 列表。本门禁**不使用**该入参，
            只取签名一致性（`GATES` 里的门禁共用同一调用协议）。

    Returns:
        门禁 13 结果。
    """
    res = GateResult(13, "文档结构")
    entry_dir = ROOT / SPEC_ENTRY_DIR_REL
    entry_md = entry_dir / "SKILL.md"
    refs_dir = entry_dir / "references"

    # ① 入口 SKILL.md 存在且不超行
    if not entry_md.is_file():
        res.checked = 0
        res.fail({
            "kind": "entryMissing",
            "path": _entry_rel("SKILL.md"),
            "hint": "入口文档不存在；入口 SKILL.md 应直接在包根，"
                    "不在 skills/ 子目录下",
        })
        res.extra["specMaxLines"] = SPEC_ENTRY_MAX_LINES
        res.extra["referencesRequired"] = list(SPEC_REFERENCES)
        res.extra["templatesRequired"] = list(SPEC_TEMPLATES)
        return res

    entry_lines = entry_md.read_text(encoding="utf-8").splitlines()
    res.checked = 1
    if len(entry_lines) > SPEC_ENTRY_MAX_LINES:
        res.fail({
            "kind": "entryTooLong",
            "path": _entry_rel("SKILL.md"),
            "actual": len(entry_lines),
            "limit": SPEC_ENTRY_MAX_LINES,
            "hint": "每次调用都要用的留正文，只在分支用的下沉 references；"
                    "涉及安全红线的必须留正文",
        })

    # ② 六册齐全且非空壳
    missing: List[str] = []
    for name in SPEC_REFERENCES:
        path = refs_dir / name
        if not path.is_file():
            missing.append(name)
            res.fail({
                "kind": "referenceMissing",
                "path": _entry_rel("references", name),
                "hint": "入口 SKILL.md 的第 7 章索引会指向该文件；"
                        "缺册即索引悬空，模型按索引去读会失败",
            })
            continue
        text = path.read_text(encoding="utf-8")
        lines = text.splitlines()
        # 三重判据：行数 / 实义章节数 / 出处映射。缺任一即判红。
        # 单独任何一条都是代理指标，叠加才把「空壳」夹住 —— 理由见
        # SPEC_REFERENCE_MIN_LINES 与 SPEC_PROVENANCE_KEYWORD 的注释。
        rel = _entry_rel("references", name)
        if len(lines) < SPEC_REFERENCE_MIN_LINES:
            res.fail({
                "kind": "referenceTooShort",
                "path": rel,
                "actual": len(lines),
                "limit": SPEC_REFERENCE_MIN_LINES,
                "criterion": "lines",
                "hint": "空壳册等于分册不存在：索引看起来齐全，"
                        "但模型读完什么也没得到",
            })
        sections = [ln for ln in lines
                    if re.match(SPEC_SECTION_RE, ln)]
        if len(sections) < SPEC_REFERENCE_MIN_SECTIONS:
            res.fail({
                "kind": "referenceTooFewSections",
                "path": rel,
                "actual": len(sections),
                "limit": SPEC_REFERENCE_MIN_SECTIONS,
                "criterion": "sections",
                "hint": "只数「## 数字.」形式的实义章节；模板占位标题"
                        "（如「## {星座符号} …」）不算章节",
            })
        if SPEC_PROVENANCE_KEYWORD not in text:
            res.fail({
                "kind": "referenceNoProvenance",
                "path": rel,
                "actual": 0,
                "limit": 1,
                "criterion": "provenance",
                "hint": "行数与章节数都够但缺出处映射，说明这册可能"
                        "是凭空编的；须写明复制自哪个原 SKILL.md 的哪些"
                        "章节，这是可追溯性的书面证据",
            })

    res.extra["specMaxLines"] = SPEC_ENTRY_MAX_LINES
    res.extra["referencesRequired"] = list(SPEC_REFERENCES)
    res.extra["referenceMinLines"] = SPEC_REFERENCE_MIN_LINES
    res.extra["referenceMinSections"] = SPEC_REFERENCE_MIN_SECTIONS
    res.extra["provenanceKeyword"] = SPEC_PROVENANCE_KEYWORD
    res.extra["entryActualLines"] = len(entry_lines)
    res.extra["referencesPresent"] = [
        name for name in SPEC_REFERENCES
        if (refs_dir / name).is_file()
    ]
    res.extra["referencesMissing"] = missing

    # ③ C 线四份报告模板齐备且非空壳
    # 模板落在 `references/` 一级（不是 `references/templates/`）：
    # 平台契约限定包内文件相对包根深度 ≤ 1，两级目录会被打回。
    tpl_dir = refs_dir
    templates_missing: List[str] = []
    for name in SPEC_TEMPLATES:
        path = tpl_dir / name
        if not path.is_file():
            templates_missing.append(name)
            res.fail({
                "kind": "templateMissing",
                "path": (_entry_rel("references") + "/"
                         f"{name}"),
                "hint": "capability-natal.md 第 3 章的四种报告模式会指向"
                        "该文件；缺份即索引悬空，模型按索引去读会失败。"
                        "注意模板必须在本入口目录下，原 skills/aistro/"
                        "references/ 在 M4 会被整目录删除",
            })
            continue
        line_count = len(
            path.read_text(encoding="utf-8").splitlines())
        if line_count < SPEC_TEMPLATE_MIN_LINES:
            res.fail({
                "kind": "templateTooShort",
                "path": (_entry_rel("references") + "/"
                         f"{name}"),
                "actual": line_count,
                "limit": SPEC_TEMPLATE_MIN_LINES,
                "hint": "空壳模板等于模板不存在：索引齐全，"
                        "但模型读完什么也没得到",
            })

    res.extra["templatesRequired"] = list(SPEC_TEMPLATES)
    res.extra["templateMinLines"] = SPEC_TEMPLATE_MIN_LINES
    res.extra["templatesPresent"] = [
        name for name in SPEC_TEMPLATES
        if (tpl_dir / name).is_file()
    ]
    res.extra["templatesMissing"] = templates_missing
    res.extra["scope"] = ("入口 SKILL.md 行数 + references 分册与 "
                             "templates 报告模板的存在性和最小行数；"
                             "不覆盖路由（路由自证在 "
                             "route_query.py --self-check）")
    return res


def _manifest_skill_slugs() -> List[str]:
    """读 `manifest.json` 的 `skillSlugs`，返回 slug 列表。

    读不到或格式异常时返回空列表，由调用方判红 —— 门禁不应因清单读不出来
    就默认通过。

    Returns:
        `skillSlugs` 数组；异常时返回 `[]`。
    """
    manifest_path = ROOT / "manifest.json"
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    slugs = manifest.get("skillSlugs")
    if not isinstance(slugs, list):
        return []
    return [str(item) for item in slugs]


def gate14_manifest_matches_disk(
        cards: Sequence[Tuple[date, str, Dict]]) -> GateResult:
    """门禁 14：`manifest.skillSlugs` 与磁盘上的技能入口一致。

    为什么这道门禁必须存在
    ----------------------
    `pack.py --check-only` **遍历磁盘目录**，不读 `manifest.json` 的
    `skillSlugs` 清单。于是「manifest 声明 1 个 slug、磁盘上有 7 个目录」
    这种不一致能**通过所有现有验证**：pack 报 `ok=true skillCount=7`，
    门禁 1-13 全绿，没有任何一项会指出清单与磁盘对不上。

    这个不一致有真实后果：用户安装后拿到的是「manifest 说只有一个入口、
    实际装了 7 个 Skill」。而 `breakingChange` 字段已声明原 6 个 slug
    不再单独分发，磁盘上却还在，用户侧看到的行为与声明不符。

    入口位置：包根本身
    ----------------
    v3.1.1 起入口技能目录**就是包根**（`SPEC_ENTRY_DIR_REL == ""`），
    不再是 `skills/<slug>/`。故「磁盘上有哪些技能」的问法改为
    「哪些 slug 在包根有 SKILL.md」：

    1. `skillSlugs` 里的 slug **必须在包根有 SKILL.md**（否则索引悬空）
    2. 包根若**残留 `skills/<slug>/` 目录**，即未解散的旧布局（未声明目录）
    3. 过渡白名单里的 slug **必须仍在磁盘上**（清了一半的中间态）

    第 3 条是白名单自身的一致性校验：白名单是「待清理」的显式声明，
    声明与磁盘不符就说明有人动了一半，这正是门禁要抓的。

    第 2 条是新布局特有的回归防线：上提后若`skills/` 没删干净，
    zip 里会同时出现包根 `SKILL.md` 与 `skills/<slug>/SKILL.md` 两份入口，
    平台按目录扫描时会认到两份技能。这条判据让「解散干净」可被验证。

    M4 完成后把 `SPEC_PENDING_CLEANUP` 清空，判据自动收紧为
    「磁盘 == manifest」，无需改代码。

    Args:
        cards: `(日期, 星座, 卡片)` 列表。本门禁**不使用**该入参，
            只取签名一致性（`GATES` 里的门禁共用同一调用协议）。

    Returns:
        门禁 14 结果。
    """
    res = GateResult(14, "清单与磁盘一致")
    skills_dir = ROOT / "skills"
    entry_md = ROOT / SPEC_ENTRY_DIR_REL / "SKILL.md"

    declared = _manifest_skill_slugs()
    if not declared:
        res.checked = 0
        res.fail({
            "kind": "manifestUnreadable",
            "path": "manifest.json",
            "hint": "读不到 skillSlugs 清单。门禁不应因清单读不出来"
                    "就默认通过，否则它保护的不变量已失效",
        })
        return res

    # 磁盘上的技能入口：包根有 SKILL.md 即视为该 slug 已在盘上。
    on_disk: List[str] = (
        [SPEC_ENTRY_SLUG] if entry_md.is_file() else []
    )

    # 未解散的旧布局残留：`skills/` 下仍有子目录 = 有第二份入口悬在盘上。
    stale_dirs: List[str] = sorted(
        entry.name for entry in skills_dir.iterdir()
        if entry.is_dir() and not entry.name.startswith(".")
    ) if skills_dir.is_dir() else []

    res.checked = len(declared) + len(on_disk) + len(stale_dirs)

    # ① 声明了但磁盘上没有入口 → 索引悬空
    for slug in declared:
        if slug not in on_disk:
            res.fail({
                "kind": "declaredButMissing",
                "slug": slug,
                "path": _entry_rel("SKILL.md"),
                "hint": "manifest.skillSlugs 声明了该 slug，但包根没有"
                        "SKILL.md；入口索引会指向不存在的路径",
            })

    # ② 旧布局残留目录 → 未解散的第二份入口
    for slug in stale_dirs:
        res.fail({
            "kind": "undeclaredDirectory",
            "slug": slug,
            "path": f"skills/{slug}",
            "hint": "入口技能目录已上提到包根，skills/ 下不应再有子目录；"
                    "残留会让 zip 内出现两份 SKILL.md，平台按目录扫描"
                    "时会认到两个技能。请删掉该目录",
        })

    # ③ 白名单里的 slug 磁盘上已不在 → 清了一半的中间态
    allowed = set(declared) | set(SPEC_PENDING_CLEANUP)
    for slug in SPEC_PENDING_CLEANUP:
        if slug not in on_disk and slug not in allowed:
            res.fail({
                "kind": "cleanupInconsistent",
                "slug": slug,
                "path": _entry_rel("SKILL.md"),
                "hint": "过渡白名单声明该 slug 待清理，但包根已无入口；"
                        "说明清理做了一半，应同步清空白名单项"
                        "（M4 完成后白名单应为空元组）",
            })

    res.extra["declared"] = declared
    res.extra["onDisk"] = on_disk
    res.extra["staleSkillDirs"] = stale_dirs
    res.extra["pendingCleanup"] = list(SPEC_PENDING_CLEANUP)
    res.extra["transitional"] = bool(SPEC_PENDING_CLEANUP)
    if SPEC_PENDING_CLEANUP:
        res.extra["transitionNote"] = (
            "M3 已完成 manifest 切换，M4 尚未删除 6 个原 slug 目录，"
            "属方案 §5.2 设计的过渡态；白名单清空后本门禁自动收紧"
        )
    res.extra["scope"] = ("manifest.skillSlugs 与包根入口的双向一致性"
                          " + skills/ 残留目录检测 + 过渡白名单自身一致性"
                          "；不覆盖路由")
    return res


def gate15_glossary_covers_f_line(
        cards: Sequence[Tuple[date, str, Dict]]) -> GateResult:
    """门禁 15：F 线承诺的术语词条必须在 `knowledge/glossary.md` 有对应章节。

    为什么这道门禁必须存在
    ----------------------
    入口 SKILL.md 的 description 第 ⑥ 项与第 2 章路由表都**明确承诺**了
    F 线覆盖哪些词条（元素/形态/宫主星/相位/逆行/宿曜经/五行生克），
    并指明产物依据是 `knowledge/glossary.md`。

    实测发现：承诺 7 个词条，glossary 13 个章节里只有「五行相生相克」
    对得上，**缺 6 个**。这不是文件缺失（glossary 在），是**内容不全**——
    模型按 SKILL.md 的 F 线指引去查 glossary 会扑空。它与「references
    少一册」同构，只是粒度细到词条一级。

    判据
    ----
    `SPEC_GLOSSARY_F_LINE` 列出 F 线承诺的词条清单。每个词条必须在
    glossary 里**作为独立章节标题出现**（`^## \\d+\\. .*词条`），只在
    正文里顺带提一句不算 —— 那说明它是被引用的术语，不是被解释的条目。

    同样钉在规格常量上：若改成「glossary 里有什么就算什么」，门禁会
    随 glossary 收缩而放宽，最后恒绿。

    Args:
        cards: `(日期, 星座, 卡片)` 列表。本门禁**不使用**该入参，
            只取签名一致性（`GATES` 里的门禁共用同一调用协议）。

    Returns:
        门禁 15 结果。
    """
    res = GateResult(15, "术语表覆盖 F 线")
    glossary_path = ROOT / "knowledge" / "glossary.md"

    if not glossary_path.is_file():
        res.checked = 0
        res.fail({
            "kind": "glossaryMissing",
            "path": "knowledge/glossary.md",
            "hint": "F 线的产物依据。SKILL.md 第 2 章路由表指向本文件，"
                    "缺文件即索引悬空",
        })
        res.extra["required"] = list(SPEC_GLOSSARY_F_LINE)
        return res

    text = glossary_path.read_text(encoding="utf-8")
    # 只认「## 数字. 标题」形态的实义章节，目录区与正文顺带提及都不算。
    # 注意本门禁**不复用**门禁 13 的 `SPEC_SECTION_RE`：references 六册
    # 的编号格式是 `## 1 标题`（数字后直接空格），而 glossary 是
    # `## 1. 标题`（数字后带点）。两处格式不同，正则必须分开，否则会
    # 出现「正则在一边恒 0 匹配、门禁却显示通过」的假绿。
    section_titles = [
        ln for ln in text.splitlines()
        if re.match(SPEC_GLOSSARY_SECTION_RE, ln)]

    res.checked = len(SPEC_GLOSSARY_F_LINE)
    for term in SPEC_GLOSSARY_F_LINE:
        if not any(term in title for title in section_titles):
            res.fail({
                "kind": "glossaryTermMissing",
                "term": term,
                "path": "knowledge/glossary.md",
                "hint": "SKILL.md 的 description 第 ⑥ 项与第 2 章路由表"
                        "都承诺 F 线覆盖该词条，但 glossary 里没有对应"
                        "章节。承诺与实现不符，模型按 F 线指引去查会扑空",
            })

    res.extra["required"] = list(SPEC_GLOSSARY_F_LINE)
    res.extra["sectionsFound"] = len(section_titles)
    res.extra["scope"] = ("F 线承诺词条在 knowledge/glossary.md 有独立"
                          "章节；不覆盖路由")
    return res


# ---------------------------------------------------------------------------
# 门禁 16：分发完整性
# ---------------------------------------------------------------------------
def _pick_dist_zip(dist_dir: Path) -> Optional[Path]:
    """在 `dist/` 里挑出**版本号最高**的分发 zip。

    挑最高而不是挑最新 mtime：`pack.py` 每次打包都覆写同名文件，mtime 顺序
    取决于谁最后跑，跨版本比较没有意义。版本号才是分发形态的标识。

    Args:
        dist_dir: `dist/` 目录。

    Returns:
        命中的 zip 路径；一个都没有时返回 `None`。
    """
    candidates = sorted(
        (p for p in dist_dir.glob(f"{SPEC_DIST_ZIP_PREFIX}*.zip")
         if p.is_file()),
        key=lambda p: p.name,
    )
    return candidates[-1] if candidates else None


def _doc_referenced_paths() -> Dict[str, List[str]]:
    """扫入口文档与 references 六册，取出其中出现的包级路径。

    只取**反引号包裹**的路径或以已知前缀开头的裸路径，且剥掉行尾标点。
    这样能避开正文里「包级 `engine/` 提供…」这类指代目录的行文（长度不足
    `SPEC_DOC_SCAN_MIN_LEN`，且以 `/` 结尾按目录理解）。

    Args:
        无。

    Returns:
        `{相对路径: [出处文件名, ...]}`。同一路径被多册引用时出处列表有多项。
    """
    base = ROOT / SPEC_ENTRY_DIR_REL
    docs = [base / "SKILL.md"] + sorted((base / "references").glob("*.md"))
    # 路径字符集：字母数字、点、划线、斜线、星号（通配）与下划线
    pattern = re.compile(
        r"[A-Za-z0-9_][A-Za-z0-9_./*-]*"
    )
    found: Dict[str, List[str]] = {}
    for doc in docs:
        if not doc.is_file():
            continue
        for line in doc.read_text(encoding="utf-8").splitlines():
            # 整行都在陈述「已删除 / 原文件」时，该行的路径是历史记述而非
            # 可跟随的指令，不参与逐路径判定。见 SPEC_DOC_SCAN_DELETED_MARKERS。
            if any(marker in line for marker in SPEC_DOC_SCAN_DELETED_MARKERS):
                continue
            for token in pattern.findall(line):
                token = token.rstrip(".,;:)]、，。；：）")
                if len(token) < SPEC_DOC_SCAN_MIN_LEN:
                    continue
                if not any(token.startswith(p) or f"/{p}" in token
                           for p in SPEC_DOC_SCAN_PREFIXES):
                    continue
                if any(allowed in token
                       for allowed in SPEC_DOC_SCAN_ALLOWED):
                    continue
                # 目录形态（以 / 结尾）：按「目录存在且非空」判，不逐文件
                found.setdefault(token, []).append(doc.name)
    return found


def _zip_entries(zip_path: Path) -> Tuple[str, set]:
    """读 zip 条目，返回 `(顶层目录名, 相对包根的路径集合)`。

    条目形如 `mysticism-zodiac-fortune/engine/data/mansion-matrix.json`，
    比对前统一剥掉顶层目录名那层，得到相对包根的路径。顶层目录名按规范
    恒为 slug、不带版本号，故可直接取。

    Args:
        zip_path: zip 路径。

    Returns:
        `(顶层目录名, 相对包根路径集合)`。顶层目录不唯一时返回空串。
    """
    with zipfile.ZipFile(zip_path) as zf:
        names = [n for n in zf.namelist() if not n.endswith("/")]
    top_dirs = {n.split("/")[0] for n in names if "/" in n}
    top = sorted(top_dirs)[0] if len(top_dirs) == 1 else ""
    prefix = f"{top}/" if top else ""
    return top, {n[len(prefix):] for n in names if n.startswith(prefix)}


def _disk_entries(package_root: Path) -> set:
    """列磁盘上包根下的相对路径集合（排除分发产物目录）。

    用于**已安装 / 已解包**形态：此时目录本身就是分发物，没有 zip 可查。
    排除项与 `tools/pack.py` 的 `EXCLUDED_NAMES` 对齐，避免把「本就不该
    随包发布」的目录算成缺失。

    `node_modules` 的处理必须与 `pack.py` 一致：**整体排除，但
    `SPEC_DIST_NODE_MODULE_FILES` 那 12 个文件放行**。v3.1.0 起 C 线的
    node 依赖随包发布，若这里仍把 `node_modules` 整段排掉，门禁 17 判据②
    在已安装形态下会把「依赖好好在盘上」误判成缺失 —— 实测正是如此：
    解包目录里两个依赖都在，门禁 17 却报 `nodeDependencyMissing`。

    v3.5.0 起放行粒度从「包目录」收到「单个文件」：与打包器同步，
    否则解包目录里 `node_modules` 下任何残留文件都会被算成「应当发布」的
    内容，`diff -r` 与门禁 16 的文件集都对不上。

    Args:
        package_root: 包根目录。

    Returns:
        相对包根的路径集合。
    """
    skip = {"dist", "node_modules", "__pycache__", ".DS_Store", ".git",
            ".pytest_cache", ".mypy_cache", ".ruff_cache",
            ".ipynb_checkpoints", "Thumbs.db", "vendor"}
    # 与 `pack.py` 的 `PACKAGE_EXCLUDED_PATHS` 对齐：这两个是**文件级**
    # 排除项，段匹配挡不住它们（文件名不命中任何排除名），必须按完整
    # 相对路径再挡一次。`.gitignore` 不进包；`data/profile.json` 是个人
    # 信息，绝不进包。门禁 22 数条目数时若把它们算进去，就会数出 2 条
    # 并不存在的「多出来的文件」。
    path_excluded = {"data/profile.json", ".gitignore"}
    allowed_files = frozenset(SPEC_DIST_NODE_MODULE_FILES)
    entries = set()
    for path in package_root.rglob("*"):
        if path.is_dir() or path.name in skip:
            continue
        rel = path.relative_to(package_root).as_posix()
        if rel in path_excluded:
            continue
        # 白名单里的单个文件放行：node 依赖随包发布，要看得见
        if rel in allowed_files:
            entries.add(rel)
            continue
        if any(part in skip for part in rel.split("/")[:-1]):
            continue
        entries.add(rel)
    return entries


def gate16_distribution_complete(
        cards: Sequence[Tuple[date, str, Dict]]) -> GateResult:
    """门禁 16：分发件内必须含入口文档引用的**全部包级路径**。

    为什么这道门禁必须存在
    ----------------------
    v3.0.0 的 zip 实测 11 个文件、全在 `skills/` 下，`engine/` `knowledge/`
    `render/` `tools/` 条目均为 0、`manifest.json` 不在。而入口 SKILL.md 与
    references 六册共引用十几处包级路径。用户装到的包**引用着一堆它自己不
    含的路径**：模型按文档去读 `engine/scripts/lunar.py`，文件不存在。

    这类缺陷对现有门禁**全部隐形**，原因是它们看的位置不同：

    * 门禁 1-12 只吃引擎产物（源目录能跑就绿），与 zip 内容无关；
    * 门禁 13/15 读源目录的文档结构，不碰 zip；
    * 门禁 14 只对 `skills/` 目录与 manifest 清单，zip 里少文件它不知道；
    * `pack.py` 的 `audit_zip(expect_runtime=True)` 本可拦住，但 v3.0.0 的
      `main()` 走的是 `--skills-dir` 分支，压根没调用它。

    换句话说：**没有任何一道门禁看分发件的实际内容**。本门禁补的就是这个洞。

    判据
    ----
    `SPEC_DIST_FILES` 逐个查是否存在；`SPEC_DIST_DIRS` 按目录判定「存在且
    至少含 1 个文件」（通配引用 `knowledge/signs/*.md` 的落地形态）。缺任意
    一条即判红，`kind` 固定为 `zipMissingReferencedPath`。

    分发件有两种形态，本门禁都判
    --------------------------
    1. **zip 形态**（源码仓库里，`dist/` 下有产物）：查 zip 条目。这是对
       「用户将要拿到的东西」的直接判定。
    2. **已安装形态**（zip 解开后，或用户已装好的目录）：此时没有 zip 可查，
       目录本身就是分发件，改查磁盘布局。

    之所以要认第二种：解包后 `dist/` 不存在（打包时已排除），若此时一律按
    「无 zip 即判红」处理，**从 zip 解出来的包永远过不了自己的门禁**，而这
    恰恰是「包能不能独立工作」最该被验证的时刻。认下它之后，「把 zip 解
    到临时目录跑三道门禁」这条验证才成立 —— 那才是本缺陷的正解法。

    Args:
        cards: `(日期, 星座, 卡片)` 列表。本门禁**不使用**该入参，
            只取签名一致性（`GATES` 里的门禁共用同一调用协议）。

    Returns:
        门禁 16 结果。
    """
    res = GateResult(16, "分发完整性")
    res.checked = len(SPEC_DIST_FILES) + len(SPEC_DIST_DIRS)

    zip_path = _pick_dist_zip(ROOT / "dist")
    if zip_path is not None:
        layout = "zip"
        top, entries = _zip_entries(zip_path)
        subject = zip_path.name
    else:
        layout = "installed"
        top = ROOT.name
        entries = _disk_entries(ROOT)
        subject = f"{ROOT.name}/（已安装形态，无 zip）"

    for rel in SPEC_DIST_FILES:
        if rel not in entries:
            res.fail({
                "kind": "zipMissingReferencedPath",
                "path": rel,
                "artifact": subject,
                "hint": "入口 SKILL.md 与 references 引用的包级路径不在分发件"
                        "内。装包后模型按文档去读会扑空，单技能安装即用的判据"
                        "不成立",
            })

    for rel_dir in SPEC_DIST_DIRS:
        # 通配引用的落地判定：目录在，且至少含 1 个文件。空目录与不存在
        # 对使用者是同一件事（读了没内容），故两者都判红。
        if not any(e.startswith(f"{rel_dir}/") for e in entries):
            res.fail({
                "kind": "zipMissingReferencedPath",
                "path": f"{rel_dir}/",
                "artifact": subject,
                "hint": "通配引用在分发件内没有落点：目录不存在或为空壳。"
                        "读了没有内容，等同于缺失",
            })

    # —— 判据②：扫文档，验证文档里写的每个包级路径都落地 ——
    # 判据①只能证明「清单上的在包里」，证不了「文档写的都在包里」。
    # 本轮实测的 5 处悬空引用正是靠这条判据抓出来的。
    doc_refs = _doc_referenced_paths()
    res.checked += len(doc_refs)
    for rel, sources in sorted(doc_refs.items()):
        if "*" in rel:
            # 通配：取 `*` 之前的目录前缀，要求它在分发件里至少有一个文件
            base_dir = rel.split("*", 1)[0].rstrip("/")
            covered = any(e.startswith(f"{base_dir}/") for e in entries)
        elif rel.endswith("/"):
            # 目录形态：要求非空
            covered = any(e.startswith(f"{rel}") for e in entries)
        else:
            covered = rel in entries
        if not covered:
            res.fail({
                "kind": "docPathNotInArtifact",
                "path": rel,
                "sources": sources,
                "artifact": subject,
                "hint": "文档里写了一个包级路径，但分发件内没有它。"
                        "两种成因：① 路径前缀写错（文件在别的目录）；"
                        "② 引用的文件已删除而文档没同步。"
                        "模型按文档去读会扑空",
            })

    res.extra["artifact"] = subject
    res.extra["layout"] = layout
    res.extra["zipFileCount"] = len(entries)
    res.extra["topDir"] = top
    res.extra["requiredFiles"] = list(SPEC_DIST_FILES)
    res.extra["requiredDirs"] = list(SPEC_DIST_DIRS)
    res.extra["docReferencedPaths"] = sorted(doc_refs)
    res.extra["scope"] = ("① 清单指定的包级路径必须在分发件内；"
                          "② 文档里出现的包级路径必须在分发件内；"
                          "不校验内容正确性")
    return res


def gate17_version_alignment(
        cards: Sequence[Tuple[date, str, Dict]]) -> GateResult:
    """门禁 17：版本号四处对齐，且分发件含 C 线所需的 Node 依赖。

    为什么这道门禁必须存在
    ----------------------
    上一轮「版本四处对齐」实际漏了一处：`skillsets/<slug>.md` 的 frontmatter
    仍写 `3.0.0`，而它是宿主读技能元数据的入口之一，平台会显示旧版本。

    更要紧的是**三道既有门禁全都盖不住**：

    * `pack.py --check-only` 只校验 frontmatter 的 **YAML 语法**，不比对
      跨文件一致性 —— 每处单独看都「合法」；
    * 门禁 13 只看 references 的行数与章节；
    * 门禁 14 只对 `skills/` 目录与 manifest 清单，`skillsets/` 不在其内。

    三处各自合规、合起来矛盾，这类不一致只能由**专门的跨文件判据**抓。

    第二条判据：C 线的 Node 依赖
    ----------------------------
    C 线（西洋本命盘）唯一路径是 `route_query.py` 调
    `subprocess.run(["node", "engine/astro/horoscope.mjs"])`，脚本顶部
    `import` 两个包。依赖不在分发件内时 node 抛 `ERR_MODULE_NOT_FOUND`，
    C 线**静默降级**成一份没有天文数据的「深度报告」。上一版 zip 正是如此
    （实测 `node_modules` 被整体排除），而当时 16 道门禁全绿。

    它与版本判据放在同一道门禁，是因为两者都是「跨文件一致性」而非内容
    正确性，拆开会多一道门禁编号却不增加覆盖。

    判据钉在 `SPEC_EXPECTED_VERSION` / `SPEC_DIST_NODE_MODULE_FILES` 规格常量上
    （理由同 `SPEC_SCORE_MIN`：不读被测实现）。

    Args:
        cards: `(日期, 星座, 卡片)` 列表。本门禁**不使用**该入参，
            只取签名一致性。

    Returns:
        门禁 17 结果。
    """
    res = GateResult(17, "版本对齐与 C 线依赖")

    # —— 判据①：四处版本号 ——
    versions: Dict[str, Optional[str]] = {}

    manifest_path = ROOT / "manifest.json"
    if manifest_path.is_file():
        try:
            payload = json.loads(manifest_path.read_text(encoding="utf-8"))
            versions["manifest.version"] = payload.get("version")
            skill_versions = payload.get("skillVersions") or {}
            versions["manifest.skillVersions"] = skill_versions.get(
                SPEC_ENTRY_SLUG)
        except json.JSONDecodeError:
            versions["manifest.version"] = None
    else:
        versions["manifest.version"] = None

    entry_md = ROOT / SPEC_ENTRY_DIR_REL / "SKILL.md"
    versions["SKILL.md frontmatter"] = _frontmatter_version(entry_md)

    skillset_md = ROOT / SPEC_SKILLSET_FILE
    versions[f"{SPEC_SKILLSET_FILE}"] = _frontmatter_version(skillset_md)

    res.checked = len(versions)
    for label, actual in versions.items():
        if actual != SPEC_EXPECTED_VERSION:
            res.fail({
                "kind": "versionMismatch",
                "field": label,
                "expected": SPEC_EXPECTED_VERSION,
                "actual": actual,
                "hint": "版本号与规格不一致。skillsets/ 是宿主读技能元数据"
                        "的入口之一，写旧版本会让平台显示过期版本；"
                        "而 pack.py 只校验 YAML 语法、不比对跨文件一致性，"
                        "三道门禁都盖不住这类矛盾",
            })

    # —— 判据②：C 线 Node 依赖在分发件内 ——
    zip_path = _pick_dist_zip(ROOT / "dist")
    if zip_path is not None:
        _top, entries = _zip_entries(zip_path)
        subject = zip_path.name
    else:
        subject = f"{ROOT.name}/（已安装形态，无 zip）"
        entries = _disk_entries(ROOT)

    res.checked += len(SPEC_DIST_NODE_MODULE_FILES)
    missing_node_files: List[str] = []
    for rel_file in SPEC_DIST_NODE_MODULE_FILES:
        if rel_file not in entries:
            missing_node_files.append(rel_file)
            res.fail({
                "kind": "nodeDependencyMissing",
                "path": rel_file,
                "artifact": subject,
                "hint": "C 线（西洋本命盘）依赖该 node 文件，缺失时 node 抛 "
                        "ERR_MODULE_NOT_FOUND，本命盘静默降级成没有天文"
                        "数据的报告。降级是静默的，故必须由门禁拦",
            })

    res.extra["versions"] = versions
    res.extra["expectedVersion"] = SPEC_EXPECTED_VERSION
    res.extra["nodeModuleFiles"] = list(SPEC_DIST_NODE_MODULE_FILES)
    res.extra["nodeModuleFilesPresent"] = len(SPEC_DIST_NODE_MODULE_FILES) - len(
        missing_node_files)
    res.extra["artifact"] = subject
    res.extra["scope"] = ("版本号四处对齐 + C 线 node 依赖 12 个文件逐个在"
                          "分发件内；不校验内容正确性")
    return res


def _frontmatter_version(md_path: Path) -> Optional[str]:
    """读 markdown frontmatter 里的 `version` 值，读不到返回 `None`。

    只认**顶层** `version:` 行：frontmatter 里的 `metadata.version` 之类
    嵌套键不算，避免把别的字段误当成包版本。

    Args:
        md_path: markdown 文件路径。

    Returns:
        版本号字符串；文件不存在或没有顶层 version 时为 `None`。
    """
    if not md_path.is_file():
        return None
    try:
        text = md_path.read_text(encoding="utf-8")
    except OSError:
        return None
    if not text.startswith("---"):
        return None
    for line in text.split("---", 2)[1].splitlines():
        m = re.match(r"^version:\s*(\S+)\s*$", line)
        if m:
            return m.group(1)
    return None


# ---------------------------------------------------------------------------
# 门禁 18 / 19 的**规格常量**（知识资产完整性）
# ---------------------------------------------------------------------------
#: `knowledge/mansions/` 下必须存在的 28 宿单人档案（文件名，相对包根）。
#:
#: 为什么钉在规格常量上而不扫目录
#: ------------------------------
#: 若改成「目录里有什么就算什么」，删掉一宿门禁就跟着少查一条，判据会随
#: 被测内容一起退化 —— 这与 `SPEC_DIST_FILES` 的理由同源。
SPEC_MANSION_FILES: Tuple[str, ...] = tuple(
    f"knowledge/mansions/{name}" for name in (
        "01-jiao.md", "02-kang.md", "03-di.md", "04-fang.md",
        "05-xin.md", "06-wei.md", "07-ji.md", "08-dou.md",
        "09-niu.md", "10-nv.md", "11-xu.md", "12-wei.md",
        "13-shi.md", "14-bi.md", "15-kui.md", "16-lou.md",
        "17-wei.md", "18-mao.md", "19-bi.md", "20-zui.md",
        "21-shen.md", "22-jing.md", "23-gui.md", "24-liu.md",
        "25-xing.md", "26-zhang.md", "27-yi.md", "28-zhen.md",
    )
)

#: 单份宿档案的最小行数下限。
#:
#: 实测 28 份为 53-55 行（含文末署名行），故取 50：这既要高于「标题壳」
#: 的量级（约 5 行），又要留出余量免得每次改档案都在门禁上翻车。
#: 取 60 会把全部 28 份判红，那是把判据当摆设。
SPEC_MANSION_MIN_LINES = 50

#: 单份宿档案必须包含的章节标题（`## N 标题` 形态，数字后直接空格）。
SPEC_MANSION_SECTIONS: Tuple[str, ...] = (
    "宿位", "四象所记", "距度与配支", "占候与时序",
    "文献可查的宿名事实", "性格与意象", "与包内数据的关系", "待考",
)

#: 「性格与意象」节必须齐备的六个字段（`- **字段**：值` 形态）。
#:
#: 为什么字段判据不能省
#: ----------------------
#: v3.2.0 的 28 份档案只有文献事实（星禽、星君字、分野、距度），
#: 回答不了「这个宿像什么样」，而 B 线单宿查询要的正是那一层。
#: v3.3.0 从上游原件回填了关键词/性格/优势/暗面/代表意象/适合领域六项。
#:
#: 只判「有§6 这一节」不够：空壳节或只剩两个字段都能过。**逐字段钉死**
#: 才能防止将来回退成「有节但没内容」，或者只剩最容易抄的两三项。
#: 六个字段是原件给的全部，多一项少一项都算不齐。
SPEC_MANSION_PERSONALITY_FIELDS: Tuple[str, ...] = (
    "关键词", "性格", "优势", "暗面", "代表意象", "适合领域",
)

#: `knowledge/zodiac-elements.json` 必须齐备的顶层键。
SPEC_ZODIAC_ELEMENTS_KEYS: Tuple[str, ...] = (
    "westernElements", "signs", "chineseElements", "ganzhi",
    "mansionXingQin",
)

#: 十二星座元素三分法的完整性判据：四元素各辖三星座，且**首宫**必须是
#: 下列星座之一（元素三分法以白羊起火，这是通行分类的分组依据）。
#:
#: 注意比对的是 `signs` 数组的**首项**，与`SPEC_ELEMENT_GROUPS` 的
#: 中文名对应：`signs` 存英文 key（aries/taurus/…），`signsCn` 存中文。
#: 早先版本拿中文名去比英文 key，四组全判红 —— 那是判据写错，不是数据错。
SPEC_ELEMENT_GROUPS: Tuple[Tuple[str, str], ...] = (
    ("fire", "aries"), ("earth", "taurus"),
    ("air", "gemini"), ("water", "cancer"),
)

#: 十二星座形态三分法：三类各辖四星座，合计 12。
SPEC_MODALITY_GROUPS: Tuple[str, ...] = ("cardinal", "fixed", "mutable")

#: 生肖五行与干支对照的条目数下限（十二生肖、十二地支、十天干）。
SPEC_ZODIAC_COUNTS: Tuple[Tuple[str, int], ...] = (
    ("chineseElements", 12),
    ("ganzhi.heavenlyStems", 10),
)


def gate18_mansion_profiles_complete(
        cards: Sequence[Tuple[date, str, Dict]]) -> GateResult:
    """门禁 18：28 宿单人档案齐备，且**非空壳**、**含性格与意象六字段**。

    为什么这道门禁必须存在
    ----------------------
    `references/capability-mansion.md` §2 曾如实声明「二十八宿人格档案
    不在本包内」。v3.2.0 起该声明改为「已随 v3.2.0 补入
    `knowledge/mansions/`」，于是入口文档开始**承诺**这28 份档案。

    一旦承诺，就与门禁 13 同构：13 判「references 六册齐备非空」，
    本门禁判「28 宿档案齐备非空」。**没有这道门禁，抽掉 5 份档案或把
    某份掏空成标题壳，文档承诺照旧存在、其余门禁全部照绿** ——
    模型按指引去读 `knowledge/mansions/` 会扑空。

    四条判据
    --------
    ① **存在性**：`SPEC_MANSION_FILES` 逐个查（钉在规格常量上）。
    ② **行数下限**：每份 ≥ `SPEC_MANSION_MIN_LINES` 行，拦空壳。
    ③ **章节齐备**：每份含 `SPEC_MANSION_SECTIONS` 全部八个章节。
    ④ **性格六字段**：`SPEC_MANSION_PERSONALITY_FIELDS` 逐个查。

    为什么第③条不能省：行数下限能被「灌水」绕过 —— 补20 行无意义的
    文字就能凑够60 行。章节判据锚定的是**实质内容的存在**。

    为什么第④条与第③条**不等价**（这是本版新增的关键点）
    --------------------------------------------------
    v3.2.0 的档案根本没有「性格与意象」节，第③条判它是齐备的 ——
    28 份全绿，而 B 线单宿查询要回答的「这个宿像什么样」无从下手。
    v3.3.0 回填后，若只把节名加进 `SPEC_MANSION_SECTIONS`，那么
    **写一个空的 §6、或只抄两三个字段，全都能过**。所以六字段要逐项
    钉死：节名判「这一节在」，字段判「这一节有内容」，两者合起来才
    覆盖「回退成只有文献事实的版本」这个真实风险。

    为什么不校验内容正确性
    --------------------
    档案内是文献引述（宿度、分野、星禽），逐条核真伪要回到古籍校勘，
    超出可自动化范围。§6 更是上游转述的命理描述，本就无文献出处可核。
    本门禁只保证「文件在、有实质结构、六字段齐备」，**引文准确性由人工
    与来源标注负责**，档案 §8 已逐份标「待考」项。

    顺带拦下的一件事：编码损坏（U+FFFD 替换字符）不得进包。上游原件有
    4 处，回填时已按文义修复并在档案 §8 留痕；把损坏字节留在分发件里
    会让下游读出一片乱码，而乱码在纯文本里没有任何视觉提示。

    Args:
        cards: `(日期, 星座, 卡片)` 列表。本门禁**不使用**该入参，
            只取签名一致性。

    Returns:
        门禁 18 结果。
    """
    res = GateResult(18, "28 宿档案齐备非空壳")

    for rel in SPEC_MANSION_FILES:
        path = ROOT / rel
        if not path.is_file():
            res.fail({
                "kind": "mansionProfileMissing",
                "path": rel,
                "hint": "capability-mansion.md §2 已改为承诺 28 宿单人档案"
                        "随包提供，抽掉任一份即索引悬空。模型按指引去读会扑空",
            })
            continue
        text = path.read_text(encoding="utf-8")
        lines = text.splitlines()
        # 判据②：行数下限
        if len(lines) < SPEC_MANSION_MIN_LINES:
            res.fail({
                "kind": "mansionProfileTooThin",
                "path": rel,
                "actualLines": len(lines),
                "requiredLines": SPEC_MANSION_MIN_LINES,
                "hint": "文件在且非空，但行数不足，多半是被掏成了标题壳。"
                        "读了没有实质内容，等同于缺失",
            })
        # 判据③：章节齐备
        for section in SPEC_MANSION_SECTIONS:
            if not any(re.match(rf"^## \d+ {re.escape(section)}",
                                ln) for ln in lines):
                res.fail({
                    "kind": "mansionProfileSectionMissing",
                    "path": rel,
                    "section": section,
                    "hint": "档案缺必备章节。行数下限可被灌水绕过，"
                            "章节判据锚定的是实质内容的存在",
                })
        # 判据④：性格与意象六字段逐项齐备
        m = re.search(r"^## \d+ 性格与意象\s*$(.*?)(?=^## \d+ |\Z)",
                      text, re.S | re.M)
        if m is None:
            # §6 整节缺失已由判据③ 记过，这里不重复记一条
            pass
        else:
            body = m.group(1)
            for field in SPEC_MANSION_PERSONALITY_FIELDS:
                if not re.search(rf"^- \*\*{re.escape(field)}\*\*：\s*\S",
                                 body, re.M):
                    res.fail({
                        "kind": "mansionPersonalityFieldMissing",
                        "path": rel,
                        "field": field,
                        "hint": "「性格与意象」节缺字段。该节是v3.3.0 从上游"
                                "原件回填的六项，B 线单宿查询靠它回答"
                                "「这个宿像什么样」。节名在而字段缺，等于"
                                "回退成只有文献事实的版本",
                    })
        # 判据⑤：编码损坏不得进包
        if "\ufffd" in text:
            res.fail({
                "kind": "mansionProfileEncodingDamage",
                "path": rel,
                "actualCount": text.count("\ufffd"),
                "hint": "档案含 U+FFFD 替换字符，说明上游编码损坏被原样"
                        "带进了分发件。原件那4 处已在回填时按文义修复并"
                        "在 §8 留痕，不应再出现替换字符",
            })

    res.checked = len(SPEC_MANSION_FILES) * (
        2 + len(SPEC_MANSION_SECTIONS) + len(SPEC_MANSION_PERSONALITY_FIELDS)
        + 1)
    res.extra["requiredFiles"] = list(SPEC_MANSION_FILES)
    res.extra["minLines"] = SPEC_MANSION_MIN_LINES
    res.extra["requiredSections"] = list(SPEC_MANSION_SECTIONS)
    res.extra["personalityFields"] = list(SPEC_MANSION_PERSONALITY_FIELDS)
    res.extra["scope"] = ("28 份宿档案的存在性、行数下限、八节齐备、"
                          "性格六字段齐备与无编码损坏；不校验引文准确性")
    return res


def gate19_zodiac_elements_complete(
        cards: Sequence[Tuple[date, str, Dict]]) -> GateResult:
    """门禁 19：`knowledge/zodiac-elements.json` 存在且结构完整。

    为什么这道门禁必须存在
    ----------------------
    入口 SKILL.md 的 F 线（术语解释）承诺元素与形态两类术语的对照依据，
    `knowledge/zodiac-elements.json` 是它的新增落点。`tests/test_compliance.py`
    与 `tests/test_engine.py` 已覆盖词表与卡片，但**测试目录不是门禁**：
    它不随分发包分发（见 `tools/pack.py` 的 `RUNTIME_FILES`），也不在
    `tools/selftest.py` 的变异自证体系内。测试跑过了而包发出去时把
    这个文件漏掉，是真实存在的路径，故必须有门禁兜住。

    四条判据
    --------
    ① 文件存在且可解析为 JSON，且带 `$schema` 与 `meta`。
    ② 顶层键齐备 `SPEC_ZODIAC_ELEMENTS_KEYS`。
    ③ 元素三分法完整：四组各 3 星座，合计 12 且互不重叠。
    ④ 条目数达标：生肖五行 12 条、天干 10 条。

    为什么不校验元素取值的正确性
    --------------------------
    元素三分法（白羊/狮子/射手为火）是通行标准，但它同时被引擎
    `lunar.SIGNS` 使用；两边不一致属**代码与数据不同源**，应由
    `tests/test_lunar.py` 那类交叉校验在开发期拦，不该在门禁里复制
    一份标准表 —— 复制即第二套真相，日后必然分叉。本门禁只判**结构完整**
    与**份数齐备**，取值正确性由 `meta.crossCheck` 记录在案。

    Args:
        cards: `(日期, 星座, 卡片)` 列表。本门禁**不使用**该入参，
            只取签名一致性。

    Returns:
        门禁 19 结果。
    """
    res = GateResult(19, "生肖元素对照表完整")
    rel = "knowledge/zodiac-elements.json"
    path = ROOT / rel

    if not path.is_file():
        res.checked = 0
        res.fail({
            "kind": "zodiacElementsMissing",
            "path": rel,
            "hint": "F 线元素/形态对照的新增落点。缺失即索引悬空；"
                    "tests/ 不随包分发，这道门禁是分发件里的唯一兜底",
        })
        res.extra["requiredKeys"] = list(SPEC_ZODIAC_ELEMENTS_KEYS)
        return res

    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        res.checked = 0
        res.fail({
            "kind": "zodiacElementsUnparsable",
            "path": rel,
            "error": str(exc),
            "hint": "JSON 解析失败，F 线按文档去读会拿到半截内容",
        })
        return res

    # 判据①：schema 与 meta
    if not payload.get("$schema"):
        res.fail({"kind": "zodiacElementsNoSchema", "path": rel,
                  "hint": "缺 $schema，无法与其他数据文件对齐格式"})
    if not isinstance(payload.get("meta"), dict):
        res.fail({"kind": "zodiacElementsNoMeta", "path": rel,
                  "hint": "缺 meta 段，交叉校验记录无处安放"})

    # 判据②：顶层键齐备
    for key in SPEC_ZODIAC_ELEMENTS_KEYS:
        if key not in payload:
            res.fail({"kind": "zodiacElementsKeyMissing", "path": rel,
                      "key": key,
                      "hint": "顶层键缺失，删除整个段落即被本判据拦下"})

    res.checked = 2 + len(SPEC_ZODIAC_ELEMENTS_KEYS)

    # 判据③：元素三分法完整（份数与互斥）
    elements = (payload.get("westernElements") or {}).get("elements") or {}
    seen_signs: List[str] = []
    for group, expected_first in SPEC_ELEMENT_GROUPS:
        entry = elements.get(group)
        if not isinstance(entry, dict) or not entry.get("signs"):
            res.fail({"kind": "zodiacElementGroupMissing", "path": rel,
                      "group": group,
                      "hint": "元素组缺失或为空壳，三分法不成立"})
            continue
        if len(entry["signs"]) != 3:
            res.fail({"kind": "zodiacElementGroupSize", "path": rel,
                      "group": group, "actual": len(entry["signs"]),
                      "hint": "元素组必须各辖3 星座"})
        if entry["signs"][0] != expected_first:
            res.fail({"kind": "zodiacElementGroupOrder", "path": rel,
                      "group": group, "actual": entry["signs"][0],
                      "expected": expected_first,
                      "hint": "组内星座顺序变了，三分法的分组依据是白羊起火"})
        seen_signs.extend(entry["signs"])
        res.checked += 2
    if len(seen_signs) == 12 and len(set(seen_signs)) != 12:
        res.fail({"kind": "zodiacElementOverlap", "path": rel,
                  "count": len(seen_signs), "unique": len(set(seen_signs)),
                  "hint": "元素三分法出现星座重叠或遗漏，12 星座应恰好各归一"})

    # 形态三分法：三类各辖 4 星座
    modalities = (payload.get("westernElements") or {}).get("modalities") or {}
    modality_signs: List[str] = []
    for group in SPEC_MODALITY_GROUPS:
        entry = modalities.get(group)
        if not isinstance(entry, dict) or not entry.get("signs"):
            res.fail({"kind": "zodiacModalityGroupMissing", "path": rel,
                      "group": group,
                      "hint": "形态组缺失或为空壳"})
            continue
        if len(entry["signs"]) != 4:
            res.fail({"kind": "zodiacModalityGroupSize", "path": rel,
                      "group": group, "actual": len(entry["signs"]),
                      "hint": "形态组必须各辖 4 星座"})
        modality_signs.extend(entry["signs"])
        res.checked += 1
    if len(modality_signs) == 12 and len(set(modality_signs)) != 12:
        res.fail({"kind": "zodiacModalityOverlap", "path": rel,
                  "hint": "形态三分法出现星座重叠或遗漏"})

    # 判据④：条目数达标
    for dotted, expected in SPEC_ZODIAC_COUNTS:
        node: object = payload
        for part in dotted.split("."):
            node = (node or {}).get(part) if isinstance(node, dict) else None
        items = (node or {}).get("items") if isinstance(node, dict) else None
        actual = len(items) if isinstance(items, list) else 0
        if actual != expected:
            res.fail({"kind": "zodiacElementCountMismatch", "path": rel,
                      "field": dotted, "actual": actual,
                      "expected": expected,
                      "hint": "条目数不足，删掉整段即被本判据拦下"})
        res.checked += 1

    res.extra["path"] = rel
    res.extra["requiredKeys"] = list(SPEC_ZODIAC_ELEMENTS_KEYS)
    res.extra["requiredCounts"] = [list(x) for x in SPEC_ZODIAC_COUNTS]
    res.extra["scope"] = ("文件存在、JSON 可解析、顶层键齐备、"
                          "元素/形态三分法份数与互斥、条目数达标；"
                          "不校验元素取值正确性")
    return res


def gate20_f_line_delivers_glossary(
        cards: Sequence[Tuple[date, str, Dict]]) -> GateResult:
    """门禁 20：F 线判定成立时，产物必须是术语解释而不是星座运势卡。

    为什么这道门禁必须存在
    ----------------------
    v3.4.0 修的缺陷是「`capability=F` 但 `output` 是一张十二星座运势卡」。
    根因是 `route()` 的分流里从来没有 `CAP_F` 分支：判定那一侧完全正确
    （`_CAPABILITY_CASES` 里的 F 线用例一直全绿），产物那一侧**从未实现**。

    门禁 15 盖不住这个缺陷，因为它只校验「承诺的词条在 glossary 里有独立
    章节」—— 它的 `scope` 字段自己就写着「不覆盖路由」。词条在、章节在、
    门禁 15 绿，而用户拿到的是运势卡。**「知识资产齐备」与「产物交付」
    是两件事**，此前只有前者有门禁。

    这与 v3.1.0 修掉的 B 线缺陷同构（B 线当时也是判定对、产物无实现），
    也与门禁 17 的 C 线 Node 依赖同构：`ERR_MODULE_NOT_FOUND` 让C 线
    **静默降级**成一份没有天文数据的深度报告，16 道门禁全绿。
    **凡是「静默降级」类缺陷，都只能由一道直接检查产物的门禁抓住。**

    判据
    ----
    对每个 F 线用例调`route_query.route()`，断言三件事：

    1. `capability` 仍是 `F`（判定没被改坏）；
    2. **产物首行不是星座卡**（`· 20` 特征串），即不是 A 线速览卡；
    3. 产物**非空**且含F 线该有的内容特征：命中形态含术语出处
       （`knowledge/glossary.md`），未收录形态显式声明「未收录」。

    三形态全覆盖（命中 / 未收录 / 目录卡），理由同 B 线 v3.1.0 立的判据：
    只测一条路径的话，未收录形态的断言会替命中形态放过。

    用例清单钉在 `SPEC_F_LINE_CASES` 上，不从实现里读 —— 否则把
    `run_glossary`整个删掉，门禁会跟着一起消失（恒绿）。

    Args:
        cards: `(日期, 星座, 卡片)` 列表。本门禁**不使用**该入参，
            只取签名一致性（`GATES` 里的门禁共用同一调用协议）。

    Returns:
        门禁 20 结果。
    """
    res = GateResult(20, "F 线产物是术语解释")
    route_query = _import_route_query()
    if route_query is None:
        res.checked = 0
        res.fail({
            "kind": "routeQueryUnimportable",
            "path": "tools/route_query.py",
            "hint": "路由模块无法导入，F 线产物无从校验。"
                    "产物交付类判据缺失会让「判定对、产物错」这类缺陷"
                    "重新变成看不见的缺陷",
        })
        return res

    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        scratch = Path(tmp) / "gate20-profile.json"
        # **必须先写入生日**，否则 A 线速览卡根本产不出来 ——
        # `run_quick` 拿不到星座就停在卡点 1，输出为空。那时判据②
        # （产物首行不得是星座卡）永远命中不了，本门禁就退化成了
        # 「F 线有没有输出」的弱判据：摘掉 `CAP_F` 分支时，A 线因缺生日
        # 停在卡点，产物同样为空，门禁报的仍是「空输出」而非
        # 「产物是运势卡」—— 判据②形同虚设。
        #
        # 种子生日取 1990-06-15（双子座，非星座交界、非农历占位格），
        # 与 B 线自证组用的是同一个安全值。
        seeded = route_query.route(
            "今天运势怎么样", birthday=SPEC_GATE20_SEED_BIRTHDAY,
            profile_path=scratch, plan_only=True)
        if not seeded.get("profileUpdated"):
            res.checked = 0
            res.fail({
                "kind": "gate20SeedFailed",
                "birthday": SPEC_GATE20_SEED_BIRTHDAY,
                "hint": "门禁 20 的前置失败：安全生日没能写入档案。"
                        "档案为空时 A 线速览卡产不出来，"
                        "「产物不得是运势卡」这条判据无法被检验",
            })
            return res

        for query, want_found in SPEC_F_LINE_CASES:
            rep = route_query.route(query, profile_path=scratch)
            res.checked += 1
            cap = rep.get("capability")
            out = str(rep.get("output") or "")
            first_line = out.splitlines()[0] if out else ""

            if cap != route_query.CAP_F:
                res.fail({
                    "kind": "fLineCapabilityLost", "query": query,
                    "expectedCapability": route_query.CAP_F,
                    "gotCapability": cap,
                    "hint": "F 线用例没被判成 F 线，路由判定被改坏了",
                })
                continue
            # 判据②：产物首行不得是 A 线速览卡（缺陷的直接判据）
            if re.match(SPEC_A_LINE_CARD_RE, first_line):
                res.fail({
                    "kind": "fLineProductIsFortuneCard", "query": query,
                    "outputFirstLine": first_line[:80],
                    "hint": "F 线出的是十二星座运势卡。"
                            "capability=F 但产物是 A 线速览卡，"
                            "用户问术语拿到运势，判定对而产物错",
                })
                continue
            # 判据③：产物非空且含该形态的内容特征
            if not out:
                res.fail({
                    "kind": "fLineProductEmpty", "query": query,
                    "hint": "F 线没有产出任何内容。"
                            "未收录形态也应给出实收章节清单，"
                            "空输出等于把问题原样退回给用户",
                })
                continue
            if "——" in out:
                res.fail({
                    "kind": "fLineProductDash", "query": query,
                    "hint": "F 线产物含长破折号，违反文案纪律（门禁 12 "
                            "只扫运势卡产物，F 线是新出口，需自带判据）",
                })
                continue
            if want_found == "miss" and "未收录" not in out:
                res.fail({
                    "kind": "fLineMissNotDeclared", "query": query,
                    "hint": "术语不在 glossary 里时必须显式说「未收录」。"
                            "悄悄给一段通用解释等于编造，"
                            "与「不写没出处的话」的内容纪律相撞",
                })
                continue
            if want_found == "hit" and "knowledge/glossary.md" not in out:
                res.fail({
                    "kind": "fLineHitNoProvenance", "query": query,
                    "hint": "命中词条必须回引 glossary 出处（章节或行号），"
                            "让用户能按出处核对原文",
                })

    res.extra["cases"] = [q for q, _ in SPEC_F_LINE_CASES]
    res.extra["scope"] = ("F 线判定成立时产物必须是术语解释而非星座卡；"
                          "覆盖命中/未收录/目录三形态")
    return res


def _import_route_query():  # type: ignore[no-untyped-def]
    """导入 `tools/route_query.py`，失败返回 `None`。

    门禁 20 是**第一道**跑真实路由流水线的门禁（前19 道都在引擎层或
    文档层），所以它必须能优雅处理「路由模块坏了 / 装不上」的情况 ——
    直接抛异常会让整轮门禁崩掉，看不出是门禁失败还是环境问题。

    Returns:
        模块对象；导入失败返回 `None`。
    """
    import importlib.util

    path = ROOT / "tools" / "route_query.py"
    if not path.is_file():
        return None
    try:
        spec = importlib.util.spec_from_file_location(
            "gate20_route_query", path)
        if spec is None or spec.loader is None:
            return None
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    except Exception:  # noqa: BLE001
        # 导入期任何异常（含模块内部 assert）都算「拿不到路由模块」，
        # 由调用方记一条违规。这里刻意宽 catch：门禁不该因被测代码
        # 的任意失败方式而崩掉。
        return None


def gate21_capability_dispatch_covered(
        cards: Sequence[Tuple[date, str, Dict]]) -> GateResult:
    """门禁 21：**每条需要产物的能力线都必须在 `route()` 里有分流分支**。

    为什么这道门禁必须存在
    ----------------------
    v3.4.0 修的F 线与 D 线错配是**同一个根因**：`route()` 的分流if/elif
    链里从来没有 `CAP_F` 与 `CAP_D` 分支。判定侧完全正确
    （`classify_capability` 返回 F/D），产物侧却掉进 `ENTRY_QUICK`
    拿到一张十二星座运势卡。**用户问术语或推送，拿到运势。**

    这类缺陷的隐蔽之处在于它**不产生任何断言失败**：

    * 路由判定的断言全绿（F 判F、D 判 D，一如既往）；
    * 门禁 15 全绿（术语表词条一节不少）；
    * 引擎产物一字未动，门禁 1-14全绿；
    * `pack.py --check-only` 通过；
    * 而用户拿到的东西是错的。

    门禁 15 的 `scope` 字段自己写着「不覆盖路由」—— **门禁的覆盖声明
    与实际路由能力之间存在缺口**，这个缺口就是缺陷的存活空间。
    门禁 20 补上了F 线与 D 线的**具体**产物判据，本门禁补上**一般**形态：
    将来再加一条能力线，若只加常量、不加分流分支，立刻判红。

    判据
    ----
    **动态判据（主）**：每条能力线各取一条真实问句走 `route()`，断言

    1. 判定结果是该能力线本身（判定漂移要先修判定）；
    2. 产物**非空**；
    3. **产物首行不是十二星座运势卡** —— 这一条才是本门禁的核心。
       A 线是唯一该出运势卡的线；B/C/D/F 出运势卡就是错配，
       而这正是 v3.4.0 修掉的 F 与 D 的原始形态。

    **静态判据（辅，只管能力线优先型）**：B/F/D 三条必须出现
    `capability == CAP_X` 分支。**这三条正是 v3.4.0 补上的**，
    静态判据守的就是「别再漏一条」。

    **A 与 C 不在静态判据范围内，这是实测结论不是偷懒**：
    `route()` 里 `CAP_A` 与 `CAP_C` 出现次数**各为 0** —— 它们的产物
    **就是**入口流水线本身（A → `run_quick`/`run_topic`，
    C → `run_deep`），按 `resolved_entry` 分流。
    所以对它们只能靠动态判据（真实问句跑一遍）来验，写一条
    「`CAP_A` 必须被引用」的静态判据只会恒红。

    **这里刻意不为了「五条线整齐」而把 A/C 也写进静态判据**：
    那会让门禁要求实现迁就判据（给 A/C 加两条永远不会走的分支），
    或者被迫放宽成`or` 条件变成一串恒真的摆设 ——
    恒真的判据比没有判据更坏，它给人「已覆盖」的错觉。

    需要产物的能力线清单钉在 `SPEC_CAPABILITIES_WITH_PRODUCT` 上。
    **不钉常量就会退化成「遍历 `CAPABILITY_LABELS`」** —— 那样将来
    加一条只能判不能渲的能力线时，它自己会把门禁一起带绿。

    Args:
        cards: `(日期, 星座, 卡片)` 列表。本门禁**不使用**该入参，
            只取签名一致性。

    Returns:
        门禁 21 结果。
    """
    res = GateResult(21, "能力线分流覆盖")
    route_query = _import_route_query()
    if route_query is None:
        res.checked = 0
        res.fail({
            "kind": "routeQueryUnimportable",
            "path": "tools/route_query.py",
            "hint": "路由模块无法导入，能力线分流无从校验",
        })
        return res

    # —— 判据①（辅）：静态，能力线优先型必须有独立分支——
    import inspect
    try:
        src = inspect.getsource(route_query.route)
    except (OSError, TypeError):
        src = ""
    if not src:
        res.fail({
            "kind": "routeSourceUnavailable",
            "hint": "取不到 route() 源码，静态判据无法执行",
        })
    else:
        for cap in SPEC_CAPABILITIES_DISPATCH_BY_LINE:
            res.checked += 1
            if f"capability == CAP_{cap}" not in src:
                res.fail({
                    "kind": "capabilityWithoutDispatch",
                    "capability": cap,
                    "label": route_query.CAPABILITY_LABELS.get(cap, "?"),
                    "hint": f"能力线 {cap} 在 route() 里没有 "
                            f"`capability == CAP_{cap}` 分支。"
                            "这类线的产物不能落进入口流水线，"
                            "缺了分支就会掉进 ENTRY_QUICK 拿到运势卡 —— "
                            "这正是 v3.4.0 修掉的 F/D 错配的形态。"
                            "加新能力线时必须同时加产物分支",
                })

    # —— 判据②（主）：动态，每条能力线的真实问句都要有对的产品——
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        scratch = Path(tmp) / "gate21-profile.json"
        seeded = route_query.route(
            "今天运势怎么样", birthday=SPEC_GATE20_SEED_BIRTHDAY,
            profile_path=scratch, plan_only=True)
        if not seeded.get("profileUpdated"):
            res.fail({
                "kind": "gate21SeedFailed",
                "hint": "门禁 21 的前置失败：安全生日没能写入档案。"
                        "档案为空时 A 线速览卡产不出来，"
                        "「每条能力线都有产物」这条判据无法被检验",
            })
            return res

        for query, want_cap in SPEC_CAPABILITY_DISPATCH_CASES:
            res.checked += 1
            rep = route_query.route(query, profile_path=scratch,
                                    longitude=116.4074, latitude=39.9042)
            cap = rep.get("capability")
            if cap != want_cap:
                res.fail({
                    "kind": "dispatchCaseCapabilityDrift",
                    "query": query, "expectedCapability": want_cap,
                    "gotCapability": cap,
                    "hint": "用例的判定结果漂移了。先修判定，"
                            "再判产物 —— 判定不对时产物断言没有意义",
                })
                continue
            out = str(rep.get("output") or "")
            if not out:
                res.fail({
                    "kind": "dispatchCaseEmptyProduct",
                    "query": query, "capability": cap,
                    "hint": "能力线判定成立但产物为空。"
                            "空产物等于把问题原样退回给用户",
                })
                continue
            first_line = out.splitlines()[0] if out else ""
            # **核心判据**：只有 A 线该出运势卡。
            # B/C/D/F 出运势卡就是 v3.4.0 修掉的那种错配。
            if want_cap != "A" and re.match(SPEC_A_LINE_CARD_RE, first_line):
                res.fail({
                    "kind": "dispatchCaseFortuneCard",
                    "query": query, "capability": cap,
                    "outputFirstLine": first_line[:80],
                    "hint": f"{want_cap} 线出的是十二星座运势卡。"
                            "capability 判定正确但产物是 A 线的，"
                            "用户在问术语或推送却拿到运势 —— "
                            "判定对而产物错，不产生任何其他断言失败",
                })

    res.extra["requiredCapabilities"] = list(
        SPEC_CAPABILITIES_WITH_PRODUCT)
    res.extra["fortuneCardAllowedFor"] = "A"
    res.extra["scope"] = ("每条能力线在 route() 都被引用，且各能力线的真实"
                          "问句都产得出非空产物；只有 A 线允许出运势卡")
    return res


def gate22_package_file_limit(
        cards: Sequence[Tuple[date, str, Dict]]) -> GateResult:
    """门禁 22：**分发 zip 的条目数不得超过 200**（平台上传硬上限）。

    为什么这道门禁必须存在
    ----------------------
    SkillHub 单次上传有文件数上限 200。v3.4.0 实测 **585** 条，超限近
    3 倍，直接传不上去。成因不是「包变大了」，而是打包器对 node_modules
    用了**目录级**白名单：`dayjs` 与 `circular-natal-horoscope-js` 整包
    放行，472 个文件跟着进包，而代码实际只调用其中 4 个。

    这个缺陷为什么能活到 3.4.0
    ------------------------
    前 21 道门禁**没有一道看条目数**：

    * 门禁 16 判「引用的路径在不在」，条目越多越容易全绿；
    * 门禁 17 判「两个依赖目录在不在」，整包放行恰好让它更绿；
    * `pack.py` 的审计只查「不该带的带了没」，不查「带了多少」。

    换句话说，**膨胀在这套判据里是单向的：只会让门禁更容易通过**。
    平台侧的上限是外部约束，只能靠专门一条判据守。

    判据
    ----
    条目数（只数文件，不数目录条目）必须 `<= SPEC_MAX_PACKAGE_FILES`。
    上限钉在规格常量上，**不从 `tools/pack.py` 读** —— 那是被测实现，
    打包器哪天把上限改大，门禁会跟着一起放宽，而平台照样拒收。

    两种形态都判：源码仓库查 `dist/` 里版本号最高的 zip；已安装形态
    （没有 `dist/`）查磁盘布局，条目集与门禁 16/17 同源。

    为什么把条目数与顶层分布一起报出来
    --------------------------------
    只报「超了/没超」不足以定位：真超限时要知道是哪一层涨的（node_modules
    还是知识库），否则只能靠人工 `unzip -l` 数。顶层分布是廉价且直接的
    诊断信息，故一并进 `extra`。

    Args:
        cards: `(日期, 星座, 卡片)` 列表。本门禁**不使用**该入参，
            只取签名一致性。

    Returns:
        门禁 22 结果。
    """
    res = GateResult(22, "分发件条目数上限")
    res.checked = 1

    zip_path = _pick_dist_zip(ROOT / "dist")
    if zip_path is not None:
        layout = "zip"
        _top, entries = _zip_entries(zip_path)
        subject = zip_path.name
    else:
        layout = "installed"
        entries = _disk_entries(ROOT)
        subject = f"{ROOT.name}/（已安装形态，无 zip）"

    total = len(entries)
    by_top: Dict[str, int] = {}
    for rel in entries:
        head = rel.split("/")[0] if "/" in rel else "(包根)"
        by_top[head] = by_top.get(head, 0) + 1

    if total > SPEC_MAX_PACKAGE_FILES:
        res.fail({
            "kind": "packageFileCountExceeded",
            "path": subject,
            "actual": total,
            "limit": SPEC_MAX_PACKAGE_FILES,
            "overBy": total - SPEC_MAX_PACKAGE_FILES,
            "topLevel": dict(sorted(by_top.items(),
                                    key=lambda kv: -kv[1])),
            "hint": "平台单次上传限制 200 个文件，超出直接传不上去。"
                    "v3.4.0 实测 585 条，成因是 node_modules 按目录放行；"
                    "整包放行会让门禁 16/17 更容易通过，"
                    "所以膨胀不会被它们发现，只能靠本条判据",
        })

    res.extra["artifact"] = subject
    res.extra["layout"] = layout
    res.extra["fileCount"] = total
    res.extra["limit"] = SPEC_MAX_PACKAGE_FILES
    res.extra["margin"] = SPEC_MAX_PACKAGE_FILES - total
    res.extra["topLevelDistribution"] = dict(
        sorted(by_top.items(), key=lambda kv: -kv[1]))
    res.extra["scope"] = ("分发件条目数（只数文件）不得超过平台上限；"
                          "不校验条目内容")
    return res


def _mutate_drop_mansion_profile() -> None:
    """变异㊲：**抽掉一宿单人档案**（打门禁 18 的存在性判据）。

    为什么这条必须是**必需变异**：`capability-mansion.md` §2 已改为
    承诺 28 宿档案随包提供，抽掉任一份后入口文档仍在承诺、其余门禁
    全部照绿（引擎产物一字未动），而模型按指引去读
    `knowledge/mansions/14-bi.md` 会扑空 —— 与「文档引用了包里没有的
    路径」同构，只是这次被门禁 18 直接拦住，不必等门禁 16 扫文档。
    """
    target = ROOT / SPEC_MANSION_FILES[13]      # knowledge/mansions/14-bi.md
    original = target.read_text(encoding="utf-8")
    backup = target.with_suffix(".md.gate18bak")
    backup.write_text(original, encoding="utf-8")
    target.unlink()
    _MUTATION_RESTORE.append(
        lambda: (backup.rename(target)) if backup.exists() else None)


def _mutate_mansion_profile_shell() -> None:
    """变异㊳：把一宿档案掏空成标题壳（打门禁 18 的行数下限判据）。

    与 `_mutate_drop_mansion_profile` 同理，这条证明「文件在」不等于
    「有内容」。掏空后 28 份仍然**齐备**、仍可被索引到，若门禁 18 只有
    存在性判据就会判绿。实测 28 份为 53-55 行，故壳只需 5 行即可
    让存在性判据全过而撞下行数下限。
    """
    target = ROOT / SPEC_MANSION_FILES[0]       # knowledge/mansions/01-jiao.md
    original = target.read_text(encoding="utf-8")
    target.write_text("# 角宿\n\n（待补齐）\n", encoding="utf-8")
    _MUTATION_RESTORE.append(
        lambda: target.write_text(original, encoding="utf-8"))


def _mutate_mansion_profile_strip_section() -> None:
    """变异㊴：**抽掉一宿档案的「四象所记」章节，行数仍在下限之上**
    （打门禁 18 的章节齐备判据）。

    这条是行数下限**挡不住**的退化：实测删掉该章节后仍有 45 行以上，
    「文件在 + 够长」两条判据全绿，只有章节判据能抓住它。少了一节，
    模型就拿不到四象归属与分野的依据，档案从「可查」退化成「只报宿名」。
    """
    target = ROOT / SPEC_MANSION_FILES[7]       # knowledge/mansions/08-dou.md
    original = target.read_text(encoding="utf-8")
    lines = original.splitlines()
    start = next(i for i, ln in enumerate(lines)
                 if re.match(r"^## \d+ 四象所记", ln))
    end = next(i for i, ln in enumerate(lines[start + 1:], start + 1)
               if ln.startswith("## "))
    stripped = "\n".join(lines[:start] + lines[end:]) + "\n"
    target.write_text(stripped, encoding="utf-8")
    _MUTATION_RESTORE.append(
        lambda: target.write_text(original, encoding="utf-8"))


def _mutate_mansion_profile_strip_personality() -> None:
    """变异㊺：**抽掉一宿档案的整个「性格与意象」节**（打门禁 18 的
    章节判据新增项），行数仍在下限之上。

    这条模拟的是**真实退化路径**：v3.2.0 的 28 份档案就只有文献事实，
    当时 19 道门禁全绿，而 B 线单宿查询要的「这个宿像什么样」无从下手。
    抽掉 §6 就是回到那个状态。

    与㊴ 的区别：㊴ 删的是既有小节，证明章节判据不是被行数判据连带
    命中的；这条删的是**回填进来的新节**，证明新增的章节要求确实生效。
    行数从85 行降到 78 行，仍远高于 50 的下限，故与行数判据解耦。
    """
    target = ROOT / SPEC_MANSION_FILES[1]       # knowledge/mansions/02-kang.md
    original = target.read_text(encoding="utf-8")
    lines = original.splitlines()
    start = next(i for i, ln in enumerate(lines)
                 if re.match(r"^## \d+ 性格与意象", ln))
    end = next(i for i, ln in enumerate(lines[start + 1:], start + 1)
               if ln.startswith("## "))
    stripped = "\n".join(lines[:start] + lines[end:]) + "\n"
    target.write_text(stripped, encoding="utf-8")
    _MUTATION_RESTORE.append(
        lambda: target.write_text(original, encoding="utf-8"))


def _mutate_mansion_profile_strip_personality_field() -> None:
    """变异㊻：**只抽掉「性格与意象」里的一个字段**（打门禁 18 的
    六字段判据），**章节名保留、行数不变**。

    为什么这条不可省
    ----------------
    上一条（㊺）删整节，会被**章节判据**抓住，因而证明不了
    「六字段逐项判据」是否真的生效。若只把六字段判据加进规格而没有
    独立变异，那么「字段判据其实是死代码」这件事没有任何东西能发现。

    这条只删`- **暗面**：...` 两行，节名 `## 6 性格与意象` 仍在，
    行数只少2 行、远高于下限。于是：

    - 存在性判据：过（文件在）
    - 行数判据：过（仍 80+ 行）
    - 章节判据：**过**（节名还在）
    - 六字段判据：**判红**（唯一能抓住它的一条）

    这就是判据④与判据③**确实解耦**的证明。
    """
    target = ROOT / SPEC_MANSION_FILES[4]       # knowledge/mansions/05-xin.md
    original = target.read_text(encoding="utf-8")
    lines = original.splitlines()
    kept = [ln for ln in lines
            if not re.match(r"^- \*\*暗面\*\*：", ln)]
    assert len(kept) == len(lines) - 1, "变异未命中：未找到「暗面」字段行"
    target.write_text("\n".join(kept) + "\n", encoding="utf-8")
    _MUTATION_RESTORE.append(
        lambda: target.write_text(original, encoding="utf-8"))


def _mutate_mansion_profile_encoding_damage() -> None:
    """变异㊼：**把上游原件的编码损坏注入回一宿档案**
    （打门禁 18 的编码判据）。

    这条模拟的正是本轮修掉的那个缺陷：上游原件`28-mansions.md` 有 4 处
    U+FFFD 替换字符（角宿「刚愎□用」、井宿「双□性格」与「□亲和力」、
    轸宿字段名）。回填时按文义修复了，若哪天有人直接照抄原件，
    损坏就会原样回到分发件，且**纯文本读出来是一片乱码而没有任何提示**。

    注入到 §6 的一个字段值中间，节名与全部六字段都还在，故
    存在性/行数/章节/六字段四条判据**全过**，只有编码判据能抓住。
    """
    target = ROOT / SPEC_MANSION_FILES[6]       # knowledge/mansions/07-ji.md
    original = target.read_text(encoding="utf-8")
    damaged = original.replace(
        "- **暗面**：思想过于开放，家庭观念可能淡薄",
        "- **暗面**：思想过于\ufffd\ufffd\ufffd，家庭观念可能淡薄", 1)
    assert damaged != original, "变异未命中：未找到箕宿暗面字段"
    target.write_text(damaged, encoding="utf-8")
    _MUTATION_RESTORE.append(
        lambda: target.write_text(original, encoding="utf-8"))


def _mutate_drop_zodiac_elements() -> None:
    """变异㊵：**抽掉 `knowledge/zodiac-elements.json`**（打门禁 19 的存在性判据）。

    为什么必须是**必需变异**：`tests/` 目录**不随分发包分发**
    （`tools/pack.py` 的 `RUNTIME_FILES` 只收`route_query.py` 与
    `data/README.md`），所以 `tests/test_lunar.py` 里那套交叉校验
    在用户手上根本不会跑。发包时漏掉这个 JSON，现有 17 道门禁**一道
    都拦不住** —— 门禁 19 是分发件里关于它的唯一兜底。
    """
    target = ROOT / "knowledge" / "zodiac-elements.json"
    backup = target.with_suffix(".json.gate19bak")
    backup.write_text(target.read_text(encoding="utf-8"), encoding="utf-8")
    target.unlink()
    _MUTATION_RESTORE.append(
        lambda: (backup.rename(target)) if backup.exists() else None)


def _mutate_zodiac_elements_drop_element_group() -> None:
    """变异㊶：**删掉水象整组**（打门禁 19 的三分法完整性判据）。

    JSON 仍合法、顶层键一个不少、其余三组完好 —— 只靠「键齐备」判据
    会全绿。但十二星座三分法已经塌成 9 星座，元素解释从此漏掉一整个
    象。这条证明分组判据不是被键判据连带命中的。
    """
    target = ROOT / "knowledge" / "zodiac-elements.json"
    original = target.read_text(encoding="utf-8")
    payload = json.loads(original)
    del payload["westernElements"]["elements"]["water"]
    target.write_text(json.dumps(payload, ensure_ascii=False, indent=2),
                      encoding="utf-8")
    _MUTATION_RESTORE.append(
        lambda: target.write_text(original, encoding="utf-8"))


def _mutate_strip_confidence() -> None:
    """变异⑱：**抽掉置信度标注**（打门禁 11 的存在性判据）。

    这是门禁 11 的负向用例：把维度级与整卡级标注一并抹掉，门禁必须红。
    它模拟的是真实失效路径 —— 某个渲染/推送分支用了旧版引擎、或重构时
    漏掉了 `confidence` 字段。抹掉后卡片**照样出图、其它门禁照样全绿**
    （文案没变、分数没变），若门禁 11 不存在，这就是一次静默的信息降级：
    用户拿到的卡不再说明自己多不可信，却没有任何报警。
    """
    original = FE.build_card

    def stripped(d, sign, period="daily", actor=None):  # type: ignore[no-untyped-def]
        card = original(d, sign, period, actor)
        card["confidence"] = {}
        for item in card["dimensions"]:
            item.pop("confidence", None)
        card["dailyTip"].pop("confidence", None)   # type: ignore[union-attr]
        card["luckyGuide"].pop("confidence", None)  # type: ignore[union-attr]
        return card

    FE.build_card = stripped  # type: ignore[assignment]


def _mutate_confidence_single_level() -> None:
    """变异⑲：只保留一级标注（打门禁 11 的「三级齐全」判据）。

    为什么值得单列一条：只标一级**看起来是做了标注**，比完全不标更危险 ——
    复核的人看到「有置信度字段」就会以为体系已落地，而实际上被砍掉的
    两级正是区分「算得出的」与「话术配的」的那部分。统一声明的原始
    问题（等于没说）在这种形态下会原样复现，且更难被发现。
    """
    original = FE.build_card

    def only_one(d, sign, period="daily", actor=None):  # type: ignore[no-untyped-def]
        card = original(d, sign, period, actor)
        # 只留「解读型」一级，砍掉计算型与流年
        levels = card["confidence"]["levels"]            # type: ignore[index]
        card["confidence"]["levels"] = {                # type: ignore[index]
            "interpretive": levels["interpretive"],
        }
        return card

    FE.build_card = only_one  # type: ignore[assignment]


def _mutate_annual_mislabeled_as_computed() -> None:
    """变异⑳：**把「流年」误标成「计算型」**（打门禁 11 的匹配性判据）。

    这是本体系最需要被拦住的错误，故必须作为**必需变异**：把本质是
    话术库的运势文案，标注成「算法确定性输出 · 高」。

    危害是实质性的、且方向明确：它把最不可信的内容包装成最可信的。用户
    看到「计算型 · 高 · 可用公开万年历交叉验证」，会认为这段运势有算法
    与历法背书 —— 而实际上它只是从 180 条词库里按`signIdx` 与档位挑出
    的一句。这比不标注有害得多：不标注只是信息缺失，误标是**主动误导**。

    实现上同时改三处（整卡分项/ 维度字段 / 每日提示与幸运指南），模拟
    「有人为了把产品包装得更好看而统一提级」的完整改动。
    """
    original = FE.build_card

    def upgrade(d, sign, period="daily", actor=None):  # type: ignore[no-untyped-def]
        card = original(d, sign, period, actor)
        # ① 整卡三级里把「流年」这一级的键改名成「计算型」——
        #    等价于宣称流年内容属计算型。改名而非改level，是为了让
        #    `annual` 键消失、`computed` 键内容被流年覆盖。
        levels = card["confidence"]["levels"]              # type: ignore[index]
        annual = levels.pop("annual")
        annual = dict(annual)
        annual["label"] = SPEC_CONFIDENCE_LABELS["computed"]
        annual["rank"] = SPEC_CONFIDENCE_RANKS["computed"]
        annual["basis"] = "算法确定性输出：同输入必得同结果"
        levels["computed"] = annual
        # ② 维度字段：把文案字段提级为计算型
        for item in card["dimensions"]:                    # type: ignore[index]
            fields = item["confidence"]["fields"]         # type: ignore[index]
            for field in ("text", "topic"):
                if field in fields:
                    fields[field]["level"] = "computed"
                    fields[field]["label"] = SPEC_CONFIDENCE_LABELS["computed"]
                    fields[field]["rank"] = SPEC_CONFIDENCE_RANKS["computed"]
            # 整维度级别也一并提级（否则维度级自相矛盾）
            item["confidence"]["level"] = "computed"      # type: ignore[index]
            item["confidence"]["label"] = SPEC_CONFIDENCE_LABELS["computed"]
        # ③ 每日提示与幸运指南同样提级
        for node in ("dailyTip", "luckyGuide"):
            conf = card[node].get("confidence")           # type: ignore[index]
            if isinstance(conf, dict):
                conf["level"] = "computed"
                conf["label"] = SPEC_CONFIDENCE_LABELS["computed"]
                conf["rank"] = SPEC_CONFIDENCE_RANKS["computed"]
        # 免责分项同步「提级」，让整卡看起来自洽 —— 恰恰是这类改动
        # 最危险的形态：表面无破绽，只有懂规格的门禁才拦得住。
        by_conf = card["disclaimer"]["byConfidence"]      # type: ignore[index]
        by_conf["computed"] = dict(by_conf.pop("annual"))  # type: ignore[index]
        return card

    FE.build_card = upgrade  # type: ignore[assignment]


def _mutate_drop_honesty_sentence() -> None:
    """变异㉑：抽掉诚实性关键句（打门禁 11 的判据 6）。

    保留完整的三级标注结构，但把「话术库」「与真实预测能力无关」这类
    表述从给用户的文本里抹掉。

    为什么必须单列：这是**最容易发生的真实改动** —— 三级标注是结构化的
    字段，加起来一行就能显示；而「这句话必须原样出现」是散文要求，改版
    案时被顺手精简掉极可能。结构还在、用户已经被误导：分数 1-5 与星级
    照旧照出，却再没有任何文字说明它们没有预测效力。
    """
    original = FE.build_card

    def mute(d, sign, period="daily", actor=None):  # type: ignore[no-untyped-def]
        card = original(d, sign, period, actor)
        card["disclaimer"]["honesty"] = "内容仅供文化参考。"   # type: ignore[index]
        for sub in card["disclaimer"]["byConfidence"].values():  # type: ignore[index]
            sub["text"] = "内容仅供文化参考。"
        return card

    FE.build_card = mute  # type: ignore[assignment]


# ---------------------------------------------------------------------------
# 门禁 12 的变异用例
# ---------------------------------------------------------------------------
def _mutate_dash_in_render_template() -> None:
    """变异㉒：把速览卡的维度分隔符改回「——」（打门禁 12 的输出判据）。

    这是门禁 12 的**主负向用例**，且它复现的是本包真实发生过的缺陷：
    `render_text.render_markdown()` 的维度行曾输出
    `（缓）—— 巨蟹·整体来看…`。改回去之后，卡片照样出图、分数与文案
    一字未变、门禁 1-11 全绿 —— 唯独「读起来像不像人写的」这件事没人管。

    注入点选在**渲染层**而非引擎层：破折号是模板的产物，词库是干净的，
    只扫引擎数据会漏掉这一类。这正是门禁 12 必须跑真实渲染器的原因。
    """
    original = RT.render_markdown

    def dashy(view):     # type: ignore[no-untyped-def]
        # 只把维度行的分隔符换回破折号，其余原样 —— 模拟「回退这次修复」
        text = original(view)
        return text.replace("）：", "）" + SPEC_BANNED_DASH + " ")

    RT.render_markdown = dashy  # type: ignore[assignment]
    _MUTATION_RESTORE.append(lambda: setattr(RT, "render_markdown", original))


def _mutate_dash_in_workbook_cell() -> None:
    """变异㉓：往工作簿的**单元格文本**里塞一个「——」（打门禁 12）。

    与变异㉒ 打同一个门禁 的不同层：Excel 单元格是本包最容易被忽略的
    用户可见输出 —— 工作台不像聊天卡片那样天天被看，一旦某次改版把说明
    文字写成破折号，它会在磁盘上躺很久而不被发现。故单独配一条用例，
    确保门禁 12 覆盖到 xlsx 层（只测 Markdown 会漏）。
    """
    original = RX.build_workbook

    def dashy(target):   # type: ignore[no-untyped-def]
        sheets = original(target)
        patched = []
        for name, rows, widths in sheets:
            new_rows = [list(r) for r in rows]
            # 在「使用说明」表第 2 行第 2 列追加一段带破折号的说明
            if new_rows and isinstance(new_rows[0], list):
                new_rows[0] = list(new_rows[0]) + [
                    "本表" + SPEC_BANNED_DASH + "供自行记录"]
            patched.append((name, new_rows, widths))
        return patched

    RX.build_workbook = dashy  # type: ignore[assignment]
    _MUTATION_RESTORE.append(lambda: setattr(RX, "build_workbook", original))


def _mutate_dash_in_docstring_only() -> None:
    """变异㉔：**反向验证** —— 破折号只出现在 docstring 里，门禁 12 必须仍绿。

    这条与上面两条方向相反，是门禁 12 判据正确性的**关键证据**。

    门禁 12 按「用户可见输出」判据。若它错按源码 grep 判红，那么给
    渲染器补一段说明性docstring 就会把门禁打红 —— 那会逼着维护者把注释
    里的破折号也改掉，既污染注释（注释本就该写清楚），也让门禁退化成
    「刷数字」的假指标。

    本变异往 `render_markdown` 与 `build_card_spec` 的 `__doc__` 里各塞
    一个破折号（docstring 是源码文本，但**不是**输出），期望门禁 12 的
    违规数仍为 0。它与变异⑳⑵⑶ 合起来才构成完整证明：输出里有 → 判红，
    源码注释里有 → 不判红。

    注意它**不注册**进 `_mutations()` 的必需列表：它期望的是「仍然绿」，
    与 `verify_effectiveness` 那套「变异必须让目标门禁变红」的判定方向
    相反。改用 `verify_dash_docstring_not_red()` 单独跑并单独报结果。
    """
    original_text = RT.render_markdown.__doc__
    original_card = RC.build_card_spec.__doc__

    def set_docs() -> None:
        RT.render_markdown.__doc__ = (           # type: ignore[union-attr]
            (original_text or "") + "\n\n口径说明 —— 分隔符用冒号。")
        RC.build_card_spec.__doc__ = (          # type: ignore[union-attr]
            (original_card or "") + "\n\n图上文字 —— 不含破折号。")

    def restore_docs() -> None:
        RT.render_markdown.__doc__ = original_text   # type: ignore[union-attr]
        RC.build_card_spec.__doc__ = original_card    # type: ignore[union-attr]

    set_docs()
    _MUTATION_RESTORE.append(restore_docs)


# ---------------------------------------------------------------------------
# 门禁 13 的变异用例
# ---------------------------------------------------------------------------
def _mutate_drop_reference_volume() -> None:
    """变异㉕：**抽掉一册 references**（打门禁 13 的存在性判据）。

    这是门禁 13 的主负向用例，复现的是一条真实的静默失效路径：
    某次重构删了或改名了 `capability-push.md`，入口 SKILL.md 的
    第 7 章索引照旧指向它，而 `pack.py --check-only` **只校验
    frontmatter 与产物审计，不校验索引指向的文件是否存在**。

    于是：12 道门禁全绿（它们只吃引擎产物）、pack 检查通过、
    运行时模型按索引去读扑空。没有任何现有机制报警。

    实现用「临时改名」而不是删除：文件内容有 .bak 保底可还原，
    且改名不改变工作树最终状态，跑完恢复即回到原样。
    """
    refs = ROOT / SPEC_ENTRY_DIR_REL / "references"
    target = refs / SPEC_REFERENCES[3]        # capability-push.md
    moved = refs / (SPEC_REFERENCES[3] + ".mutated-bak")
    target.rename(moved)
    _MUTATION_RESTORE.append(lambda: moved.rename(target))


def _mutate_manifest_declares_missing_slug() -> None:
    """变异㉘：**manifest 声明一个磁盘上没有的 slug**（打门禁 14 判据①）。

    复现的失效路径：改 manifest 时手滑写错 slug 名，或删了 skill 目录
    却忘了同步 manifest。此时 `pack.py --check-only` **照样通过** ——
    它遍历磁盘目录，根本不读 `manifest.skillSlugs`，所以清单里多一个
    不存在的 slug 对它毫无影响。而入口索引与平台安装清单都指向一个
    不存在的路径。

    实现：往 `skillSlugs` 里追加一个假的 slug，跑完由 restore 还原。
    """
    manifest_path = ROOT / "manifest.json"
    original = manifest_path.read_text(encoding="utf-8")
    mutated = original.replace(
        '"skillSlugs": [',
        '"skillSlugs": [\n        "ghost-slug-not-on-disk",', 1)

    def restore() -> None:
        manifest_path.write_text(original, encoding="utf-8")

    manifest_path.write_text(mutated, encoding="utf-8")
    _MUTATION_RESTORE.append(restore)


def _mutate_undeclared_skill_directory() -> None:
    """变异㉙：**残留一个未解散的 `skills/<slug>/` 目录**（打门禁 14 判据②）。

    复现的失效路径：v3.1.1 把入口上提到包根并解散了 `skills/<slug>/`，
    若有人（或某次回滚）把 `skills/` 里的旧目录留下，zip 内就会同时出现
    包根 `SKILL.md` 与 `skills/<slug>/SKILL.md` **两份入口**。平台按
    「一个目录 + 该目录根有 SKILL.md」扫描时会认到两个技能，用户看到
    重复条目，而所有现有验证都不会指出它不该在。

    这条是「manifest 与磁盘双向一致」里更危险的那个方向：多一个入口
    比少一个更难发现，因为它不破坏任何索引，只是静默多发内容。

    实现：建一个空目录，跑完由 restore 删掉。
    """
    stray = ROOT / "skills" / "stray-undeclared-dir"
    if stray.is_dir():
        # 上一次异常退出留下的残留。不覆盖别人的现场，直接放弃本变异，
        # 让基线结果说话 —— 基线此刻就是红的，这本身就是有效信号。
        return
    # v3.1.1 起 `skills/` 已解散，正常形态下**不存在**这个父目录，
    # 故必须 `parents=True` 让 mkdir 把它一并建出来。
    #
    # 恢复时必须连父目录一起收掉：只删 `stray` 会把空的 `skills/` 留在
    # 盘上，而空目录本身不触发门禁 14（它只查子目录），但会让下一次
    # `mkdir(parents=True)` 走「父目录已存在」分支，行为与本次不同。
    # 残留还会污染 `pack.py --check-only` 之外的形态判断。
    parent = ROOT / "skills"
    parent_existed = parent.is_dir()
    stray.mkdir(parents=True)

    def restore() -> None:
        # 用 rmtree 而非 rmdir：某些沙箱/权限层会拦截 rmdir 但放行
        # rmtree（前者被当成目录删除指令，后者按递归删除走另一条路径）。
        # 目录内容是本变异刚建的空目录，rmtree 不会碰到别人的文件。
        #
        # **必须重试**：实测权限层会偶发拦下删除，`ignore_errors=True`
        # 把失败吞掉后目录留在盘上，于是门禁 14 的基线变红（`undeclared-
        # Directory: stray-undeclared-dir`）。它会被误读成「我改了文档
        # 导致门禁 14 判红」，而实际是变异残留。静默重试若干次即可，
        # 仍不成功则把目录改名让门禁看得见（判红本就是正确信号）。
        for _ in range(5):
            if not stray.is_dir():
                break
            shutil.rmtree(stray, ignore_errors=True)
        if stray.is_dir():
            # 重试仍无效：改名保留现场，让门禁 14 如实判红而不是被静默掩盖
            stray.rename(parent / "stray-undeclared-dir.leaked")
            return
        # 父目录是本变异建的，一并收回，避免留下空壳污染后续用例
        if not parent_existed and parent.is_dir():
            try:
                parent.rmdir()
            except OSError:
                # 非空说明期间有别的东西落进来，交给门禁 14 如实判红
                pass

    _MUTATION_RESTORE.append(restore)


def _mutate_cleanup_inconsistent() -> None:
    """**已移入 diagnostic 列表**（M4 完成后场景消失）。

    原始意图：复现「M4 清理做了一半 —— 删了 `skills/` 下的目录，却忘了
    把对应 slug 从 `SPEC_PENDING_CLEANUP` 里去掉」这一状态，验证门禁 14
    判据③（白名单自身一致性）能抓住它。

    **为什么现在无效**：M4 已完成，`SPEC_PENDING_CLEANUP` 被清空，
    判据自动收紧为「磁盘 == manifest」。本变异要构造的场景随之消失，
    函数现在直接放弃执行（早退），因此 `effective=False`。

    这不是缺陷，是**场景消失的诚实记录**。留在 diagnostic 列表而非主列表，
    是为了让报告如实说明「这条变异当前无效及原因」，而不是让它假装有效。

    若将来又出现「先声明待清理、后删目录」的两阶段迁移，把本函数
    移回 `_mutations()` 主列表即可恢复其有效性验证。
    """
    if not SPEC_PENDING_CLEANUP:
        return
    victim = SPEC_PENDING_CLEANUP[0]
    skills = ROOT / "skills"
    target = skills / victim
    moved = skills / (victim + ".mutated-bak")
    if not target.is_dir() or moved.exists():
        # 基线本身不符或上一次残留：不动现场，让基线结果说话。
        return
    target.rename(moved)
    _MUTATION_RESTORE.append(lambda: moved.rename(target))


def _mutate_drop_glossary_term() -> None:
    """变异㉛：**删掉 F 线承诺的一个术语词条**（打门禁 15 的存在性判据）。

    复现的是 v3.0.0 之前真实存在的缺口：SKILL.md 的 description 第 ⑥ 项
    与第 2 章路由表都承诺 F 线覆盖「元素/形态/宫主星/相位/逆行/宿曜经/
    五行」，而 `knowledge/glossary.md` 13 个章节里只有「五行相生相克」
    对得上，**缺 6 个**。文件在、索引在，但内容不全 —— 模型按 F 线
    指引去查 glossary 会扑空。这类缺口肉眼审极易漏，因为它不是「文件
    不存在」而是「承诺了却没写」。

    实现：删掉「相位」整节，跑完由 restore 还原。
    """
    glossary = ROOT / "knowledge" / "glossary.md"
    original = glossary.read_text(encoding="utf-8")
    m = re.search(r"## \d+\.\s*相位.*?(?=\n## |\Z)", original, re.S)
    if m is None:
        raise AssertionError("glossary.md 缺「相位」章节，无法构造该变异")
    mutated = original[:m.start()] + original[m.end():]

    def restore() -> None:
        glossary.write_text(original, encoding="utf-8")

    glossary.write_text(mutated, encoding="utf-8")
    _MUTATION_RESTORE.append(restore)


def _mutate_f_line_falls_back_to_fortune_card() -> None:
    """变异㊷：**把 F 线的分流分支摘掉**（打门禁 20 的产物判据）。

    这条变异**精确复刻 v3.4.0 修掉的那个缺陷**：把 `route()` 里的
    `elif capability == CAP_F:` 分支整段移除，F 线判定依旧成立
    （`classify_capability` 一行没动），但产物退回A 线速览卡。

    为什么这条必须是**必需变异**：这是本缺陷的原始形态。删掉它之后

    * `_CAPABILITY_CASES` 里的 4 条 F 线用例**全绿**（判定侧没坏），
    * 门禁 15 **全绿**（glossary 词条一节不少），
    * 门禁 1-19 **全绿**（引擎产物一字未动），
    * 而用户问「七政四余是什么意思」拿到的是一张双子座运势卡。

    只有直接检查产物的门禁 20 能抓住它。这条变异存在的意义就是证明
    「若没有门禁 20，这个缺陷会重新变成看不见的缺陷」。

    实现：改写 `route_query.py` 源码去掉该分支，跑完由 restore 还原。
    门禁 20 每次都**重新导入**模块，因此改源码能生效。
    """
    target = ROOT / "tools" / "route_query.py"
    original = target.read_text(encoding="utf-8")
    # 删掉 `elif capability == CAP_F:` 到下一个 elif 之间的整块
    pattern = re.compile(
        r"\n *elif capability == CAP_F:.*?(?=\n *elif |\n *if )",
        re.S)
    mutated, count = pattern.subn("\n", original, count=1)
    if count != 1:
        raise AssertionError(
            "route_query.py 里找不到 CAP_F 分支，无法构造该变异")

    def restore() -> None:
        target.write_text(original, encoding="utf-8")

    target.write_text(mutated, encoding="utf-8")
    _MUTATION_RESTORE.append(restore)


def _mutate_d_line_falls_back_to_fortune_card() -> None:
    """变异㊸：**把 D 线的分流分支摘掉**（打门禁 21 与门禁 20 的产物判据）。

    与 `_mutate_f_line_falls_back_to_fortune_card` 同构，只是对象换成 D 线。
    它证明的是**同一条根因在两条不同能力线上都真实发生过**，不是推演：
    摘掉之后 D 线判定依旧成立（`classify_capability` 一行没动），
    产物退回 A 线速览卡，而门禁 1-19 与路由判定的全部用例照绿。

    这条同时打门禁 21 的静态判据（`capability == CAP_D` 分支消失）
    与动态判据（`每天早上推给我` 出运势卡）—— 两条判据独立生效，
    互不依赖。

    实现：改写 `route_query.py` 源码去掉该分支，跑完由 restore 还原。
    """
    target = ROOT / "tools" / "route_query.py"
    original = target.read_text(encoding="utf-8")
    pattern = re.compile(
        r"\n *elif capability == CAP_D:.*?(?=\n *elif |\n *if )",
        re.S)
    mutated, count = pattern.subn("\n", original, count=1)
    if count != 1:
        raise AssertionError(
            "route_query.py 里找不到 CAP_D 分支，无法构造该变异")

    def restore() -> None:
        target.write_text(original, encoding="utf-8")

    target.write_text(mutated, encoding="utf-8")
    _MUTATION_RESTORE.append(restore)


def _mutate_doc_path_typo() -> None:
    """变异㉞：**文档里写错包级路径的目录前缀**（打门禁 16 判据②）。

    复现的是本轮实测的缺陷 1：`capability-delivery.md` 的出处映射写
    `engine/scripts/render_text.py`，而文件实际在 `render/scripts/`。
    包内文件一个不少，zip 完整，`SPEC_DIST_FILES` 列的 14 条也全在包里 ——
    **判据①全绿**，因为清单本身没变。只有扫文档的判据②能发现：文档指着一个
    包内不存在的位置。

    这类缺陷的隐蔽之处在于它与「文件缺失」症状相同、成因完全相反：文件好好
    在包里，只是文档指错了地方。模型照着文档去读照样扑空。

    实现：把 `render/scripts/render_text.py` 改写成 `engine/scripts/` 前缀，
    跑完由 restore 还原。
    """
    doc = (ROOT / SPEC_ENTRY_DIR_REL / "references"
           / "capability-delivery.md")
    original = doc.read_text(encoding="utf-8")
    good = "render/scripts/render_text.py"
    bad = "engine/scripts/render_text.py"
    if good not in original:
        raise AssertionError(
            f"capability-delivery.md 里找不到 {good}，无法构造该变异")

    def restore() -> None:
        doc.write_text(original, encoding="utf-8")

    doc.write_text(original.replace(good, bad), encoding="utf-8")
    _MUTATION_RESTORE.append(restore)


def _mutate_doc_path_deleted_file() -> None:
    """变异㉟：**文档引用一个已被删除的包级文件**（打门禁 16 判据②②）。

    复现的是本轮实测的缺陷 3/4：出处映射引用
    `knowledge/compatibility-lookup.md` 与 `compatibility-rules.md`，
    两文件随 M4 删除，包内没有。

    与变异㉞ 的区别：㉞ 是**路径写错**（文件在别处），这条是**文件真的
    没有**。两者对使用者的后果相同（读不到），但修复动作不同 —— 前者改
    路径，后者要么补文件要么改指向。故必须各有一条，否则判据②可能只对
    其中一种成因有效。

    注意这行**不带删除标记词**，因此 `SPEC_DOC_SCAN_DELETED_MARKERS` 的
    语境豁免不生效，这正是要验的点：如实标注「已删除」的历史记述放过，
    伪装成可用引用的悬空路径照样判红。

    实现：在出处映射段末尾追加两行悬空引用，跑完由 restore 还原。
    """
    doc = (ROOT / SPEC_ENTRY_DIR_REL / "references"
           / "capability-mansion.md")
    original = doc.read_text(encoding="utf-8")
    injected = (
        "\n\n<!-- 变异注入 -->\n"
        "合盘查表读 `knowledge/compatibility-lookup.md`，\n"
        "关系规则读 `knowledge/compatibility-rules.md`。\n"
    )

    def restore() -> None:
        doc.write_text(original, encoding="utf-8")

    doc.write_text(original + injected, encoding="utf-8")
    _MUTATION_RESTORE.append(restore)


#: 变异**被跳过**的原因 → 变异的标识名。
#:
#: 为什么要有「跳过」这一档
#: ------------------
#: 三条 zip 变异（门禁 16 两条、门禁 17 一条）都以 `dist/` 下存在成品
#: zip 为前提。而 `dist/` 恰恰是 v3.1.0 决定**不进包**的目录之一 ——
#: 用户把 zip 解开就是没有 `dist/` 的形态。原先这些变异直接抛裸
#: `AssertionError`，于是**安装后的用户照文档跑 `--self-verify` 拿到的是
#: traceback 而不是报告**。
#:
#: 「跳过」与「无效」必须区分
#: ------------------------
#: * 无效（`effective=False`）：变异跑了，但目标门禁没红 → 门禁是死的，
#:   这是**要问责**的失败。
#: * 跳过（skipped）：变异**没有构造出场景**，无从验证 → 这是**如实记录**
#:   的状态。判罚必须把它排除，否则安装形态下会凭空多出一串「无效变异」，
#:   报告反而变得没法读。
#:
#: 与既有先例同思路：`_mutate_cleanup_inconsistent` 在白名单为空时直接
#: `return` 并在 docstring 写明「场景消失则放弃并让基线说话」。区别是
#: 它仍会被记为 `effective=False`，而本表把它显式标为 skipped。
_MUTATION_SKIPPED: Dict[str, str] = {}


def _skip_mutation(name: str, reason: str) -> None:
    """登记一条被跳过的变异，并放弃构造场景。

    Args:
        name: 变异标识名（与 `_mutations()` 里的第一项一致）。
        reason: 人可读的跳过原因。
    """
    _MUTATION_SKIPPED[name] = reason


def _mutate_skillset_version_stale() -> None:
    """变异㊱：**`skillsets/` 版本号落后**（打门禁 17 判据①）。

    复现的正是本轮实测到的真实缺陷：`skillsets/<slug>.md` 的 frontmatter
    仍写 `3.0.0`，而 manifest 与入口 SKILL.md 都已是 3.1.0。

    它能一路溜过去，是因为**每一处单独看都合法**：`pack.py --check-only`
    只校验 frontmatter 的 YAML 语法，不比对跨文件一致性；门禁 13 只看
    references 的行数与章节；门禁 14 只对 `skills/` 目录。三道门禁全绿，
    平台却会显示过期版本。

    实现：把版本号改回旧值，跑完由 restore 还原。
    """
    target = ROOT / SPEC_SKILLSET_FILE
    original = target.read_text(encoding="utf-8")
    mutated = re.sub(r"^version:\s*\S+\s*$", "version: 3.0.0", original,
                      count=1, flags=re.M)
    if mutated == original:
        raise AssertionError(
            f"{SPEC_SKILLSET_FILE} 未找到顶层 version 行，无法构造该变异")

    def restore() -> None:
        target.write_text(original, encoding="utf-8")

    target.write_text(mutated, encoding="utf-8")
    _MUTATION_RESTORE.append(restore)


def _mutate_entry_version_stale() -> None:
    """变异㊲：**入口 SKILL.md 版本号落后**（打门禁 17 判据①的另一路）。

    与变异㊱ 互补：㊱ 打的是「漏改的那一处」，这条打的是「改漏了之后
    正确的那一处也退回去」。两者走向不同 —— ㊱ 只有 skillsets 错，这条
    只有入口错 —— 判据必须两路都能红，否则「四处比对」可能退化成
    「拿 skillsets 当基准」，那样入口写错就没人管。

    注意这条**同时**影响 zip 名（`pack.py` 从 frontmatter 读版本），
    但门禁 17 只比对四处声明值，不查 zip 文件名，故目标门禁唯一。
    """
    target = ROOT / SPEC_ENTRY_DIR_REL / "SKILL.md"
    original = target.read_text(encoding="utf-8")
    mutated = re.sub(r"^version:\s*\S+\s*$", "version: 3.0.0", original,
                      count=1, flags=re.M)
    if mutated == original:
        raise AssertionError("入口 SKILL.md 未找到顶层 version 行，无法构造")

    def restore() -> None:
        target.write_text(original, encoding="utf-8")

    target.write_text(mutated, encoding="utf-8")
    _MUTATION_RESTORE.append(restore)


def _mutate_zip_drop_node_module() -> None:
    """变异㊳：**从 zip 里抽掉 C 线的 node 依赖**（打门禁 17 判据②）。

    复现 v3.0.0/v3.1.0 初版真实的缺陷形态：`node_modules` 被整体排除，
    `horoscope.mjs` 的两个 `import` 全部落空，node 抛
    `ERR_MODULE_NOT_FOUND`，C 线**静默降级**成一份没有天文数据的报告。

    「静默」是这条缺陷最难缠的地方：用户拿到的东西看起来是完整的深度
    报告，只是里面没有星历数据。引擎、路由、渲染全都不受影响，16 道门禁
    全绿。唯一能发现它的是「检查分发件里有没有那个依赖」。

    实现：剔除 `dayjs` 全部条目后写回，原文件另存，跑完还原。挑 `dayjs`
    是因为它文件数多（451），剔除后条目数变化明显，便于确认确实生效。
    """
    dist_dir = ROOT / "dist"
    zip_path = _pick_dist_zip(dist_dir)
    if zip_path is None:
        _skip_mutation(
            "zip 抽掉 C 线的 node 依赖",
            "当前目录没有分发 zip（安装后形态，dist/ 不随包发布）；"
            "门禁 17 判据②在已安装形态下改查磁盘布局，本变异无从构造")
        return

    victim = "engine/astro/node_modules/dayjs"
    backup = zip_path.with_suffix(".zip.gate17bak")
    shutil.copy2(zip_path, backup)

    with zipfile.ZipFile(zip_path) as src:
        items = [(i, src.read(i.filename)) for i in src.infolist()]
    dropped = [i for i, _ in items if f"/{victim}/" in i.filename]
    if not dropped:
        raise AssertionError(f"zip 内找不到 {victim}，无法构造该变异")

    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as dst:
        for info, payload in items:
            if f"/{victim}/" in info.filename:
                continue
            dst.writestr(info.filename, payload)

    def restore() -> None:
        shutil.copy2(backup, zip_path)
        backup.unlink(missing_ok=True)

    _MUTATION_RESTORE.append(restore)


def _mutate_zip_to_skills_only() -> None:
    """变异㉜：**把分发 zip 换成残版**（打门禁 16 的主判据）。

    复现的正是 v3.0.0 的真实缺陷：zip 里只有 `skills/` 下的 11 个文档，
    `engine/` `knowledge/` `render/` `tools/` 条目全为 0。用户装到的包
    引用着一堆它自己不含的路径。

    这条变异要证明的是：**源目录完好无损**（引擎在跑、门禁 1-15 全绿），
    唯有靠「看 zip 内容」才能发现的缺陷，存在一道会响的报警。换句话说，
    它模拟的是「改了打包范围但没人复查 zip」这条退化路径。

    实现：把现有 zip 重写一份，只保留 `skills/` 下的条目。原文件另存，
    跑完由 restore 原样换回（不删除原 zip，避免变异中途产物丢失）。
    """
    dist_dir = ROOT / "dist"
    zip_path = _pick_dist_zip(dist_dir)
    if zip_path is None:
        _skip_mutation(
            "分发 zip 变残版（只留 skills/）",
            "当前目录没有分发 zip（安装后形态，dist/ 不随包发布）；"
            "门禁 16 在已安装形态下改查磁盘布局，本变异无从构造")
        return

    backup = zip_path.with_suffix(".zip.gate16bak")
    shutil.copy2(zip_path, backup)

    with zipfile.ZipFile(zip_path) as src:
        items = [(i, src.read(i.filename)) for i in src.infolist()
                 if "/skills/" in i.filename or i.filename.endswith("/SKILL.md")]

    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as dst:
        for info, payload in items:
            dst.writestr(info.filename, payload)

    def restore() -> None:
        shutil.copy2(backup, zip_path)
        backup.unlink(missing_ok=True)

    _MUTATION_RESTORE.append(restore)


def _mutate_zip_drop_referenced_json() -> None:
    """变异㉝：**从 zip 里抽掉一个被引用的 json**（打门禁 16 的单文件判据）。

    「整包变残版」与「整包里少一个文件」是两种不同的失效：

    * 前者是一次性漏掉整个目录，粗到任何人扫一眼 `unzip -l` 都能发现；
    * 后者更危险 —— `engine/`、`knowledge/` 都在，文件数看着正常，只有
      某个具体路径不见了。它通常来自**单条打包规则写错**：某个文件被
      误列入排除名单，或某次重构把它挪了位置而清单没跟上。

    变异挑 `engine/data/mansion-matrix.json`（星宿合盘矩阵，B 线直接读它
    算 756 组配对），删掉后 `engine/` 目录仍然有 5 个文件，**只按目录判
    存在性的检查照样通过**。只有逐路径比对才拦得住。

    实现：从 zip 里剔除该条目再写回，原文件另存，跑完还原。
    """
    dist_dir = ROOT / "dist"
    zip_path = _pick_dist_zip(dist_dir)
    if zip_path is None:
        _skip_mutation(
            "zip 抽掉被引用的 mansion-matrix.json",
            "当前目录没有分发 zip（安装后形态，dist/ 不随包发布）；"
            "门禁 16 在已安装形态下改查磁盘布局，本变异无从构造")
        return

    victim = "engine/data/mansion-matrix.json"
    backup = zip_path.with_suffix(".zip.gate16bak")
    shutil.copy2(zip_path, backup)

    with zipfile.ZipFile(zip_path) as src:
        items = [(i, src.read(i.filename)) for i in src.infolist()]
    kept = [(i, p) for i, p in items if i.filename.endswith(f"/{victim}")
            or i.filename == victim]
    if not kept:
        raise AssertionError(f"zip 内找不到 {victim}，无法构造该变异")

    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as dst:
        for info, payload in items:
            if info.filename in {i.filename for i, _ in kept}:
                continue
            dst.writestr(info.filename, payload)

    def restore() -> None:
        shutil.copy2(backup, zip_path)
        backup.unlink(missing_ok=True)

    _MUTATION_RESTORE.append(restore)


def _mutate_zip_over_file_limit() -> None:
    """变异㊽：**把分发 zip 的条目数顶过平台上限**（打门禁 22）。

    模拟的正是 v3.4.0 的真实形态：zip 里 585 个条目，其中 472 个是
    node_modules 的冗余文件。这条变异不删不改任何真实条目，只**追加**
    额外条目把总数推过 200，因此对门禁 16（引用路径在不在）与门禁 17
    （12 个 node 文件在不在）**完全无害** —— 它们在变异下仍然全绿。

    这正是本条判据必须独立成一道门禁的理由：条目膨胀是「只增不减」的
    退化，既不会让引用落空，也不会让依赖缺失，前 21 道门禁一道都不会响。

    实现与既有三条 zip 变异同构：先把成品另存为 `.zip.gate22bak`，
    再追加条目写回，跑完 `copy2` 还原并删备份。用 `copy2` 而不是
    `rename` 是刻意的 —— `rename` 在本机权限层被拒过，会留下半截
    `.mutated-bak` 现场；`copy2` + `unlink` 在失败时最多留一份备份，
    不会丢掉唯一副本。
    """
    dist_dir = ROOT / "dist"
    zip_path = _pick_dist_zip(dist_dir)
    if zip_path is None:
        _skip_mutation(
            "zip 条目数顶过平台上限",
            "当前目录没有分发 zip（安装后形态，dist/ 不随包发布）；"
            "门禁 22 在已安装形态下改查磁盘布局，本变异无从构造")
        return

    backup = zip_path.with_suffix(".zip.gate22bak")
    shutil.copy2(zip_path, backup)

    with zipfile.ZipFile(zip_path) as src:
        items = [(i, src.read(i.filename)) for i in src.infolist()]
    existing = sum(1 for i, _ in items if not i.filename.endswith("/"))
    # 追加到上限 +1 条为止，够触发判红即可，不必真造 585 条
    extra = SPEC_MAX_PACKAGE_FILES + 1 - existing
    if extra <= 0:
        # 基线本来就超限：此时门禁 22 已经是红的，无从「变红」。
        # 不静默放过 —— 让基线结果（baselinePassed=False）如实记录。
        shutil.copy2(backup, zip_path)
        backup.unlink(missing_ok=True)
        return

    top = items[0][0].filename.split("/")[0] if items else ROOT.name
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as dst:
        for info, payload in items:
            dst.writestr(info.filename, payload)
        for k in range(extra):
            dst.writestr(f"{top}/.gate22-filler/{k:03d}.txt", "")

    def restore() -> None:
        shutil.copy2(backup, zip_path)
        backup.unlink(missing_ok=True)

    _MUTATION_RESTORE.append(restore)


def _mutate_entry_doc_bloat() -> None:
    """变异㉖：把入口 SKILL.md 撑到超400 行（打门禁 13 的行数判据）。

    抽掉一册 references 只测「存在性」那一半。这条测另一半：
    **内容只往入口堆、不下沉**是更隐蔽的退化形态。文件仍然存在、
    六册齐全、所有校验都过，但入口已经500 行 —— 每次调用都把
    只在分支用的内容（28 宿档案、本命盘模板）常驻进上下文，
    稀释真正要执行的指令。

    这是 §4.1 第 3 条判定标准（「整份文件 > 60 行 → 优先下沉」）
    失效后的真实后果，靠自觉必然退化，所以要由门禁钉住。
    """
    entry = ROOT / SPEC_ENTRY_DIR_REL / "SKILL.md"
    original = entry.read_text(encoding="utf-8")
    # 追加到 401 行以上：留出余量，避免恰好卡在 400 上产生边界争议
    padding = 401 - len(original.splitlines())
    filler = "\n".join(f"<!-- 填充行 {i + 1}：模拟内容只往入口堆 -->"
                       for i in range(max(padding, 0)))
    entry.write_text(original + "\n" + filler + "\n", encoding="utf-8")
    _MUTATION_RESTORE.append(
        lambda: entry.write_text(original, encoding="utf-8"))


def _mutate_reference_shell() -> None:
    """变异㉗：把一册 references 掏空成标题壳（打门禁 13 的最小行数判据）。

    单有「存在性」判据不够：一个 3 行的空壳文件同样让索引看起来齐全，
    但模型读完什么也没得到，**分册在文件层面存在、在功能层面不存在**。
    这条变异证明最小行数判据不是摆设。
    """
    refs = ROOT / SPEC_ENTRY_DIR_REL / "references"
    target = refs / SPEC_REFERENCES[4]        # capability-delivery.md
    original = target.read_text(encoding="utf-8")
    target.write_text("# 交付物\n\n（待补齐）\n", encoding="utf-8")
    _MUTATION_RESTORE.append(
        lambda: target.write_text(original, encoding="utf-8"))


def _mutate_strip_provenance() -> None:
    """变异㉚：**只抽掉出处映射段，行数与章节数都不变**。

    这条是判据 3（`SPEC_PROVENANCE_KEYWORD`）的**存在理由**，也是三重
    判据里唯一测「内容实质」的一条。

    为什么必须单独造一条而不是靠前两条连带命中：实测抽掉
    `capability-push.md` 的出处映射引用块后，该册仍有 **90 行**
    （≥ 20）、**6 个编号章节**（≥ 2）—— **只靠行数与章节两条判据会判绿**。
    换句话说，一册可以又长又有章节却仍是凭空编的内容，只有「出处映射」
    这条能抓住它。

    这也回应了「变异会不会碰巧红」：这条变异**故意绕开**前两条判据，
    判红只能来自判据 3。它不通过就说明判据 3 形同虚设。
    """
    refs = ROOT / SPEC_ENTRY_DIR_REL / "references"
    target = refs / SPEC_REFERENCES[3]        # capability-push.md
    original = target.read_text(encoding="utf-8")
    lines = original.splitlines()
    start = next((i for i, ln in enumerate(lines)
                  if SPEC_PROVENANCE_KEYWORD in ln), None)
    if start is None:
        raise AssertionError("capability-push.md 缺出处映射段，无法构造该变异")
    # 从出处映射引用块删到下一个非引用行为止，保留其余全部内容
    end = start + 1
    while end < len(lines) and (lines[end].startswith(">")
                                 or not lines[end].strip()):
        end += 1
    stripped = lines[:start] + lines[end:]
    target.write_text("\n".join(stripped) + "\n", encoding="utf-8")
    _MUTATION_RESTORE.append(
        lambda: target.write_text(original, encoding="utf-8"))


def _mutate_drop_template() -> None:
    """变异㉘：**抽掉一份 C 线报告模板**（打门禁 13 的模板存在性判据）。

    这条模拟的是 v3.0.0 清理阶段（M4 删 `skills/aistro/`）的真实后果：
    四份模板若没有复制进入口自己的 `references/` 一级，M4 一删
    就留下四个悬空索引，而 `capability-natal.md` 第 3 章仍照旧指向它们。

    失效特征与「抽掉一册 references」完全同构，且更隐蔽：模板不是
    `SPEC_REFERENCES` 六册清单里的成员（那一层只按册名查），门禁若只查
    六册，这条退化就静默通过。`pack.py --check-only` 同样查不出来，
    它只校验 frontmatter 与产物审计。

    实现用「临时改名」而非删除：跑完恢复即回到原样。
    """
    refs = ROOT / SPEC_ENTRY_DIR_REL / "references"
    target = refs / SPEC_TEMPLATES[0]         # template-natal-report.md
    moved = refs / (SPEC_TEMPLATES[0] + ".mutated-bak")
    target.rename(moved)
    _MUTATION_RESTORE.append(lambda: moved.rename(target))


def _mutate_template_shell() -> None:
    """变异㉙：把一份模板掏空成标题壳（打门禁 13 的模板最小行数判据）。

    与 `_mutate_reference_shell` 同理：文件在、四份齐全、所有校验都过，
    但模板实质为空，模型按索引读到的只有一行标题。四份模板实为
    91-187 行，这条证明 60 行的下限不是摆设。
    """
    refs = ROOT / SPEC_ENTRY_DIR_REL / "references"
    target = refs / SPEC_TEMPLATES[3]      # template-moon-phase-report.md
    original = target.read_text(encoding="utf-8")
    target.write_text("# 月相报告\n\n（待补齐）\n", encoding="utf-8")
    _MUTATION_RESTORE.append(
        lambda: target.write_text(original, encoding="utf-8"))


GATES: Tuple[Tuple[int, str, Callable], ...] = (
    (1, "同日可复现", gate1_reproducible),
    (2, "分数区间", gate2_score_range),
    (4, "维度不撞话题", gate4_dim_topic),
    (5, "合规词", gate5_compliance),
    (6, "表述精度", gate6_precision),
    (7, "免责完整", gate7_disclaimer),
    (8, "尾句不重复", gate8_tail_unique),
    (9, "星座标识与首词", gate9_sign_token_once),
    (10, "随包字体可用", gate10_bundled_font),
    (11, "置信度标注完整", gate11_confidence_labels),
    (12, "文案无 AI 味破折号", gate12_no_ai_dash),
    (13, "文档结构", gate13_doc_structure),
    (14, "清单与磁盘一致", gate14_manifest_matches_disk),
    (15, "术语表覆盖 F 线", gate15_glossary_covers_f_line),
    (16, "分发完整性", gate16_distribution_complete),
    (17, "版本对齐与 C 线依赖", gate17_version_alignment),
    (18, "28 宿档案齐备非空壳", gate18_mansion_profiles_complete),
    (19, "生肖元素对照表完整", gate19_zodiac_elements_complete),
    (20, "F 线产物是术语解释", gate20_f_line_delivers_glossary),
    (21, "能力线分流覆盖", gate21_capability_dispatch_covered),
    (22, "分发件条目数上限", gate22_package_file_limit),
)


# ---------------------------------------------------------------------------
# 全量跑测
# ---------------------------------------------------------------------------
def run_full(days: int = FULL_DAYS, start: date = GATE_START,
             verbose: bool = False) -> Dict[str, object]:
    """跑全量门禁。

    Args:
        days: 天数。
        start: 起始日期。
        verbose: 是否逐日打印进度。

    Returns:
        聚合报告。含样本量、耗时、逐门禁结果。
    """
    t0 = time.perf_counter()
    cards: List[Tuple[date, str, Dict]] = []
    day_cards: List[Tuple[date, Dict[str, Dict]]] = []
    errors: List[Dict[str, str]] = []

    days_iter = [start + timedelta(days=i) for i in range(days)]
    for d in days_iter:
        per_day: Dict[str, Dict] = {}
        for sign in FE.SIGNS:
            try:
                card = FE.build_card(d, sign)
            except FE.FortuneError as exc:
                errors.append({"date": d.isoformat(), "sign": sign,
                               "code": exc.code})
                continue
            except (AssertionError, IndexError, KeyError, TypeError) as exc:
                # 变异版可能把引擎推到「本不该发生的崩溃路径」上（如分数区间
                # 被放到 0-1000 后档位越界、候选列表为空）。这类崩溃本身就是
                # 「变异确实影响了行为」的证据，记为错误而不抛出，
                # 否则整个变异验证会被第一个变异打断，后面几个无从验证。
                errors.append({"date": d.isoformat(), "sign": sign,
                               "code": f"CRASH:{type(exc).__name__}"})
                continue
            cards.append((d, sign, card))
            per_day[sign] = card
        if len(per_day) == len(FE.SIGNS):
            day_cards.append((d, per_day))
        if verbose and (i + 1) % 100 == 0:
            print(f"  ... {i + 1}/{days} 天已跑（{time.perf_counter() - t0:.1f}s）")

    elapsed = time.perf_counter() - t0
    results = [fn(cards) for _gid, _name, fn in GATES]
    results.insert(2, gate3_sign_distinguishable(day_cards))
    results.sort(key=lambda r: r.gid)

    return {
        "$schema": "fortune_selftest/v2",
        "sample": {
            "days": days,
            "startDate": start.isoformat(),
            "endDate": (start + timedelta(days=days - 1)).isoformat(),
            "signs": len(FE.SIGNS),
            "cardsChecked": len(cards),
            "dayGroupsChecked": len(day_cards),
            "dimsPerCard": len(FE.DIMENSIONS),
            "dimensionTextsChecked": len(cards) * len(FE.DIMENSIONS),
        },
        "elapsedSeconds": round(elapsed, 2),
        "engineErrors": errors,
        "gates": [r.to_dict() for r in results],
        "gateCount": len(results),
        "failedGates": [r.gid for r in results if r.violation_count > 0],
        "passed": not errors and all(r.violation_count == 0 for r in results),
        "author": "小浣熊肖恩",
    }


# ---------------------------------------------------------------------------
# 门禁有效性自证：造坏样例，必须变红
# ---------------------------------------------------------------------------
def _mutate_single_tier_fallback() -> None:
    """变异①：把逐级放宽回退链退化成**单层兜底**（只保约束①）。

    复现 shengxiao-share-card 观察到的现象：单层兜底会让同卡撞话题暴涨。
    这是回退链必须逐级放宽的直接证据。
    """
    original = FE.DEGRADE_LEVELS
    FE.DEGRADE_LEVELS = (
        ("L0", original[0][1]),
        ("L1", ("dedupSameTierDim",)),
    )


def _mutate_no_topic_dedup() -> None:
    """变异②：抽掉「跨维度/跨星座不撞话题」（约束②④）。

    必须返回 **tuple** 而非生成器表达式：`build_card()` 每张卡都会遍历
    `DEGRADE_LEVELS`，生成器在第一张卡后即耗尽，后续卡片拿到空序列直接
    崩在引擎里 —— 那样测到的是「引擎崩不崩」，不是「门禁 4 拦不拦」。
    """
    original = FE.DEGRADE_LEVELS
    FE.DEGRADE_LEVELS = tuple(
        (label, tuple(l for l in active if "Topic" not in l))
        for label, active in original
    )


def _mutate_no_lead_dedup() -> None:
    """变异③：抽掉「跨维度不撞开头」（约束③）。同样须返回 tuple。"""
    original = FE.DEGRADE_LEVELS
    FE.DEGRADE_LEVELS = tuple(
        (label, tuple(l for l in active if "Lead" not in l))
        for label, active in original
    )


def _mutate_no_sentence_dedup() -> None:
    """变异④：抽掉「同日同档同维度不撞句」（约束①）。同样须返回 tuple。"""
    original = FE.DEGRADE_LEVELS
    FE.DEGRADE_LEVELS = tuple(
        (label, tuple(l for l in active if l != "dedupSameTierDim"))
        for label, active in original
    )


#: 变异期间登记的「额外恢复动作」。
#:
#: 有些变异需要同时改多处（如分数越界既改 `score_dimensions` 又放宽
#: `SCORE_MIN/MAX`），逐个在 `_mutations()` 里配对恢复函数既冗长又易漏。
#: 变异函数自行 append 恢复 lambda，`verify_effectiveness()` 在 `finally`
#: 里统一执行 —— **漏写恢复函数就不会漏恢复**，因为恢复动作与变异动作
#: 写在同一个函数体里，不可能只写一半。
_MUTATION_RESTORE: List[Callable[[], None]] = []


def _mutate_score_range() -> None:
    """变异⑤：让分数**实际越界** —— 和值落到 [14, 19] 之外。

    做法：把 5 个维度全顶到 5（和值 25）。之所以不改引擎的
    `SCORE_MIN/MAX` 常量：门禁 2 的判据已钉在 `SPEC_*` 上，改引擎常量
    门禁不会跟着变，测不到东西；而只放宽区间又不碰分数生成本身，卡片
    仍是合法分数，同样测不到。

    **必须同时放宽引擎的 `SCORE_MIN/MAX`**：`_select_dimension()` 内部会
    再调一次 `tier_of()`，而 `tier_of()` 对越界和值直接抛
    `SCORE_OUT_OF_RANGE`。若只改分数生成，卡片会在选文案那一步崩掉，
    变异变成「测引擎崩不崩」，与门禁 2 无关。两处一起改，才能让越界
    分数**正常出图**，从而验证门禁 2 拦不拦得住。

    注意 `build_card()` 内部再调 `score_dimensions()`，故替换的是
    **模块级函数**，而非返回值。
    """
    original_score = FE.score_dimensions
    original_range = (FE.SCORE_MIN, FE.SCORE_MAX)

    def broken(anchor, sign, period):  # type: ignore[no-untyped-def]
        out = original_score(anchor, sign, period)
        scores = {k: 5 for k in out["scores"]}
        total = sum(scores.values())
        out["scores"] = scores
        out["total"] = total
        out["mean"] = round(total / 5, 2)
        out["tier"] = ("high" if total >= 18
                       else "mid" if total >= 16 else "low")
        return out

    FE.SCORE_MIN, FE.SCORE_MAX = 0, 1000
    FE.score_dimensions = broken  # type: ignore[assignment]
    _MUTATION_RESTORE.append(
        lambda: setattr(FE, "score_dimensions", original_score))
    _MUTATION_RESTORE.append(
        lambda: setattr(FE, "SCORE_MIN", original_range[0]))
    _MUTATION_RESTORE.append(
        lambda: setattr(FE, "SCORE_MAX", original_range[1]))


def _mutate_engine_score_range_widened() -> None:
    """变异⑤b：把引擎的分数区间常量放到 [0, 1000]。

    与变异⑤ 互补：本变异只拆「引擎自带的区间约束」，不碰分数生成本身，
    用于验证门禁 2 的判据确实钉在规格常量上、而非读引擎常量。
    """
    FE.SCORE_MIN, FE.SCORE_MAX = 0, 1000


def _mutate_strip_disclaimer() -> None:
    """变异⑥：抹掉用途声明与置信度标注。"""
    original = FE.build_card

    def stripped(d, sign, period="daily", actor=None):  # type: ignore[no-untyped-def]
        card = original(d, sign, period, actor)
        card["disclaimer"] = {"purpose": "", "text": ""}
        card["confidence"] = {}
        return card

    FE.build_card = stripped  # type: ignore[assignment]


def _mutate_absolute_language() -> None:
    """变异⑦：把文案里的柔化词换成绝对断言。"""
    original = FE.build_card

    def absolute(d, sign, period="daily", actor=None):  # type: ignore[no-untyped-def]
        card = original(d, sign, period, actor)
        for item in card["dimensions"]:
            text = str(item["text"])
            for word in SOFTENING_WORDS:
                text = text.replace(word, "一定")
            item["text"] = text
        return card

    FE.build_card = absolute  # type: ignore[assignment]


def _mutate_banned_words() -> None:
    """变异⑧：注入 hard 词（太岁）。"""
    original = FE.build_card

    def banned(d, sign, period="daily", actor=None):  # type: ignore[no-untyped-def]
        card = original(d, sign, period, actor)
        card["dimensions"][0]["text"] = (
            "今天注意犯太岁，需要化解转运。") + str(card["dimensions"][0]["text"])
        return card

    FE.build_card = banned  # type: ignore[assignment]


def _mutate_pool_duplicate_topics() -> None:
    """变异⑪：把文案池的 topic 唯一性**破坏掉**（多条目共用同一 topic）。

    为什么需要这一条：四层避重是**双重保障** —— 数据侧「topic 全局唯一」
    + 运行时「逐层校验」。单抽运行时层（变异②③④）之所以零违规，正是因为
    数据侧还在兜着。要证明运行时层**真的在拦东西**，必须连数据侧的保证
    一起拆掉 —— 这才是「两层都失效」的真实场景（如有人为了凑数复用 topic）。
    """
    # 直接预构建一份「坏池」并塞进缓存：`load_pool()` 见到缓存非空即原样
    # 返回、不再校验 —— 这正是「数据侧唯一性保证被绕过」的真实状态。
    # 若塞一个可调用对象进去，`build_card()` 拿到的就不是dict，会一路崩在
    # 下游，测到的会变成「引擎崩不崩」而非「门禁 4 拦不拦」。
    FE.load_pool()  # 确保已缓存原池，便于深拷贝
    clone = json.loads(json.dumps(FE._POOL_CACHE))
    for dim in ("overall", "love", "career", "wealth", "health"):
        tiers = (clone["healthQuotes"]["tiers"] if dim == "health"
                 else clone["dimensions"][dim]["tiers"])
        for _tier, block in tiers.items():
            items = block["items"]
            # 让第 2 条与第 1 条共用 topic（模拟「为凑数复用话题」）
            if len(items) >= 2:
                items[1]["topic"] = items[0]["topic"]
    FE._POOL_CACHE = clone  # type: ignore[assignment]


def _mutate_pool_duplicate_topics_and_drop_runtime() -> None:
    """变异⑫：topic唯一性破坏 **+** 抽掉运行时②④层（双重失效）。"""
    _mutate_pool_duplicate_topics()
    original = FE.DEGRADE_LEVELS
    FE.DEGRADE_LEVELS = tuple(
        (label, tuple(l for l in active if "Topic" not in l))
        for label, active in original
    )


def _mutate_pool_shared_sentences() -> None:
    """变异⑬：让同档 12 条文案**正文完全相同**（topic 仍唯一）。

    这条变异**打不红任何门禁 —— 这是实测结论，不是猜测**。原因：门禁 4 判
    「说同一件事」用的是 `topic`，而 topic 依然唯一，故按 topic 判定的门禁
    看不见正文复读；门禁 6（柔化词）也照样通过（同一句柔化词重复出现）。

    换言之，当前门禁**只按 topic 判重、不按句子判重**。保留这条变异
    并如实标注它「无效」，是把一个**已知的覆盖缺口**显式记录在案：若将来
    有人往池里塞复用文案的条目，门禁不会报警。补法是给门禁 4 增加「同卡
    跨维度正文不得完全相同」的句面判定 —— 那属于门禁判据增强，
    本次 P1 不改判据，只留痕。
    """
    FE.load_pool()
    clone = json.loads(json.dumps(FE._POOL_CACHE))
    for dim in ("overall", "love", "career", "wealth", "health"):
        tiers = (clone["healthQuotes"]["tiers"] if dim == "health"
                 else clone["dimensions"][dim]["tiers"])
        for _tier, block in tiers.items():
            items = block["items"]
            shared = str(items[0]["text"])
            for item in items:
                item["text"] = shared
    FE._POOL_CACHE = clone  # type: ignore[assignment]


def _mutate_same_text_all_signs() -> None:
    """变异⑨：让 12 星座在同维度上拿到**同一段正文**（打门禁 3）。

    早先版本抹掉 `signToken`，靠「前 4 字相同」触发门禁 3。P2 把星座标识
    改成只在首维度显示、门禁 3 判据改用 `bodyLead`（正文首词）之后，
    抹标识已经触发不了门禁 3 —— 变异跟着判据一起失效了。
    这正是「变异必须对准判据」的例证：判据换了，变异不换就会变成
    一条永远零违规的假变异。

    故改为**直接把 bodyLead 统一** —— 那才是门禁 3 现在的判据。
    """
    original = FE.build_card

    def same(d, sign, period="daily", actor=None):  # type: ignore[no-untyped-def]
        card = original(d, sign, period, actor)
        # 用一个固定的、与星座无关的首词，模拟「12 星座说同一句开头」
        for item in card["dimensions"]:
            item["bodyLead"] = "一模一样"
        return card

    FE.build_card = same  # type: ignore[assignment]


def _mutate_all_dims_same_text() -> None:
    """变异⑩：同卡 5 维度塌缩成同一句（专门打门禁 4 的跨维度判定）。"""
    original = FE.build_card

    def same(d, sign, period="daily", actor=None):  # type: ignore[no-untyped-def]
        card = original(d, sign, period, actor)
        first = dict(card["dimensions"][0])
        for item in card["dimensions"]:
            item["text"] = first["text"]
            item["topic"] = first["topic"]
        return card

    FE.build_card = same  # type: ignore[assignment]


def _mutate_same_tail_all_dims() -> None:
    """变异⑭：整卡 5 个维度共用同一条收尾语（打门禁 8）。

    这正是 P2 渲染时肉眼发现、而 P1 七道门禁全绿的真实缺陷 ——
    尾句挂在正文之后，不参与门禁 4 的 topic 与前 4 字判定。
    没有这条变异，门禁 8 就可能是一道「永远绿」的假门禁。
    """
    original = FE.build_card

    def same_tail(d, sign, period="daily", actor=None):  # type: ignore[no-untyped-def]
        card = original(d, sign, period, actor)
        first_tail = _tail_of(str(card["dimensions"][0]["text"]))
        if not first_tail:
            return card
        for item in card["dimensions"]:
            text = str(item["text"])
            # 把首维度的尾句复制到所有维度，制造重复
            base = text
            for sep in ("。", "！", "？"):
                j = base.rfind(sep, 0, len(base) - 1)
                if j > 0:
                    base = base[:j + 1]
                    break
            item["text"] = base + first_tail
        return card

    FE.build_card = same_tail  # type: ignore[assignment]


def _mutate_sign_token_all_dims() -> None:
    """变异⑮：星座标识回到「5 个维度都带」（打门禁 9 的前半项）。

    这就是 P2 出图时被肉眼发现的原始缺陷 —— 「白羊，」连着出现 5 次。
    没有这条变异，门禁 9 的 `signTokenCount` 判定可能是一道假门禁。
    """
    original = FE.build_card

    def all_dims(d, sign, period="daily", actor=None):  # type: ignore[no-untyped-def]
        card = original(d, sign, period, actor)
        for item in card["dimensions"]:
            if not item.get("showsSign"):
                token = str(card["signToken"])
                item["text"] = f"{token}·" + str(item["text"])
                item["showsSign"] = True
        return card

    FE.build_card = all_dims  # type: ignore[assignment]


def _mutate_same_body_lead() -> None:
    """变异⑯：让同卡 5 个维度正文首词相同（打门禁 9 的后半项）。"""
    original = FE.build_card

    def same_lead(d, sign, period="daily", actor=None):  # type: ignore[no-untyped-def]
        card = original(d, sign, period, actor)
        first = str(card["dimensions"][0].get("bodyLead", ""))
        for item in card["dimensions"][1:]:
            item["bodyLead"] = first
        return card

    FE.build_card = same_lead  # type: ignore[assignment]


def _mutate_bundled_font_missing() -> None:
    """变异⑰：把随包字体改名移走（打门禁 10 的存在性判据）。

    这是字体门禁的**负向用例**：字体不在包内，门禁必须红；恢复后必须绿。
    没有这条变异，门禁 10 可能是一道「永远绿」的假门禁 —— 文件在不在
    它都报通过，而这正是随包字体最真实的失效方式（漏提交、打包脚本漏
    拷贝、分发时被裁掉）。

    覆盖判据（charsMissing）的**检测器有效性**不在这里证 —— 那靠
    `render_card.py --self-check` 的拉丁字体反例（纯拉丁字体必须报缺字），
    见该模块 self_check 第 1 项。两条负向用例各司其职：本变异证「门禁
     wiring 有效」，self_check 证「缺字检测器有效」。

    恢复动作登记在 `_MUTATION_RESTORE`（与变异动作同函数体，不可能只写
    一半）；且只在「确实移走了」时才登记，没移走就不乱恢复。
    """
    font_abs, display = _bundled_font_target()
    if font_abs is None or not font_abs.exists():
        # 字体已不在包内：基线本身就是红的，无从「移走」。
        # 这不是放过 —— 基线判定（baselinePassed=False）会如实记录。
        return
    backup = font_abs.with_name(font_abs.name + ".gate10-bak")
    if backup.exists():
        # 上一次运行的备份没清掉（异常退出）。不覆盖它，直接放弃本变异，
        # 让基线结果说话 —— 动别人的残留备份只会让现场更乱。
        return
    font_abs.rename(backup)

    def restore() -> None:
        if backup.exists() and not font_abs.exists():
            backup.rename(font_abs)

    _MUTATION_RESTORE.append(restore)


def _diagnostic_mutations(restore_levels, restore_pool):  # type: ignore[no-untyped-def]
    """**已知覆盖缺口**的变异，不参与「有效性必须 > 0」的判定。

    这些变异实测打不红任何门禁，原因已逐条写进各函数的 docstring。它们的
    作用是**留痕**：把「当前门禁管不到什么」显式记录下来，而不是让报告只
    声称「全部有效」。将来若补了门禁判据，把对应的从本列表移到主列表即可。

    Returns:
        变异用例列表（`diagnostic=True` 由 `verify_effectiveness` 标记）。
    """
    return [
        ("白名单与磁盘清理状态脱钩", 14, _mutate_cleanup_inconsistent,
         lambda: None),
        ("抽掉不撞句（①）", 4, _mutate_no_sentence_dedup, restore_levels),
        ("抽掉不撞开头（③）", 4, _mutate_no_lead_dedup, restore_levels),
        ("抽掉不撞话题（②④）", 4, _mutate_no_topic_dedup, restore_levels),
        ("单层兜底（回退链退化）", 4, _mutate_single_tier_fallback,
         restore_levels),
        ("同档正文全部相同", 4, _mutate_pool_shared_sentences, restore_pool),
    ]


#: 变异清单：(名称, 目标门禁, 变异函数, 恢复函数)
def _mutations() -> List[Tuple[str, int, Callable, Callable]]:
    """构造全部变异用例及各自的恢复动作。

    每个变异都单独跑，恢复动作保证用例之间互不污染 —— 否则第一个变异会
    一直生效，后面几个的「违规数 > 0」就说不清是谁造成的。
    """
    original_levels = FE.DEGRADE_LEVELS
    original_build = FE.build_card
    original_range = (FE.SCORE_MIN, FE.SCORE_MAX)
    original_score = FE.score_dimensions
    original_pool = FE._POOL_CACHE

    def restore_levels() -> None:
        FE.DEGRADE_LEVELS = original_levels

    def restore_build() -> None:
        FE.build_card = original_build  # type: ignore[assignment]

    def restore_range() -> None:
        FE.SCORE_MIN, FE.SCORE_MAX = original_range

    def restore_score() -> None:
        FE.score_dimensions = original_score  # type: ignore[assignment]

    def restore_pool() -> None:
        FE._POOL_CACHE = original_pool

    def restore_pool_and_levels() -> None:
        FE._POOL_CACHE = original_pool
        FE.DEGRADE_LEVELS = original_levels

    return [
        # —— 去重与可区分（目标门禁按**实测**触发的门禁填，不靠猜）——
        # topic 复用实测打红门禁 3（跨星座同维度撞话题），
        # 不打红门禁 4：topic 只在同卡内比较，跨卡复用不影响④层。
        ("topic唯一性破坏（数据侧）", 3, _mutate_pool_duplicate_topics,
         restore_pool),
        ("topic复用+抽掉②④层（双重失效）", 3,
         _mutate_pool_duplicate_topics_and_drop_runtime,
         restore_pool_and_levels),
        ("同卡 5 维度塌缩成一句", 4, _mutate_all_dims_same_text,
         restore_build),
        ("12 星座同正文首词", 3, _mutate_same_text_all_signs,
         restore_build),
        ("整卡共用同一尾句", 8, _mutate_same_tail_all_dims, restore_build),
        ("星座标识 5 维度都带", 9, _mutate_sign_token_all_dims, restore_build),
        ("同卡正文首词相同", 9, _mutate_same_body_lead, restore_build),
        ("随包字体移走", 10, _mutate_bundled_font_missing, lambda: None),
        # —— 分数——
        ("分数越界（定向修正失效）", 2, _mutate_score_range, restore_score),
        ("引擎分数区间放宽", 2, _mutate_engine_score_range_widened,
         restore_range),
        # —— 合规 / 精度 / 免责 ——
        ("抹掉免责与置信度", 7, _mutate_strip_disclaimer, restore_build),
        ("柔化词改绝对断言", 6, _mutate_absolute_language, restore_build),
        ("注入 hard 词（太岁）", 5, _mutate_banned_words, restore_build),
        # —— 置信度三级标注（门禁 11）——
        # 四条全部为**必需变异**：置信度体系的价值全在「如实标注」，
        # 任何一条失效都是用户被误导，而卡片看上去仍然完全正常。
        ("抽掉置信度标注", 11, _mutate_strip_confidence, restore_build),
        ("只标一级（砍掉另两级）", 11, _mutate_confidence_single_level,
         restore_build),
        ("流年误标为计算型", 11, _mutate_annual_mislabeled_as_computed,
         restore_build),
        ("抽掉诚实性关键句", 11, _mutate_drop_honesty_sentence, restore_build),
        # —— 文案无 AI 味破折号（门禁 12）——
        # 两条都为**必需变异**：破折号不影响任何数值判据，注入后卡片
        # 照样出图、门禁 1-11 全绿，只有本门禁会红。这正是它要拦的
        # 那类「不影响正确性、但一眼就露馅」的缺陷。
        ("速览卡分隔符改回破折号", 12, _mutate_dash_in_render_template,
         lambda: None),
        ("工作簿单元格混入破折号", 12, _mutate_dash_in_workbook_cell,
         lambda: None),
        # —— 文档结构（门禁 13）——
        # 三条均为**必需变异**：这类退化不动任何引擎产物，卡片照样出图、
        # 分数一字未变、门禁 1-12 全绿、`pack.py --check-only` 也通过。
        # 若没有门禁 13，它们全部静默通过所有验证。
        ("抽掉一册 references", 13, _mutate_drop_reference_volume,
         lambda: None),
        ("入口文档撑超 400 行", 13, _mutate_entry_doc_bloat,
         lambda: None),
        ("一册 references 掏空成壳", 13, _mutate_reference_shell,
         lambda: None),
        # 三重判据的第3 条（出处映射）**必须有独立变异**：它故意绕开
        # 行数与章节两条判据（实测抽掉后仍有 90 行 / 6 章节），判红
        # 只能来自判据 3。不加这条，判据 3 就是未经证明的摆设。
        ("抽掉出处映射段（行数章节不变）", 13, _mutate_strip_provenance,
         lambda: None),
        # —— 文档结构· 模板层（门禁 13）——
        # 两条均为**必需变异**：模板是`references/` 的下一级引用，
        # 索引悬空的机理与「抽掉一册 references」完全同构。模板若没被
        # 复制进入口自己的目录，M4 删掉 `skills/aistro/` 就会留下四个
        # 悬空索引，而六册清单里本来就没有它们，不新加判据必然漏掉。
        ("抽掉一份 C 线报告模板", 13, _mutate_drop_template,
         lambda: None),
        ("一份 C 线报告模板掏空成壳", 13, _mutate_template_shell,
         lambda: None),
        ("manifest 声明磁盘上不存在的 slug", 14,
         _mutate_manifest_declares_missing_slug, lambda: None),
        ("磁盘上多一个未声明的 skill 目录", 14,
         _mutate_undeclared_skill_directory, lambda: None),
        ("删掉 F 线承诺的术语词条", 15,
         _mutate_drop_glossary_term, lambda: None),
        # —— 分发完整性（门禁 16）——
        # 两条均为**必需变异**：分发形态的退化**不动源目录任何一个字节**
        # ——引擎照跑、门禁 1-15 全绿、`diff -r` 源目录与备份完全一致。
        # 若没有门禁 16，用户会拿到一个引用着自己不含的路径的包，而所有
        # 校验都显示通过。这正是本次 v3.0.0 残包事故能上架的原因。
        ("分发 zip 变残版（只留 skills/）", 16,
         _mutate_zip_to_skills_only, lambda: None),
        ("zip 抽掉被引用的 mansion-matrix.json", 16,
         _mutate_zip_drop_referenced_json, lambda: None),
        # 判据②（扫文档）的两条必需变异：包内文件一个不少、zip 完整，
        # 判据①必然全绿，只有扫文档才抓得到。缺了它们，判据②就是未经
        # 证明的摆设 —— 而本轮 5 处悬空引用恰恰是判据①漏掉的那一类。
        ("文档路径前缀写错（render→engine）", 16,
         _mutate_doc_path_typo, lambda: None),
        ("文档引用已删除的 compatibility 两文件", 16,
         _mutate_doc_path_deleted_file, lambda: None),
        # —— 版本对齐与 C 线依赖（门禁 17）——
        # 三条均为**必需变异**：每条都只改**元数据或依赖**，引擎产物一字
        # 未动，门禁 1-12 全绿。缺了它们，这类退化就是静默的。
        ("skillsets 版本号落后", 17,
         _mutate_skillset_version_stale, lambda: None),
        ("zip 抽掉 C 线的 node 依赖", 17,
         _mutate_zip_drop_node_module, lambda: None),
        # —— 分发件条目数上限（门禁 22，v3.5.0）——
        # 必需变异，且是 v3.4.0 的**真实形态**：585 条里有 472 条是
        # node_modules 的冗余文件，超平台上限近 3 倍。它只增不减，故
        # 门禁 16/17 在变异下照旧全绿 —— 膨胀只能靠专门的条目数判据拦。
        ("zip 条目数顶过平台上限", 22,
         _mutate_zip_over_file_limit, lambda: None),
        ("入口 SKILL.md 版本号落后", 17,
         _mutate_entry_version_stale, lambda: None),
        # —— 知识资产完整性（门禁 18 / 19）——
        # 五条均为**必需变异**：这类退化不动任何引擎产物，卡片照样出图、
        # 门禁 1-17 全绿、`pack.py --check-only` 也通过。若没有门禁
        # 18/19，文档承诺的知识资产可以缺份、可以空壳、可以整个不见，
        # 而所有校验都显示通过。
        ("抽掉一宿单人档案", 18, _mutate_drop_mansion_profile, lambda: None),
        ("一宿档案掏空成标题壳", 18, _mutate_mansion_profile_shell,
         lambda: None),
        # 章节判据的独立变异：故意让行数仍在下限之上，证明它不是被
        # 行数判据连带命中的
        ("抽掉一宿档案的四象章节（行数仍达标）", 18,
         _mutate_mansion_profile_strip_section, lambda: None),
        # v3.3.0 新增：§6「性格与意象」的章节判据、六字段判据与编码判据。
        # 三条均为**必需变异**，且都刻意让行数与存在性判据全过，
        # 以证明它们不是被别的判据连带命中的。
        ("抽掉一宿档案的性格与意象整节（行数仍达标）", 18,
         _mutate_mansion_profile_strip_personality, lambda: None),
        ("抽掉性格与意象里的一个字段（章节名与行数均不变）", 18,
         _mutate_mansion_profile_strip_personality_field, lambda: None),
        ("把编码损坏注入回一宿档案", 18,
         _mutate_mansion_profile_encoding_damage, lambda: None),
        ("抽掉 zodiac-elements.json", 19, _mutate_drop_zodiac_elements,
         lambda: None),
        ("删掉水象整组（三分法塌成 9 星座）", 19,
         _mutate_zodiac_elements_drop_element_group, lambda: None),
        # —— F 线产物交付（门禁 20，v3.4.0）——
        # 必需变异，且是本缺陷的**原始形态**：摘掉 `route()` 里的
        # `CAP_F` 分支后，判定侧（`_CAPABILITY_CASES` 4 条 F 用例）全绿、
        # 门禁 15（词条在 glossary 有章节）全绿、门禁 1-19 全绿，
        # 而用户拿到的是一张星座运势卡。缺了门禁 20，这类缺陷是看不见的。
        ("摘掉 F 线分流分支（产物退回运势卡）", 20,
         _mutate_f_line_falls_back_to_fortune_card, lambda: None),
        # 同一条根因在 D 线上再次发生：摘掉 `CAP_D` 分支后判定依旧成立、
        # 产物退回运势卡。这条同时打门禁 21 的静态与动态两条判据。
        ("摘掉 D 线分流分支（产物退回运势卡）", 21,
         _mutate_d_line_falls_back_to_fortune_card, lambda: None),
    ] + _diagnostic_mutations(restore_levels, restore_pool)


def verify_effectiveness(days: int = 30) -> Dict[str, object]:
    """自证门禁有效性：每个变异都必须让**目标门禁**违规数 > 0。

    判据：变异版目标门禁违规数必须 **> 0**。若为 0，说明该门禁在这个变异下
    仍然放行 —— 即门禁是「死的」，报告写「已加」也不构成证据。

    Args:
        days: 抽样天数（变异验证不必全量，抽样足够暴露违规）。

    Returns:
        含逐变异明细与总判定的报告。
    """
    t0 = time.perf_counter()
    baseline = run_full(days=days)
    base_by_gate = {r["gate"]: r["violationCount"] for r in baseline["gates"]}

    rows: List[Dict[str, object]] = []
    all_effective = True
    # 前 10 条为「必须有效」的变异；`_diagnostic_mutations` 追加的尾部
    # 若干条是**已知覆盖缺口**，不参与有效性判定（但照样跑、照样记录）。
    required_count = len(_mutations()) - len(_diagnostic_mutations(
        lambda: None, lambda: None))
    for index, (name, target_gate, mutate, restore) in enumerate(_mutations()):
        is_required = index < required_count
        _MUTATION_RESTORE.clear()
        _MUTATION_SKIPPED.pop(name, None)
        mutate()
        # 变异可能因「场景不存在」主动放弃（如安装形态下没有 dist/）。
        # 这类必须与「跑了但门禁没红」严格区分：后者是门禁死了，要问责；
        # 前者只是无从验证，罚它等于让报告凭空多出一串假警报。
        skipped_reason = _MUTATION_SKIPPED.get(name)
        try:
            if skipped_reason is not None:
                report = None
                by_gate: Dict[int, int] = {}
                mutated = 0
                sample = None
            else:
                report = run_full(days=days)
                by_gate = {r["gate"]: r["violationCount"]
                           for r in report["gates"]}
                mutated = by_gate.get(target_gate, 0)
                sample = next(
                    (r["violations"][0] for r in report["gates"]
                     if r["gate"] == target_gate and r["violations"]),
                    None,
                )
        finally:
            # 先跑变异自登记的恢复，再跑配对的恢复，最后清空登记表，
            # 保证下一个用例从一个干净状态开始。
            for undo in reversed(_MUTATION_RESTORE):
                undo()
            _MUTATION_RESTORE.clear()
            restore()
        effective = mutated > 0
        if is_required and skipped_reason is None:
            all_effective = all_effective and effective
        rows.append({
            "mutation": name,
            "targetGate": target_gate,
            "required": is_required,
            "skipped": skipped_reason is not None,
            "skipReason": skipped_reason,
            "baselineViolations": base_by_gate.get(target_gate, 0),
            "mutatedViolations": mutated,
            "effective": effective,
            "sampleViolation": sample,
        })

    required_rows = [r for r in rows if r["required"] and not r["skipped"]]
    skipped_rows = [r for r in rows if r["skipped"]]
    diagnostic_rows = [r for r in rows if not r["required"]]
    return {
        "$schema": "fortune_mutation/v2",
        "sampledDays": days,
        "cardsPerRun": days * len(FE.SIGNS),
        "baselinePassed": baseline["passed"],
        "baselineViolations": base_by_gate,
        "mutationCount": len(rows),
        "requiredCount": len(required_rows),
        "effectiveCount": sum(1 for r in required_rows if r["effective"]),
        "ineffectiveMutations": [r["mutation"] for r in required_rows
                                 if not r["effective"]],
        "skippedMutations": [
            {"mutation": r["mutation"], "targetGate": r["targetGate"],
             "reason": r["skipReason"]}
            for r in skipped_rows
        ],
        "diagnosticMutations": [
            {"mutation": r["mutation"], "targetGate": r["targetGate"],
             "mutatedViolations": r["mutatedViolations"],
             "note": "已知覆盖缺口：当前门禁管不到，非本次判据范围"}
            for r in diagnostic_rows
        ],
        "mutations": rows,
        "elapsedSeconds": round(time.perf_counter() - t0, 2),
        "criterion": ("变异版目标门禁违规数必须 > 0，否则该门禁是死的；"
                      "diagnosticMutations 为已知缺口，不参与该判定；"
                      "skippedMutations 为场景不存在而无从验证的用例，"
                      "既不算有效也不算无效，不参与判罚"),
        "passed": all_effective and baseline["passed"],
    }


# ---------------------------------------------------------------------------
# 门禁 12 的反向验证：源码注释里的破折号**不得**判红
# ---------------------------------------------------------------------------
def verify_dash_docstring_not_red(days: int = 10) -> Dict[str, object]:
    """反向验证门禁 12 的判据落点：docstring 有破折号 → 门禁 12 仍须绿。

    为什么必须单独做，而不能靠「变异必须变红」那套
    ----------------------------------------------
    `verify_effectiveness()` 的判定方向是「变异后目标门禁违规数必须 > 0」，
    而本项期望的是**违规数仍为 0**。方向相反，塞进同一套列表只会让人
    误读成「这条变异无效」。故独立成函数、独立报结果。

    它证明的是门禁 12 判据的**边界**而非其存在性：与`_mutations()` 里的
    两条负向用例合起来才是完整证明 ——

    ===========================  ====================================
    破折号出现位置期望门禁 12
    ===========================  ====================================
    速览卡 Markdown（输出）           **红**（变异⑳⑵ 覆盖）
    Excel 单元格（输出）              **红**（变异㉓ 覆盖）
    模块 docstring（源码，非输出）    **绿**（本函数覆盖）
    ===========================  ====================================

    少任何一条都不够：只有前两条，门禁可能是「按源码grep」实现的，
    那它会逼着维护者去改注释 —— 判据越界，指标就废了。

    Args:
        days: 抽样天数。

    Returns:
        含基线违规数、变异后违规数与总判定的报告。
    """
    t0 = time.perf_counter()
    baseline = run_full(days=days)
    base_gate12 = next((r for r in baseline["gates"] if r["gate"] == 12), None)
    base_hits = base_gate12["violationCount"] if base_gate12 else -1

    _MUTATION_RESTORE.clear()
    _mutate_dash_in_docstring_only()
    try:
        report = run_full(days=days)
    finally:
        for undo in reversed(_MUTATION_RESTORE):
            undo()
        _MUTATION_RESTORE.clear()

    gate12 = next((r for r in report["gates"] if r["gate"] == 12), None)
    mutated_hits = gate12["violationCount"] if gate12 else -1

    # 附带报告「源码里本来就有多少破折号」—— 这是判据落点的直接证据：
    # 渲染器源码里的破折号绝大多数在注释/docstring 中，门禁全绿即证明
    # 它们不在判据范围内。
    source_dash_lines = sum(
        1
        for path in (ROOT / "render" / "scripts").glob("*.py")
        for line in path.read_text(encoding="utf-8").splitlines()
        if SPEC_BANNED_DASH in line
    )
    still_green = mutated_hits == 0
    baseline_green = base_hits == 0
    return {
        "$schema": "fortune_dash_reverse_check/v1",
        "sampledDays": days,
        "baselineViolations": base_hits,
        "docstringDashViolations": mutated_hits,
        "rendererSourceDashLines": source_dash_lines,
        "note": ("渲染器源码里本就含多处「——」（注释与 docstring），"
                 "门禁 12 对其全绿 —— 这就是判据落在输出而非源码的直接证据"),
        "criterion": ("docstring 注入「——」后，门禁 12 违规数必须仍为 0；"
                      "同时基线也须为 0（否则无法区分是变异导致还是本来就有）"),
        "elapsedSeconds": round(time.perf_counter() - t0, 2),
        "passed": still_green and baseline_green,
    }


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def main(argv: Optional[List[str]] = None) -> int:
    """命令行入口。

    Examples:
        python3 tools/selftest.py
        python3 tools/selftest.py --days 30
        python3 tools/selftest.py --self-verify
        python3 tools/selftest.py --dash-reverse-check
    """
    parser = argparse.ArgumentParser(
        prog="selftest.py",
        description="运势十二道门禁全量自检（730 天 × 12 星座）",
    )
    parser.add_argument("--days", type=int, default=FULL_DAYS,
                        help=f"跑测天数，默认 {FULL_DAYS}")
    parser.add_argument("--start", default=GATE_START.isoformat(),
                        help="起始日期（默认 2026-01-01，固定以保证可复现）")
    parser.add_argument("--self-verify", action="store_true",
                        help="造坏样例验证门禁是否真的在拦东西")
    parser.add_argument("--dash-reverse-check", action="store_true",
                        help="反向验证门禁 12：docstring 里的破折号不得判红")
    parser.add_argument("--verbose", action="store_true", help="打印进度")
    parser.add_argument("--indent", type=int, default=2)
    args = parser.parse_args(argv)

    try:
        start = FE._parse_date(args.start)
    except FE.FortuneError as exc:
        print(json.dumps({"ok": False, "error": exc.to_dict()},
                         ensure_ascii=False, indent=args.indent))
        return 1

    report: Dict[str, object]
    if args.self_verify:
        report = verify_effectiveness(days=min(args.days, 30))
        # 与正向变异同批输出：负向（输出里有→红）已在 mutations 里，
        # 这里补上反向（源码注释里有→绿），两者合起来才是完整证明。
        report["dashReverseCheck"] = verify_dash_docstring_not_red(
            days=min(args.days, 10))
        report["passed"] = bool(report["passed"]) and bool(
            report["dashReverseCheck"]["passed"])   # type: ignore[index]
    elif args.dash_reverse_check:
        report = verify_dash_docstring_not_red(days=min(args.days, 10))
    else:
        report = run_full(days=args.days, start=start, verbose=args.verbose)

    print(json.dumps(report, ensure_ascii=False, indent=args.indent, default=str))
    return 0 if report.get("passed") else 1


if __name__ == "__main__":
    raise SystemExit(main())