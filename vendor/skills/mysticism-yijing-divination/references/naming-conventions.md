# 命名规范（v3 六个内部模块共用）

> 层级：共享规范 · 六个内部模块共用 · 由根级 `SKILL.md` 的「L3 可达路径清单」节登记
> 上游来源：v2 六个模块各自的 `references/naming-conventions.md`（内容搬运，未改条文）
> 机器校验：`scripts/selftest_all.py` 第一段校验每个 `## 模块：<id>` 标题只出现一次且六个 id 齐备

## 通用（唯一共识层）

以下内容六个模块完全一致，只在此处出现一次。模块节只写差异，不复述本节。

### 通用·成果文件命名

命名三段固定：成果类型前缀 + 八位日期 + 事项简述。事项简述用连字符连接，不含空格与斜杠。

| 序号 | 成果文件 | 命名示例 |
|---|---|---|
| 1 | 主驱动卦象 | `卦象报告-20261013-换工作事宜.md` |
| 2 | 六爻断卦报告 | `六爻断卦-20261013-换工作事宜.md` |
| 3 | 梅花易数解读 | `梅花解读-20261013-换工作事宜.md` |
| 4 | 小六壬速断 | `小六壬速断-20261013-出门办事.md` |
| 5 | 卦辞决策建议 | `赛博卦师解读-20261013-换工作事宜.md` |
| 6 | 跨流派融合结论 | `融合结论-20261013-换工作事宜.md` |

### 通用·包内资产命名（v3 扁平布局）

| 对象 | 规范 | 示例 |
|---|---|---|
| 目录分隔符 | 文档 / 数据 / 配置文件用 `-`，Python 模块用 `_` | `gua-workflow.md` vs `gua_qi_gua.py` |
| 模块方法论文档 | 前缀化 + 分散在 `references/`，不加 `MODULE.md` | `references/gua-workflow.md` |
| 引擎脚本 | 前缀化，原名保留为后缀；扁平后文件名必须唯一 | `scripts/gua_qi_gua.py` |
| 自检脚本 | `scripts/selftest_<前缀>.py`（模块级 6 份）、`scripts/selftest_all.py`（包级）、`scripts/selftest_router.py`（路由级） | |
| 数据底座 | `references/hexagrams-full.json`（固定名，全包唯一） | |
| 构建输入 | `build-sources/` 固定名 | `build-sources/yijing.js` |
| 模块归属表达 | 文件名前缀；共享文件不加前缀 | `references/arbitration.md` |

### 通用·二进制约定

全包统一：自下而上，1=阳，0=阴。cyber 模块的「0=阳」反向约定仅存在于其自身输出信封内，
由其引擎自行换算，不污染本约定。

### 通用·版本号

版本号一致性检查对象为三处：根级 `SKILL.md` frontmatter、`manifest.json`、`config/shawn.json`。
`engine_version` 与 `schema_version` 独立演进（算法未改时不动）。

---

## 模块分节

每节以 `## 模块：<id>` 起头，内容为该模块 v2 原文逐字搬运。
节内不重新定义本节已给出的表头与公共行；需要引用时按锚点跳转。

## 模块：gua

**易经起卦解卦**（v2 slug `gua`，v3 前缀 `gua`）

## 文件命名

| 对象 | 规范 | 示例 |
|---|---|---|
| 起卦报告 | `起卦报告-YYYYMMDD-事项简述.md` | `起卦报告-20261013-换工作事宜.md` |
| 数据底座 | `hexagrams-full.json`（固定名，勿改） | |
| 构建输入 | 固定名，见专家包 `tools/source/` | |

## JSON 信封字段（--json 输出）

| 字段 | 类型 | 说明 |
|---|---|---|
| engine | str | 固定 `qi_gua` |
| engine_version | str | 引擎版本，当前 `2.0.0` |
| schema_version | str | 信封结构版本，当前 `1.0`；演进只增字段不改语义 || question | str | 占问句 |
| method | str | 起卦方法，当前 `coin-md5` |
| timestamp | str | 起卦时间（本地时区） |
| result | object | 起卦结果（见下） |
| disclaimer | str | 免责声明 |

## result 字段

