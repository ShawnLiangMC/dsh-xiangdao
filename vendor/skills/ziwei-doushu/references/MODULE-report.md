---
name: zwds-report
description: 紫微斗数交付层。当需要把紫微命盘与分析结果渲染成可交付报告、命盘图、可打印文档或可转发长图时使用。输入 canonical chart v2 与分析层输出，产出单文件 HTML 报告，含 SVG 命盘图、十二宫详参、大限时间轴、算法口径声明与一致性自审。零外部依赖（无 CDN/框架/外链字体），可离线双击打开、可转发、可打印 PDF，移动端自适应（≤640px 命盘图自动降级为卡片列表）。本层零计算，不做排盘与解读。
displayName: 紫微报告渲染
displayName_en: Ziwei Report Renderer
version: 1.0.0
description_zh: 紫微斗数交付层。将命盘与分析结果渲染为单文件 HTML 报告，含命盘图、十二宫详参、大限时间轴、算法口径声明与一致性自审。零外部依赖，离线可开、移动端可读、可打印 PDF。
description_en: Delivery layer for Ziwei Dou Shu. Renders chart and analysis into a single-file HTML report with chart diagram, twelve palaces, decade timeline, algorithm calibration block and consistency audit. Zero external dependencies; offline-openable, mobile-readable, printable to PDF.
license: MIT
author: 小浣熊肖恩
category: 12-IndustryConsultant
subcategory: 传统文化研究
tags: [ziwei, report, html, svg, offline, mobile-first]
entry: scripts/render_report.py
triggerKeywords: [紫微报告, 命盘图, 排版, 导出报告]
---

# 紫微报告渲染（zwds-report）

本技能负责把结构化数据变成**可交付产物**。

## 定位与边界

- **零计算**：只做校验、渲染与格式化。任何「看起来像算命」的判断都不允许出现在本层。
- 接收 canonical chart v2 与分析层输出，产出单文件 HTML。
- 渲染失败不阻断数据产出——上游仍可消费 JSON。

## 三条硬性约束

1. **零外部依赖**：不引 CDN、不引框架、不引外链字体。全部 CSS/SVG 内联，离线双击可开、可微信转发。
2. **单文件自包含**：CSS、命盘图 SVG、图表全部内联，可直接打印为 PDF。
3. **移动端优先**：375px 可读；命盘图在小屏（≤640px）自动降级为宫位卡片列表，避免横向挤压。

## 三套主题

| 主题 | 风格 |
|---|---|
| `classic` | 宣纸底 + 朱红主线，传统易读 |
| `minimal` | 素白 + 蓝主线，克制现代 |
| `dark` | 暗色护眼，长时间阅读友好 |

## 报告结构（7 章）

| 章 | 内容 |
|---|---|
| 一 | 命盘图（SVG 四方布局 + 移动端卡片视图） |
| 二 | 命宫、身宫、五行局 |
| 三 | 十二宫详参（主星、辅星杂曜、大限区间表） |
| 四 | 大限时间轴 |
| 五 | 生年四化与飞化结构 |
| 六 | 质量校验（一致性自审 + 覆盖率） |
| 七 | **算法口径声明** + 免责声明 |

**第七章的「算法口径」是本包的独特价值**：报告明确告诉用户本次排盘用了哪套算法、子时按哪个口径、真太阳时校正了多少分钟、经度从何而来。市面产品通常不告知——这正是把内部缺陷透明化的做法。

## 顶部提示（notice）

以下情况会在报告顶部生成醒目提示，而非埋在附录：

- 真太阳时校正后跨越时辰边界
- 出生地未命中经度表，已降级估算
- 出生时间处于子时边界，已按指定口径排定

## 调用方式

```bash
echo '{"chart": {...}, "analysis": {...}, "theme": "classic"}' | python3 scripts/render_report.py > report.html
```

## 依赖

Python 3.9+，零第三方依赖（仅用标准库）。

## 边界

- 不排盘、不解读、不预测
- 生辰信息仅在本地渲染，不上传