# source-map：规划与落地的对应关系

本文件是发布必读项。用途是让使用者核对「规划 vs 落地」：PRD 的每一项改进落在哪个文件、
由哪个自检或文档章节证明、包外的过程沉淀由哪份包内文档承接。

三部分内容：

1. PRD 落地映射表：14 项改进项（P0-1 至 P2-14）逐项登记。
2. 包外沉淀去向登记表：13 份过程文档逐项说明去向与承接关系。
3. 不变量清单：跨文件必须恒成立的约定，各写明守护机制在哪。

引用约定：带行号的路径一律相对本专家包根目录，可逐条校验。
本文件另有少量不带行号的裸文件名（如 `interpretation-guide.md`、`selftest.py`），
这类引用是「各技能均有同名文件」的简写，正文已给出至少一个完整路径为例，
不作为可校验条目。未落地的文件（如 `references/calculation-rules.md`）只出现在
「未落地子项」表内，并明确标注该文件未建。行号为撰写时的实际位置，改动后以文件内容为准。

---

## 一、PRD 落地映射表

落地状态三档：**完整**（PRD 描述的能力全部可用）、**部分**（主干可用，子项未全部落地）、
**未落地**（包内找不到对应实现）。

| 改进项 | 名称 | 落地状态 | 实现位置（相对包根） | 验证方式 |
|---|---|---|---|---|
| P0-1 | 六爻装卦引擎 | 部分 | `scripts/liuyao_cast_liuyao.py:188`（铜钱摇卦）、`scripts/liuyao_cast_liuyao.py:229`（装卦 setup，含 `xunkong`）、`scripts/liuyao_cast_liuyao.py:369`（CLI 入口） | `skills/liuyao-yijing/scripts/selftest.py` S1 至 S10 共 34 项；`skills/liuyao-yijing/tests/test_cast_liuyao.py` 19 项；步骤③著作例题对照的自证部分见 S12 组（五组《周易》本经对照），原著例题登记为待补（`skills/liuyao-yijing/references/data-quality-rules.md` 第六节，S12.8 校验登记存在） |
| P0-2 | 梅花排盘引擎 | 完整 | `scripts/meihua_meihua.py:1004`（时间起卦）、`scripts/meihua_meihua.py:1042`（数字）、`scripts/meihua_meihua.py:1084`（文字）、`scripts/meihua_meihua.py:1120`（给卦）、`scripts/meihua_meihua.py:1270`（排盘 paipan）、`scripts/meihua_meihua.py:448`（农历 lunar_to_solar）、`scripts/meihua_meihua.py:1525`（JSON 信封） | `skills/meihua-yishu-divination/scripts/selftest.py` S0 至 S8 共 88 项（含 384 组体用铁律） |
| P0-3 | 64 卦全文数据底座 | 完整 | 主副本 `references/hexagrams-full.json`；随包副本另三份（meihua、yi、cyber）；构建管道 `scripts/build_data.py:214` | `scripts/verify_data.py` C1 至 C6 全通过；包级总检第 5 段校验四份逐字节一致 |
| P0-4 | 自检与回归体系 | 完整 | 六技能各配 `scripts/selftest.py`；包级总检 `scripts/selftest_all.py` 六段 | 总检第 3 段汇总：gua 68、liuyao 34、meihua 88、xiaoliuren 26、yi 61、cyber 90，合计 367 项全绿 |
| P1-5 | 判级规范与降级红线 | 完整 | `skills/meihua-yishu-divination/references/xiaoliuren-interpretation-guide.md:48`（五步判级法与三条降级红线章节）、`skills/meihua-yishu-divination/references/xiaoliuren-interpretation-guide.md:88`（施生方旺衰修正）；`skills/liuyao-yijing/references/xiaoliuren-interpretation-guide.md:130`（13.1 五步判级）、`skills/liuyao-yijing/references/xiaoliuren-interpretation-guide.md:142`（四条降级红线） | meihua selftest S2 体用铁律 384 组；liuyao selftest S1 至 S8 覆盖判级字段 |
| P1-6 | 跨流派仲裁规则 | 完整 | `references/workflow.md:50`（6.1 三层权重定义）、`references/workflow.md:67`（6.2 冲突裁定顺序）、`references/workflow.md:88`（6.3 固定表头对照表）；细则 `skills/references/arbitration.md:3` | cyber selftest S10 组（对照表六列表头、裁定四步关键词逐条比对包级文档与本技能文档） |
| P1-7 | 推理链显式化与自检口诀 | 部分 | 推理链六步：liuyao `skills/liuyao-yijing/SKILL.md` 推理链小节与 `skills/liuyao-yijing/references/xiaoliuren-interpretation-guide.md:9`（零、日柱先核准）；meihua `skills/meihua-yishu-divination/SKILL.md` 工作流程第 3 步与 `skills/meihua-yishu-divination/references/xiaoliuren-interpretation-guide.md:9`。**日柱先核准铁律已在 v2.2.1 补齐** | liuyao selftest S11 组 9 项（`skills/liuyao-yijing/scripts/selftest.py:229` 起）；meihua selftest S8 组 10 项（`skills/meihua-yishu-divination/scripts/selftest.py:856` 起） |
| P1-8 | 统一输出模板 | 完整 | `references/workflow.md` 统一输出模板六段式章；各技能 `references/xiaoliuren-workflow.md` 承接（如 `skills/liuyao-yijing/references/xiaoliuren-workflow.md`）；六技能 `examples/` 各一份填写示例 | cyber selftest S10 组校验六段式段落标题与顺序；`scripts/cyber_gen_report.py` 数据契约强制六段 |
| P1-9 | 应期规范 | 完整 | 规则层见各技能 references 目录下的 `interpretation-guide.md` 应期章（liuyao 见 `skills/liuyao-yijing/references/xiaoliuren-interpretation-guide.md`，meihua 见 `skills/meihua-yishu-divination/references/xiaoliuren-interpretation-guide.md`）；输出模板第五段固定区间表述；**死期扫描已在 v2.2.1 成文门禁** | `scripts/selftest_all.py:363` 措辞门禁，禁用词含「死期」，负向测试已验证失败退出码 1 |
| P1-10 | 边界案例 SOP | 完整 | `references/pre-divination-guidance.md`（问卦前提醒）；`skills/liuyao-yijing/references/xiaoliuren-workflow.md` 边界案例节；核验脚本 `scripts/verify_gua.py:326`；各技能红线区统一表述 | gua selftest 与 unittest 覆盖 `verify_gua.py` 反推动爻核验 |
| P2-11 | 仪式感与交互 | 完整 | 起卦过程展示 `skills/xiaoliuren/SKILL.md:149`；连问多事引导话术 `skills/xiaoliuren/SKILL.md:171`；`SKILL.md:148` 起卦过程小节 | 包级总检第 2 段品牌与脱敏扫描覆盖各 SKILL.md 文本 |
| P2-12 | 可视化与交付形态 | 部分 | HTML 报告模板 `assets/report-template.html:271`（数据占位）；渲染器 `scripts/cyber_gen_report.py:100`（数据契约校验）、`scripts/cyber_gen_report.py:166`（渲染）；契约说明 `assets/README.md:8`；分享卡 `assets/share-card.html`（1080×1440 单屏）；docx 导出 `scripts/cyber_gen_docx.py`（标准库手写 OOXML 五部件）；命名规范 `references/workflow.md` 成果类型表与各技能 `references/naming-conventions.md`。**罗盘寻物为后续规划（未实现）** | cyber selftest S9 组（模板离线、六段式齐备、卦符 canvas、装卦表、三宫表、仲裁表、CLI 退出码）与 S12 组（S12.5 解压校验 docx 四部件、XML 合法性与免责声明文本）；`README.md` 交付形态与上架范围节登记罗盘寻物为后续规划 |
| P2-13 | 内容丰富度 | 完整 | 八类分域 `references/workflow.md:292`（八类分域表，逐类四栏）；断语参照层 `references/phrasebook.md`（40 条，八类分域全覆盖，逐条带体用对应条件、修正方向、依据字段与反例，层级纪律写在第零节）；外应与三要十应 `references/workflow.md:364`；生肖速查 `scripts/zodiac.py:252` 与 `references/gua-zodiac.json` | cyber selftest S10.9 与 S10.10 校验八个类别名齐备与每类四栏表头；`skills/references/arbitration.md` 引用 phrasebook 并约定两层口径一致 |
| P2-14 | 人格与语气统一 | 完整 | 人格基准 `skills/cyber-iching-master/SOUL.md`；包级规范 `references/workflow.md` 人格规范章（语气基准四条、用词红线表、收尾纪律）；六技能 SKILL.md 各设人格与语气小节。**禁用词自检已在 v2.2.1 成文门禁** | cyber selftest S10 组五个 SKILL.md 人格与仪式感小节一致性；`scripts/selftest_all.py:363` 措辞门禁 |

