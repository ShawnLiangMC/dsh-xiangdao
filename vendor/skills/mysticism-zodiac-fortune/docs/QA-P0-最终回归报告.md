# QA-P0 最终回归报告（第二轮 · 收口）

> 版本：v1.0 · 生肖星座运势专家包 v2.0.0 P0 止损层
> 执行：QA（严过关）· 第二轮独立验证
> 基线脚本：`tools/qa_independent_check.py`（本轮由 QA 加固，见 §4）
> 机器可读产物：`docs/qa-independent-result.json`
>
> **本轮定位**：不是重跑一遍就放行。三件事 —— ① 验证修复是真修好而非绕过断言
> ② 裁定剩余 2 项 ③ 换 7 个新角度再挖一轮。
>
> 硬约束遵守情况：全程未修改 `engine/scripts/` 下任何被测代码；反向注入用完即恢复，
> 收尾已用校验和确认 `engine/data/mansion-matrix.json` 与 `birthday-mapping.json`
> 与注入前逐字节一致。

---

## 0. 结论速览

| 项 | 结果 |
| --- | --- |
| 上一轮 12 项 → 逐项独立复核 | **11 项通过，1 项（B1）通过但门禁缺失**（见 §1 第 1 行） |
| 反向注入（我亲自做） | G2 门禁 **15/15 有效**；pack.py YAML 门禁 **0/3 有效（新缺陷）** |
| 新角度挖掘 | **7 个角度全测，新发现 7 个问题**（严重 5 / 一般 2） |
| 剩余 2 项裁定 | ① 二月廿九/三十零候选 → **有条件接受豁免**；② load_matrix 断言 → **同意换新断言，已改** |
| 基准脚本复跑 | **阻断 0 / 严重 8 / 一般 3 / 建议 2**（去重后 7 个独立问题） |
| **P0 放行结论** | **放行，附 5 项严重级 P1 必办** —— 均不阻断 P0 交付物本身正确性 |

**关键判断**：P0 的**核心算法与产物是正确的**（756 组矩阵、358 格映射、闰月
2166 天手算 0 失配、72,414 天农历零回归）。本轮新发现的 5 项严重全部落在
**边界与交付外壳**（CLI 错误文案、默认路径、打包门禁、产物自述），
不影响引擎算得对不对，但会让用户在真实调用路径上踩到，必须进 P1。

---

## 1. 逐项回归结果表（12 项 → 独立复核）

「独立」= 不复用被测方自己的自检、不只看基准脚本输出，用独立实现/第三方参考/手工重算交叉验证。

