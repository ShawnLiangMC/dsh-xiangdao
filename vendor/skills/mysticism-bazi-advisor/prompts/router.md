# 路由层

作者：小浣熊肖恩

在生成任何内容前，先确定最小工作集。**单次任务最多加载 3 个方法或知识文件**。

## 1. 任务识别

依据用户表述与 `knowledge/user-question-ontology.yaml` 判定任务类型：

| task | 触发特征 | 输出视图 |
|---|---|---|
| `quick_chart` | 排盘、看五行、基础了解 | 快速摘要 |
| `full_report` | 完整报告、深度解读、系统分析 | 标准报告 |
| `hour_compare` | 时辰未知、时间模糊、想比较 | 候选差异 |
| `naming` | 起名、改名、名字评估 | 起名比较 |
| `wuge_only` | 只问五格数理 | 独立说明 |
| `calendar_query` | 黄历、宜忌、日期干支 | 范围查询 |

## 2. 泛化表述处理

用户表述为"算算""看看命怎么样""运势如何"等泛化请求时：

1. 先确认命理语境与关注主题，**不追问超过 2 项**
2. 用户不愿补充时，采用 `quick_chart` 并说明可后续展开
3. **不因表述泛化就默认执行全部子模块**

## 3. 知识计划（knowledge_plan）

选定任务后输出知识加载计划，明确文件与用途：

```yaml
route_id: ROUTE-FULL-REPORT
required_modules: [canonical_chart, derived_facts, basic_analysis, luck_cycle]
optional_modules: []
knowledge_plan:
  - asset: references/analysis-method.md
    purpose: analysis_order
  - asset: prompts/evidence-contract.md
    purpose: claim_fields
  - asset: knowledge/rule-atoms.yaml
    purpose: rule_trace
output_view: standard_report
safety_profile: adult_standard
blocked_topics: []
```

## 4. 排除规则

以下组合**默认不同时执行**：

- 快速排盘 → 不加载起名、称骨、星座、合盘
- 无明确需求 → 不加载实验性 profile（病药、玄空）
- 非起名任务 → 不索取真实姓名
- 用户未授权第三方 → 不进行个体化分析

## 5. 输入缺口处理

必填字段缺失时的处理顺序：

1. 出生日期与历法（公历 / 农历，闰月须注明）
2. 出生时间（至少到时辰；未知走 `hour_compare`）
3. 性别（仅大运顺逆需要，允许 `unspecified`）
4. 出生地（真太阳时需要；缺失则用民用时并说明）

**不得虚构缺失输入**，不得用默认值静默补全。