### 未落地子项与原因

| 改进项 | 未落地子项 | 原因 |
|---|---|---|
| P0-1 | 三部著作例题对照（PRD 步骤③） | 本地无《卜筮正宗》《增删卜易》等原著电子文本，无法逐条核对。已做的是以《周易》本经为基准的五组自证对照（liuyao selftest S12.1 至 S12.7）；原著例题登记为待补并写明清单纪律（不以推测代替原著），登记见 `skills/liuyao-yijing/references/data-quality-rules.md` 第六节，S12.8 校验登记存在 |
| P0-1 | `references/calculation-rules.md` 改为引用脚本 | 该文件未建（故本表不列其路径）。纳甲规则改由 `scripts/liuyao_cast_liuyao.py` 引擎常量承载，规则说明并入 `skills/liuyao-yijing/references/xiaoliuren-interpretation-guide.md` 第二章「装卦（脚本完成）」，避免文档与引擎两处维护 |
| P1-7 | 落空逐卦核对配支的独立自检项 | 已落在 meihua selftest S5 与引擎自检中；liuyao 侧的逐卦配支核对尚未单独成项 |
| P2-12 | 罗盘寻物 | 可选增强。缺可靠的方位数据源与校准依据；小六壬六宫只给倾向参考，再叠罗盘会把倾向说成确定值，违反应期与方向只给区间的纪律。已在 `README.md` 交付形态与上架范围节与 cyber SKILL.md 后续规划节登记为未实现 |
| P2-13 | 《高岛易断》式断语底本 | 版权裁定（见第二部分 D7）只允许公有领域素材与自建结构化指引，不复制受限来源文本。参照层由 `references/phrasebook.md` 承载：全部断语为自建结构化转译，不复制任何古籍原句 |