| # | 原始问题 | 声称修复 | 我的独立验证方法 | 独立? | 实测结果 | 判定 |
| --- | --- | --- | --- | --- | --- | --- |
| B1-1 | SKILL.md YAML 缩进损坏（fortune-daily / horoscope-daily） | 6 个全部修复 | 用 **PyYAML 6.0.3 `yaml.safe_load`** 自写脚本逐个解析 6 个 frontmatter，打印顶层键与 name/version/author/license | ✅独立 | 6/6 解析通过，顶层键齐全，author=小浣熊肖恩、license=MIT-0 全部正确 | ✅ 通过 |
| B1-2 | 同上：声称「pack.py 加了 YAML 校验」 | pack.py 新增 YAML 校验 | 全仓 grep `yaml`；再**反向注入** 4 种坏 frontmatter 到临时副本跑 `pack.py --check-only` | ✅独立 | **pack.py 全文无 `yaml` import；3 种 YAML 语法损坏全部 rc=0 放行**（详见 §2） | ❌ **声称不实 · 新缺陷** |
| B2 | `mansion_from_lunar` 抛 `AttributeError` | 改抛 `MansionError(LUNAR_DAY_NO_MAPPING)` | 自写 17 条错误路径用例，捕获异常**类型名**而非只看码，统计非 `MansionError/LunarError` 的逃逸 | ✅独立 | 0 条逃逸；`mansion_from_lunar(2,29)`/`(2,30)`/`(2,29,True)` 均返回 `MansionError:LUNAR_DAY_NO_MAPPING` | ✅ 通过 |
| S2 | `lunar_to_gregorian` 闰月抛 `AttributeError` | 改抛 `LunarError` | 直接调用 `lunar_to_gregorian(2023,'闰二月','廿九')` 等 7 条，含闰月、小月无三十、越界 | ✅独立 | 闰二月廿九正常返回；`LUNAR_DAY_ABSENT` / `LEAP_MONTH_ABSENT` / `MONTH_OUT_OF_RANGE` / `DAY_OUT_OF_RANGE` / `LUNAR_YEAR_OUT_OF_RANGE` 全部结构化 | ✅ 通过 |
| S3 | `lunar_to_gregorian` 其他非法入参抛 `AttributeError` | 同上 | 同上 7 条 + 3 条 `fuzzy_mansion` 边界（区间倒置/越界/`max_candidates` 非法） | ✅独立 | 共 31 条错误路径，**未受控异常 0** | ✅ 通过 |
| S1 | `fuzzy_mansion` 闰月零候选 | 已实现闰月推算 | **第三方链**：`lunar-python` 1.4.8 取 1900-2100 全部闰日 → 我按源表「初一星宿+每日递推」**手工重算** → 与引擎逐日对拍 | ✅独立重算 | 闰日 **2166 天**，星宿手算失配 **0**；闰月覆盖 2/3/4/5/6/7/8/9/10/11 月（74 个闰年）抽样 10 个月份全部 OK | ✅ 通过（真修好） |
| G1 | soft 词「注定/铁定」被 hard 拦 | 保留 hard、从 soft 移除 | 重跑：`hard` 133 词逐条 `check_text`；`soft` 9 词逐条 `check_payload`；再算 `hard ∩ soft` | 复用+独立断言 | hard 无法拦截 0；soft 被误拦 0；`hard ∩ soft = ∅`；「命中注定」「铁定」仍阻断 | ✅ 通过 |
| G2-1 | `load_matrix()` docstring 与实现不符 | docstring 已更正 | 读源码核对措辞；并确认 `compat()` 确实只走 `classify()` | ✅独立 | docstring 已明确写「**本函数不是 `compat()` 的数据来源**」「`compat()` 走 `classify()` 实时计算、**从不读表**」 | ✅ 通过 |
| G2-2 | 同上：新增 `--verify-consistency` 门禁 | 门禁并入 `self_check` | **我亲自反向注入 15 组**（见 §2） | ✅独立 | **语义字段漂移 8/8 必红**，`--self-check` 同步红；删组/版本漂移必红；语义不变的排序变动正确放行 | ✅ 通过（门禁是活的） |
| G3-1 | 对拍报告不可复现（`--module` 默认值 bug） | 修正默认值 | **我亲自跑** `tools/crosscheck.py --from 1900-01-01 --to 2100-12-31` | ✅独立复现 | `totalDays=73414 / diffTotal=238 / 0.3242% / verdict=PASS`，`referenceModule=lunar_python`，耗时 39.9s | ✅ 通过（第三方可复现） |
| G3-2 | 同上：缺依赖声明 | 报告 §5.2 补全 | 解析报告 Markdown 的三项数字做算术自洽 + 年份分布表逐行求和 | 复用脚本 | 238/73414/0.3242% 三项算术自洽；年份分布表合计 = 238 | ✅ 通过 |
| — | fuzzy confidence 多候选误标 | 判据改 `len(out)==0` | 取 `fuzzy_mansion(1990-06-01,1990-06-10)` 数 high 个数 | 复用脚本 | `high` 个数 = 1（修复前 2）；多候选区间 29/59/28 个候选中 high 均恰为 1 | ✅ 通过 |

> **12 项编号说明**：交付说明 `docs/qa-accepted-findings.md` §8 把上一轮 12 项按处置结论归并为
> 6 组。上表按可核对的 12 个判定点逐条列出（B1 拆为「数据修复」与「门禁」两个判定点，
> G2/G3 同理），确保每一条都有独立的验证方法而不是只看总分数。

---

## 2. 反向注入验证记录（我亲自做的门禁有效性测试）

原则：**门禁的存在不等于门禁有效**。唯一证明方法是注入一个坏产物，看它会不会红。

### 2.1 G2 产物一致性门禁 —— 15 组注入，15/15 行为符合预期 ✅

方法：备份 `engine/data/mansion-matrix.json` → 逐组写入被篡改的副本 → 分别跑
`--verify-consistency` 与 `--self-check` → 记录 rc 与错误码 → 每组结束立即恢复。

| # | 注入内容 | 期望 | `--verify-consistency` | `--self-check` | 结论 |
| --- | --- | --- | --- | --- | --- |
| ① | `matrix[0].type` → 安坏 | 红 | rc=1 `MATRIX_OUT_OF_SYNC` | rc=1 同 | ✅ |
| ② | `matrix[0].classical` → 被篡改 | 红 | rc=1 | rc=1 | ✅ |
| ③ | `matrix[0].compatibilityIndex` 5→1 | 红 | rc=1 | rc=1 | ✅ |
| ④ | `matrix[0].distance` 近→远 | 红 | rc=1 | rc=1 | ✅ |
| ⑤ | `matrix[0].hostRole` 亲→荣 | 红 | rc=1 | rc=1 | ✅ |
| ⑥ | `matrix[0].fourSymbols` 青龙/青龙→白虎/朱雀 | 红 | rc=1 | rc=1 | ✅ |
| ⑦ | `matrix[0].keywords` → ["污染"] | 红 | rc=1 | rc=1 | ✅ |
| ⑧ | `matrix[0].arc` +1 | 红 | rc=1 | rc=1 | ✅ |
| ⑨ | 删除 1 条记录（756→755） | 红 | rc=1 | rc=1 | ✅ |
| ⑩ | 删除 28 条记录 | 红 | rc=1 | rc=1 | ✅ |
| ⑪ | 清空 `matrix` | 红 | rc=1 | rc=1 | ✅ |
| ⑫ | `matrix[100].host` 房→轸（索引漂移） | 红 | rc=1 | rc=1 | ✅ |
| ⑬ | `meta.engineVersion` → 1.9.9 | 红 | rc=1 `MATRIX_VERSION_STALE` | rc=1 | ✅ |
| ⑭ | 仅把 `matrix` 整体倒序（语义不变） | 绿 | rc=0 | rc=0 | ✅ 正确放行 |
| ⑮ | `meta.pairCount` / `$schema` / `algorithm` / `regressionAnchor` / `invariants` / `mansions` 声明性字段 | 绿（已知缺口） | rc=0 | rc=0 | ⚠ 见 §3.7 |

