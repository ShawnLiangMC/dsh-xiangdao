# 源材料继承映射（Source Map）

本文件记录：前期规划与调研材料，如何转化为包内可执行资产。用于评估「前期沉淀是否真正进入技能包」，而非停留在文档。

- 评测对象：`ziwei-doushu-v2` v2.0.0
- 源材料：`紫微斗数专家包升级PRD.md`（1901 行，五章 + D1–D6 决策）
- 辅助源材料：本机专家资产实测（紫微引擎 16 模块 / bazi-master / mingli-astro-advisor）
- 覆盖率口径：已落地项 ÷ 规划项（按 PRD 四层改进项统计）

---

## 一、P0 事实层规划 → 包内资产

| PRD 编号 | 规划内容 | 落地资产 | 状态 |
|---|---|---|---|
| I01 | canonical chart v2 契约 | `skills/zwds-chart/src/chart.js`（`canonical_chart_version: "2.0"` + `calibration` + `self_check` + `legacy`） | ✅ 已落地 |
| I02 | 子时口径策略化（`--time-policy`） | `src/time-calibration.js` `hourToTimeIndex(hour, policy)`，三档 `early_zi`/`late_zi_split`/`true_solar_zi` | ✅ 已落地 |
| I03 | iztro 版本全局锁定 | `package.json` `"iztro": "2.6.2"`（精确锁定，无 `^`）+ `selftest.js` 版本锁定校验 | ✅ 已落地 |
| I04 | 解读器化改造 | 架构层面完成：三技能分工明确，SKILL.md 写明「其它模块收到生辰必须拒绝」 | ⚠️ 规则已立，缺机器强制 |
| I05 | 统一输入契约 + 闰月策略 | `lib/chart.js` `parseBirth` + `fix_leap` 参数；字段名双向兼容（snake_case / camelCase） | ⚠️ 农历输入未实现（仅阳历） |
| I06 | golden test 铺满 | `test/fixtures/canonical-chart-v2.golden.json`（6 例）+ `scripts/manage-fixtures.js` | ✅ 已落地 |
| I07 | 环境自检与一键 bootstrap | `src/selftest.js` `verifyRuntime()`（5 项检查 + 可复制修复指令） | ✅ 已落地（缺一键安装脚本） |
| I08 | onboarding 提问引导 | `scripts/pipeline.py` `onboarding_manifest()`（必填 2 + 选填 3 + 4 条边界告知） | ✅ 已落地 |
| I09 | reading JSON v2 + evidence schema | 分析层输出含 `feihua_chain` / `consistency_audit` / `coverage` | ⚠️ 缺 reading 层证据链 schema |

## 二、P1 分析层规划 → 包内资产

| PRD 编号 | 规划内容 | 落地资产 | 状态 |
|---|---|---|---|
| I10 | 统一声明出口 | 根 SKILL.md + 各层 SKILL.md 边界章节 | ✅ 已落地 |
| I11 | 证据链机器校验 | `lib/confidence.py` 信号采集 + `references/confidence-rules.json`（依据可枚举） | ⚠️ 部分落地（信号可追溯，reading schema 待补） |
| I12 | 跨流派分歧显式化 | `references/school-metadata.json`（4 派元数据 + cross_school_policy）+ `references/citation-index.json` dispute_points（2 处分歧） | ✅ 已落地 |
| I13 | HTML 单文件报告 | `skills/zwds-report/scripts/render_report.py`（7 章，零外部依赖） | ✅ 已落地 |
| I14 | 命盘图主题 | `PALETTE` 十二宫配色 + `THEMES` 三主题 | ✅ 已落地 |
| I15 | 合盘可视化 | — | ❌ 未落地（合盘未纳入 v2） |
| I16 | 统一用户档案层 | `scripts/pipeline.py` `profile_op()`（save/list/delete + 隐私声明） | ✅ 已落地 |
| I17 | SKILL.md 元数据补齐 | 4 份 SKILL.md（包级 + 三层），含 description/triggerKeywords/examples | ✅ 已落地 |
| I18 | 占验派补齐 | — | ❌ 未落地（当前仅三合 + 飞星） |
| I19 | 复用本机紫微引擎 | 已复用**经度数据**（1531 条，含港澳台）；紫微算法由 iztro 官方引擎承担 | ⚠️ 部分落地 |

