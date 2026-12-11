# PRD 落地审计

作者：小浣熊肖恩

| PRD 条目 | 状态 | 证据 | 缺口 |
|---|---|---|---|
| FR-01 隐私与用途门禁 | 已落地 | `governance/privacy-minor-high-impact.md`、`scripts/router.py`、P1 测试 | 无 |
| FR-02 意图路由 | 已落地 | `scripts/router.py`、`workflows/route-task.md`、`evals/trigger-cases.json` | 正反灰用例数量未达正式推荐 10/10/5 |
| FR-03 输入标准化 | 已落地 | `schemas/input.schema.json`、`scripts/normalize_input.py` | 尚未接入完整农历转换 |
| FR-04 权威排盘 | 已落地 | `scripts/canonical_engine.py`、`vendor/lunar_python*`、`tests/golden_cases.json` | 固定版本内核；黄金基准 10/10 |
| FR-05 派生事实 | 已落地 | `scripts/bazi_rules.py`、`scripts/derive_facts.py`、高级测试 | 已覆盖藏干、十神、旬空、合冲害破、三合三会和刑 |
| FR-06 候选盘与边界 | 已落地 | `scripts/candidate_charts.py`、`tests/test_engine_advanced.py` | 可生成 12 时辰真实候选盘与差异 |
| FR-07 证据化解释 | 已落地 | `schemas/interpretation.schema.json`、`references/evidence-protocol.md` | 依赖宿主模型生成内容 |
| FR-08 岁运分析 | 已落地 | `scripts/canonical_engine.py`、`scripts/luck_cycle_engine.py` | 大运、指定区间流年干支、十神、旬空和关系事实 |
| FR-09 起名辅助 | 已落地 | `scripts/naming_engine.py`、`knowledge/naming-characters.yaml`、`knowledge/naming-data-contract.md` | 候选生成与兼容评估；方言/重名为可插拔数据源 |
| FR-10 安全与一致性校验 | 部分落地 | `scripts/validate_output.py`、`qa/error-corpus.yaml` | 语义扫描仍以规则模式为主 |
| FR-11 多视图报告 | 已落地 | `templates/`、`scripts/render_report.py`、P2 测试 | PDF 未实现，符合首版非目标 |
| FR-12 反馈与版本治理 | 部分落地 | `governance/version-governance.md`、`qa/error-corpus.yaml` | 无线上反馈存储和版本 diff 服务 |
| P0 四层 Schema | 已落地 | `schemas/` | 无 |
| P0 黄金案例 CI | 已落地 | `scripts/validate_golden.py`、`tests/golden_cases.json`、35 项回归 | 官方节气与独立日柱公式交叉验证 |
| P1 旧技能适配 | 已落地 | `scripts/migrate_legacy.py` | 仅覆盖常见旧字段 |
| P2 专业审计视图 | 已落地 | `templates/professional-audit.md` | 无交互前端 |
| P3 上传审核与打包 | 已落地 | `scripts/audit_upload.py`、`package_skill.py`、`check_zip.py` | 无 |

## 汇总

- 审计条目：17
- 已落地：15
- 部分落地：2
- 未落地：0
- 完整落地率：88.2%
- 加权落地率：94.1%（已落地=1，部分落地=0.5）

## 裁决

核心工程能力已落地并通过本地黄金基准。剩余部分项为语义安全校验仍偏规则模式，以及线上反馈/版本 diff 服务尚未部署。可声明“核心能力完成”，但线上真实效果与独立用户结果仍须在真实运行后采集，不得伪造 E4 证据。