**结论**：G2 门禁**是活的**，覆盖矩阵全部 9 个语义字段 × 756 组 + 版本 + 覆盖度。
注入后 `--self-check` 同步红，证明门禁确已并入自检、不需要「记得单独跑一道」。

> **一处自我纠错**：首轮我注入的 `fourSymbols` 恰好与原值相同（角×亢 本就是
> 青龙×青龙/同象），判定为「门禁失效」是我的注入无效，不是门禁失效。已重做并改为
> 注入真差异值，⑥ 通过。这一条写在这里留痕，避免误信我第一次的错误读数。

### 2.2 pack.py YAML 门禁 —— 0/3 有效 ❌（新缺陷）

方法：复制 `skills/fortune-daily` 到临时目录 → 注入坏 frontmatter → 用 PyYAML 确认
**确实解析失败** → 跑 `tools/pack.py --check-only` 看是否拦截。

| # | 注入方式 | PyYAML 判定 | pack.py rc | pack.py 是否拦截 |
| --- | --- | --- | --- | --- |
| A | 复现 B1 原始根因：`tags:` 缩进到 `version:` 之下 | `ScannerError: mapping values are not allowed here` | **0** | ❌ 放行（输出 `ok: true`） |
| C | `description:` 引号未闭合 | `ParserError: while parsing a block mapping` | **0** | ❌ 放行 |
| D | 注入 TAB 缩进 | `ScannerError: while scanning for the next token` | **0** | ❌ 放行 |
| B | `author`/`version` 缩进到 `metadata:` 下 | YAML 合法 | 1 | ✅ 拦截（但这是**误打误撞**：逐行解析器读不到顶层 `version`，触发 `VERSION_MISSING`，与 YAML 校验无关） |

**结论**：**B1 只修了数据，没有修门禁**。`read_frontmatter()` 是逐行解析器，
遇到 ` ` / `\t` / `-` 开头的行直接 `continue`，因此所有「YAML 语法损坏」类问题
它一律看不见。已把该测试固化进基准脚本（`check_pack_yaml_gate`），永久可复跑。

### 2.3 leapGrid 门禁 —— 1/1 有效 ✅

注入 `birthday-mapping.json` 的 `leapGrid[0][5]`（闰六月初一「鬼」→「角」），
`--verify-mapping` 返回 rc=1 `BIRTHDAY_MAPPING_MISMATCH`。恢复后 rc=0。
即：**`--verify-mapping` 确实校验了 leapGrid，不是只校验平月 `grid`**。

---

## 3. 新角度挖掘结果（7 个角度，全部实测）

### 3.1 闰月引入的回归风险 —— 三者口径一致 ✅（附 1 项严重缺陷）

| 核对项 | 实测 | 结论 |
| --- | --- | --- |
| 闰月手算 vs 引擎（2166 天） | 失配 0 | ✅ |
| `leapGrid` vs 引擎实时模型（360 格） | 失配 0 | ✅ |
| `leapGrid` vs 平月 `grid` | 360/360 完全相同 | ✅ 同递推规则 |
| 落盘矩阵 vs `classify()`（9 字段 × 756） | 漂移 0 / 缺失 0 | ✅ |
| 闰月参与枚举后 `max_candidates` 截断 | 取 1/2/3/5/29/30/60/100 八档，`len(candidates)==min(mc, total)`、`truncated`、`needNarrowDown` 三项**全部符合预期** | ✅ 截断逻辑正确 |

**但发现 1 项严重缺陷（闰月回归引入）**：

`mansion_from_solar()` 的 `basis` 在闰月占位格上**标注误导**。

```
2023-04-19  闰二月廿九   mansion = None
                          basis  = 「闰月沿用本月初一星宿顺推」   ← 声称已推导，实则无果
2023-03-21  二月三十     mansion = None
                          basis  = 「农历月日占位格（源表「—」，无对应星宿）」   ← 正确
```

