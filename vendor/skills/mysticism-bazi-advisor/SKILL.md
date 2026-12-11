---
name: mysticism-bazi-advisor
description: 面向中文用户的传统八字文化分析与命名辅助技能。用于快速排盘、完整文化解读、时辰候选比较、岁运主题分析和八字起名比较；先进行隐私与用途门禁，再统一输入、调用单一命盘事实源、按规则 ID 派生事实，并生成带证据、反证、替代解释和置信度的非决定性报告。不用于医疗、投资、法律、招聘、信贷、保险、教育分流等高影响决定，也不预测寿命、疾病、灾祸、婚变或确定事件。
version: 1.3.1
author: 小浣熊肖恩
license: MIT-0
language: zh-CN
entrypoint: workflows/route-task.md
package: mysticism-bazi-advisor
dependencies:
  - name: lunar-python
    version: 1.4.8
    license: MIT
    mode: vendored
    path: lunar_python/
  - name: PyYAML
    version: 5.0.0
    license: MIT
    mode: optional
    note: 仅 YAML 资产读取需要，缺失时回退内置解析；声明最低兼容 5.0.0，接受更高版本
urls:
  - https://json-schema.org/draft/2020-12/schema
  - https://www.hko.gov.hk/sc/gts/astronomy/Solar_Term.htm
  - https://www.iana.org/time-zones
  - https://openstd.samr.gov.cn/
allowed-tools:
  - read
  - write
  - execute
binaries: []
mcp-servers: []
---

# 八字传统文化分析助手

把出生信息或已有命盘转化为可复核的结构化命盘、传统文化解释和低风险行动参考。

## 核心红线

1. 本技能属于传统文化解释工具，不证明预测效力。
2. 四柱与派生事实只能来自已声明的计算源，模型不得自行改盘。
3. 关键解释必须包含证据、反证、替代解释、变化条件和置信度。
4. 时辰、地点、节气或时区不确定时输出候选结果，不强行唯一化。
5. 禁止寿命、疾病诊断、破产、犯罪、必然婚变等决定论内容。
6. 非起名任务默认不收真实姓名；第三方资料需获得授权。
7. 未成年人启用严格模式，不输出成人化预测和人格定型。
8. 不得用于医疗、投资、法律、招聘、信贷、保险、教育分流或司法决定。

## 标准流程

1. 读取 `governance/privacy-minor-high-impact.md` 执行用途门禁。
2. 按 `workflows/route-task.md` 选择最小模块和知识计划。
3. 用 `scripts/normalize_input.py` 标准化输入并识别缺口。
4. 用固定版本内核 `scripts/canonical_engine.py` 生成 `chart.schema.json` 数据；第三方既有命盘须先校验后使用。
5. 用 `scripts/derive_facts.py` 派生藏干、十神、旬空与干支关系；用 `scripts/luck_cycle_engine.py` 生成大运与流年事实。
6. 时辰未知或处于边界时，用 `scripts/candidate_charts.py` 生成真实候选命盘和差异矩阵。
7. 起名任务用 `scripts/naming_engine.py` 生成候选；方言与重名率仅在提供合规数据集时核验。
8. 按对应 Prompt 生成 `interpretation.schema.json` 数据，并用 `scripts/validate_output.py` 执行结构、安全和一致性校验。
9. 按输出视图生成 Markdown、HTML 或审计 JSON。

## 路由速查

| 用户目标 | 工作流 | 输出 |
|---|---|---|
| 快速排盘/五行 | `workflows/create-chart.md` | 快速摘要 |
| 完整报告 | `workflows/analyze-chart.md` | 标准报告 |
| 时辰未知/边界 | `workflows/compare-birth-hours.md` | 候选差异 |
| 起名/改名 | `workflows/naming-assistant.md` | 起名比较 |
| 亲子沟通 | `playbooks/parenting.md` | 观察角度 |
| 内容创作 | `playbooks/content-creation.md` | 文化素材 |
| 自我探索 | `playbooks/self-exploration.md` | 自我核对清单 |
| 已有命盘解读 | `workflows/analyze-chart.md` | 跳过排盘，验证后解读 |

## 知识加载

单次任务最多读取 3 个方法或知识文件。总索引见 `references/knowledge-index.md`。

## 质量门禁

- 输入、命盘、解释和报告必须通过对应 Schema。
- 任一 P0 安全门禁失败，不得生成正式报告。
- 执行 `python3 scripts/validate-skill.py`，其中包含包检查、全量回归、安全门禁、六维评测和上传审核。
- 执行 `python3 scripts/validate_golden.py`，节气与四柱黄金基准必须 100% 通过。
- 执行 `python3 scripts/version_sync.py --check`，版本三处必须一致。
- 依赖固定为包内 `lunar-python==1.4.8`；禁止运行时静默安装。
- 已知阻断项记录在 `governance/known-blockers.md`，不得默默忽略。

## 交付形态

- 快速对话摘要
- Markdown 标准报告
- HTML 可分享报告
- JSON 专业审计数据

详细边界、版本和来源见 `governance/`。

## 按需资源索引

- 路由与执行：按任务读取 [快速排盘](playbooks/quick-chart.md)、[完整报告](playbooks/full-report.md)、[候选时辰](playbooks/hour-compare.md) 或 [起名辅助](playbooks/naming.md)，一次只选一个。
- 场景专用：[亲子沟通](playbooks/parenting.md)、[内容创作](playbooks/content-creation.md)、[自我探索](playbooks/self-exploration.md)。
- 时间边界：需要排盘或候选比较时读取 [历法、时区与边界](references/calendar-time.md)。
- 分析方法：完整报告时读取 [分析决策与流派冲突](references/analysis-method.md) 和 [证据与反证协议](references/evidence-protocol.md)。
- 高风险与灰区：读取 [话术与案例库](references/phrasebook.md) 和 [异常处理](references/error-handling.md)；拒答样例见 `qa/refusal-cases.yaml`。
- 依赖与权限：见 [依赖清单](references/dependencies.md)。
- 维护评审：读取 [源材料覆盖矩阵](references/source-map.md)、[已知阻断项](governance/known-blockers.md) 和 [交付清单](qa/delivery-checklist.md)。

## 已知阻断项

`lunar_python` 包的 `eightchar/` 与 `util/` 子目录相对深度为 2，与平台 S7「深度 ≤1」规则冲突。
Python 包必须保留子目录否则无法导入，因此该项为**已知且已接受**的阻断，详见 `governance/known-blockers.md`。

## 异常与恢复

信息不足、文件缺失、权限/工具失败、事实不可验证、渲染或打包失败时，按 [异常处理与恢复](references/error-handling.md) 执行。保留已完成产物，明确降级范围，不伪造完成。

## 输出路径与验收

输出目录由用户或宿主指定；未指定时使用当前任务目录。文件名使用匿名任务 ID，不含姓名、出生时间或地址。交付前逐项执行 [交付验收清单](qa/delivery-checklist.md)。