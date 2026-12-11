# 1.2.0 变更说明

作者：小浣熊肖恩  
日期：2026-10-13

## P0 变更

| 变更项 | 内容 |
|---|---|
| 修复包自校验 | `validate_package.py` 的 REQUIRED 列表移除 `vendor/optional-lao-huangli/huangli_calc.py`，改为 OPTIONAL 条件校验：存在则校验非空，缺失不阻断 |
| 门禁升级 | 版本门禁升到 1.2.0；新增富字段基准 10 条、术语库 30 条、子类型结构三项门禁；新增品牌词扫描 |
| 刷新示例口径 | `examples/standard-cases.md`、`before-after-diff-case.md` 按 1.1.0+ available 口径重写，消除与实际输出矛盾 |
| 富字段提取层 | `calendar_engines.py` 新增 `extract_rich_fields`，从内核 raw 提取 20 类富字段，带 status、口径标签与非禁令免责 |
| 富字段接入 | `almanac_core.py` 按档位与 Profile 门禁释放：standard 及以上展示，quick 档返回 skipped，待审或禁用 Profile 全字段 gated |
| 富字段基准 | `authoritative-baseline.json` 新增 10 条 `rich_field_cases` 与 4 条 `hour_engine_cases` |
| 修复格式缺陷 | SKILL.md 资源索引中两处字面量 `\n` 断行错误 |

## P1 变更

| 变更项 | 内容 |
|---|---|
| 事项子类型 | 九类事项拆为 23 个子类型；`decision_engine.py` 新增 `ACTIVITY_SPECS`、`resolve_subtype`；`activities.yaml` 补 subtypes 与要点字段 |
| 子类型接入 | `almanac_core.py` 解析子类型并回写 `decision.activities`，无法解析时如实标注 unresolved；修复决策对象持有旧引用的问题 |
| 时辰层 | 新增 `scripts/hour_engine.py`：日干起子时五鼠遁、十二时辰映射、黄道吉时、日界双口径、软偏好语义声明 |
| 时辰接入 | standard 及以上档位附 `hour_advice`；quick 档返回 skipped |
| 术语白话库 | 扩充至 31 条三栏词条（古籍原义、今解、常被误读），新增 `term-glossary` playbook 与模板 |
| 双列对照 | 新增 `build_comparison`，现实理由与民俗理由分列 |
| 分享卡 | 新增 `export_share_card` 竖版单文件 HTML，内容全量转义、无外链 |
| 第二内核评估 | 完成双轨评估报告，结论为本期不切换（候选内核缺可核验许可） |
| 可用性结果 | 新建 `qa/usability-test-results.json` 为 pending 占位，指标全为 null |

## P2 变更

| 变更项 | 内容 |
|---|---|
| 月份分布 | 新增 `build_month_distribution`，三态（候选、淘汰、信息不足）编码，要求文字标签区分 |
| 生肖粗筛 | 新增 `zodiac_clash`，相冲为软偏好（扣 10 分并标注），不构成硬约束，不收集生日 |
| 多 Profile 对照 | 新增 `build_profile_comparison`，原典版如实标注 evidence_gap，不可计分、不可否决 |
| 导出扩展 | 新增 `export_comparison_csv` 双列对照 CSV；ICS PRODID 改为中性标识 |
| 测试 | 新增 `tests/test_rich_fields.py`、`test_hour_engine.py`、`test_p2_extension.py` |

## 兼容说明

`process_request(request)` 签名不变；两类规范意图、旧意图与六个 legacy aliases
保持映射；顶层 `status/intent/mode/layers` 与四层结构不变；新增字段
（`rich_fields`、`hour_advice`、`comparison`、`month_distribution`、
`profile_comparison`、`subtype_resolution`、`zodiac_scan`）均为增量，
1.1.0 客户端可忽略。`lunar/ganzhi/solar_terms` 状态语义不变。
