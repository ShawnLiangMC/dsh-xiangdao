# tools/source 构建输入快照

本目录是数据底座的构建输入（只读快照），由专家包级 `scripts/build_data.py` 消费。除构建与核对外，任何流程不得直接修改这些文件；需要变更时改上游来源并重新走构建管道。

| 文件 | 来源 | 许可 | 用途 |
|---|---|---|---|
| `yijing.js` | 梅占技能（meizhan-meihuayishu）app/utils/yijing.js | MIT（底层文本为公有领域经典） | 一级来源：十三经注疏本《周易》经文（繁体），覆盖卦辞/大象传/爻辞/小象传 |
| `cyber-hexagrams.json` | 本包 v1 cyber 子技能 scripts/data/hexagrams.json | 本包自有（MIT） | 二级来源：简体数据，用于繁简交叉核对；彖传唯一来源 |
| `structure.json` | 本包 v1 gua HEXAGRAM_DATA | 本包自有 | 结构表：seq/卦名/上下卦/八宫/卦符 |
| `t2s-mapping.json` | zhconv 1.4.3 逐字转换 + 人工复核 | 本包自有 | 繁简显式映射（279 条 + 保留字 12 + 同形字 675） |

## 引用纪律

1. 一级底本已由原提供方对权威底本核对 447/448（差异为临卦标点与卦名前缀，非内容错误）。
2. 二级来源未经权威底本核对，其彖传字段引用时必须标注「底本待核」。
3. 本目录文件随包发布，保证构建可复现；核对口径详见 gua 子技能 `references/data-quality-rules.md`。
