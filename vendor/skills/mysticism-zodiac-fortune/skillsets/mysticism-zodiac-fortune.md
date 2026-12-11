---
name: mysticism-zodiac-fortune
description: >-
  生肖星座运势专家包。单一入口，内部按意图路由到 6 条能力线，用户无需选择用哪个技能。
  适用于十二星座与生肖融合运势、中国二十八星宿、西洋本命盘与行运、每日定时推送、
  交付物渲染、术语释义。
version: 3.5.0
metadata:
  author: 小浣熊肖恩
  package_type: meta-skill
  display_name: 生肖星座运势
  aliases:
    - 生肖星座运势
    - 生肖星座运势专家包
    - 生肖星座运势技能包
    - mysticism-zodiac-fortune
    - zodiac-fortune
routing:
  judge: tools/route_query.py
  self_check: tools/route_query.py --self-check
compatibility: SkillHub meta-skill, exportable to Claude Code / Codex markdown skill.
---

# 生肖星座运势 · 路由层（本文件是薄层）

本文件只做两件事：**把查询交给路由器**、**告诉模型产物从哪取**。
判定规则、能力线定义、拒答词表、匹配顺序，全部在 `tools/route_query.py` 里。

> **路由判据的单一来源是代码。** 本文件与 `SKILL.md`
> 都不重复列关键词表。两者与代码冲突时以代码为准，并同步修文档。
> 重复列一份散文路由表会形成两个事实源，这是本包 v2.0.0 之前星宿路由失灵的根因。

## 1 怎么调

先只出计划，不执行（推荐，用户看不到过程噪音）：

```bash
python3 tools/route_query.py --plan-only "<用户原话>"
```

确认路由结果符合预期后，去掉 `--plan-only` 实际执行。

| 场景 | 命令 |
| --- | --- |
| 只判路由与卡点 | `python3 tools/route_query.py --plan-only "<query>"` |
| 实际执行流水线 | `python3 tools/route_query.py "<query>"` |
| 首次使用，用户未给生日 | 加 `--birthday <公历 YYYY-MM-DD 或农历原文>` |
| 深度盘需要星历 | 加 `--longitude <经度> --latitude <纬度>` |
| 改判据后自证 | `python3 tools/route_query.py --self-check` |

`--self-check` 是路由判据的自证手段（156 条用例覆盖分流与卡点），**改路由后必须跑**。

## 2 能力线与产物对应

路由器返回 `capability`（A~F）与 `modifiers`。按下表取产物，**不要自己另判一遍**。

| 线 | 名称 | 路由器返回的产物主线 | 读哪册拿细则 |
| --- | --- | --- | --- |
| A | 星座运势 | 五维度运势卡、分维度周期报告、12 星座相性矩阵 | `references/capability-fortune.md` |
| B | 二十八宿 | 星宿查表结果、28 宿人格画像、星宿合盘 | `references/capability-mansion.md` |
| C | 本命盘 | 行星落座与十二宫、上升星座、逆行、月相、两层本命报告 | `references/capability-natal.md` |
| D | 每日推送 | 推送计划与渠道投递结果 | `references/capability-push.md` |
| E | 交付物 | 竖版分享卡 PNG、12 星座日报、Excel 五表对照 | `references/capability-delivery.md` |
| F | 术语解释 | 词条释义 | `references/redlines.md`、`knowledge/glossary.md` |

**E 与 F 是修饰符**，叠加在主能力线上，不单独构成能力线（路由器把它们放在
`modifiers` 字段而非 `capability`）。「给我一张竖版运势图」判为 A + E。

## 3 深度与产物

同一能力线还要再判深度，路由器返回 `entry`：

| 深度 | 产物形态 |
| --- | --- |
| 快问快答 | 单星座速览卡：综合分 + 档位 + 一句话 |
| 专题深读 | 分维度展开报告；相性走十二星座横向矩阵 |
| 深度咨询 | 两层报告：Layer-1 概览表必出，Layer-2 按需展开 |

两处按能力线修正深度，否则答非所问：

- **C 线默认深度咨询**。快问分支只有单星座速览一个实现，产不出星历结论。
  唯一例外是「守护星是什么」这类单点概念，走专题。
- **B 线的合盘不进深度**。星宿矩阵查表即可，不该跑西洋星历。

## 4 路由无命中时

路由器给不出能力线时，**追问，不兜底**。用星座运势硬答会让低频但真实的能力
（星宿、推送、术语）被高频能力吞掉。追问时给出各线一句话示例供用户点选，
话术见 `SKILL.md` 第 8 章。

## 5 命中拒答域时

路由器判定为拒答（`rejectTier`）的查询，**明确说明边界并停下**，
不用星座运势暗示、不折中回答、不给替代方案。拒答域优先于一切能力线。
词表以代码与 `references/redlines.md` 为准。

## 6 安全红线（常驻）

以下四条每次调用都要遵守，细则见 `references/redlines.md`：

1. **凭据走环境变量**：不硬编码、不落盘、不回显，缺失即报错并拒绝开启。
2. **合规词表由引擎消费**：`engine/data/compliance-words.json`，输出前自检。
3. **用户可见文案禁破折号**（U+2014 连续两次），门禁 12 命中即判红。
4. **不泄路径**：只用包内相对路径，不出现主机名、用户名、绝对路径。

## 7 变更纪律

| 改什么 | 改哪里 | 必跑 |
| --- | --- | --- |
| 路由判据、关键词、能力线定义 | `tools/route_query.py` | `--self-check` |
| 能力线细则、输出模板 | `references/` 对应分册 | `tools/selftest.py` |
| 合规词表 | `engine/data/compliance-words.json` | `compliance_check.py` |
| 宫位领域口径 | `route_query.py` 的 `HOUSE_DOMAINS`，同步 `knowledge/glossary.md` | 两处一起改 |

作者：小浣熊肖恩