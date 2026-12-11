# 富字段口径目录

作者：小浣熊肖恩

1.2.0 新增。富字段全部来自已授权主内核 lunar-typescript 1.8.6 的 raw 输出，
按 Profile 门禁释放。口径统一为「建除通书简化口径」，不构成国标认证或吉凶断言。

## 字段清单与口径

| 字段 | 内核键 | 呈现 | 口径与边界 |
|---|---|---|---|
| 宜 | yi | 条目列表 | 建除通书简化口径；参考非命令 |
| 忌 | ji | 条目列表加免责 | 统一附「不是禁令，只是提醒」；医疗类附就医提示 |
| 冲煞 | chongSha | 日冲生肖、煞方 | 生肖相冲为粗筛，传统建议「缓一缓」 |
| 彭祖百忌 | pengZu | 天干、地支各一条 | 民俗口诀，只作文化知识；涉健康附医嘱 |
| 胎神 | taiShen | 方位与神名 | 不作医学判断 |
| 十二值神 | tianShen / tianShenType | 黄道或黑道 | 呈现为「传统偏顺/偏慎」，不断言吉凶 |
| 建除十二神 | zhiXing | 十二神之一 | 日的基调总开关，破日给正面读法 |
| 吉神 | jiShen | 条目列表 | 加分项，非决定性 |
| 凶煞 | xiongSha | 条目列表 | 提示项，不单独否决 |
| 二十八宿 | xiu | 宿名、吉凶、动物、方位 | 与建除并立不混用 |
| 纳音 | naYin | 年月日纳音 | 文化研究参考，不据以计算 |
| 六神 | liuYao | 单一神名 | 民俗参考 |
| 月相 | yueXiang | 月相名 | 历法事实 |
| 吉神方位 | positions | 喜福财阳贵阴方位 | 文化参考 |
| 胎元命禄 | dayLu | 单一字段 | 文化参考 |
| 佛道节日 | fotoFestivals / taoFestivals | 节日列表 | 明确为文化资料，不推断放假 |
| 佛道斋日 | fotoZhai | 斋日列表 | 文化资料 |

## 展示规则

- 仅 standard 及以上档位展示；quick 档返回 status=skipped。
- Profile 为 pending_review 或 disabled 时全部字段标记 gated，不释放内容。
- 字段缺失标 unavailable；该日本就无此栏目标 available_empty 并保留空列表，二者不混淆。
- 每字段带 caliber 标签，输出顶层附 caliber_note。
- pending_review 内容不渲染为结论，仅作待审线索。
