---
name: zwds-analysis
description: 紫微斗数分析层。当需要对已排好的紫微命盘做四化飞星分析、来因宫判定、互化与化忌连锁推演、命盘一致性自审或解读覆盖率检查时使用。输入 canonical chart v2 JSON，产出飞化链路（自化/互化/化忌连锁/化禄流通/飞化焦点）、一致性自审 findings（矛盾/注意/提示三级）与六视角解读覆盖率。本层不具备排盘能力，输出标记 authoritative=false，不可作为出盘依据。不适用于排盘本身，也不替代人工复核。
displayName: 紫微分析层
displayName_en: Ziwei Analysis Layer
version: 1.0.0
description_zh: 紫微斗数分析层。消费上游 canonical chart v2，产出四化飞星链路分析、命盘一致性自审与六视角解读覆盖率门禁。本层不具备排盘能力，输出不可作为出盘依据。
description_en: Analysis layer for Ziwei Dou Shu. Consumes canonical chart v2 and produces four-transformation fly-chain analysis, consistency audit and six-facet coverage gate. Not capable of charting; outputs must not be used as the charting source of truth.
license: MIT
author: 小浣熊肖恩
category: 12-IndustryConsultant
subcategory: 传统文化研究
tags: [ziwei, analysis, feihua, consistency-audit, coverage]
entry: scripts/analyze.py
triggerKeywords: [四化飞星, 来因宫, 互化, 化忌连环, 一致性自审, 格局, 减格]
---

# 紫微分析层（zwds-analysis）

本技能是排盘层与解读层之间的**确定性分析环节**。

## 定位与边界

- **只消费上游产出的 canonical chart v2**，不具备排盘能力。
- 输出标记 `authoritative: false`，**不得作为出盘依据**，仅供解读层参考与质量校验。
- 收到生辰字符串时必须拒绝，要求先经排盘层产出 canonical chart。

## 三项核心能力

### 1. 四化飞星链路分析

构建宫干四化有向图并逐链追溯，覆盖五类结构：

| 结构 | 含义 |
|---|---|
| `self_mutagen` | 自化——化星落于本宫。向心（先有后无）／离心（先无后有）皆有解读意义，**不应被排除** |
| `mutual_lu` / `mutual_ji` | 互化——A 化入 B、B 亦化入 A，双禄交流或双忌交战 |
| `ji_chains` | 化忌连锁——忌气自 A 传 B、B 传 C，层层递减（深度 ≤ 3，避免成环） |
| `lu_flow` | 化禄流通——禄气由 A 流 B 流 C |
| `focus_palace` | 飞化焦点——多宫飞化所汇之宫，为一盘枢机 |

### 2. 命盘一致性自审

检测各子模块潜藏矛盾，输出结构化 findings（`severity` 分 `矛盾` / `注意` / `提示`）：

- 命宫主星落陷却评为上格
- 命宫见煞与化忌并存却仍取高格
- 命宫空宫但无借星标记
- 命宫三方四正定位缺失
- 大限区间生成不完整

`severity` 为 `矛盾` 的 finding 会阻断解读输出（`audit_passed: false`）。

### 3. 六视角解读覆盖率门禁

确保子模块「算了就用」，避免算了却没解读。六个视角：

`命身格局` / `三方四正` / `四化飞星` / `十二宫分布` / `煞曜杂曜` / `长生博士`

某视角 `available: false` 表示本盘无对应数据，**解读时应显式说明而非静默跳过**。

## 调用方式

```bash
echo '<canonical chart JSON>' | python3 scripts/analyze.py
```

输出结构：

```json
{
  "success": true,
  "data": {
    "analysis_version": "1.0",
    "authoritative": false,
    "feihua_chain": { "self_mutagen": [], "mutual_lu": [], "mutual_ji": [],
                      "ji_chains": [], "lu_flow": [], "focus_palace": null },
    "consistency_audit": [],
    "coverage": { "facets_total": 6, "facets_available": 6, "facets": {}, "unavailable": [] },
    "audit_passed": true,
    "blocking_findings": []
  }
}
```

## 兼容输入

同时接受 `{ "success": true, "data": {...} }` 包裹形式与裸 chart 对象。

## 依赖

Python 3.9+，零第三方依赖（仅用标准库）。

## 边界

- 不排盘、不解读措辞、不做预测
- 自审 findings 必须显式呈现，不得静默修正