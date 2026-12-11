# CHANGELOG

## [3.2.0-P2] - 2026-10-15（体验增强 · P2 层）

P0 完成形态改造、P1 完成路由能力增强，均已通过独立 QA 验收。P2 在其之上做
**体验增强，不改形态、不动引擎**：路由命中日志、分层加载降首屏、可视化交付
作为路由可选形态、对照增益实验设计。**六个引擎的算法、参数、输出结构、
数据底座一个字节都没改。**

### 新增

- `scripts/route_log.py`：**路由命中日志记录器**（P2-1）。只记路由决策
  （时间、问题原文、mode、domain、起卦法、参与层、主判层、是否仲裁、回执可见性），
  白名单字段 12 个，**不记卦象、不记排盘、不记种子**。默认关闭；路径由调用方给出，
  包内无默认日志位置；写失败只在 stderr 提示、不打断主流程。
  单独成文件的原因：`router.py` 的 import 白名单不含 datetime，时间戳与落盘
  逻辑放本文件，由两个入口在 CLI 层经 exec 加载（`route()` 纯函数不碰日志）。
- `scripts/divine.py` 新增 `--form`（P2-3）：交付形态 `markdown`（默认）/
  `html` / `share_card` / `docx`，枚举与 `router.py` 的 `OUTPUT_FORMS`、
  `route-rules.json` 的 `enum_sync.output_forms` 三处一致。可视化形态与
  markdown 报告**同源同一批信封**（`build_report_payload`），不重新起卦；
  docx 须配 `--out`。`--out` 同时支持把 markdown/html 写到文件。
- `references/faq.md`：常见问题十问（P2-2 下沉件）。原 SKILL.md 的八问
  原样迁入，新增两问覆盖 P2 新能力（Q9 交付形态、Q10 命中日志隐私口径），
  已在 SKILL.md 的 L3 可达路径清单登记。

### 变更

- **`scripts/router.py` 新增可选 `--log <路径>`**（P2-1）。决策出来后、
  输出之前写一条命中日志；灰区与折叠档同口径记录。`--log` 不带值或值为空
  返回用法错误 2。`route()` 本身零改动（纯函数与 import 白禁言不变）。
- **`scripts/divine.py` 新增可选 `--log <路径>`**（P2-1）与 `--form` / `--out`。
  markdown 默认形态的输出与 P2 之前**逐字节一致**（固定文案抽为常量
  `ADVICE_ROWS` / `YINGQI_*` / `POEM_LINES` 等，两种渲染器共用）；
  非 markdown 形态的回执改走 stderr，保证 stdout 是可直接落盘的纯净产物。
  新增进程内 `sys.dont_write_bytecode = True`：不带环境变量运行时也不会在
  `scripts/` 留 `__pycache__`。
- **SKILL.md 分层加载**（P2-2）：首屏 18408 → 16266 字符（**-11.6%**，
  token 估算 4602 → 4066）。下沉/压缩：FAQ 整节移 `references/faq.md`；
  仲裁四步表、六段式表、日柱核准表压缩为骨架 + references 指针；
  人格与仪式感两节压缩为骨架；任务状态机表改散文；L3 清单内容列精简。
  P2 自身新增文档（--form/--log、交付形态行、红线 7 的日志例外条款）
  约 1500 字符，已计入净值。**L3 可达路径清单新增 `references/faq.md` 登记，
  总检第八段逐条实存校验不受影响**（实测 57 个路径 token 全部可解析）。
- **`config/route-rules.json`**：`enum_sync` 新增 `output_forms` 四值枚举；
  新增 `output_forms` 块（四形态说明 + 与仲裁正交的硬约束声明 + CLI 用法）。
- **SKILL.md 红线第 7 条与数据合规表**：为 P2-1 增补唯一例外条款——
  调用方显式 `--log` 的命中日志（默认关闭、只记路由决策、不记卦象）。
  不增补就会让红线与已实现行为互相矛盾，属如实修订而非放松。
