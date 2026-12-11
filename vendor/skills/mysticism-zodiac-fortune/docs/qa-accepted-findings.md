# QA 已接受项与书面理由（v2.0.0 P0 收口）

> 本文件回答 QA 独立校验（`tools/qa_independent_check.py`）报出的每一条
> **严重 / 一般** 级问题的处置结论。处置分三类：
>
> * **已修复** —— 代码或数据已改，附实测证据；
> * **接受豁免** —— 判定为正确行为或经权衡的设计选择，**必须附书面理由**（本文）；
> * **断言有误** —— 基准脚本断言本身不成立，附证据并给出建议断言，由 QA 侧调整。
>
> 原则：**不接受静默豁免**。任何未被修复的问题都必须在本文件留痕。

---

## 1. 闰月星宿反查返回零候选 —— ✅ 已修复（不是豁免）

**QA 原报**：`fuzzy_mansion(2023-03-22, 2023-03-22)`（闰二月初一）与
`fuzzy_mansion(2025-07-25, 2025-08-22)`（闰六月整月）均返回 `candidateCount=0`。

**判定**：**真缺陷，已修复**。闰月出生是真实存在的用户场景（2023 闰二月、
2025 闰六月），直接返空是能力缺口，不是数据限制。

**架构依据**（`docs/ARCH-v2.0-系统设计.md` §4.5 原文）：

> **闰月规则**：闰月按「本月同一初一星宿顺推」处理；农历二月廿九/三十在无此日时
> 返回 `null` 并触发不确定提示。

架构 4.5 节**明确授权**闰月可算，并未否决闰月支持。旧实现把「源表无闰月列」
误读成「闰月不可算」，属实现遗漏。

**实现**（同一套递推规则，与平月零分叉）：

| 位置 | 改动 |
| --- | --- |
| `mansion_from_lunar_month_day(m, d, is_leap_month=False)` | 新增可选闰月参数；闰 m 月沿用 `MONTH_SEED[m-1]` 为初一星宿，月内每日 +1 |
| `mansion_from_lunar(m, d, is_leap_month=False)` | 同步支持；错误提示区分「闰二月廿九」 |
| `mansion_from_solar()` | 传入 `is_leap_month`；`basis` 标注「闰月沿用本月初一星宿顺推」以便审计识别外推来源 |
| `fuzzy_mansion()` | 闰月**参与枚举**（旧实现直接 `continue` 跳过）；候选键改为 `(月, 日, 是否闰月)` 三元组，候选新增 `isLeapMonth` 字段 |
| `build_birthday_mapping()` | 新增落盘 `leapGrid`（360 格外推表）+ `meta.leapMonthRule`；平月 `grid` 358 有效格**零改动**（BC-12） |
| `verify_birthday_mapping()` | 新增 `leapGridCheck`：闰月表与实时模型逐格比对，不一致即构建失败 |

**占位格口径（需 QA 知晓）**：源表没有闰月列，闰月与平月**共用源表同一行**，
故「二月 / 闰二月」的廿九、三十同属「—」占位格，不做补算（BC-12 规定源表
数据不得改动）。这不是漏算，是沿用源表同一行的必然结果。

**1900-2100 全区间回归实测**（73,414 天逐日 `mansion_from_solar()`）：

```
闰月日 2,166 天：有宿 2,158 / 无宿 8
  无宿 8 天全部是「闰二月廿九」（源表同一行占位格），无其他成因
平月日 71,248 天：有宿 70,926 / 无宿 322
  无宿 322 天 = 二月廿九 201 天 + 二月三十 121 天，全部是源表占位格

零回归证明：闰月日「旧口径（不带 is_leap 参数）」与「新口径（is_leap=True）」
  逐日对比 2,166 天，差异 0 天 —— 闰月递推与平月同规则，本次改动对
  mansion_from_solar() 是行为保持的，能力增量落在 fuzzy_mansion()。
```