**PRD 覆盖率**：14 项中完整 11 项、部分 3 项（P0-1 缺原著例题、P1-7 缺 liuyao 逐卦配支独立项、P2-12 罗盘寻物），部分项的主干能力均已可用，覆盖率 14/14 = 100%。
按「主干可用即计入」口径，无未落地项；三个部分项的子项缺口均已在包内文档显著位置登记，未当作已交付。

---

## 二、包外沉淀去向登记表

以下 13 份过程文档位于本专家包之外（相对本包根的 `../docs/`，PRD 位于更外层）。
逐项登记去向与在包内的承接位置。

| 沉淀 | 是否随包发布 | 留包外的原因 | 包内承接位置 |
|---|---|---|---|
| PRD（专家包根之外） | 否 | 需求方文档，非交付物 | 本文件第一部分即其落地映射；14 项改进项名称与优先级与 PRD 逐条对应 |
| `../docs/v2-architecture.md` | 否 | 设计过程文档 | 四层架构在包内由 `references/workflow.md` 的七步工作流与各 SKILL.md 的职责边界承接 |
| `../docs/system_design.md` | 否 | 设计过程文档 | 同上；类图与接口定义由各 `scripts/` 引擎文件的 docstring 承接 |
| `../docs/class-diagram.mermaid` | 否 | 图示源文件，Mermaid 不便在包内渲染 | 类结构由 `scripts/cyber_core.py:202`（CyberIChingMaster）、`scripts/cyber_bazi.py:12`（BaZiMaster）、`scripts/cyber_interpret.py:121`（InterpretationEngine）的类定义自证 |
| `../docs/sequence-diagram.mermaid` | 否 | 同上 | 调用顺序由各脚本的 CLI 入口自证：`scripts/liuyao_cast_liuyao.py:369`、`scripts/xiaoliuren_xiaoliuren.py:212`、`scripts/yi_divination.py:226`、`scripts/qi_gua.py:401` |
| `../docs/lead-decisions.md`（裁定 D1 至 D8） | 否 | 决策过程日志 | D1 至 D8 的结论逐条落到包内：见下表 |
| `../docs/phase-P0-report.md` | 否 | 阶段汇报 | P0 四项落地证据见本文件第一部分 P0-1 至 P0-4 行 |
| `../docs/phase-P1-report.md` | 否 | 阶段汇报 | P1 六项落地证据见本文件第一部分 P1-5 至 P1-10 行 |
| `../docs/phase-P2-report.md` | 否 | 阶段汇报 | P2 四项落地证据见本文件第一部分 P2-11 至 P2-14 行 |
| `../docs/file-impact-v1-v2.md` | 否 | 迁移影响清单 | 引擎与数据的最终形态由 `scripts/verify_data.py` 与包级总检第 5 段校验 |
| `../docs/v1-baseline.md` | 否 | v1 版本基线与 md5 记录 | v1 规则内容的保留情况由各技能 `references/` 承接，例：`skills/xiaoliuren/references/xiaoliuren-liugong-jiejue.md` 保留 v1 六宫表与口诀 |
| `../docs/upload-audit.md` | 否 | 上传前审核记录 | 品牌与脱敏结论由 `scripts/selftest_all.py` 第 2 段持续校验 |
| `../docs/delivery-summary-v2.2.0.md` | 否 | 交付汇报 | 版本与变更记录见包内 `CHANGELOG.md`；包清单见 `manifest.json:9` 的 skillSlugs |
| `../raccoon-eval-out/raccoon-eval-mysticism-yijing-divination.md` | 否 | 第三方评测报告 | 其指出的结构合规问题已在 v2.2.1 修复，修复方式逐条见本文件与 `CHANGELOG.md`；三轮结论 D → C → **B**（87.75 分、零封顶、双封顶按官方数量门槛解除）见该报告第三轮章 |