- **SKILL.md 交付形态表**：「可视化三形态」「路由命中日志」两行标已交付；
  「按 output_form 自动选交付形态」维持**未实现**（`--form` 显式指定已交付，
  按路由计划自动选的编排规则未接进 divine.py）；新增「有无 Skill 对照增益
  实验」行标**未执行**。
- **`scripts/selftest_router.py`** 附加校验 9 → **10 项**：新增
  `check_output_form_sync()`（形态枚举三处一致 + 全部计划取值合法 +
  与仲裁字段无派生）。**未改动任何已有校验的判定标准。**
- **`scripts/selftest_all.py`** 新增 **12 项断言**（不改已有判定标准）：
  P2-1 五项（默认关闭零落盘 / 字段白名单逐项相等 / 日志与决策一致 /
  divine.py 可写 / 写失败不中断）、P2-3 五项（markdown 不回退 / html 产物
  可生成且过脱敏 / docx 五部件 / 形态与仲裁正交 / 非法形态拦截）、
  P2-2 两项（首屏字符数 ≤ 17000 预算 / FAQ 下沉且登记 L3）。包级通过项
  74 → 86；模块级 403 项不变。
- `config/module-registry.json`：`shared.shared_references` 增补
  `references/faq.md`；`shared.entry` 由 `scripts/router.py` 更正为
  `scripts/divine.py`（P1 起 entry 已改 divine.py，此处补齐遗留不一致）。
- `references/migration.md`：未实现清单两项状态更新（首屏 token 预算量化
  **已测**；可视化自动选形改为「显式指定已交付、自动选形仍未实现」）；
  迁移自检清单补 `--form` / `--log` 两行。

### 门禁项数变化

| 项 | P1 | P2 |
|---|---|---|
| 包级总检段数 | 8 | **8（不变）** |
| 包级通过项数 | 74 | **86（+12，纯新增不断言标准）** |
| 第四段断言项 | 14 | **24（+10）** |
| 第八段断言项 | 12 | **14（+2）** |
| 路由层附加校验 | 9 | **10（+1）** |
| 路由用例 | 54 | **54（不变）** |
| SKILL.md 字符数 | 18408 | **16266（-11.6%）** |
| pytest | 381 passed / 97 subtests | **415 passed / 97 subtests（新增 2 个测试文件 34 例）** |
| 数据底座 md5 | `ba9f8758…` | **`ba9f8758…`（不变）** |

### 诚实登记

- **P2-4 对照增益实验未执行**：实验方案落
  `docs/v3-P2-ab-experiment-design.md`（分组、指标、样本量、判定标准、
  所需环境），**本环境无真实宿主与对照组，不得表述为已完成**。
- 「按 `output_form` 自动选交付形态」仍为**未实现**：PRD P2-3 验收①
  （用户说「给我个报告」即路由到可视化形态）本轮**未做**——本轮交付的是
  `--form` 显式指定与枚举/正交约束，自动选形需要新增选路关键词维度，
  有动摇 54/54 路由用例的风险，留待单独一轮。
- `qa/trigger-cases.yaml` 的 `meta.tested` 仍为 `false`：宿主首轮会话
  真实执行仍未进行，本轮全部通过率均为门禁层机器断言结果。
- 版本号三处（SKILL.md / manifest.json / config/shawn.json）维持 3.0.0
  不 bump：与 P1 定点修复同一纪律（diff 最小、版本一致性门禁不覆盖
  CHANGELOG 的阶段标签）。

---

## [3.1.0-P1] - 2026-10-15（路由能力增强 · P1 层）

P0 已完成 v3 单一技能形态改造并通过独立 QA 验收。P1 在其之上做**能力增强，不改形态**：
路由决策可测、单一入口、触发用例单技能口径、回执可见性开关、灰区话术库、迁移文档。

**六个引擎的算法、参数、输出结构、数据底座一个字节都没改。**

### 新增

- `scripts/divine.py`：**单一入口 CLI**（P1-2）。一句自然语言 → 路由 → 逐层起卦 → 仲裁 → 六段式。
  支持 `--dry-run`（只看路由不起卦）、`--json`（结构化输出）、`--seed`（可复现）。
  **六个模块的原 CLI 全部保留**，参数与输出结构一字未改。