成因：`if is_leap:` 分支在 `elif name is None:` 之前，闰月 + 占位格会走进前者。
受影响 8 天（1909/1917/1928/1947/2004/2023/2042/2099 的闰二月廿九）。
后果：**调用方无法区分「闰月算出结果」与「闰月占位格无果」**，而 `basis` 的设计
目的恰恰是「供调用方与审计识别来源」。

### 3.2 数据一致性：`leapGrid` 与 `grid` 是否同一递推规则 ✅

* `grid` 30×12 = 360 格，有效 358；`leapGrid` 30×12 = 360 格，有效 358。
* `meta.leapValidCells=358 / leapPlaceholderCells=2`，与实际统计一致。
* 360/360 格 `leapGrid == grid`（闰 m 月 d 日 == 平 m 月 d 日），符合「沿用本月初一顺推」。
* `--verify-mapping` 真的校验 leapGrid（§2.3 反向注入证明），`leapGridCheck.matched=360/360`。

**零问题。**

### 3.3 跨模块契约：闰月标志传递 ✅（命名一致，无漏传）

* `mansion_compat.mansion_from_lunar_month_day(m, d, is_leap_month=False)`
* `mansion_compat.mansion_from_lunar(m, d, is_leap_month=False)`
* `mansion_compat.mansion_from_solar()` 读 `lunar.gregorian_to_lunar()["is_leap_month"]`
* `lunar.fuzzy_mansion()` 读 `info["is_leap_month"]`，候选键 `(月, 日, 是否闰月)`

**两侧公开 API 统一用 `is_leap_month`**，内部私有类 `_LunarMonthInfo.is_leap` 不外泄，
不存在「一个用 `is_leap`、一个用 `is_leap_month` 导致漏传」的问题。
2166 个闰日实测标志无丢失：与第三方 `lunar-python` 的农历口径仅 29 天不一致
（2033 年 10 天 + 2034 年 19 天，即 2033 闰十一月那一段），
**全部落在对拍报告已记录的 238 天差异集合内**（阈值 <1%，verdict=PASS），
属已知且已披露的第三方口径分歧，不是本次闰月改动引入的。

### 3.4 确定性 ✅

新增闰月逻辑后，8 类命令各跑 10 次，取 stdout 的 SHA-256：

| 命令 | 唯一输出数 | 判定 |
| --- | --- | --- |
| `mansion_compat --self-check` | 1 | ✅ |
| `mansion_compat --verify-consistency` | 1 | ✅ |
| `mansion_compat --verify-mapping` | 1 | ✅ |
| `lunar --self-check` | 1 | ✅ |
| `lunar --date 2023-04-19`（闰月日） | 1 | ✅ |
| `mansion_compat --from-lunar … --with …` | 1 | ✅ |
| `fuzzy_mansion(闰六月整月)`（进程内 10 次） | 1 | ✅ |
| `aistro random-score --seed 42` | 1 | ✅ |

**全部字节级一致，闰月未引入任何非确定性。**

### 3.5 性能 —— 无显著劣化 ✅

| 指标 | 基线 | 本轮实测 | 变化 |
| --- | --- | --- | --- |
| `lunar.py --scan 1900-01-01 2100-12-31` | 5.6s | **6.38s** | +0.78s（+14%） |
| `lunar.py --scan 2024 全年` | — | 1.37s | — |
| `mansion_from_solar()` 全区间 73,414 天（闰月热路径） | — | 6.7s | 330 天返 None（0.450%） |
| `crosscheck.py` 全区间对拍 | — | 39.9s | 第三方库耗时，非引擎回归 |

判定：+14% 属**可接受**，不构成显著劣化（`--scan` 非在线路径）。

### 3.6 Node 侧 —— 迁移零改动成立，但 shell 层有 1 项沿用问题

| 脚本 | rc | 输出 | 判定 |
| --- | --- | --- | --- |
| `engine/astro/horoscope.mjs --birthDate 1990-06-15 …` | 0 | 2399 字节 JSON | ✅ |
| `engine/astro/moon-phase.mjs` | 0 | 62 字节 JSON | ✅ |
| `skills/aistro/scripts/random-score.mjs --seed 42` | 0 | 18 字节 JSON | ✅ |
| `skills/aistro/scripts/random-score.mjs`（无参） | 0 | JSON | ✅ |
| `skills/aistro/scripts/horoscope.mjs` | **1** | `ERR_MODULE_NOT_FOUND: circular-natal-horoscope-js` | ❌ |
| `skills/aistro/scripts/moon-phase.mjs` | **1** | 同上 | ❌ |
| BC-19 字节一致 `horoscope.mjs` / `moon-phase.mjs` | — | `True` / `True` | ✅ 迁移零改动 |

