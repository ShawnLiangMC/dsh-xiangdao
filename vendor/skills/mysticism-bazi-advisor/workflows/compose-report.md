# 报告编排

作者：小浣熊肖恩

## 主流程

1. **只消费已通过 `validate_output.py` 校验的 chart 与 interpretation**。
2. 选择视图：`quick` / `standard` / `professional_audit` / `naming_comparison`。
3. 摘要先行；详细规则、完整岁运与审计日志进入附录或折叠区。
4. HTML 中全部用户文本经 `html.escape` 转义。
5. 按视图生成 Markdown / HTML / JSON，**三格式事实字段必须一致**。

## 视图选择

| 视图 | 目标用户 | 默认长度 |
|---|---|---|
| `quick` | 初次体验、单点问题 | 1 屏 |
| `standard` | 普通个人用户 | 6–10 节 |
| `professional_audit` | 爱好者、咨询师、QA | 附录式，含规则 ID 与引擎版本 |
| `naming_comparison` | 家长、改名用户 | 3–10 个候选 |

## 可视化要求

- 浅色纸张式专业风格，不用黑金玄学风
- 360px 移动端正文不横向溢出；宽表可滚动或卡片化
- **图表必须配文本或表格兜底，不以颜色表达吉凶**
- 置信度徽章配文字原因，不能只靠颜色
- 关系矩阵用中性配色，不用恐吓红色
- 空模块整节隐藏，扩展内容默认折叠

## 异常分支

| 情形 | 处理 | 状态 |
|---|---|---|
| interpretation 未通过校验 | **拒绝渲染**，先按 `safe-rewriter` 修补 | `blocked` |
| 时柱未知 | 四柱卡时柱位显示空状态，**禁止伪填** | `continue` |
| 某模块无内容 | 整节隐藏，不输出空标题 | `continue` |
| HTML 渲染失败 | 保留 Markdown 与 JSON，显式标记视觉交付未完成 | `degraded` |
| 单个claim 结构不合法 | 跳过该条并记录，其余正常渲染 | `degraded` |
| 扩展插件失败 | 不影响基础报告，显式说明未包含该模块 | `degraded` |
| 用户文本含特殊字符 | 统一 HTML 转义，防注入 | `continue` |

## 一致性要求

同一数据源生成的三种格式，四柱、五行、大运年份、置信度、规则 ID 必须完全一致。**不允许某一格式单独变更事实字段。**

## 状态机衔接

`validated` → `rendered` → `delivered`

渲染失败进入 `degraded`，必须保留已完成产物并说明降级范围。