- `scripts/selftest_trigger.py`：触发用例集执行器（P1-3）。8 项断言：条数门槛、
  两段字段齐备、无 v2 口径残留、第二段与路由用例集一致、灰区落空层、**实跑router 比对**、
  灰区话术引用可查、**内置负向自检**（七类篡改各造临时副本实跑，退出码须非 0 且指名用例；
  未篡改对照须退出 0。v3.1 定点修复新增，详见 docs/v3-P1-delivery.md 第五节）。
- `references/clarification-scripts.md`：灰区澄清话术库（P1-5）。A1 财运过宽 /
  A2 无事项起卦 / A3 泛运势问法三场景，每场景 3 个风格变体（直白型 / 含糊型 / 追问型），
  编号 `CS-A1-1` 等跨版本稳定。文末登记 3 条已废弃话术及废弃理由。
- `references/migration.md`：v2.2.1 → v3.0.0 迁移指引（P1-6）。形态差异对照表、
  老技能名到新路由的对应、「改路由只改哪个文件」、卸载建议（软提示不强制）、
  九项自检清单、回滚位说明，**未实现项如实标注**（罗盘寻物、按路由自动选交付形态、
  宿主首轮会话实测、首屏 token 预算量化）。
- `config/route-rules.json` 新增三块数据：`domain_plans`（七分域默认决策表）、
  `named_plans`（点名档对照层计划）、`receipt_visibility`（回执可见性开关与折叠触发词）。

### 变更

- **路由表成为唯一事实源**（P1-1）。`scripts/router.py` 不再持有 `DOMAIN_PLANS` /
  `NAMED_PLANS` 字面量，改为从 `config/route-rules.json` 读取。
  `qa/route-cases.yaml` 的分域组用例与该表由 `check_plan_case_sync()` 逐字段双向比对，
  只改一边即判失败。**改路由只改一个 JSON 文件。**
- `qa/route-cases.yaml` 由 19 条扩到 **32 条**：新增点名 1 条、强制对照 1 条、
  灰区 3 条（A1/A2/A3 三个 PRD 场景）、可见性 8 条（A/B/C 三档各 2 条 + 冲突回归 2 条）。
  每条登记输入原话、期望 mode、期望流派集合、期望 `arbitration_required`、判定依据。
- **回执可见性开关落地**（P1-4）。`RouteDecision` 新增三个字段：
  `receipt_visible` / `visibility_trigger` / `visibility_reason`。
  默认可见（输出一行），7 条折叠触发词可一句话折叠。**折叠不影响仲裁**——
  `arbitration_required` / `modules` / `primary` 三字段逐字不变。
- **Q17 冲突处置**：折叠触发词**不得含起卦动词**，**不得是选路关键词的子串**，
  长度须≥ 3。「结论」「流程」「不用说明起卦过程」「别解释卦」四个候选被拒，
  逐条登记拒绝理由在 `route-rules.json` 的 `conflict_policy.rejected_examples`。
  门禁 `check_fold_trigger_conflicts()` 逐条断言。
- **`qa/trigger-cases.yaml` 迁到单技能口径**（P1-3）。判定从v2 的单段
  「命中哪个子技能」改为两段：`expected.activate`（是否命中本技能）+
  `expected.route`（路由是否正确）。文件头的 v2.2.1 字样与失效的
  `execution_guide: qa/README.md` 指向已修。18 条的正向 10 / 反向 5 / 灰区 3 结构不变。
  v2 探针的 18/18 移入 `actual_results.v2_probe` 并标注**口径已变不可与 v3 合并**；
  `meta.tested` 保持 false、`status` 改为 `design_only`。
- `qa/trigger-cases.yaml` 判定口径改写过程中暴露并修复**两个真实路由缺陷**：
  1. 「帮我起一卦看这次面试能不能通过」这类事项已明确的句子被误判灰区
     （原「帮我起一卦」灰区词盖过了分域命中）。改为**灰区词不得盖过已给出的具体事项**。
  2. `daily_fortune` 缺「丢了东西」「哪个方向找」，`deliberation` 缺「坚持还是」
     「放弃还是」，导致 TC-P2、TC-P6 落灰区。已补入 `domain_keywords`。
