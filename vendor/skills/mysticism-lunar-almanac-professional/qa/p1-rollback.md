# P1 回滚方案

作者：小浣熊肖恩

1. 恢复 `scripts/almanac_core.py`、Schema、SKILL/README/_meta/CHANGELOG 和校验器至 0.1.0。
2. 停止返回可选 `decision` 字段；保留四层 P0 输出。
3. P1 新文件可保留为未引用资料，或经两次删除确认后移除。
4. 运行 `tests/test_p0.py` 与包校验，确认六 aliases 和 unavailable 语义恢复。
5. 回滚不需要迁移旧请求；包含 P1 字段的请求将按 P0 规则拒绝或忽略于入口适配层。