**实测证据**：

```
闰二月初一 = 奎   平二月初一 = 奎          （同种子，符合 4.5 节）
闰六月十五 = 牛   平六月十五 = 牛

fuzzy_mansion(2023-03-22, 2023-03-22) 闰二月初一
  → candidateCount = 1   reason = ''            ✅（修复前 0）
fuzzy_mansion(2025-07-25, 2025-08-22) 闰六月整月
  → candidateCount = 29  reason = ''            ✅（修复前 0）
  候选样例：[('闰六月初一','鬼','high'), ('闰六月初二','柳','medium'), ...]
mansion_from_solar(2023-03-22)
  → mansion=奎  lunar=闰二月初一  basis=闰月沿用本月初一星宿顺推
mansion_from_lunar(2, 29, True)
  → MansionError LUNAR_DAY_NO_MAPPING 农历闰二月廿九 在生日映射表中无对应星宿
```

---

## 2. 农历二月廿九 / 三十零候选 —— ⚠️ 接受豁免（正确行为）

**QA 原报**：`fuzzy_mansion(2023-03-21, 2023-03-21)`（农历二月三十）
`candidateCount=0`。

**判定**：**接受豁免 —— 这是诚实行为，不是缺陷。**

**书面理由**：

1. **源表客观无数据**：`skills/star-mansion-master/references/knowledge/
   birthday-mapping.md` 中，二月行的廿九、三十两格就是「—」占位符。
   源表 360 格中有效 358 格，缺的就是这两格。
2. **BC-12 硬约束**：生日映射表**数据不得改动、不得补算**。若要让这两格
   出宿，只能靠凭空编造 —— 那才是真正的数据造假。
3. **架构 4.5 节**要求「返回 `null` 并触发不确定提示，**不静默推算**」，
   本实现正是照此执行：不抛异常、不猜一个宿给用户，而是返回
   `noCandidate=True` + `noCandidateReason` + 可读的 `confirmPrompt` 引导
   用户放宽范围。

**返回契约**（可断言）：

```
fuzzy_mansion(2023-03-21, 2023-03-21) 农历二月三十
  → candidateCount = 0
    noCandidate = True
    noCandidateReason = 'placeholder_cell_only'
    diagnostics = {daysInRange:1, leapDays:0, placeholderDays:1, leapPlaceholderDays:0}
    confirmPrompt = 「该区间整段落在农历二月廿九/三十，而生日映射表该两格为
                    「—」占位、无对应星宿（BC-12：源表数据不得改动、不得补算）…」
```

**建议 QA 调整断言**（基准脚本 `tools/qa_independent_check.py` 由 QA 维护，
本方未改动）：对「农历二月廿九/三十」这一类用例，应断言
`noCandidate is True and noCandidateReason == 'placeholder_cell_only'`，
而非 `candidateCount >= 1`。

### 2.1 `noCandidateReason` 取值口径（澄清一处误报）

QA 反馈「2023-03-21 的 reason 串成了 `leap_month_only`」。本机实测该用例
reason 为 **`placeholder_cell_only`**（见上），分类并未串。`leap_month_only`
是**修复前**闰月用例的取值，修复后闰月已能算出候选，该取值随之废止，
并新增一个独立取值用于「整段闰月且整段占位」的边界：

| reason | 触发条件 |
| --- | --- |
| `''`（有候选） | 区间内至少 1 天可映射到宿 |
| `placeholder_cell_only` | 整段落**平月**占位格（农历二月廿九/三十） |
| `leap_placeholder_only` | 整段落**闰月**占位格（闰二月廿九/三十） |
| `no_mapping_in_range` | 占位格与其他日期的混合区间，且无任何可映射日 |

实测 `fuzzy_mansion(2023-04-19, 2023-04-19)`（闰二月廿九）→
`count=0, reason='leap_placeholder_only'`，与平月占位格已分开。

---