- `scripts/selftest_router.py` 的最小 YAML 读取器**新增整行注释支持**
  （用例集加了分组注释，读不到会抛错）。复用该读取器，不重复实现第二份解析器。
- `scripts/selftest_router.py` 附加校验由 4 项扩到 **9 项**（新增：路由表与用例集共用事实源、
  折叠触发词无冲突、三档可见性覆盖、用例集头部自洽、灰区话术库齐备）。
- `scripts/selftest_all.py` 第四段**新增 8 项断言**（不改动任何已有断言的判定标准）：
  触发用例两段口径、折叠词与起卦动词无混淆、折叠不影响仲裁、divine.py `--dry-run` 可跑、
  六段式与六列对照表齐备、灰区止步、路由表与用例集共用事实源、迁移文档齐备。
  第四段由 6 项增至 14 项。
- `scripts/selftest_all.py` 段三的 `selftest_*.py` 排除名单由 2 份扩到 3 份
  （新增 `selftest_trigger.py`），**并加一条反向断言**：被排除的三份包级自检
  必须真实存在，防止排除名单变成橡皮图章。**模块级计数仍断言 == 6，未放宽。**
- `manifest.json` 与 `config/shawn.json` 的 `entry` 由 `scripts/router.py` 改为
  `scripts/divine.py`，原入口保留为 `routeEntry` / `route_entry`。
- `references/pre-divination-guidance.md` 的职责收窄为「事项已明确、正式摇卦前」的提醒；
  缺事项时的追问归`references/clarification-scripts.md`。两者的先后顺序写死在 SKILL.md。

### 修复

- `scripts/divine.py` 的一事一占缺陷：六爻层原先用自带兜底爻串另摇一卦，
  与铜钱起卦层卦象不同，同一份报告出现两个卦象。现改为**六爻复用 gua 层的
  `binary_sequence` 与 `changing_positions`**，两卦必同（`references/workflow.md`
  步骤 2 原文即「在步骤 1 的卦象基础上」）。

### 门禁项数变化

| 项 | P0 | P1 |
|---|---|---|
| 包级总检段数 | 8（7 + 4b） | **8（不变）** |
| 第四段断言项| 6 | **14** |
| 路由用例| 19 | **32** |
| 路由层附加校验 | 4 | **9** |
| 触发用例 | 18（单段口径） | **18（两段口径）** |
| 触发层断言 | 无 | **7** |
| pytest | 381 passed / 97 subtests | **381 passed / 97 subtests（不变）** |
| 数据底座 md5 | `ba9f8758…` | **`ba9f8758…`（不变）** |

### 诚实登记

- `qa/trigger-cases.yaml` 的 `meta.tested` 仍为 `false`，`status` 为 `design_only`。
  **宿主首轮会话的真实执行未进行**，本轮所有通过率均为门禁层的机器断言结果，
  不等于宿主实测通过率。
- 按路由自动选交付形态（`output_form` → HTML/分享卡/docx）为**未实现**：
  三种生成脚本都在，编排规则未接进 `divine.py`。
- 首屏 token 预算量化（架构 Q18）为**待测**。

---

## [2.2.1] - 2026-10-14（结构合规与规则门禁）

本轮只改结构合规与规则门禁，不动任何引擎算法与数据底座内容。