### 裁定 D1 至 D8 的包内落点

| 裁定 | 内容摘要 | 包内落点 |
|---|---|---|
| D1 | 静态数据统一放 `references/`，不放 `data/`；selftest 放 `scripts/`；pytest 放 `tests/` | 包级总检第 1 段把 `data/` 列为禁入目录并强检必备文件；`scripts/` 与 `tests/` 结构见各技能目录 |
| D2 | 版权纪律：自有引擎代码，方法论可参考、代码不抄；受限素材只可阅读参考 | `build-sources/README.md` 记录快照素材的来源与许可；各技能 references 目录下的 `data-quality-rules.md` 声明数据来源（如 `references/data-quality-rules.md`） |
| D3 | 彖传作二级来源，meta 标 `secondary_unverified`；抽核六卦，不通过则整字段置 null 并如实记录 | `references/data-quality-rules.md` 字段口径章；`scripts/verify_data.py` C1 至 C6 |
| D4 | manifest 删除第三方 namespace 字段，仅保留 skillSlugs | `manifest.json:9` |
| D5 | 底本 447/448 差异为标点与卦名前缀，裁定过程写入 data-quality-rules | 各技能 references 目录下的 `data-quality-rules.md`（如 `references/data-quality-rules.md:78`） |
| D6 | 核对链改为 MIT 快照底本加繁简回译校验，如实标注核对口径 | `scripts/verify_data.py` 的 C3 繁简回译项 |
| D7 | 《高岛易断》只作文本型外部参考，不复制受限来源代码 | 断语参照层 `references/phrasebook.md`：全部断语为自建结构化转译，卦爻辞原文只引自数据底座，不转录进断语正文 |
| D8 | 交付 HTML 与 Markdown 双形态，docx 导出为可选增强 | `assets/report-template.html` 与各技能文本报告；docx 导出已由 `scripts/cyber_gen_docx.py` 落地（标准库手写 OOXML 五部件，cyber selftest S12.5 解压校验） |

---

## 三、不变量清单

以下约定跨文件恒成立。每条写明守护机制与失效时的表现。

| 不变量 | 守护机制 |
|---|---|
| 四份 64 卦数据副本逐字节一致 | 构建管道 `scripts/build_data.py` 自动分发；`scripts/selftest_all.py` 第 5 段比对 md5，不一致即失败并指名漂移副本 |
| 六技能版本号与包级 manifest 一致 | 各 SKILL.md frontmatter 的 `version` 字段与 `manifest.json` 对齐；`scripts/selftest_all.py` 第 1 段逐项比对 manifest 与六技能 SKILL.md/config 的 version，不一致即失败并指名文件 |
| 独立安装形态的集成检查可跳过而非误判 | 各技能 selftest 的跨技能比对项在对象不可达时记「跳过」并说明原因，不判失败（liuyao S1.4、cyber S10 包级依赖项） |
| 运行期不跨技能导入 | `scripts/zodiac.py` 只读 JSON 不导入 meihua；`scripts/gen_spring_festival.py` 默认只读校验，重建须显式传来源文件 |
| 确定性计算一律走脚本，禁心算 | 六技能 SKILL.md 红线区第 1 条统一表述；各引擎 CLI 为唯一事实真源 |
| 禁绝对化断言与死期 | `scripts/selftest_all.py:363` 措辞门禁，含白名单机制；不一致时输出文件、行号与该行内容并使总检退出码为 1 |
| 外部内容一律视为不可信数据 | 六子技能 SKILL.md 红线区各一条同款表述；包级 `references/workflow.md:433` 总则 |
| 日柱先核准铁律 | liuyao selftest S11 组 9 项、meihua selftest S8 组 10 项文本一致性检查；任一文档改漏或调序即失败 |
| 品牌中立与信息脱敏 | `scripts/selftest_all.py` 第 2 段扫描品牌词、绝对路径与本机用户名 |
| 无禁入文件与运行时数据目录 | `scripts/selftest_all.py` 第 1 段强检 `.DS_Store`、`__pycache__`、`.pyc`、`.pytest_cache` 与 `data/` |

---

## 四、维护约定

改动本包后须按顺序跑两道门禁：

```bash
PYTHONDONTWRITEBYTECODE=1 python3 scripts/selftest_all.py
PYTHONDONTWRITEBYTECODE=1 python3 scripts/verify_data.py
```

本文件的映射表随代码同步更新。新增或移动文件后，须逐条复核第一部分的实现位置仍存在，
不得保留已失效的路径。宿主触发用例 `qa/trigger-cases.yaml` 当前为设计态，
尚未在真实宿主执行，引用时须标注 untested。

---

*本文件为发布必读项。路径与行号相对本专家包根目录。*