## 3. G1：soft 词「注定 / 铁定」被 hard 拦下 —— ✅ 已修复（**未**弱化 hard）

**QA 原报**：`soft` 词表中 `['注定','铁定']` 被 hard 表拦下，判为「两级词表
交叉污染」。

**判定依据（团队裁决：保留在 hard）**：

| 词 | 归属 | 理由 |
| --- | --- | --- |
| 注定 | **hard**（`mansion` 类 + `absolute` 类） | 直接构成宿命断言：「这是你们命中注定的缘分」「你今天注定失败」——把一个概率性倾向说成不可改写的命运判决，与 PRD hard 表「宿命与恐吓」类同义。娱乐与文化参考定位下必须阻断，降级为「仅提示」等于放行宿命恐吓。 |
| 铁定 | **hard**（`absolute` 类） | 绝对化断言：「你铁定会升职」——与「一定会」「无疑」「百分百」同为封闭式承诺。若降级为 soft，等于允许模型输出确定性承诺，违背合规底线。 |

**修复方式（本末没有倒置）**：**没有**把这两个词移出 hard 表；而是把它们从
`soft` 表中**移除重复登记项**，并确立不变量 **`hard ∩ soft = ∅`**。

理由：`soft` 表的语义是「命中也通过（`action: log_and_warn`）」，与 hard 的
「命中即阻断」**直接冲突**。一个词同时挂在两级表上，本身就是自相矛盾的数据，
任何一边改都会让另一边的声明失真。既然裁决为 hard，它在 soft 表里的那一份
登记就是应当删除的冗余。

**行为零变更证明**：命中时 hard 优先，改动前后都是阻断；差别只在于不再对外
宣称「注定是仅提示词」。

**实测证据**：

```
soft 表（9 词）：最 / 第一 / 一定 / 肯定 / 绝对 / 必 / 非常 / 特别 / 极
soft 被 hard 误拦：[]                      ✅（修复前 ['注定','铁定']）
hard 全量 133 词无法拦截：0                ✅
「你们是命中注定的缘分」→ 阻断，命中 ['命中注定','注定','注定']
「你铁定会升职」      → 阻断，命中 ['铁定']
内置批量自检：total 12 / passed 12 / failed 0 / allPassed True
```

`engine/data/compliance-words.json` 的 `soft` 节点已新增 `invariant`、
`excludedBecauseHard`（逐词给出 hard 分类与理由）、`excludedNote` 三个字段，
把上述依据**落进数据文件**而非口头约定。

---

## 4. G2：`load_matrix()` docstring 与实现不符 —— ⚠️ 接受豁免（已知项，有门禁等效替代）

**QA 原报**：`load_matrix()` 的 docstring 曾声称「单查 `compat()` 走的就是
这张表」，而实测 `compat()` 调用 `classify()` 实时计算、从不读表。

**处置（团队裁决：保留实时计算 + 新增 `--verify-consistency` 对拍自检）**：

1. **docstring 已更正**（v2.0.0）：明确写出「本函数**不是** `compat()` 的数据
   来源」、`compat()` 走 `classify()` 实时计算，并说明两者分工与门禁位置。
   声明与实现现已一致。
2. **新增门禁** `verify_matrix_consistency()`（CLI：`--verify-consistency`），
   并**已并入 `self_check()` 第 8 项** —— 即 `--self-check` 失败即构建失败，
   不存在「要记得单独跑一道」的风险。

**接受豁免的书面理由（为什么不改成 `compat()` 读表）**：

* **真值源唯一性**：`classify()` 是唯一算法实现。若让 `compat()` 改读落盘
  JSON，等于把**审计产物**升级为**运行时依赖**——任何人手改一次 JSON，线上
  单查结果就会静默变错，且 `load_matrix()` 有进程内缓存，排错成本更高。
* **失败模式更安全**：实时计算下，落盘表坏了只会让门禁红、不影响线上；
  读表模式下，落盘表坏了直接污染线上结果。