### 新增
- `source-map.md`：发布必读。PRD 14 项改进项的落地映射表、包外13 份过程沉淀的去向登记表、跨文件不变量清单。
- `qa/trigger-cases.yaml`与 `qa/README.md`：宿主触发用例最低集（2 应触发 + 2 不应触发 + 1 灰区）与执行方法。当前为设计态，尚未在真实宿主执行。
- 包级总检第六段「措辞门禁」：扫描死期与绝对化措辞，含白名单机制（行内标记加章节与表头继承），不一致时输出文件、行号与该行内容并使总检退出码为 1。
- 日柱先核准铁律：liuyao 与 meihua 的判级流程前置「日柱核准」步骤，推理链顺序固定为核准日柱、定旬空、定用神与体用、判旺衰、判空破、定终级。
- `references/phrasebook.md`：断语参照层，40 条覆盖八类分域，每条带体用对应条件、修正方向、依据字段与反例。层级纪律限定三种合法修正动作（加重语气、附加条件、提示风险点），不改判级档位；全部断语为自建结构化转译，不复制任何古籍原句。
- 单屏分享卡 `assets/share-card.html`（1080×1440 定尺，Canvas 卦符，零依赖离线可用）与 docx 导出 `scripts/cyber_gen_docx.py`（标准库 zipfile 手写 OOXML 五部件，宋体正文黑体标题、1.5 倍行距），cyber SKILL.md 补入口声明与用法。
- liuyao selftest S12 组：五组《周易》本经对照（卦名宫位世应、六爻纳甲干支、六亲、底座爻辞与事象同向）；S12.8 校验「三部著作例题对照未做且待补」的诚实登记存在，本组不含任何声称出自某书的例题。
- gua 的 `references/data-quality-rules.md` 第〇节底本声明：本包底本不是 PRD 指定的中华书局杨天才、张善文《周易》本，核对链为三段式，与权威底本的逐条比对未做，引用标注方式写明。
- 包级总检第一段新增版本号一致性检查：manifest.json 与六技能 SKILL.md frontmatter、config/shawn.json 逐项比对，不一致即失败并指名文件。
- `qa/trigger-cases.yaml` 触发用例由最低集 2+2+1 扩到 **10 正向 + 5 反向 + 3 灰区共 18 条**：条数按 RACCOON 官方封顶解除门槛设定（`no_reverse_tests` 需正向 ≥10 且反向 ≥5，`no_gray_zone` 需灰区 ≥3）；新增用例覆盖首轮零触达的 `yi` 与 `cyber-iching-master`；反向用例按无交集类、「算」字泛化类、风险语义近似类、无关域四类负样本设计。
- cyber `scripts/interpret.py` 数层五行措辞修正：原先「上卦克下卦」一律印「刚柔相济」，而雷山小过（上震木克下艮土）属阳压阳，相济不成立；现按刚柔配对分支，刚上柔下保留「刚柔相济」，其余改印「以上压下，事势偏向上卦」。

### 变更
- xiaoliuren 的 frontmatter `name` 由 `xiaoliuren-divination` 改为 `xiaoliuren`，与目录名一致。
- gua 的 `gen_spring_festival.py` 解耦对 meihua 的跨技能导入：默认只读校验随包表，重建须显式传`--source <lunar-json>`；来源表导出命令写在脚本 docstring。
- cyber-iching-master 的导入风格统一为其余五技能的做法：插入脚本目录后按顶层模块名导入，去掉 `scripts.` 包路径与 `fractions.Fraction`（改为自实现的精确有理数 Ratio）。
- 六个 SKILL.md 红线区各增一条外部内容不可信声明，包级总则同步。
- 段编号统一为六段（结构完整性、品牌与脱敏、子技能自检、端到端冒烟、数据副本一致性、措辞门禁）。
- README 子技能版本列由 2.0.0 更正为 2.2.0，与各 SKILL.md frontmatter 及 manifest 对齐。
- `source-map.md` 同步 R9 至 R12 落地实况：P2-12 的分享卡与 docx 导出已落地（罗盘寻物登记为后续规划）、P2-13 因 phrasebook 落地转为完整、P0-1 步骤③登记原著例题待补；未落地子项表与覆盖率随之更新（完整 11 项、部分 3 项）。
- 主 skillset 文档八类分域节补 phrasebook 引用；包级 README 新增「交付形态与上架范围」节，登记罗盘寻物为未实现的后续规划。
- 版本号统一升 2.2.1：manifest.json、六个 SKILL.md frontmatter、六个 config/shawn.json。

