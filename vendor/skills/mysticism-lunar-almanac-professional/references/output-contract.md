# 输出契约

作者：小浣熊肖恩

顶层固定字段：`status`、`intent`、`mode`、`layers`；错误另含 `error`，专业模式可含 `audit` 和 `decision`。

## 四层

- `layers.summary`：模式、日期/范围、候选数量和简明结论。
- `layers.evidence`：公历、农历、干支、节气、节日及 `engine_validation`。
- `layers.constraints`：硬约束数量、通过/淘汰结果和原因。
- `layers.guidance`：能力边界、现实核验和下一步。

## 历法字段状态

- `available`：主内核完成计算，未发现冲突。
- `unavailable`：内核或运行环境不可用，不补造结果。
- `conflicting`：两个可用内核的稳定字段不一致，阻断择吉强结论。

`engine_validation` 至少包含主内核、第二内核状态和冲突列表。只有 C 级双内核一致时，也不得单独宣传为国标认证；正式说明以权威工程基准为准。

## 结果状态

- `ok`：查询完成或至少一个候选存活。
- `no_candidate`：全部候选被现实硬约束淘汰。
- `error`：输入、内核或兼容映射错误。

## 模式

quick 保留四层和最小结论；standard 增加候选、淘汰和字段状态；professional 增加完整决策轨迹、Profile、内核版本、兼容映射和缓存审计。

完整机器约束见 `schemas/result.schema.json`。