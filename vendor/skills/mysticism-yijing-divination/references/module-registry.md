# 模块注册表（人读版）

> 层级：共享规范 · 由根级 `SKILL.md` 的「L3 可达路径清单」节登记
> 机器可读数据源：`config/module-registry.json`（两者必须一致，由 `tests/test_module_registry.py` 双向断言）

## 为什么需要这份注册表

v3 是**扁平两层布局**：包根即 skill root，最大目录深度 ≤ 1，
**不存在 `skills/` 或 `modules/` 这样的模块目录**。这不是省事，是硬约束——
平台的目录深度门禁上限为 1，任何模块嵌套都会 fail，改目录名也救不了。

模块归属改由两个东西表达：**文件名前缀** + **本注册表**。前缀让文件可寻址，
本注册表让「这个模块是什么、怎么调、什么时候不该用」有一处明文事实真源。

每模块五要素：**模块 → 文件清单 → CLI 入口 → 适用边界 → 何时不用**。

## 命名规则

| 模块 id | 文档 / 数据 / 配置前缀 | Python 模块前缀 | 说明 |
|---|---|---|---|
| `gua` | `gua-` / `gua_` | `gua_` | 铜钱法 / 摇卦起卦 |
| `liuyao` | `liuyao-` / `liuyao_` | `liuyao_` | 六爻纳甲 |
| `meihua` | `meihua-` / `meihua_` | `meihua_` | 梅花易数 |
| `xiaoliuren` | `xiaoliuren-` / `xiaoliuren_` | `xiaoliuren_` | 小六壬（速断层） |
| `yi` | `yi-` / `yi_` | `yi_` | 周易义理与哲思 |
| `cyber` | `cyber-` / `cyber_` | `cyber_` | 赛博易经（融合层） |
| **共享** | **无前缀** | — | L3 仲裁层、共享规范、数据底座、包级脚本 |

**分隔符**：文档、数据、配置用连字符 `-`；Python 模块用下划线 `_`。
理由：Python 模块名含连字符无法 `import`；Markdown 与 JSON 用下划线可读性差。

**易混淆前缀的对冲**：`yi-` 是最短前缀，且是 `liuyao-` 的尾部。
校验必须**按已知前缀全集精确前缀匹配**（先匹配 `liuyao-` 再匹配 `yi-`），
不得用「是否以 `yi` 开头」这类模糊判断。

## 一 · gua · 易经起卦解卦

**v2 对应**：可独立安装技能 `gua`。**角色**：主驱动起卦层。

**文件清单**

| 类别 | 路径 |
|---|---|
| 引擎 | `scripts/gua_qi_gua.py` |
| 辅助 | `scripts/gua_verify_gua.py`、`scripts/gua_zodiac.py`、`scripts/gua_gen_spring_festival.py` |
| 自检 | `scripts/selftest_gua.py` |
| pytest | `tests/test_gua_qi_gua.py`、`tests/test_gua_verify_gua.py`、`tests/test_gua_zodiac.py` |
| 方法论 | `references/gua-workflow.md`、`references/gua-changing-yao-rules.md` |
| 数据 | `references/gua-zodiac.json`、`references/gua-spring-festival.json` |
| 示例 | `examples/gua-example-cast.md` |

**CLI 入口**

```bash
python3 scripts/gua_qi_gua.py "<占问句>" --json [--seed N]
```

**适用边界**：起卦本身是主要诉求；需铜钱/摇卦取本卦并立即取辞。

**何时不用**：用户点名六爻、梅花、小六壬等体系时（那一层不归它主判）；
或问的是趋势、方位等速断类问题（归小六壬）。

## 二 · liuyao · 周易六爻纳甲占

**v2 对应**：可独立安装技能 `liuyao-yijing`。**角色**：六爻纳甲深断层（主判层）。

**文件清单**

| 类别 | 路径 |
|---|---|
| 引擎 | `scripts/liuyao_cast_liuyao.py` |
| 自检 | `scripts/selftest_liuyao.py` |
| pytest | `tests/test_liuyao_cast_liuyao.py` |
| 方法论 | `references/liuyao-workflow.md`、`references/liuyao-interpretation-guide.md` |
| 示例 | `examples/liuyao-example-liuyao.md` |

**CLI 入口**

```bash
python3 scripts/liuyao_cast_liuyao.py --ben <6位二进制> --moving <动爻> --day <YYYY-MM-DD> --json --question "<占问句>"
```

**适用边界**：需用神旺衰生克制化深断吉凶、需精确应期区间。
单一成败判定与时间窗口两个分域默认参与。

**何时不用**：日常小事求速断（归小六壬，权重最低的速断层更合适）；
或用户点名梅花（体用体系与纳甲用神是两套判卦依据，混用会产生自相矛盾的判据）。

## 三 · meihua · 梅花易数排盘断卦

**v2 对应**：可独立安装技能 `meihua-yishu-divination`。**角色**：梅花体用深断层（主判层）。

**文件清单**

| 类别 | 路径 |
|---|---|
| 引擎 | `scripts/meihua_meihua.py` |
| 自检 | `scripts/selftest_meihua.py` |
| pytest | `tests/test_meihua_meihua.py` |
| 方法论 | `references/meihua-workflow.md`、`references/meihua-interpretation-guide.md` |
| 示例 | `examples/meihua-example-meihua.md` |

**CLI 入口**

```bash
python3 scripts/meihua_meihua.py {time|num|text} ... --json
```

**适用边界**：趋势买卖与合作意向类事项；需体用生克与五步判级法。

**何时不用**：用户点名六爻或小六壬时；或不需体用体系的卦辞义理决策（归 yi）。