### 门禁结果
- 六子技能 precheck gate 全部 pass（改前 gua、xiaoliuren、cyber 三个 fail）。
- 子技能自检 400 项全绿（gua 68、liuyao 57、meihua 88、xiaoliuren 26、yi 61、cyber 100；较 v2.2.0 的 367 项，liuyao 增 S12 组 23 项、cyber 增 S12 组 26 项与 S13 组 3 项）。
- 各技能 unittest 通过数不低于基线：gua 125、liuyao 19、meihua 62、xiaoliuren 46、yi 49、cyber 80。
- `verify_data.py` C1 至 C6 全通过，四份数据副本 md5 仍全等。
- 版本号一致性检查通过：manifest 与六技能 SKILL.md/config 均为 2.2.1。
- phrasebook 40 条断语引用的 10 个依据字段路径全部经引擎 `--json` 信封实证存在：`result.ben_gua.name`、`result.hu_gua.name`、`result.bian_gua.name`、`result.relation.ben.level`、`result.wangshuai`、`result.xunkong.ti_void`、`result.xunkong.branches`（meihua）、`result.gua_info.judgment`（gua）、`result.shi`（liuyao）、`result.palaces[].gong`（xiaoliuren）。原先 6 条断语引用的裸 `judgment` 已修正为逐字路径 `result.gua_info.judgment`。
- liuyao selftest S12 组与 cyber selftest S12 组通过（后者含 S12.5 对 docx 的四部件解压校验、XML 合法性与免责声明文本校验）。
- cyber selftest 新增 S13 组三例：雷山小过与泽风大过须写「以上压下」、雷地豫保留「刚柔相济」（本轮由触发实测暴露的措辞缺陷，已锁进门禁）。
- 触发用例模型路由探针实测：六子技能注册入宿主用户技能目录后，18 条原话逐条由独立上下文直投，召回 10/10、反向抑制 5/5、灰区处理 3/3，全部符合期望。RACCOON 复评据此解除 `no_reverse_tests` 与 `no_gray_zone` 双封顶，等级由 C 升为 B（87.75 分）。宿主用户首轮会话的发现路径仍待实测，已在 `qa/README.md` 与评测报告中如实标注。

## [2.0.0] - 2026-10-13（P0 正确性根基）

### 新增
- 64 卦全文数据底座（gua/references/hexagrams-full.json）：64 卦辞 + 384 爻辞 + 大象传 + 小象传 + 乾/坤用九用六，共 448+2 条；双来源交叉核对 960 字段，40 处版本差异全部人工裁定并留审计记录；繁简回译校验通过。
- 数据构建管道与独立核对脚本（专家包级 scripts/build_data.py、scripts/verify_data.py）。
- gua：互卦计算、七种变爻取辞代码化（select_texts）、--json 统一信封、--seed 可复现起卦。
- liuyao-yijing：装卦引擎 cast_liuyao.py（京房八宫纳甲/六亲/六神/世应/旬空，纯标准库），结束纯规则型历史。
- meihua-yishu-divination：排盘引擎 meihua.py（互变错综/体用/旺衰/旬空），结束纯规则型历史。
- xiaoliuren：排盘引擎 xiaoliuren.py（三宫/六亲/死活六神）。
- yi：数据层切换为统一底座（hexagram_data.py 改为兼容垫层）。
- cyber-iching-master：修正卦名映射错误、默认数据路径相对化、蓍草法分堆边界收紧。
- 全技能统一结构：SKILL.md（十章）+ README（八段）+ references 六份 + assets + config/shawn.json + examples + tests。
- 各子技能 selftest.py 发布门禁。

### 变更
- 署名统一为「小浣熊肖恩」，许可统一 MIT-0；manifest 移除第三方 namespace 字段。
- 第 33 卦卦名由「遯」改为「遁」（简体规范）。
- 数据底座文本不存标点（v1 judgment 含句读）；呈现层按文句添加句读，不得改字。
- 技能包内品牌中立化（无第三方产品名），全部路径相对化（无本机绝对路径与用户名）。

### 兼容性
- v1 入口全部保留：gui CLI 位置参数、qi_gua(question) 导入函数及返回键集合；yi 的 coin/number/time 子命令与 JSON 键；cyber 的 -m coin -q -s 参数与类 API。
- 删除的仅是 v1 的运行时缓存与占位空目录，不影响接口。
