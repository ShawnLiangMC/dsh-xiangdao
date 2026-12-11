# P1 阶段报告

作者：小浣熊肖恩

## 变更说明

新增可执行路由器、边界分析、旧输入适配、六条工作流、知识索引、分析/证据/起名规范和分层 Prompt。

## 影响范围

- 用户入口、模块选择和知识加载
- 模糊输入、第三方资料、未成年人和高影响用途处理
- 旧技能输入向统一 Schema 的迁移

## 验证步骤

```bash
python3 -m unittest discover -s tests -p 'test_p1_routing.py'
```

## 扩展接口

- `KEYS/MODULES/VIEWS` 可添加新意图。
- `boundary_analyzer.py` 可接入精确节气距离和 DST fold。
- `migrate_legacy.py` 可增加旧版本映射器。

## 回滚方案

停用 Router 和适配器，继续使用 P0 的事实源契约；原技能不受影响。
