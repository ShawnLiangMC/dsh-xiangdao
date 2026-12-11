# 源材料覆盖矩阵

作者：小浣熊肖恩

| 源材料 | 路径或标识 | 包内位置 | 转化形式 | 状态 |
|---|---|---|---|---|
| 最新研发 PRD | `../mysticism-bazi-analysis/八字传统文化分析技能升级PRD-v2.0-2026-10-05.md` | `SKILL.md`、`workflows/`、`schemas/`、`qa/prd-implementation-audit.md` | 角色、功能、状态机、数据契约、验收 | 已覆盖 |
| 方法论总索引 | `../mysticism-bazi-analysis/KNOWLEDGE-INDEX.md` | `references/knowledge-index.md` | 强制加载顺序与门禁 | 已覆盖 |
| 命局分析决策树 | `methodology/p0-analysis-decision-tree.md` | `references/analysis-method.md`、`prompts/basic-analysis.md` | 分析顺序、判断标准、禁区 | 已覆盖 |
| 流派冲突机制 | `methodology/p0-method-conflict-resolution.md` | `config/school-profiles.yaml`、`examples/multi-school.yaml` | 主/辅/实验 profile 与案例 | 已覆盖 |
| 不确定性方法 | `methodology/p0-uncertainty-boundary-policy.md` | `scripts/boundary_analyzer.py`、`workflows/compare-birth-hours.md` | 边界检测与候选模式 | 已覆盖 |
| 历法时区知识 | `knowledge/p0-calendar-time-knowledge.md` | `references/calendar-time.md`、`schemas/input.schema.json` | 时间口径、审计字段 | 已覆盖 |
| 规则原子库 | `knowledge/p0-rule-atoms.yaml` | `knowledge/rule-atoms.yaml`、`scripts/bazi_rules.py`、`scripts/derive_facts.py` | 规则 ID 与确定性派生 | 已覆盖 |
| 安全语言库 | `knowledge/p0-safe-language-map.yaml` | `knowledge/safe-language-map.yaml`、`scripts/validate_output.py` | 禁止表达与安全改写 | 已覆盖 |
| 反模式库 | `knowledge/p0-anti-patterns.md` | `references/anti-patterns.md`、`qa/error-corpus.yaml` | 反例与回归症状 | 已覆盖 |
| 用户问题本体 | `knowledge/p1-user-question-ontology.yaml` | `knowledge/user-question-ontology.yaml`、`scripts/router.py` | 任务路由 | 已覆盖 |
| 岁运触发机制 | `knowledge/p1-luck-cycle-trigger-model.md` | `prompts/luck-cycle.md`、`playbooks/full-report.md` | 原局—大运—流年协议 | 已覆盖 |
| 证据反证协议 | `methodology/p1-evidence-counterevidence-protocol.md` | `schemas/interpretation.schema.json`、`references/evidence-protocol.md` | Claim 数据契约 | 已覆盖 |
| 起名真实使用 | `knowledge/p1-naming-real-world-usage.md` | `references/naming-real-world-usage.md`、`playbooks/naming.md` | 音形义、系统兼容、降级 | 已覆盖 |
| 隐私与未成年人 | `governance/p1-privacy-minor-high-impact.md` | `governance/privacy-minor-high-impact.md`、`scripts/router.py` | 前置用途门禁 | 已覆盖 |
| 来源与版本治理 | `governance/p1-*` | `governance/source-register.yaml`、`governance/version-governance.md` | 来源登记与版本策略 | 已覆盖 |
| 多流派案例 | `examples/p2-multi-school-cases.yaml` | `examples/multi-school.yaml` | 参数化分歧案例 | 部分覆盖 |
| 时辰差异案例 | `examples/p2-birth-hour-difference-cases.yaml` | `examples/hour-comparison.yaml` | 边界与候选案例 | 部分覆盖 |
| 专业术语图谱 | `knowledge/p2-terminology-graph.yaml` | `knowledge/terminology-graph.yaml` | 术语定义与安全说明 | 部分覆盖 |
| 用户反馈错例 | `qa/p2-feedback-error-corpus.yaml` | `qa/error-corpus.yaml` | 错误症状与修复方向 | 部分覆盖 |
| 脱敏评测集 | `qa/p2-anonymized-report-eval.yaml` | `qa/eval-cases.yaml`、`tests/` | 合成测试与自动回归 | 部分覆盖 |

## 覆盖率

- 源材料条目：20
- 已覆盖：15
- 部分覆盖：5
- 未覆盖：0
- 加权覆盖率：87.5%（已覆盖=1，部分覆盖=0.5）

## 结论

- 结构合规：是
- 专业深度：达到 80% 门槛
- 待加厚：全量规则原子、63 个完整术语、14 个完整报告案例及康熙字典许可审计
