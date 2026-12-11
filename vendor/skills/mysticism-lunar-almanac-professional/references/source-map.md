# 来源与能力继承地图

作者：小浣熊肖恩

| 源材料/能力 | 转化位置 | 转化形式 | 状态 |
|---|---|---|---|
| 最新升级 PRD | SKILL、schemas、playbooks、qa | 路由、协议、验收和发布门禁 | 已覆盖 |
| 四层决策方法 | methodology、核心流程 | 事实/规则/约束/建议分层 | 已覆盖 |
| 事项本体 | knowledge/activities.yaml | 9 类事项、别名、约束、偏好 | 已覆盖 |
| 反事实方法 | decision_engine、playbook | 淘汰原因和最小变更 | 已覆盖 |
| lunar-typescript 1.8.6 | vendor/lunar-typescript、calendar_engines | 农历、干支、节气、节日主内核 | 已接入 |
| Lao Huangli | calendar_engines、工作区可选源码 | 第二算法接口 | 条件可用，不进入分发包 |
| GB/T 33661-2017 公开规则 | authoritative-baseline、THIRD_PARTY_NOTICES | 工程规则和边界 | 已纳入，不宣称认证 |
| 香港天文台 2026 节气 | authoritative-baseline | 24 节气分钟级基准 | 已覆盖 |
| 新华社/权威报道 | authoritative-baseline | 2025 闰六月、春节等日期基准 | 已覆盖 |
| 原典规则 | Profile 门禁、审核模板 | 未审条目禁用 | 待双人审核 |
| 双语与地区框架 | i18n、region spec | 受控术语与扩展契约 | 已覆盖框架 |
| 知识治理 | governance、release gate | 状态、撤回、匿名指标 | 已覆盖机制 |
| Agent 触发测试 | triggers、agent-routing-run | 10+10+5 独立评测 | 已完成 25/25 |
| 用户可用性 | usability-test-protocol | 真实参与者测试方案 | 待执行 |
| 独立专家审核 | independent-review-template | 历法/民俗双签 | 待执行 |

## 边界

主内核与权威工程基准可复验，但不构成国家标准符合性认证。可选第二算法当前因依赖缺失未运行，不使用“两个内核一致”作为宣传。人工测试和专家签字没有结果时保持 pending。