**判定**：
* **迁入的 `engine/astro/*.mjs` 全部跑通，与原 aistro 版逐字节一致** —— BC-19 成立。
* `skills/aistro/scripts/` 缺 `node_modules`，两个脚本开箱即崩。
  但对照 v1 备份 `aistro.zip`，**v1 同样不含 `node_modules`**，属**沿用自 v1，非本次引入**。
  补充问题：`skills/aistro/SKILL.md` 全文**没有任何** `npm install` / 依赖安装说明
  （grep `npm|node_modules|install|依赖` 零命中），用户装完只会看到一个 Node 报错。
  → 定为**一般**，进 P1（补一段安装说明即可，不阻断 P0）。

### 3.7 向后兼容 ✅（附 2 项声明性字段缺口）

| 核对项 | 实测 |
| --- | --- |
| 6 个 slug | `aistro / daily-astro / fortune-daily / horoscope-daily / star-mansion-master / western-sun-signs` 未变 |
| `manifest.skillSlugs` vs `skills/` 目录 | 一致 ✅ |
| `manifest.skillVersions` vs frontmatter | 6 个均 2.0.0，零偏差 ✅ |
| 每个 skills 项含 `namespace` | ✅ |
| 公开 API 签名 | `compat/classify/build_matrix/load_matrix/mansion_from_lunar*/mansion_from_solar/verify_matrix_consistency/self_check`、`fuzzy_mansion/gregorian_to_lunar/lunar_to_gregorian` 签名未变，闰月以**可选参数**追加，向后兼容 ✅ |
| `dist/*.zip` 与当前源码 | 6 个包逐文件比对：**零缺失、零多余、零内容差异**（不是陈旧产物）✅ |
| 全包品牌词/绝对路径/用户名扫描 | 84 个文件，**命中 0** ✅ |
| 对外输出格式 | `--host/--guest`、`--date`、`--fuzzy` 顶层键与 v1 契约一致 ✅ |

**2 项声明性字段无对拍（一般，进 P1）**：`verify_matrix_consistency()` 只校验
语义字段与 `engineVersion`，`meta.pairCount`（声明 784 但实际 756）与
`mansions` 数组（截断到 1 个宿）被篡改时**门禁仍绿**。产物自述失真无门禁。

### 3.8 附加发现（本轮新挖，不在原 7 个角度清单内）

**（严重）CLI 边界把 Python 的 `None` 泄漏进用户文案**

```
$ python3 engine/scripts/mansion_compat.py --host 2023-03-21 --guest 亢
$ python3 engine/scripts/mansion_compat.py --from-lunar 2023-04-19 --with 2025-08-01
→ {"code":"INVALID_MANSION","message":"「None」不是合法的二十八宿名",
   "hint":"合法宿名为：角、亢、氐、…"}
```

* 根因：`main()` 里 `compat(str(a["mansion"]), …)`，占位格 `mansion=None` 被
  `str()` 成字符串 `"None"`，再当非法宿名报错。
* 三重错误：**错误码错**（不是宿名非法，是映射缺失）、**文案泄漏内部 None**、
  **hint 对生日查询毫无意义**。
* 影响面：73,414 天中 **330 天（0.450%）** 的生日走 CLI 必踩。
* 这条同时也是对「剩余项①豁免是否成立」的重要证据 —— 见 §4.1。

**（严重）`install.py` 默认 `--scripts-dir` 路径错误**

```
DEFAULT_SCRIPTS = PKG_ROOT / "engine" / "astro"     # PKG_ROOT = <pkg>/engine
→ 解析为 <pkg>/engine/engine/astro                   # 多了一级 engine
```

`--verify` / `--audit` / `--offline` / `--install` 用默认参数**全部直接失败**
（`SCRIPTS_DIR_MISSING`）。传入正确目录 `--scripts-dir engine/astro` 则
`ok: true`、`versionConsistent: true`、依赖版本全对 —— 证明逻辑本身没问题，
只是默认路径常量错了一级。

**（严重）`install.py` 运行时输出泄漏绝对路径 + 用户名**

错误信息 `message` 直接把绝对磁盘路径（含用户名）写进 JSON。
源码级扫描查不出来（因为是运行时拼出来的），但违反「全包禁止主机名/用户名/绝对路径」约束，
且这条错误是**默认参数的必现路径**，等于一跑就漏。

**（一般）占位格错误提示与客观事实冲突**

`mansion_from_lunar(2,29)` 的 hint 是「农历二月只有 28 或 29 天，请确认生日是否记错」。
实测 1900-2100：**201/201 年二月有廿九，121/201 年有三十**。提示会让用户误以为
自己生日记错了，实际是引擎算不出来。

**（一般）`fuzzy_mansion` 平月/闰月同宿重复计数**

闰月与平月同一 `(月,日)` 得到同一星宿，却被算作两个候选：

| 区间 | candidateCount | 去重后星宿数 |
| --- | --- | --- |
| 2020 平四月 + 闰四月 | 59 | **28**（28 个宿各出现 2 次） |
| 2025 闰六月整月（29 天） | 29 | **28** |