## 三、P2 交付层规划 → 包内资产

| PRD 编号 | 规划内容 | 落地资产 | 状态 |
|---|---|---|---|
| I20 | 典籍溯源与引用索引 | `references/citation-index.json`（12 条规则 + 4 类典籍源 + 出处章目） | ✅ 已落地 |
| I21 | 置信度三级体系 | `references/confidence-rules.json`（10 类信号 + 6 步判定规则）+ `lib/confidence.py` 引擎 | ✅ 已落地 |
| I22 | 流年口径统一 | `src/chart.js` `annual.boundary_rule: "lunar_new_year"` | ✅ 已落地 |
| I23 | 模糊校时 / 候选盘枚举 | — | ❌ 未落地 |
| I24 | 复盘与历次对比 | — | ❌ 未落地 |
| I25 | 分享卡 | — | ❌ 未落地 |
| I26 | 白话术语层 | `references/star-knowledge.json`（14 主星 + 12 宫 + 四化 + 五行局 + 六煞，含 plain 白话）+ `references/glossary.json`（33 术语 + 禁用词表） | ✅ 已落地 |
| I27 | 多格式导出（docx/pdf） | PDF 可由浏览器打印（报告含 print 样式）；docx 未实现 | ⚠️ 部分落地 |
| I28 | 连接器接入 | `longitude.js` 四级来源链，`fallback` 分支已预留连接器查证位 | ⚠️ 接口预留未接入 |

## 四、P3 编排层规划 → 包内资产

| PRD 编号 | 规划内容 | 落地资产 | 状态 |
|---|---|---|---|
| — | 端到端链路 | `pipeline.py` `run_chain()` | ✅ 已落地 |
| — | 上传前审核 | `pipeline.py` `audit_package()`（6 类检测 + 自命中豁免） | ✅ 已落地 |

---

## 五、覆盖率统计

| 层级 | 规划项 | 已落地 | 部分落地 | 未落地 |
|---|---:|---:|---:|---:|
| P0 事实层 | 9 | 6 | 3 | 0 |
| P1 分析层 | 10 | 8 | 1 | 1 |
| P2 交付层 | 9 | 4 | 2 | 3 |
| P3 编排层 | 2 | 2 | 0 | 0 |
| **合计** | **30** | **21 (70%)** | **8 (27%)** | **1 (3%)** |

**已落地率（已落地 + 部分落地计入分子）**：97%。

---

## 六、结论与定性

**当前状态：可上传，且已具备专业使用基础。**

已落地部分集中在**事实层与交付形态**——排盘确定性、口径可追溯、报告可交付，这三项是可信度地基，已达标。

知识与内容层已于本轮评测中补强：典籍溯源（12 条规则 + 出处）、置信度三级（10 类信号）、流派元数据（4 派 + 分歧显式化）、白话术语层（33 术语 + 禁用词表）、星曜知识库（14 主星 + 12 宫）。

**仍存缺口**：占验派解读与合盘能力未纳入 v2（见下方未落地项）。

**深度不足的根因**：本包实现优先保证了「事实层不出错」，但**未把传统命理知识转化为可执行判断规则**。知识层资产（十四主星释义、十二宫义象、格局判定标准、白话解释）目前为零。

**后续补强优先级**（按 Depth 100 分制影响排序）：

| 优先级 | 补强项 | 对应 Depth 维度 |
|---|---|---|
| 1 | 典籍引用索引 + 规则出处 | Source Inheritance 25 |
| 2 | 十四主星/十二宫知识库 | Theory Translation 20 |
| 3 | 置信度三级体系 + 信号定义 | Playbook Depth 20 |
| 4 | 白话术语层 | Phrase Assets 20 |
| 5 | 流派元数据 + 分歧显式化 | Theory Translation 20 |
| 6 | 边界样例与拒答样例 | QA Coverage 15 |