| 字段 | 类型 | 说明 |
|---|---|---|
| question / time | str | 占问句 / 起卦时间 |
| gua_info | object | 本卦（index/name/full_name/symbol/judgment/upper_lower/palace/upper/lower/binary/daxiang/tuan/yaos/yongjiu/yongliu） |
| gua_name / gua_full_name | str | 本卦短名 / 全称 |
| bian_gua_info / bian_gua_name / bian_gua_full_name | 同 gua | 变卦 |
| yao_details | array[6] | 六爻详情（position/coins_sum/coins/yao_type/yao_value/is_changing） |
| binary_sequence / bian_binary_sequence | tuple | 本卦 / 变卦六爻二进制（自下而上，1=阳 0=阴） |
| hu_gua_info / hu_gua_name / hu_gua_full_name | 同 gua | 互卦（v2 新增） |
| changing_positions | array | 动爻爻位（v2 新增） |
| selected_texts | object | 取辞依据：rule/rule_name/basis/note（v2 新增） |

## 二进制约定

全包统一：自下而上，1=阳，0=阴。cyber 内部模块的「0=阳」反向约定仅存在于其自身输出信封内，由其引擎自行换算，不污染本约定。

## verify_gua 核验信封（--json 输出）

### Python API 入参形式

| 函数 | 参数 | 可传形式 |
|---|---|---|
| `verify()` | `base_yao` / `hu_yao` / `bian_yao` | 6 元整数序列、6 位 0/1 串（自下而上，1 阳 0 阴）、卦名（`泰`、`地天泰`、`坤上乾下`、卦序 `06`） |
| `verify()` / `flip_yao()` | `moving` / `positions` | None、单个整数（`3`）、整数序列（`(2, 5)` / `[2, 5]`）、逗号分隔字符串（`"2,5,6"`，中文逗号与空格亦可）。统一规整为去重升序列表；空形式等价于未提供 |
| `normalize_moving()` | `moving` | 同上，返回 `list[int]` 或 None，非法值抛 ValueError |

动爻位取值须在 1 至 6 之间。非法值（0、7、负数、非数字文本、布尔值、浮点数）一律抛 ValueError 并给中文提示。

### 字段表

| 字段 | 类型 | 说明 |
|---|---|---|
| engine | str | 固定 `verify_gua` |
| engine_version | str | 核验工具版本，当前 `2.1.0` |
| schema_version | str | 信封结构版本，当前 `1.0` |
| base | object | 本卦：`binary`（六爻串）/ `name`（卦名） |
| hu | object | 互卦核验：`given`/`given_name`（用户提供）/ `derived`/`derived_name`（本卦推算）/ `match`（布尔，未提供时为 null） |
| bian | object | 变卦：`given`/`given_name`（未提供时为 null） |
| moving_claimed | array | 用户标注的动爻位，未提供时为 null |
| moving_confirmed | bool | 用户标注是否与变卦自洽，未提供变卦时为 null |
| moving_candidates | array[array] | 候选动爻位组合，按动爻少者优先排序 |
| candidate_detail | array | 候选明细：`positions`/`count`/`derived_bian`/`derived_bian_name` |
| unmatched_count | int | 排除掉的动爻组合数 |
| unique | bool | 动爻位是否唯一确定 |
| consistent | bool | 本卦与互卦、变卦是否自洽 |
| verdict | str | 一句话结论 |
| notes | array[str] | 处置要点 |
| disclaimer | str | 免责声明 |

## 版本号

技能版本（SKILL.md frontmatter 与 config）与引擎版本（ENGINE_VERSION）联动升级；信封 schema_version 独立演进。当前技能版本 2.2.0，qi_gua 引擎版本 2.0.0（v2.1.0 未改动起卦引擎算法，只增规则层与辅助脚本 verify_gua.py；v2.2.0 未改引擎算法，只增生肖速查 zodiac.py、春节查表 spring-festival.json 与其生成脚本 gen_spring_festival.py）。

## 模块：liuyao

**周易六爻纳甲占**（v2 slug `liuyao-yijing`，v3 前缀 `liuyao`）

## JSON 信封字段（--json）

| 字段 | 类型 | 说明 |
|---|---|---|
| engine | str | 固定 `cast_liuyao` |
| engine_version | str | `2.0.0` |
| schema_version | str | `1.0`；演进只增字段不改语义 |
| question | str | 所问之事 |
| method | str | `coin`（摇卦）或 `ben`（按给定六爻装卦） |
| timestamp | str | 基准日干支（与 --day 对应） |
| result | object | 装卦结果 |
| disclaimer | str | 免责声明 |

