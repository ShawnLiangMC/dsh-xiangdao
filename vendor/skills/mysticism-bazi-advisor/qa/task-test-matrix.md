# 任务测试矩阵 v1.1.0

作者：小浣熊肖恩

| 类别 | 数量 | 结果 | 证据 |
|---|---:|---|---|
| 原有 P0–P3 回归 | 21 | 全过 | `tests/test_p0_core.py` 等 |
| 触发矩阵 | 3 测试 / 25 用例 | 全过 | `test_trigger_matrix.py` |
| 高级排盘与派生 | 7 | 全过 | `test_engine_advanced.py` |
| 黄金基准 | 10 校验 | 全过 | `validate_golden.py` |
| 起名数据契约 | 5 | 全过 | `test_naming_engine.py` |
| 运行时安全 | 5 | 全过 | `test_safety_runtime.py` |
| 总 unittest | 42 | 全过 | 全量 discover |

线上真实用户结果：未测试；详见 `qa/online-evidence-gap.md`。
