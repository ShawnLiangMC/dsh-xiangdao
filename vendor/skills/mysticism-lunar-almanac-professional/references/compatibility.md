# 1.1.0 向后兼容说明

作者：小浣熊肖恩

- `scripts/almanac_core.py::process_request(request)` 签名不变。
- `daily_query`、`date_selection`、P0 旧意图和六个 legacy aliases 保持映射。
- 顶层 `status/intent/mode/layers` 与 `summary/evidence/constraints/guidance` 四层不变。
- P1/P2/1.1 只增加可选 `decision`、`audit`、`engine_validation`、导出和历法内容字段；旧客户端可忽略。
- 硬约束、错误码和 Profile 门禁语义保持。
- `lunar/ganzhi/solar_terms` 仍使用带 `status` 的对象：主内核可用时为 available，内核不可用时为 unavailable，冲突时为 conflicting。
- 回滚到 1.0.1 时无需迁移输入；只需禁用历法内核适配和恢复 unavailable 状态。