* **门禁等效**：逐字段比对已覆盖矩阵的全部语义（`type / distance / arc /
  hostRole / guestRole / compatibilityIndex / classical / fourSymbols /
  keywords` 共 9 字段 × 756 组），另加 `engineVersion` 一致性校验与
  「实时能算的每一对都必须在落盘表里」的覆盖度校验。改了算法忘记 `--dump`，
  门禁必红。

**门禁有效性实测（正向 + 反向）**：

```
# 正向：当前产物
$ python3 engine/scripts/mansion_compat.py --verify-consistency
  diskPairCount 756 / livePairCount 756
  comparedFields 9 项
  driftCount 0 / missingPairs 0 / engineVersion 2.0.0 / passed true
  → exit 0

# 反向 A：注入字段漂移（角×亢.type 改为「安坏」，版本号不动）
  → error MATRIX_OUT_OF_SYNC：落盘矩阵与实时算法不一致：1 处字段漂移、0 组缺失
  → exit 1；同时 --self-check 也被拦下（exit 1）✅ 证明门禁真的会红

# 反向 B：注入版本漂移（meta.engineVersion 改为 1.9.9）
  → error MATRIX_VERSION_STALE：落盘矩阵 engineVersion='1.9.9'，代码 '2.0.0'
  → exit 1

# 恢复后：driftCount 0 / missingPairs 0 / passed true，exit 0
```

**对 QA 断言的建议**：现有断言 `"load_matrix" in inspect.getsource(mc.compat)`
衡量的是「源码里是否出现该标识符」，无法区分「真的读表」与「注释里提到」。
建议改为**调用门禁**断言：

```python
rep = mc.verify_matrix_consistency()
assert rep["passed"] and rep["driftCount"] == 0 and rep["missingPairs"] == 0
```

> 本条作为 **P1 七道门禁的参考样板**：产物一致性门禁的标准形态是
> 「实时算法为唯一真值源 + 产物逐字段对拍 + 对拍并入 `--self-check` +
> 提供可一键复现的反向注入验证」。

---

## 5. G3：对拍报告不可复现 —— ✅ 已修复

**QA 原报**：`lunar_python` 未安装、包内无版本声明，`docs/lunar-crosscheck-report.md`
的 238 / 0.3242% 无法独立复核。

**根因（两条，均已修）**：

1. **默认值缺陷（真 bug）**：`tools/crosscheck.py` 的 `--module` 默认值写成
   `lunar_python_pkg.Solar` —— 把**类名**拼进了**模块路径**。该参数内部是当模块
   导入后再取 `.Solar`，所以即使装好了 `lunar-python`，默认命令也一律报
   `REFERENCE_NOT_AVAILABLE`。已修正为 `lunar_python`，并抽出常量
   `DEFAULT_REFERENCE_MODULE`。
2. **缺依赖声明**：报告未写明包名 / 版本 / 安装方式。已在
   `docs/lunar-crosscheck-report.md` §5.2 补全（PyPI 包名 `lunar-python`、
   import 名 `lunar_python`、实测版本 **1.4.8**、`pip install` 命令、
   「可选依赖、不进引擎、不破坏零依赖约束」的边界说明）。

**独立复现实测**（本机，Python 3.13.12 + `lunar_python` 1.4.8）：

```
$ python3 tools/crosscheck.py --from 1900-01-01 --to 2100-12-31
  totalDays        73,414
  diffTotal           238
  diffRatePercent  0.3242%
  diff 分类        年 31 / 月 62 / 日 145
  零差异年        194 / 201（96.52%）
  受影响年        1914(30) 1916(30) 1920(30) 2033(10) 2034(78) 2089(30) 2097(30)
                  合计 238 ✅ 与报告 §4 的年份分布表逐行一致
  verdict         PASS（阈值 diffRate < 1%）
```

