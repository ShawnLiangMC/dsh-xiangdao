# P0 阶段报告

作者：小浣熊肖恩

## 变更说明

建立技能骨架、四层 Schema、配置、最小规则原子、输入标准化、事实源契约、十神派生、安全校验、包级检查和 P0 测试。

## 影响范围

- 新技能入口和元数据
- 输入、命盘、解释、报告数据契约
- 基础规则派生与安全门禁

## 验证步骤

```bash
python3 -m unittest discover -s tests -p 'test_p0_core.py'
python3 scripts/validate_package.py .
```

## 扩展接口

- `chart_engine.py` 接受符合 Schema 的外部权威命盘。
- `rule-atoms.yaml` 可追加稳定规则 ID。
- `validate_output.py` 可挂接更完整的安全和一致性规则。

## 回滚方案

本阶段全部位于新目录；回滚时停止使用该目录并恢复旧技能入口，不修改原技能包。