## 四 · xiaoliuren · 道传小六壬占断

**v2 对应**：可独立安装技能 `xiaoliuren`。**角色**：日常速断层。

**文件清单**

| 类别 | 路径 |
|---|---|
| 引擎 | `scripts/xiaoliuren_xiaoliuren.py` |
| 自检 | `scripts/selftest_xiaoliuren.py` |
| pytest | `tests/test_xiaoliuren_xiaoliuren.py` |
| 方法论 | `references/xiaoliuren-workflow.md`、`references/xiaoliuren-liugong-jiejue.md` |
| 示例 | `examples/xiaoliuren-examples.md` |

**CLI 入口**

```bash
python3 scripts/xiaoliuren_xiaoliuren.py <n1> <n2> <n3> --json --question "<占问句>"
```

**适用边界**：近期日常事项（出门、见面、找东西、今天怎么样）。
日常顺逆分域下它是**速断层唯一主场**。

**何时不用**：占问涉及事业、财运、健康、婚恋等**长期事项**——
此时速断层权重最低，其结论只作时间窗口提示，不得用于定吉凶。
另：涉及生死大事时路由层直接不启用速断层。

## 五 · yi · 周易智慧占断

**v2 对应**：可独立安装技能 `yi`。**角色**：卦辞义理参考层。

**文件清单**

| 类别 | 路径 |
|---|---|
| 引擎 | `scripts/yi_divination.py` |
| 辅助 | `scripts/yi_hexagram_data.py`（数据底座垫层） |
| 自检 | `scripts/selftest_yi.py` |
| pytest | `tests/test_yi_divination.py` |
| 方法论 | `references/yi-workflow.md`、`references/yi-philosophy-decision.md` |
| 示例 | `examples/yi-example-yi.md` |

**CLI 入口**

```bash
python3 scripts/yi_divination.py {coin|number|time} [--json]
```

**适用边界**：义理决策（该不该做、两难抉择）；或哲思与自我反思类不占卦对话。

**何时不用**：需用神或体用定吉凶的成败判定（六爻与梅花才是主判层）；
或纯日常速断。

## 六 · cyber · 赛博易经（融合层）

**v2 对应**：可独立安装技能 `cyber-iching-master`。**角色**：汇总融合与可视化承载层。

**文件清单**

| 类别 | 路径 |
|---|---|
| 引擎 | `scripts/cyber_core.py`、`scripts/cyber_bazi.py`、`scripts/cyber_interpret.py` |
| 辅助 | `scripts/cyber_gen_report.py`、`scripts/cyber_gen_docx.py` |
| 自检 | `scripts/selftest_cyber.py` |
| pytest | `tests/test_cyber_master.py`、`tests/test_cyber_gen_report.py` |
| 方法论 | `references/cyber-workflow.md`、`references/cyber-three-layer-meaning.md`、`references/cyber-arbitration-rules.md` |
| 资产 | `assets/report-template.html`、`assets/share-card.html` |
| 示例 | `examples/cyber-example-fusion.md` |

**CLI 入口**

```bash
python3 scripts/cyber_core.py --method {milfoil|coin|number} --json
python3 scripts/cyber_bazi.py --year --month --day --hour
```

**适用边界**：八字、命理、十神类问题；或需要 HTML 报告、分享卡、docx 等可视化交付形态。

**何时不用**：用户只问单一日常小事（速断层足够）；
或需严格六爻 / 梅花判级口径时（cyber 是融合层，不替代主判层的判级规范）。

## 共享资产

| 资产 | 路径 | 说明 |
|---|---|---|
| 数据底座 | `references/hexagrams-full.json` | 64 卦全文，**全包唯一副本** |
| 路由入口 | `scripts/router.py` | L1 纯函数选路器 |
| 仲裁规则 | `references/arbitration.md` | L3 唯一事实真源 |
| 构建输入 | `build-sources/` | 五份构建可复现性资产 |

## 旧名到新名的对应（老用户迁移用）

v2.2.1 的六个可独立安装技能已全部下线为内部模块。对应关系：

| v2 可独立安装名 | v3 模块 id | v3 是否仍可单独调用 |
|---|---|---|
| `gua` | `gua` | 可（`scripts/gua_qi_gua.py`），但不再作为独立技能分发 |
| `liuyao-yijing` | `liuyao` | 可（`scripts/liuyao_cast_liuyao.py`），同上 |
| `meihua-yishu-divination` | `meihua` | 可（`scripts/meihua_meihua.py`），同上 |
| `xiaoliuren` | `xiaoliuren` | 可（`scripts/xiaoliuren_xiaoliuren.py`），同上 |
| `yi` | `yi` | 可（`scripts/yi_divination.py`），同上 |
| `cyber-iching-master` | `cyber` | 可（`scripts/cyber_core.py`），同上 |

**引擎 CLI 参数与输出结构一字未改**，只改了脚本文件名（加模块前缀），
故上表「可单独调用」列指命令行直接调用仍然可用。

**老用户怎么办**：装新版一个技能即可，原来指向六个子技能的话术照旧能用——
六家触发词已全部并入唯一 `SKILL.md` 的 `triggerKeywords`，点名体系必定命中。
旧名与新名不重合（对外名是 `mysticism-yijing-divination`），故不会覆盖你已装的任何一个。
旧技能可留可卸，不影响新版运行。

## 注册表防腐

扁平布局最大的新风险是**注册表腐烂**：文件改了名而注册表没改。
故由 `tests/test_module_registry.py` 做双向断言——

1. 注册表里每个 `files.*` 路径 `is_file()` 为真；
2. 全包每个带前缀的文件都能在注册表里反查到条目。

任一方向不成立即判失败并指名文件。
