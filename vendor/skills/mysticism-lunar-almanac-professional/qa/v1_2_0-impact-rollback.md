# 1.2.0 影响范围与回滚方案

作者：小浣熊肖恩  
日期：2026-10-13

## 影响范围

### 代码（scripts/）

| 文件 | 变更类型 | 影响说明 |
|---|---|---|
| `almanac_core.py` | 修改 | 新增富字段、时辰、子类型、生肖、双列对照、月份分布、Profile 对照；修正 decision 引用与 Profile 门禁语义 |
| `calendar_engines.py` | 修改 | 新增 `extract_rich_fields` 与 20 类字段常量；区分 available / available_empty / unavailable |
| `decision_engine.py` | 修改 | 改为子类型结构；新增生肖映射与冲煞粗筛；软偏好新增 morning 类型 |
| `exporters.py` | 修改 | 新增分享卡与双列对照 CSV；ICS PRODID 中性化 |
| `hour_engine.py` | 新增 | 时辰层，独立模块，可单独回滚 |
| `validate_package.py` | 修改 | 可选资产条件校验、版本门禁、三项新门禁、品牌词扫描 |
| `pre_upload_audit.py` | 修改 | 审核扩展为五类，含品牌词、命名规范、未引用资源 |

### 知识与配置（knowledge/）

| 文件 | 变更类型 | 影响说明 |
|---|---|---|
| `activities.yaml` | 重写 | 增 subtypes 字段，九类含 23 个子类型 |
| `glossary.yaml` | 重写 | 6 条扩为 31 条三栏词条 |
| `evaluation/authoritative-baseline.json` | 修改 | 新增 rich_field_cases 与 hour_engine_cases |

### 资产与文档

新增 `references/field-catalog.md`、`playbooks/term-glossary.md`、
`templates/candidate-comparison.md`、`templates/term-glossary-card.md`、
`templates/share-card.html`、`qa/second-engine-evaluation.md`、
`qa/usability-test-results.json`、`qa/v1_2_0-changes.md`、
`tests/test_rich_fields.py`、`tests/test_hour_engine.py`、`tests/test_p2_extension.py`。

修改 `SKILL.md`、`README.md`、`CHANGELOG.md`、`_meta.json`、
`examples/*.md`、`qa/pre-upload-audit-report.md`、`qa/security-human-review.md`、
`qa/trace-depth-review.md`。

## 外部接口影响

- 请求 Schema：新增可选 `subtype`（字符串）与 `avoid_zodiac`（字符串）字段。
- 结果 Schema：`decision` 新增可选字段，全部为增量。
- 破坏性变更：**无**。1.1.0 客户端可忽略新增字段继续工作。

## 回滚方案

### 完整回滚

1. 停用 1.2.0，恢复使用 1.1.0 分发包。
2. 1.1.0 目录与 zip 未被修改，可直接复用。
3. 回滚后需重新执行 1.1.0 的包门禁与 22 项回归确认。

### 分层回滚

| 层级 | 回滚动作 | 验证 |
|---|---|---|
| P0 | 恢复 `validate_package.py` 的旧 REQUIRED 列表；移除 `extract_rich_fields` 调用；删除 `rich_field_cases` | 22 项回归 + 门禁 |
| P1 | 停用 `hour_engine.py` 并将 `hour_advice` 固定为 skipped；恢复 `decision_engine.py` 旧结构；删除子类型字段 | 43 项回归 |
| P2 | 移除 `comparison`、`month_distribution`、`profile_comparison` 输出与 `export_share_card` | 43 项回归 |

### 单点回滚

富字段与时辰层均为独立模块，异常时可单独关闭而不影响日期筛选主链路：
- 关闭富字段：设 `RICH_FIELD_MODES` 为空集，standard 档不再加载富字段。
- 关闭时辰层：将 `hour_advice` 返回值固定为 skipped。
- 关闭生肖：忽略 `avoid_zodiac` 输入，不进入决策。

### 回滚前置条件

回滚不依赖外部输入，可随时执行。回滚后须重跑对应层级测试，确认无残留引用。
回滚过程不修改历史结果与 provenance 记录。