## result 字段

| 字段 | 类型 | 说明 |
|---|---|---|
| hexagram / bian_hexagram | str | 本卦 / 变卦名（无动爻则后者为 null） |
| palace / palace_trigram / palace_wuxing | str | 八宫（宫全名 / 宫卦 / 宫五行） |
| upper / lower / binary | str | 上卦、下卦；六爻二进制（自下而上，1=阳 0=阴） |
| shi / ying | object | 世爻 / 应爻：position、label、liuqin、ganzhi |
| yaos | array[6] | 逐爻：position、label、yang、value(6/7/8/9)、kind、moving、ganzhi、ganzhi_wuxing、liuqin、liushen、xunkong、is_shi、is_ying；动爻含 bian（变爻 yang/ganzhi/liuqin/xunkong） |
| moving_positions | array | 动爻爻位 |
| day_ganzhi / day_xun / xunkong | str | 日辰 / 日旬 / 旬空两支 |
| month_branch / month_branch_note | str | 月建与其口径说明 |
| notes | array | 校正与近似说明 |

## 约定

- 爻位自下而上：初爻=1，上爻=6。
- 爻值：6 老阴、7 少阳、8 少阴、9 老阳；动爻为 6/9。
- 六神顺序：青龙→朱雀→勾陈→螣蛇→白虎→玄武，从初爻排到上爻。

## 模块：meihua

**梅花易数排盘断卦**（v2 slug `meihua-yishu-divination`，v3 前缀 `meihua`）

## 文件命名

| 对象 | 规范 | 示例 |
|---|---|---|
| 排盘报告 | `起卦报告-YYYYMMDD-事项简述.md` | `起卦报告-20261013-换工作事宜.md` |
| 引擎脚本 | `scripts/meihua_meihua.py`（固定名，勿改） | |
| 自检脚本 | `scripts/selftest_gua.py`（固定名，勿改） | |
| 元数据配置 | `config/shawn.json`（固定名） | |
| 完整示例 | `examples/example-meihua.md` | |
| 数据底座 | 随包副本 `references/hexagrams-full.json`，回退 `references/hexagrams-full.json` | |

## JSON 信封字段（`--json` 输出）

| 字段 | 类型 | 说明 |
|---|---|---|
| engine | str | 固定 `meihua` |
| engine_version | str | 引擎版本，当前 `2.0.0` |
| schema_version | str | 信封结构版本，当前 `1.0`；演进只增字段不改语义 |
| question | str | 占问句 |
| method | str | 起卦方法：`time-solar` / `time-lunar` / `num2` / `num3` / `text-char-count` / `given-hexagram` |
| timestamp | str | 起卦时间（本地时区） |
| result | object | 排盘结果（见下） |
| disclaimer | str | 免责声明 |

信封结构与 gua 内部模块一致，上层工作流可统一消费。

## result 字段

| 字段 | 类型 | 说明 |
|---|---|---|
| question | str | 占问句 |
| timestamp | str | 起卦时间 |
| method | str | 起卦方法标识 |
| calendar | object | 历法信息（见下） |
| cast | object | 起卦信息：`upper_num` / `upper_trigram` / `lower_num` / `lower_trigram` / `moving` / `detail`（逐条算式）/ `note`（口径说明，文字起卦才有） |
| ben_gua | object | 本卦卦象（见「卦象对象」） |
| moving_line | int | 动爻爻位 1 至 6 |
| hu_gua | object | 互卦卦象 |
| bian_gua | object | 变卦卦象 |
| cuo_gua | object | 错卦卦象 |
| zong_gua | object | 综卦卦象 |
| ti_yong | object | 体用定位（见下） |
| relation | object | `ben` 与 `bian` 两组生克，各含 `relation` / `level` / `meaning`；`note` 说明变卦体用变化 |
| wangshuai | object | `month_branch` / `season` / `month_command` / `ti` / `yong` / `bian_yong` / `note` |
| xunkong | object | `day_ganzhi` / `xun` / `branches` / `branch_map` / `ti_void` / `yong_void` / `note` |
| yingqi | object | `moving_line` / `ti_num` / `yong_num` / `bian_yong_num` / `note` |

### calendar 字段

