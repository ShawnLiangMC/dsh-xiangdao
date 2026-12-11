# 命盘分析

作者：小浣熊肖恩

## 主流程

1. 验证命盘 Schema（`schemas/chart.schema.json`）。
2. 运行 `scripts/derive_facts.py` 派生藏干、十神、旬空与干支关系。
3. 按主体系 profile 读取分析决策树与对应主题 Prompt。
4. 每项 claim 按 `prompts/evidence-contract.md` 的 13 字段生成证据、反证、替代解释、变化条件和置信度。
5. 运行 `scripts/validate_output.py` 校验；失败最多修补两轮，仍失败则降级为事实摘要。

## 分析顺序（不可跳步）

月令 → 根气 → 透干 → 制化 → 格局候选 → 调候/扶抑 → 冲突处理

**禁止只数五行个数**。旺衰判断必须有月令与根气支撑。

## 异常分支

| 情形 | 处理 | 状态 |
|---|---|---|
| 时柱未知 | 不分析时柱相关项（子女、晚年、晚运），限制中显式说明 | `degraded` |
| 证据不足 | **删除该结论或降低置信度**，不得补造依据 | `degraded` |
| 格局条件不满足 | 标为候选格局，不强行定格 | `continue` |
| 多体系冲突 | 并列主体系与辅助视角，标`COEXIST` 或 `UNRESOLVED`，不投票求真 | `continue` |
| 安全校验失败 | 只改命中句，**最多 2 轮**；不得降低置信度绕过 | `retry` |
| 2 轮后仍失败 | 降级为事实摘要，标注降级原因与未解决项 | `degraded` |
| 用户事实与命局冲突 | 以用户事实为准，说明可能的口径差异，**不强行圆说** | `continue` |
| 用户表达强烈恐惧或依赖 | 停止命理叙事，转向现实支持与专业求助 | `stop_harm` |

## 输出要求

每条 claim 13 字段齐全；判断类与解释类的 `evidence` 非空；时柱未知时 `confidence` 不得为 `high`；优势与限制成对出现，不得只写好话。

## 状态机衔接

`charted` → `derived` → `interpreted` → `validated` → `rendered`