后果：`candidateCount` / `truncated` / `needNarrowDown` 被放大近一倍，
用户被要求「缩小范围」的次数多于实际需要。`max_candidates` 截断逻辑本身仍正确（§3.1）。

**（一般·沿用）`gregorian_to_lunar()["boundary"]` 泄漏内部字段 `_nextAnimal`** ——
上一轮已记录为一般项，本轮仍在，未恶化。

---

## 4. 剩余 2 项裁定

### 4.1 剩余项①：`fuzzy_mansion(2023-03-21, 2023-03-21)` 返回零候选

#### 裁定：**有条件接受豁免** —— 接受「不静默补算」这个原则，但**不接受「客观无法映射」这个理由**

**接受的部分（成立）**

1. **BC-12 成立**：源表 `birthday-mapping.md` 二月行的廿九、三十两格确实就是「—」，
   源表 360 格有效 358。把这两格静默写进 `birthday-mapping.json` 的 `grid`
   才是真正改数据。这一点我同意，豁免成立。
2. **返回契约完整**（我实测）：`noCandidate=True`、`noCandidateReason='placeholder_cell_only'`、
   `confirmPrompt` 非空且给出可执行引导、`diagnostics.placeholderDays == daysInRange == 1`。
   不是「什么都不说」，是「诚实返空 + 引导」。

**不接受的部分（理由不成立，必须留痕）**

1. **这不是「客观无法映射」，是源表自身的内部缺陷。**
   我独立从源表「初一」行抽出种子循环，反推每个月隐含天数：

   ```
   二月初一 奎(14) → 三月初一 胃(16)，差 +2  ⟹ 二月隐含 30 天
   ```
   可源表把二月的廿九、三十标成「—」。**源表自己的递推规则与自己的占位符互相矛盾**。
   引擎的 `MONTH_SEED` 模型已被验证 358/358 全对，按它外推，二月廿九=奎、二月三十=娄，
   且 娄+1=胃 恰好接上三月初一 —— **递推是自洽的、唯一的**。
   所以这两格是「可算而不算」，不是「算不出」。

2. **真实农历里这两天大量存在。** 实测 1900-2100：**201/201 年有二月廿九，121/201 年有二月三十**。
   源表注释「二月只有 29 天（闰年）或 28 天」与事实不符。全区间 **330 天**（0.450%）
   的公历生日撞上这个洞。

3. **「不得补算」的标准在引擎内部不一致。** 源表**根本没有闰月列**，
   但引擎按同一套递推规则外推了 **360 格 `leapGrid`**，并在 `meta.leapNote` 里
   标明「非源表原样数据」。同一套规则，闰月方向外推、二月廿九/三十方向拒绝 ——
   `BC-12` 只在一个方向被援引。

4. **PRD 要求的处置口径没有被实现。** PRD §3.4「不确定即停」原文：

   > 农历日期超出映射表范围（如二月三十）时，按 fortune-daily 已有做法
   > **标注「以农历推算，可能有 1-2 天误差」并显式请用户确认**，不静默推算。

   当前实现是「什么都不给 + 让用户放宽范围」，**漏掉了 PRD 明确要求的那条路径**
   （给结果 + 标误差 + 请确认）。

5. **该设计在 CLI 边界已经产生实害**（§3.8）：`--host <占位格生日>` 输出
   「「None」不是合法的二十八宿名」。一个「诚实返空」的设计不该在下游变成
   泄漏 Python `None` 的垃圾报错。

**结论**：**P0 放行，此条不阻断**；但降级为「有条件接受」，且把下列两项挂 **P1 必办**：

* **P1-①**：`--host` / `--from-lunar` 占位格生日必须返回业务错误
  （如 `LUNAR_DAY_NO_MAPPING`），**不得**出现 `INVALID_MANSION` 或「None」字样。
* **P1-②**：按 PRD §3.4 补「以农历推算，可能有 1-2 天误差 + 显式确认」路径
  （可以只给推荐宿 + 显式标注外推来源，不写进 `grid`，不违反 BC-12）。

#### 断言如何区分「应豁免」与「真缺陷」

**不写死日期，全部由数据反推**（已实现在 `classify_zero_candidate()`）：

```python
对区间内每一天：
    (m, d, leap) = 农历月日
    name = mansion_from_lunar_month_day(m, d, leap)
    if name is None and (m, d) 在源表「—」占位格集合里:  placeholder += 1
    elif name is not None:                              mappable  += 1

if mappable > 0:                 → "must_have"   必须 candidateCount ≥ 1，返 0 即【阻断·真缺陷】
elif placeholder == 天数总数:     → "exempt"      豁免，但必须满足返回契约，否则【严重】
else:                            → "defect"      【阻断·真缺陷】（没有任何可映射日，却也不是源表占位）
```

豁免成立时再断言完整契约（否则报严重，避免「豁免」变成「什么都不给」的挡箭牌）：