| 字段 | 类型 | 说明 |
|---|---|---|
| solar | str | 公历日期 YYYY-MM-DD |
| hour | int | 24 小时制钟点 |
| hour_branch / hour_branch_num | str / int | 时支名与序数（子 1 至亥 12） |
| lunar | object | `year` / `month` / `day` / `is_leap` / `text` |
| year_ganzhi / year_branch / year_branch_num | str / str / int | 年柱、年支、年支序数 |
| month_ganzhi / month_branch | str / str | 月柱、月支 |
| month_branch_source | str | `solar-term-approx`（节气近似）或 `manual`（手工指定） |
| day_ganzhi | str | 日柱 |
| day_ganzhi_source | str | `computed`（推算）或 `manual`（手工指定） |
| hour_ganzhi | str | 时柱 |
| day_boundary | str | `late`（23 点换日，默认）或 `midnight`（0 点换日） |
| xun | str | 旬名，如甲寅旬 |
| xunkong | array[2] | 旬空两支 |
| ganzhi_text | str | 四柱合排文本 |

### 卦象对象字段

| 字段 | 类型 | 说明 |
|---|---|---|
| seq | int | 卦序 1 至 64；数据底座缺失时为 0 |
| name | str | 卦名，如恒 |
| full_name | str | 全称，如雷风恒 |
| symbol | str | Unicode 卦符 |
| upper / lower | str | 上卦名与下卦名 |
| upper_num / lower_num | int | 上卦与下卦先天数 1 至 8 |
| binary | str | 六爻二进制字符串，自下而上，1 为阳 |
| lines | tuple[int] | 六爻序列，自下而上，长度 6 |

### ti_yong 字段

| 字段 | 类型 | 说明 |
|---|---|---|
| ti_name / ti_num / ti_wuxing | str / int / str | 体卦名、先天数、五行 |
| yong_name / yong_num / yong_wuxing | str / int / str | 用卦名、先天数、五行 |
| bian_ti_name / bian_ti_num / bian_ti_wuxing | str / int / str | 变卦体卦（与本卦体卦恒相同） |
| bian_yong_name / bian_yong_num / bian_yong_wuxing | str / int / str | 变卦用卦 |
| moving | int | 动爻爻位 |
| moving_in | str | `下卦`（动爻 1 至 3）或 `上卦`（动爻 4 至 6） |
| reasoning | str | 完整推理链文本，逐字写入输出第一段 |

## 二进制约定

全包统一：**自下而上，1 为阳爻，0 为阴爻**。

| 位置 | 对应爻位 |
|---|---|
| 下标 0 | 初爻（第 1 爻） |
| 下标 1 | 第 2 爻 |
| 下标 2 | 第 3 爻 |
| 下标 3 | 第 4 爻 |
| 下标 4 | 第 5 爻 |
| 下标 5 | 上爻（第 6 爻） |

`binary` 字符串按同一顺序拼接，与 gua 内部模块的数据底座 `binary` 字段口径一致（selftest S7.5 逐条校验）。

cyber 内部模块的反向约定仅存在于其自身输出信封内，由其引擎自行换算，不污染本约定。

## 版本号

- 技能版本（SKILL.md frontmatter）与引擎版本（`ENGINE_VERSION`）联动升级。
- 信封 `schema_version` 独立演进，演进只增字段不改语义。
- 数据底座版本由 gua 内部模块管理，本模块不复制数据，随其升级。

## 模块：xiaoliuren

**道传小六壬占断**（v2 slug `xiaoliuren`，v3 前缀 `xiaoliuren`）

## 文件命名

| 对象 | 规范 | 示例 |
|---|---|---|
| 排盘报告 | `小六壬报告-YYYYMMDD-事项简述.md` | `小六壬报告-20261013-谈合作事宜.md` |
| 验证用例 | `examples/examples.md`（固定名，勿改） | |
| 引擎 | `scripts/xiaoliuren.py`（固定名，勿改） | |

## JSON 信封字段（`--json` 输出）

| 字段 | 类型 | 说明 |
|---|---|---|
| engine | str | 固定 `xiaoliuren` |
| engine_version | str | 引擎版本，当前 `2.0.0` |
| schema_version | str | 信封结构版本，当前 `1.0`；演进只增字段不改语义 |
| question | str | 占问句 |
| method | str | 起卦方式：`num` / `time` / `gong` |
| timestamp | str | 排盘时间（本地时区） |
| result | object | 排盘结果（见下） |
| disclaimer | str | 免责声明 |

