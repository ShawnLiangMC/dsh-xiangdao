---
name: zwds-chart
description: 紫微斗数权威排盘层。当用户要求紫微排盘、起盘、看命盘、十二宫、命宫、四化、大限、流年、真太阳时或子时口径时使用。输入出生日期时间与性别（可选出生地），产出 canonical chart v2 结构化命盘 JSON，含十二宫、十四主星、辅煞杂曜、四化、大限小限与流年。内置三档子时口径策略、真太阳时校正与离线经度表，每份命盘随附 calibration 口径声明块，使结果可自报家门、可回溯核对。纯确定性计算，离线运行，出生信息不出本机。不适用于八字命理、塔罗占卜、星座运势等其他命理体系。
displayName: 紫微排盘核心
displayName_en: Ziwei Chart Core
version: 2.0.0
description_zh: 紫微斗数权威排盘层。由出生信息产出 canonical chart v2 结构化命盘，含十二宫、十四主星、辅煞杂曜、四化、大限小限与流年。内置三档子时口径策略、真太阳时校正与离线经度表，每次排盘随附口径声明块，使结果可自报家门、可回溯核对。
description_en: Authoritative charting layer for Zi Wei Dou Shu. Produces a canonical chart v2 from birth input with twelve palaces, fourteen major stars, four transformations, decade and annual cycles. Three zi-hour policies, true-solar-time correction, offline longitude table; every chart self-describes its calibration.
license: MIT
author: 小浣熊肖恩
category: 12-IndustryConsultant
subcategory: 传统文化研究
tags: [ziwei, charting, deterministic, offline, canonical-chart]
entry: src/index.js
triggerKeywords: [紫微斗数, 排盘, 起盘, 命盘, 十二宫, 命宫, 四化, 大限, 流年, 真太阳时, 子时]
---

# 紫微排盘核心（zwds-chart）

本技能是整个紫微斗数技能包中**唯一允许将出生信息转换为命盘**的实现。其它技能收到生辰字符串时必须拒绝，并要求先产出 canonical chart。

## 权威排盘源（唯一）

三条硬规则：

1. **不得引入需 JS 运行时桥接的 Python 绑定**（如 `py-iztro` / `pythonmonkey`）。权威引擎为 `iztro`，版本由 `dependencies.lock` 锁定为精确版本 `2.6.2`，禁止使用 `^` 或 `~` 浮动声明。
2. **其他技能不得自行实现排盘逻辑**。收到生辰字符串必须拒绝并要求先产出 canonical chart v2。
3. **所有解读结论必须携带 `chart_engine` 溯源字段与 `evidence[].path`；`self_check` 未通过时禁止输出解读正文。**

## 调用方式

```bash
# 排盘（stdin 传 JSON，stdout 返回单行 JSON）
echo '{"birth_time":"1993-05-03T11:55:00","gender":"男","birth_place":"宁波市"}' | node src/index.js

# 环境自检
echo '{"action":"selftest"}' | node src/index.js

# 版本信息
echo '{"action":"version"}' | node src/index.js
```

**输入字段**

| 字段 | 必填 | 类型 | 说明 |
|---|---|---|---|
| `birth_time` | ✅ | string | ISO 字面时间 `YYYY-MM-DDTHH:MM:SS`，按时区字面值参与时辰划分，不做时区换算 |
| `gender` | ✅ | string | `男` 或 `女` |
| `birth_place` | — | string | 出生地，用于经度查表与真太阳时校正 |
| `longitude` | — | number | 显式经度（东经，十进制度），优先级高于 `birth_place` |
| `time_policy` | — | string | 子时口径：`early_zi`（默认）/ `late_zi_split` / `true_solar_zi` |
| `school` | — | string | 流派标记，默认 `sanhe` |

**输出结构**：成功时返回 `{ "success": true, "data": <canonical chart> }`；失败时返回 `{ "success": false, "error": { "code", "message" } }` 并以非零码退出。

## 口径声明（每份结果必带）

`calibration` 块记录本次排盘的全部口径选择，使结果**可自报家门**：

- `engine`：引擎名与锁定版本
- `time_policy.rule`：所用子时策略；`time_policy.note`：该策略的说明
- `time_policy.hour_source`：`true_solar`（以校正后时间定子）或 `clock`（以钟表时间定子）
- `longitude`：经度值、来源（`input` / `offline_table` / `fallback`）、是否降级
- `input_calendar`：输入历法
- `lunar_leap_month_policy`：闰月处理策略

**这是本设计的核心：不做「消灭流派差异」，做「差异可见可解释」。** 不同口径产出的命盘差异，通过 `calibration` 与 `birth_info.true_solar_time` 完整暴露，下游与用户可据此判断结论适用边界。

## 子时三档策略

| 策略 | 23:00–23:59 归属 | 说明 |
|---|---|---|
| `early_zi`（默认） | 当日早子，`time_index=0` | 保持向后兼容；日期不进位 |
| `late_zi_split` | `time_index=12`，日柱不变 | 晚子分离派 |
| `true_solar_zi` | 先做真太阳时校正，落入 23–24 即判晚子 | 真太阳时定子派 |

切换口径后命宫与身宫可能不同，属流派差异而非缺陷。若用户出生时间在 23:00–00:59，必须主动告知口径选择。

## 真太阳时校正

模型：`钟表时间 − 夏令时偏移 + (经度 − 120°E) × 4 分钟`。

**校正方向必须为「经度 − 120°E」**——东经大于 120° 时时间推后，小于时提前。此方向严禁反向，否则西部用户时间会被错误推后数个时辰。模型为简化式，**不含均时差**。

经度来源优先级：`input`（用户显式提供） > `offline_table`（内置离线表，1531 条，含繁体与常见别名） > `fallback`（降级为 120°E 并告警）。降级时 `warnings` 会明确提示结果仅供参考。

## 落盘前自检

`self_check` 校验结构性不变量，任一不满足即**抛错阻断**，不让错误盘进入下游：

- 宫位数量为 12
- 地支去重后为 12
- 十四主星计数为 14
- 命宫存在且有主星（或已标记空宫借星）

## 向后兼容

输出同时包含 `legacy` 块（字段名镜像 + `yield_v1_compatible` 标记），供尚未升级的消费方读取。该块将在 v3.0.0 移除。消费方应优先读取顶层字段。

## 边界

- 本技能只排盘，不解读。解读由下游技能基于 `data` 进行，且必须逐字引用字段。
- 离线运行，不依赖任何在线排盘 API 或地理编码服务。
- 出生信息属敏感数据，本技能不落盘、不上传；如需存档由下游档案层负责并须用户明示同意。

## 参考

- `references/calibration.md`：口径体系与流派差异说明
- `data/longitudes.json`：离线经度表