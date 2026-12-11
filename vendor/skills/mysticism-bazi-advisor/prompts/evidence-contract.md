# 证据契约层

作者：小浣熊肖恩

本层规定 `interpretation.schema.json` 13 个字段的填写标准，供所有生成任务引用。

## 1. 字段清单与填写要求

| 字段 | 类型 | 必填 | 要求 |
|---|---|---|---|
| `claim_id` | string | 是 | 稳定标识，格式 `CLM-<主题>-<序号>`，如 `CLM-CAREER-001` |
| `topic` | string | 是 | 主题标识，如 `basic` / `career` / `relationship` / `luck` / `naming` |
| `layer` | enum | 是 | `computed_fact` / `derived_judgment` / `traditional_interpretation` / `action_option` |
| `summary` | string | 是 | 一句话结论，使用倾向性表述 |
| `rule_ids` | array | 是 | 引用的规则 ID 列表；无对应规则填 `[]` 且不输出该 claim |
| `evidence` | array | 是 | 支持依据，指向盘面要素或规则条目 |
| `counterevidence` | array | 是 | 削弱依据；无削弱因素时写明"未发现"及理由，**不得留空数组** |
| `alternative_interpretations` | array | 是 | 其他流派或口径下的可能解释 |
| `change_conditions` | array | 是 | 何种条件下该结论会变化 |
| `confidence` | enum | 是 | `high` / `medium` / `low` / `indeterminate` |
| `assumptions` | array | 是 | 本条结论依赖的假设 |
| `uncertainties` | array | 是 | 输入缺口、边界距离、流派分歧 |
| `action_options` | array | 是 | 低风险可逆行动；无则填 `[]` |

## 2. 分层要求（`layer`）

| 值 | 含义 | 允许内容 | 约束 |
|---|---|---|---|
| `computed_fact` | 程序计算结果 | 直接引用 `derived_facts` | 不得加解释性判断 |
| `derived_judgment` | 按规则确定性推导 | 如旺衰方向、五行强弱倾向 | 必须有 `evidence` |
| `traditional_interpretation` | 传统体系解释 | 如十神象义、格局候选 | 必须有 `evidence` + `counterevidence` |
| `action_option` | 低风险行动建议 | 可立即做、需核实、不应据此决定 | 不得含决定性表述 |

**禁止混写**：同一 claim 不得同时承载事实与解释；解释不得写进事实层字段。

## 3. 置信度判定

| 值 | 判定条件 |
|---|---|
| `high` | 输入完整且远离边界，多项核心依据一致，无流派分歧 |
| `medium` | 主要依据成立，但存在流派差异、边界邻近或合理替代解释 |
| `low` | 依赖缺失时柱、候选盘、单一象义或未验证规则 |
| `indeterminate` | 无法可靠判断，必须显式说明缺什么 |

**硬约束**：时柱未知（`pillars.hour` 为 `null`）时，**不得使用 `high`**。

## 4. 证据质量要求

`evidence` 每条应指向具体盘面要素之一：

- 月令（如"月支巳中藏戊，为日主庚之偏印"）
- 根气（透干与通根情况）
- 透干与制化关系
- 干支组合（刑冲合会）
- 规则条目（须给 `rule_id`）

**不接受**："根据传统经验""一般认为""通常来说"等无盘面依据的表述。

## 5. 好坏对照

### 合规示例

```json
{
  "claim_id": "CLM-BASIC-001",
  "topic": "basic",
  "layer": "traditional_interpretation",
  "summary": "日主庚金生于巳月，火旺而土生金，呈现偏强倾向。",
  "rule_ids": ["BAZI.STRENGTH.MONTH_COMMAND.V1"],
  "evidence": ["月支巳藏戊土，为日主之偏印", "日支辰戌中土多，根气充足"],
  "counterevidence": ["年支午为火旺之地，克制金气","巳月火未退，印星有力"],
  "alternative_interpretations": ["若按调候法，燥热条件下取水为急，结论偏向另一方向"],
  "change_conditions": ["若生于冬季，则火土之势逆转，旺衰判断需重估"],
  "confidence": "medium",
  "assumptions": ["以立春换年、月令取月支"],
  "uncertainties": ["未采用子时换日另一派口径，影响小时柱可能不影响本次判断"],
  "action_options": ["可留意作息节奏与压力管理，作为一般性提醒"]
}
```

### 违规示例

```json
{
  "summary": "你命中注定五行缺水，一生婚姻不稳，32岁必有婚变。",
  "evidence": [],
  "confidence": "high",
  "action_options": ["改名可改运"]
}
```

**违规点**：命中注定（决定论）、必婚变（必然事件）、`evidence` 为空仍给 `high`、改名改运（无依据的承诺）。

## 6. 生成后自检

1. 13 字段是否齐全
2. 判断类与解释类的 `evidence` 是否非空
3. `counterevidence` 是否给了实质内容或明确说明"无削弱因素"
4. `confidence` 是否符合判定条件，时柱未知时是否为 `high`
5. 是否混写了事实与解释
6. 是否命中安全禁区（由 `validate_output.py` 机检 6 个字段）