## result 字段

| 字段 | 类型 | 说明 |
|---|---|---|
| cast | object | 起卦结果：`method` / `inputs` / `values`（天宫、地宫、人宫宫值）/ `tiangong` / `digong` / `rengong` |
| hour_zhi | str | 活六神与体用所用时辰（地支） |
| hour_range | str | 时辰对应时段，如 `05:00-07:00` |
| hour_wuxing | str | 时辰五行 |
| palaces | array[3] | 三宫详情（`role` 天宫/地宫/人宫，`gong` 宫名，`wuxing` 五行，`jixiong` 吉凶，`shishen` 六亲，`dead_god` 死六神，`live_god` 活六神） |
| wo_wuxing | str | 人宫五行，即「我」 |
| ti_yong | str | 体用关系：比和 / 用生体 / 体生用 / 体克用 / 用克体 |
| live_god_start | str | 活六神起宫 |
| live_gods | object | 宫名 → 活六神全映射（六键） |
| correction_note | str | 道传校正说明（留连属土、小吉属水） |

## 字段约定

- 三宫 `role` 与 `cast` 的键名用中文（天宫、地宫、人宫），宫名用中文宫名，五行用单字（金木水火土），六亲用中文（兄弟、父母、子孙、妻财、官鬼、我），六神用中文（青龙、朱雀、勾陈、白虎、玄武、腾蛇）与「死六神五行」形式（青龙木、四方土）。
- 引擎名、字段名一律 snake_case 的英文（`tiangong`、`ti_yong`、`dead_god`），中文只出现在取值里，便于下游程序消费。

## 版本号

技能版本（SKILL.md frontmatter）与引擎版本（ENGINE_VERSION）联动升级；信封 `schema_version` 独立演进。改动字段语义必须提升 `schema_version`。

## 二进制约定

本模块不涉及二进制卦码。爻位与阴阳表示法由各内部模块自行定义：gua 内部模块自下而上 1=阳 0=阴；cyber-iching-master 引擎内部自下而上 0=阳 1=阴，取用时按其文档换算。

## 模块：yi

**周易智慧占断**（v2 slug `yi`，v3 前缀 `yi`）

## 文件命名

| 对象 | 规范 | 示例 |
|---|---|---|
| 解读报告 | `周易解读-YYYYMMDD-事项简述.md` | `周易解读-20261013-项目推进.md` |
| 数据底座 | `hexagrams-full.json`（固定名，勿改） | |
| 兼容垫层 | `hexagram_data.py`（导出名 `HEXAGRAMS` / `BAGUA` 固定，勿改） | |

## JSON 字段（stdout 输出，兼容 v1）

### 顶层

| 方法 | 字段 |
|---|---|
| coin | method / method_zh / lines / changing_yao / hexagram / changed_hexagram / interpretation |
| number | method / method_zh / numbers / changing_yao / hexagram / interpretation |
| time | method / method_zh / time / changing_yao / hexagram / interpretation |

### hexagram

| 字段 | 类型 | 说明 |
|---|---|---|
| number | int | 卦序 1-64 |
| name | str | 卦全称，如「乾为天」 |
| short_name | str / null | 卦短名，如「乾」；垫层无该卦时为 null |
| upper | object | 上卦（number 先天序号 1-8 / name / symbol） |
| lower | object | 下卦（同上） |

### lines（仅 coin）

| 字段 | 类型 | 说明 |
|---|---|---|
| yao | int | 爻位 1-6（自下而上） |
| value | int | 爻值 6 / 7 / 8 / 9 |
| symbol | str | 爻符 |
| changing | bool | 是否动爻 |

### interpretation

| 字段 | 类型 | 说明 |
|---|---|---|
| summary | str | 概览；底座未提供义释时的默认提示语 |
| guaci | str | 卦辞（底座实有才有） |
| xiang | str | 大象传（底座实有才有） |
| tuan | str | 彖传（底座实有才有，二级来源） |
| changing_yao_text | array | 变爻取辞，元素为 {yao, text}；无有效变爻时不出现 |

## 字段约定

- 字段名一律 snake_case 英文；中文只出现在取值里（如 method_zh 为「铜钱起卦」）。
- 顶层键集合不得增删（自检 Y2 强制比对 v1 基线）；`interpretation` 内字段随底座可用性增减，`summary` 恒在。
- 爻值与爻位：爻位自下而上 1-6；爻值 6 老阴 / 7 少阳 / 8 少阴 / 9 老阳。