```python
noCandidate is True
and noCandidateReason in ("placeholder_cell_only", "leap_placeholder_only")
and confirmPrompt 非空
and diagnostics["placeholderDays"] == diagnostics["daysInRange"]
```

关键设计：占位格集合是**从源表 Markdown 现场解析**出来的
（`_source_placeholder_cells()`）。**一旦源表被补全，豁免自动失效、断言自动转红**，
不存在「白名单写死后永远绿」的风险。该分类逻辑已对 5 个区间实测：
闰二月初一→`must_have`、闰六月整月→`must_have`、普通区间→`must_have`、
二月三十→`exempt`、闰二月廿九→`exempt`，判定全部正确。

### 4.2 剩余项②：`load_matrix()` 断言加固

#### 裁定：**同意换新断言。新断言严格强于旧断言，已由我改完。**

**为什么新断言更强**

| | 旧断言 | 新断言 |
| --- | --- | --- |
| 形式 | `"load_matrix" in inspect.getsource(mc.compat)` | 直接调用 `mc.verify_matrix_consistency()` 并断言 `passed and driftCount==0 and missingPairs==0` |
| 衡量什么 | 源码文本里**有没有这个标识符** | 落盘产物与实时算法**是不是真的逐字段一致** |
| 能否被绕过 | **能**：注释里提一句 `load_matrix` 就通过（你也指出了这点） | 不能：必须 9 字段 × 756 组全对 + 覆盖度 + 版本 |
| 失效时能否定位 | 不能 | 能：返回 `driftDetail` / `missingDetail` |

实测：旧断言当前值是 `True` —— 说明它连现状都描述不准（`compat` 源码里根本没
`load_matrix`，只是 docstring 提了一句）。**新断言当前通过**（`driftCount=0 /
missingPairs=0 / passed=True`），且已被 §2.1 的 15 组反向注入证明「坏了会红」。

**我对基准脚本的改动**（`tools/qa_independent_check.py`，仅此文件）

1. **替换旧断言**：`compatUsesLoadedTable` 降级为纯信息字段（保留可观测性），
   不再产生问题条目；新增 `consistencyGate` 字段记录门禁实跑结果，
   未通过即报**阻断**（比原来的「一般」更严）。
2. **顺带补了 2 个我在 §3.7 挖到的门禁盲区**：`meta.pairCount` 与实际长度不符 → 一般；
   `mansions` 环序与 `mc.MANSIONS` 不符 → 严重（都是「声明性字段无对拍」）。
3. **新增 3 个常驻模块**（把本轮新角度固化，防止下一轮再靠人肉记）：
   * `check_leap_regression()` —— leapGrid 同源、`basis` 闰月占位格契约、
     二月真实天数与 hint 冲突、闰月标志参数命名一致性；
   * `check_cli_boundary()` —— CLI 占位格生日不得泄漏 `None`、
     `install.py` 默认路径存在性、运行时不得泄漏绝对路径；
   * `check_pack_yaml_gate()` —— 3 种坏 frontmatter 反向注入测 pack.py（§2.2 的固化版）。
4. **新增 3 个用例**：`fuzzy_mansion` 平月/闰月同宿重复计数检测（§3.8 一般项）。
5. 严重级计数加入「建议」档，便于区分「真缺陷」与「已接受但需跟踪」。

> 注：改动**只降不升**的只有一处 —— 把原本误报为「严重」的二月廿九/三十零候选
> 按 §4.1 重分类为「建议」（有条件豁免），其余新增判定都更严。

---

## 5. 基准脚本复跑结果

```
$ python3 tools/qa_independent_check.py
==============================================================================
共 13 项：阻断 0 / 严重 8 / 一般 3 / 建议 2
==============================================================================
```

去重后 **7 个独立问题**（严重 5 / 一般 2）：

| # | 级别 | 问题 | 证据条目数 |
| --- | --- | --- | --- |
| 1 | 严重 | `mansion_from_solar` 闰月占位格 `basis` 标注误导 | 1 |
| 2 | 严重 | 占位格生日在 CLI 边界泄漏 Python `None` | 2（`--host` / `--from-lunar`） |
| 3 | 严重 | `install.py` 默认 `--scripts-dir` 路径错误（`engine/engine/astro`） | 1 |
| 4 | 严重 | `install.py` 运行时输出泄漏绝对路径/用户名 | 1 |
| 5 | 严重 | `pack.py` 缺 YAML 校验，B1 无回归门禁 | 3（3 种注入各 1 条） |
| 6 | 一般 | `fuzzy_mansion` 平月/闰月同宿重复计数 | 2 |
| 7 | 一般 | 占位格错误提示与客观事实冲突（二月真实天数） | 1 |
| — | 建议 | 二月/闰二月廿九、三十零候选 —— 有条件接受豁免（P1 补能力） | 2 |

**与上一轮对比**：阻断 0 → **阻断 0**；严重 1 → 严重 8（新增 5 个独立严重，
原「fuzzy 零候选」降级为建议）；一般 1 → 一般 3（新增 2 个；原「load_matrix
文档不符」被更强的门禁断言取代后**关闭**）。

