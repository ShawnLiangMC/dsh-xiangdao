# 紫微斗数排盘与解读

紫微斗数专家包。从出生信息到可核对报告的完整链路：**权威排盘 → 确定性分析 → 交付渲染**。

全部计算离线完成，出生信息不上传。

## 快速开始

```bash
# 1. 环境自检
echo '{"action":"selftest"}' | node lib/chart-cli.js

# 2. 查看提问引导
python3 lib/pipeline.py onboarding

# 3. 完整链路
echo '{"birth_time":"1993-05-03T11:55:00","gender":"男","birth_place":"宁波市"}' \
  | python3 lib/pipeline.py run
```

## 安装

```bash
npm ci        # 安装锁定版本 iztro 2.6.2
```

Python 侧无第三方依赖，Python 3.9+ 即可。

## 三层架构

| 层 | 模块 | 职责 | 关键约束 |
|---|---|---|---|
| 事实层 | `skills/zwds-chart` | 唯一允许排盘的实现，产出 canonical chart v2 | 确定性计算，不做任何解读 |
| 分析层 | `skills/zwds-analysis` | 飞化链路、一致性自审、覆盖率、置信度 | 无排盘能力，输出 `authoritative: false` |
| 交付层 | `skills/zwds-report` | 单文件 HTML 报告 | 零计算，不排盘不解读 |
| 编排层 | `lib/pipeline.py` | 串联三层 + 档案 + 上传前审核 | 只编排，不含任何排盘逻辑 |

## 核心特性

### 口径可见

紫微斗数的子时归属、流年换日属于各派真实存在的教义分歧。本包**不做「消灭差异」，做「差异可见可解释」**——每份命盘随附 `calibration` 口径声明块，报告第七章明确告知引擎版本、子时口径、真太阳时校正分钟数与经度来源。

若同一生辰在不同口径下命宫不同，这是流派差异而非缺陷。

### 子时三档策略

| 策略 | 23:00–23:59 |
|---|---|
| `early_zi`（默认） | 当日早子，日期不进位 |
| `late_zi_split` | 晚子分离，日柱不变 |
| `true_solar_zi` | 真太阳时定子 |

出生时间在 23:00–00:59 时应主动询问口径选择。

### 真太阳时

模型：`钟表时间 − 夏令时偏移 + (经度 − 120°E) × 4 分钟`。**不含均时差**，属简化模型。

经度来源优先级：用户提供 > 内置离线表（1531 条，含港澳台） > 降级为 120°E 并告警。

### 质量闸门

- **落盘前自检**：12 宫 / 12 地支 / 14 主星 / 命宫有主星，不满足即阻断
- **一致性自审**：检测主星落陷却评高格、煞忌交冲仍取高格等矛盾，分三级严重度，「矛盾」级阻断
- **覆盖率门禁**：六视角（命身格局／三方四正／四化飞星／十二宫分布／煞曜杂曜／长生博士），确保算了就用
- **置信度三级**：按正负信号同向共振计算，含负信号降一档，命中实质争议强制低。**主动暴露不确定性比声称全知更可信**
- **回归基准**：6 例边界样本（西部经度、夏令时、子时、港澳台、降级、跨时辰）

## 命令一览

| 命令 | 说明 |
|---|---|
| `node lib/chart-cli.js` | 排盘 CLI（stdin/stdout JSON） |
| `python3 lib/analyze.py` | 分析层（飞化/自审/覆盖率） |
| `python3 lib/confidence.py` | 置信度评估 |
| `python3 lib/render_report.py` | HTML 报告渲染 |
| `python3 lib/pipeline.py run` | 端到端链路 |
| `python3 lib/pipeline.py onboarding` | 提问引导清单 |
| `python3 lib/pipeline.py profile` | 档案管理 |
| `python3 lib/pipeline.py audit` | 上传前全包审核 |
| `node lib/manage-fixtures.js verify` | 回归基准校验 |

## 隐私

- 出生信息本地处理，不上传、不默认存档
- 档案需用户明示同意后写入 `profiles/`，支持彻底删除
- 无网络出站，无 MCP，无外部写入

## 边界与免责

本包属**传统文化研究工具**，输出仅供自我认知与学习参考，**不构成医疗、法律、投资、婚姻或其他专业建议**。命盘反映的是倾向与可能性，而非既定结局。

## 更多文档

| 文档 | 内容 |
|---|---|
| `references/MODULE-chart.md` | 排盘层契约 |
| `references/MODULE-analysis.md` | 分析层契约 |
| `references/MODULE-report.md` | 交付层契约 |
| `references/citation-index.json` | 典籍出处索引与流派分歧记录 |
| `references/school-metadata.json` | 流派元数据 |
| `references/confidence-rules.json` | 置信度判定规范 |
| `references/star-knowledge.json` | 星曜知识库与白话释义 |
| `references/glossary.json` | 术语白话层与禁用词表 |
| `docs-source-map.md` | 规划落地映射 |
| `tests/trigger-cases.json` | 触发用例集 |
| `README.md` | 使用指南 |

## 许可

自有代码 MIT；排盘引擎 iztro MIT（锁定 2.6.2）；离线经度表为地理公开数据。

作者：小浣熊肖恩