## 二进制约定

本模块不做爻位二进制输出。爻位与阴阳的二进制表示由其他内部模块定义：gua 内部模块自下而上 1=阳 0=阴；cyber-iching-master 引擎内部自下而上 0=阳 1=阴，取用时按其文档换算。

## 版本号

技能版本（SKILL.md frontmatter）与垫层版本（`hexagram_data.__version__`）联动升级。兼容性承诺：CLI 子命令与 usage、退出码、stdout JSON 键结构、五个公开函数签名不变；只允许字段取值变丰富。

## 模块：cyber

**赛博易经（融合层）**（v2 slug `cyber-iching-master`，v3 前缀 `cyber`）

## 文件命名

| 对象 | 规范 | 示例 |
|---|---|---|
| 解读报告 | `赛博卦师解读-YYYYMMDD-事项简述.md` | `赛博卦师解读-20261013-项目推进.md` |
| 数据底座 | `hexagrams-full.json`（固定名，勿改） | |
| 人格基准 | `SOUL.md`（固定名，勿改） | |
| 引擎 | `scripts/cyber_core.py`（起卦）、`scripts/bazi.py`（八字）、`scripts/interpret.py`（解读） | |

## JSON 字段（`Hexagram.to_dict()`）

| 字段 | 类型 | 说明 |
|---|---|---|
| name | str | 卦短名，如「乾」 |
| chinese_name | str | 卦名拼音，如「qián」 |
| upper_trigram | str | 上卦名 |
| lower_trigram | str | 下卦名 |
| upper_trigram_code | str | 上卦三爻码（内部约定） |
| lower_trigram_code | str | 下卦三爻码（内部约定） |
| binary_code | str | 六爻码（内部约定 0=阳 1=阴），自下而上 |
| changed_binary | str | 变卦六爻码（内部约定） |
| standard_binary | str | 六爻码（底座约定 1=阳 0=阴），v2 新增 |
| changing_yao | array[int] | 动爻爻位（1-6，自下而上） |
| question | str | 所问之事 |
| method | str | 起卦方式：大衍之数 / 金钱卦 / 数字卦 / 变卦 |
| timestamp | str | 起卦时间（ISO 8601） |
| yao_list | array[6] | 逐爻详情（position / line_type / is_changing / value / changed_value） |

## 字段约定

- 字段名一律 snake_case 英文；中文只出现在取值里。
- `binary_code` 与 `standard_binary` 互为取反，两者并存是 v2 的刻意设计：前者供引擎内部与 v1 兼容，后者供 1=阳 约定的下游使用。
- `value` 与 `changed_value` 均为 0=阳 1=阴 的内部约定。
- `yao_list` 长度恒为 6，`position` 为 1-6 自下而上。

## 爻位码约定

| 场景 | 约定 | 换算 |
|---|---|---|
| 引擎内部爻码 | 自下而上 0=阳 1=阴 | 逐位取反得底座码 |
| 数据底座 `binary` | 自下而上 1=阳 0=阴 | 逐位取反得内部码 |
| 三爻码 | 内部约定，lower + upper == 六爻码 | 期望恒等式 |
| 爻位编号 | 1=初爻 … 6=上爻，自下而上 | 与二进制顺序一致 |

## 解读层输出

`interpret.py` 各方法返回纯文本，含固定小节标题（「象层」「数层」「理层」「爻辞详解」「综合论断」）与动爻标记（「←【动】」）。下游按标题解析，不要按行号。

## 版本号

技能版本（SKILL.md frontmatter）与引擎版本（`core.ENGINE_VERSION`、`scripts.__version__`）联动升级。字段语义变更须记录在 `references/data-quality-rules.md`。

---

## 合并纪律

1. **合并是搬运不是改写**：模块节内的条文、错误码、字段名逐字保留，只调整位置。
2. **表头唯一**：公共表头只在「通用」节出现一次；模块节引用它，不重新定义。
3. **锚点唯一**：每个 `## 模块：<id>` 在本文件中只出现一次，由包级总检第一段断言。
4. **交叉引用用锚点**：模块节需要公共条目时写 `[通用·数据权限](#通用数据权限)`。
