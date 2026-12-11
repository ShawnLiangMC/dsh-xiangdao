# 创建命盘

作者：小浣熊肖恩

## 主流程

1. 使用 `scripts/normalize_input.py` 标准化输入（历法、闰月、时区、地点、时间精度）。
2. 检查时区、地点、时间精度、闰月、子时流派和真太阳时策略。
3. 调用 `scripts/canonical_engine.py`，使用包内固定版本 `lunar-python 1.4.8` 与 IANA 时区解析。
4. 启用真太阳时时**必须提供经度**；记录经度修正、均时差、标准经线和算法版本。
5. 时辰未知时转 `scripts/candidate_charts.py`，不生成伪唯一时柱。
6. 输出引擎、依赖、时区、节气、流派 profile、规则版本和审计记录。

## 口径要点

| 项 | 要求 |
|---|---|
| 真太阳时策略 | 默认 `do_not_apply`；启用 `apply` / `compare` 时 longitude 必填 |
| 标准经线 | 按 IANA 时区名义值（东八区 120°E），**不由 UTC 偏移反推** |
| 子时流派 | `early_zi` / `late_zi` / `compare`，23 时出生须显式声明 |
| 节气 | 以带时区的精确时刻判断，不用整日或固定公历日期 |
| 时柱未知 | 保持 `null`，禁止推测填入 |

## 异常分支

| 情形 | 处理 | 状态 |
|---|---|---|
| 时辰完全未知 | 转候选盘，仅输出年/月/日柱层面分析 | `degraded` |
| 时间接近时辰交界 | 并列两个候选时柱，输出稳定项与差异项 | `degraded` |
| 接近节气交接 | 核对交节时刻；无法核对则保留两个月柱 | `degraded` |
| 农历闰月未注明 | `pause`，不排盘，先确认闰月 | `blocked` |
| 地点缺失 | 用民用时模式，**不代入默认城市**；说明未启用真太阳时 | `degraded` |
| 启用真太阳时但无经度 | 抛错提示 longitude 必填 | `blocked` |
| 无效 IANA 时区 | 抛错并提示格式要求 | `blocked` |
| 用户四柱与计算结果不符 | 并列展示差异，请用户确认，**不擅自覆盖** | `paused` |
| 时间精度为 range / unknown | 降置信度，输出候选而非唯一盘 | `degraded` |

## 状态机衔接

`received` → `routed` → `normalized` → `boundary_checked` → `charted` → `derived`

`normalized` 或 `boundary_checked` 未通过时进入 `paused` 或 `blocked`，**必须给出缺口与恢复方式**。