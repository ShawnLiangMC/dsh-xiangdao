# 文件级影响清单

作者：小浣熊肖恩

## 新增

- 根层：`SKILL.md`、`README.md`、`LICENSE`、`CHANGELOG.md`、`manifest.json`、`progress.md`
- Schema：4 个 JSON Schema
- 工作流：6 个 Markdown 工作流
- 脚本：输入、路由、边界、事实契约、派生、校验、渲染、迁移、缓存、审核、打包、ZIP 检查、包校验
- Prompt：公共、基础、岁运、起名和安全重写
- 知识与参考：规则原子、安全语言、意图本体、术语图谱、时间/分析/证据/起名/反模式
- 治理：隐私、来源、版本
- 模板：快速、标准、专业、起名、HTML
- 测试：P0/P1/P2/P3 单元与回归测试
- QA/Evals：评测指南、错例、合成案例、触发用例、上传审核
- Releases：P0/P1/P2/P3 阶段报告及交付摘要

## 修改

- `scripts/validate_package.py`：修复扫描器自匹配，缓存改为构建排除警告。

## 删除

- 无。现有技能包与源文件保持不变。

## 构建排除

- `__pycache__/`、`.pyc`、`.DS_Store`、`.git`、日志、临时文件、嵌套 ZIP、隐藏产物。
