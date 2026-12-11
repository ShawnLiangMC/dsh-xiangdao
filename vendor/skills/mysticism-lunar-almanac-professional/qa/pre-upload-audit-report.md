# 上传前审核报告（1.2.0）

作者：小浣熊肖恩  
日期：2026-10-13  
工具：`scripts/pre_upload_audit.py`（只读审核，不执行删除）

## 审核范围

1.2.0 包全量文件，覆盖五类检查：冗余文件（缓存、日志、临时文件）、敏感信息
（密钥、Token、凭据）、品牌词与命名规范、未引用资源、版本控制残留与无关杂物，
另含目录结构合规性检查。

## 首轮发现与处理清单

| 文件/目录 | 类别 | 原因 | 处理 |
|---|---|---|---|
| `SKILL.md` | 品牌词与格式 | 资源索引含宿主产品名与两处字面量 `\n` 断行错误 | 移除品牌词，统一替换为中性表述；修复字面量断行 |
| `scripts/exporters.py` | 品牌词 | ICS `PRODID` 含个人署名式标识 | 改为中性标识 `mysticism-lunar-almanac` |
| `examples/standard-cases.md` | 内容过期 | 仍按 1.0.x「农历/干支/节气 unavailable」口径描述 | 按 1.1.0+ available 口径重写，增补富字段、Profile 门禁、术语解读、子事项案例 |
| `examples/before-after-diff-case.md` | 内容过期 | 改造后描述停留在 1.1.0，未反映 1.2.0 能力 | 增加 1.2.0 前后对照表 |
| `examples/evaluation-run-log.md` | 内容过期 | 记录停留在 1.0.0 | 更新为 1.2.0 测试与门禁状态 |
| `qa/security-human-review.md` | 内容过期 | 复核对象为 1.1.0 vendor 状态 | 更新复核结论与文件清单 |
| `qa/trace-depth-review.md` | 内容过期 | 评审对象为 1.0.1 | 更新为 1.2.0 评审结论 |
| `qa/trace-depth-review.md`、`examples/*` 等 8 个文件 | 未引用资源 | 全包内未见其他文件引用 | 补入 `SKILL.md` 资源索引，建立可追溯引用 |
| `qa/usability-test-results.json` | 缺失资产 | 1.2.0 门禁新增必需资产 | 新建为 pending 状态占位，指标全为 null，不伪造测试数据 |
| `tests/test_p2_extension.py` | 未引用资源 | 新增测试文件未登记 | 补入 `SKILL.md` 回归测试索引 |
| `__pycache__/` 目录与 `.pyc` 文件 | 冗余文件 | 测试运行产物 | 清理（见清理执行） |
| `.DS_Store` | 版本控制残留 | 目录拷贝带入 | 清理（见清理执行） |

## 敏感信息与脱敏结果

| 检查项 | 结果 |
|---|---|
| 密钥、Token、凭据、密码 | 未发现 |
| 本机绝对路径（POSIX 用户目录、Windows 用户目录） | 未发现 |
| 主机名、用户名、home 路径 | 未发现 |
| 宿主产品品牌词（含大小写、空格、连字符变体） | 清理后零残留，已加入门禁自动拦截 |
| 个人数据 | 未发现 |

## 命名规范与目录结构

- 顶层目录与文件均在约定清单内（`adapters/ examples/ governance/ knowledge/ playbooks/ qa/ references/ schemas/ scripts/ templates/ tests/ vendor/` 及根层文档与元数据）。
- 文件名无空格与特殊字符。
- 第三方资产集中在 `vendor/`，许可与修改说明见 `THIRD_PARTY_NOTICES.md`。

## 清理执行

- 删除 `__pycache__/` 目录及其 `.pyc` 字节码缓存。
- 删除全部 `.DS_Store` 文件。
- 后续测试使用 `python3 -B` 模式，避免字节码缓存重新进入包。

## 复检结果

`pre_upload_audit.py` 返回 findings 为空（exit 0）；自有包门禁 PASS（71 项必需资产）；
全量回归 56 项通过；品牌词扫描零命中。

## 边界说明

本报告为工程审核记录，不构成许可法律意见。民俗规则与原典内容的人工双签门槛
仍未关闭，见 `qa/independent-review-template.md`；真实用户可用性测试仍为
pending，见 `qa/usability-test-results.json`。开发者与 Agent 不得代填这两项结果。