**零回归确认**：矩阵 756 组不变量、生日映射 358 格、农历全区间 73,414 天
干支生肖自洽、27 个农历锚点、24 个星座交界日、硬不变量分布
（荣亲168/友衰168/安坏168/危成196/业胎56、近252/中224/远224/无56）
**全部与上一轮一致，无一项恶化**。

**数据完整性确认**：所有反向注入已恢复，`mansion-matrix.json` 与
`birthday-mapping.json` 的 SHA-256 与注入前备份逐字节一致；
`--self-check` / `--verify-consistency` / `--verify-mapping` / `lunar --self-check`
四条自检全部 PASS。

---

## 6. P1 必办清单（按优先级）

| 序 | 级别 | 事项 | 位置 | 建议做法 |
| --- | --- | --- | --- | --- |
| P1-1 | 严重 | CLI 占位格生日返回 `INVALID_MANSION`「None」 | `mansion_compat.main()` | 在 `mansion_from_solar` 后判 `None`，直接抛 `MansionError(LUNAR_DAY_NO_MAPPING)` 并带上农历月日 |
| P1-2 | 严重 | `mansion_from_solar` 闰月占位格 `basis` 误导 | `mansion_compat.mansion_from_solar()` | 把「占位格」判定提到「闰月」之前，或 basis 改为「闰二月廿九/三十，源表占位格」 |
| P1-3 | 严重 | `install.py DEFAULT_SCRIPTS` 多一级 `engine` | `install.py:37` | 改为 `_HERE.parent.parent / "engine" / "astro"` 或 `_HERE.parent / "astro"` |
| P1-4 | 严重 | 运行时错误泄漏绝对路径/用户名 | `install.py` 报错分支 | `message` 只输出相对路径（`relative_to(PKG_ROOT)`） |
| P1-5 | 严重 | `pack.py` 无 YAML 校验，B1 可复发 | `tools/pack.py` | `read_frontmatter()` 增加 `yaml.safe_load` 并 `except yaml.YAMLError → PackError(FRONTMATTER_INVALID)` |
| P1-6 | 一般 | `fuzzy_mansion` 平月/闰月同宿重复计数 | `lunar.fuzzy_mansion()` | 候选按星宿去重后再计数，或新增 `distinctMansionCount` 字段，`truncated` 按去重数判定 |
| P1-7 | 一般 | 占位格 hint 与事实冲突 | `mansion_from_lunar()` | 改为「生日映射表该格为占位格（源表未收录），请改查公历生日或放宽范围」 |
| P1-8 | 一般 | 声明性字段无对拍 | `verify_matrix_consistency()` | 增加 `meta.pairCount == len(matrix)` 与 `mansions == MANSIONS` 两条 |
| P1-9 | 一般 | aistro 脚本缺依赖安装说明（沿用自 v1） | `skills/aistro/SKILL.md` | 补一段 `cd scripts && npm install`（`circular-natal-horoscope-js@1.1.0` / `dayjs`） |
| P1-10 | 建议 | 二月/闰二月廿九、三十能力缺口 | 引擎 + 编排层 | 按 PRD §3.4 补「以农历推算，可能有 1-2 天误差 + 显式确认」，结果标 `basis=外推`，**不写进 `grid`** |

---

## 7. 放行结论

**P0 放行，进 P1。**

依据：

1. **P0 的核心能力全部成立且可独立复现** —— 756 组合盘矩阵零不变量破坏、
   358 格生日映射与源表零差异、闰月 2166 天手算零失配、农历 73,414 天干支生肖
   自洽、合规 133 hard 词全可拦截。这五条我用独立实现/第三方参考各验了一遍，
   **没有一条是靠被测方自检得出的**。
2. **上一轮 12 项里 11 项真修好了** —— 特别是 S1 闰月（我按源表规则手算 2166 天
   零失配，不是只看 `candidateCount>0`）和 G2 门禁（我反向注入 15 组，8 组语义
   漂移全部必红，门禁是活的）。
3. **剩余 2 项已裁定并落地到基准脚本** —— ① 有条件接受豁免，断言改为数据驱动分类，
   源表一旦补全自动转红；② 换新断言，且新断言更强。
4. **本轮新挖的 7 项全部落在边界与交付外壳，不否定引擎正确性**，且都已有明确的
   修复位置，不需要重新设计。

唯一需要 team-lead 决策的是 **P1-10**：是否要在 P1 实现一个「标注误差 + 显式确认」
的外推路径，把 0.450% 生日的能力缺口补上。我的建议是**要**——这不是放开 BC-12
（不写进 `grid`），只是把 PRD 已经写好的那条路径补上，成本主要在编排层话术，
不在算法层。

*报告版本 v1.0 · 小浣熊肖恩 · MIT-0*