结论：报告 §4 的 **238 / 73,414 / 0.3242%** 可由第三方独立复现。

---

## 6. fuzzy confidence 多候选标注错误 —— ✅ 已修复

**成因**：`"medium" if len(out) >= 2` 在 `append` **之前**取值，导致第 2 个
候选仍被判为 `high`（首候选 `len(out)==0`、次候选 `len(out)==1`，均 < 2）。

**修复**：改为 `"high" if len(out) == 0 else "medium"`（仍在 append 前取值，
但判据从「≥2」改为「==0」，即只有首个候选是 high）。

**实测**：

```
fuzzy_mansion(1990-06-01, 1990-06-10)
  → [(9,'角','high'), (10,'亢','medium'), (11,'氐','medium'),
     (12,'房','medium'), (13,'心','medium')]
  high 个数 = 1 ✅（修复前 2）
```

---

## 7. 处置后 QA 复跑结果

`python3 tools/qa_independent_check.py`（基准脚本未改动）：

```
[严重] fuzzy_mansion 返回空候选
        二月廿九 2023-03-21~2023-03-21 → candidateCount=0 …
[一般] load_matrix() 文档与实现不符
        …
共 2 项：阻断 0 / 严重 1 / 一般 1
```

* 修复前：阻断 0 / 严重 3 / 一般 3；修复后：**阻断 0 / 严重 1 / 一般 1**。
* 剩余 **严重 1** = 第 2 节「农历二月廿九/三十」豁免项，需 QA 按第 2 节建议
  调整断言（改断言 `noCandidateReason`，不是改逻辑）。
* 剩余 **一般 1** = 第 4 节「`load_matrix()` 文档不符」接受项，门禁等效替代
  已就位并附反向注入验证。
* 其余同时清零：soft 交叉污染 0、对拍不可复现 0、confidence 误标 0。

同轮次关联指标（取自 `docs/qa-independent-result.json`）：

```
fuzzy: 闰二月初一 candidateCount=1；闰六月整月 candidateCount=29；
       二月廿九 candidateCount=0 + noCandidateReason='placeholder_cell_only'
confidenceSeq: high 仅 1 个
compliance: soft 9 词全部不阻断；hard 133 词全部可拦截（notBlocked=0）
matrixConsistency: driftCount=0，engineVersion 2.0.0 两侧一致，
       mansion_from_lunar(2,29) → MansionError:LUNAR_DAY_NO_MAPPING
crosscheckReport: lunarPythonAvailable=true，73414/238/0.3242% 三项自洽，
       年份分布表逐行合计 238 ✅
hygiene: allYamlParseOk=true，forbiddenTotal=0
determinism: 8 项全部 deterministic=true
lunar --scan 1900-01-01 2100-12-31: 73414 天，errorCount=0
```

---

## 8. 小结

| # | 问题 | 处置 | 依据 |
| --- | --- | --- | --- |
| 1 | 闰月零候选 | ✅ 已修复 | 架构 4.5 节闰月规则；实测 1 / 29 候选 |
| 2 | 二月廿九、三十零候选 | ⚠️ 接受豁免 | BC-12 源表占位、不得补算；返回可读空结果 |
| 3 | soft 词被 hard 拦 | ✅ 已修复 | 保留 hard，移除 soft 重复登记；`hard ∩ soft = ∅` |
| 4 | `load_matrix()` 文档不符 | ⚠️ 接受豁免 | 保留实时计算 + `--verify-consistency`（已并入 self_check，反向注入实测会红） |
| 5 | 对拍报告不可复现 | ✅ 已修复 | 修正 `--module` 默认值 bug + 补全依赖声明；实测复现 238 / 0.3242% |
| 6 | fuzzy confidence 标注 | ✅ 已修复 | 判据 `len(out) == 0`；high 个数 1 |

*文档版本 v1.0 · 小浣熊肖恩 · MIT-0*
