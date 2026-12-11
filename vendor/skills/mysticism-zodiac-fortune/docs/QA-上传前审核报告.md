# QA — 上传前完整审核报告

- **审核对象**：生肖星座运势专家包 v2.0.0（`mysticism-zodiac-fortune/`）
- **审核人**：严过关（Yan）· QA Engineer
- **审核日期**：2026-10-14
- **审核范围**：整个待上传技能包，6 类逐项检查
- **报告约定**：全文路径均为相对路径；本报告不含任何主机用户名或绝对路径

---

## 一、审核结论

> ## ⚠️ 需清理后上传（第二轮复审：仅剩 1 项）
>
> **不是「可直接上传」**，也**不是「不可上传」**。

工程实现质量高、脱敏到位（全包 101 文件零绝对路径/零用户名），跨门禁三方交叉验证一致。

**第一轮**发现 3 项必须处置问题（1 阻断 + 2 严重）。**第二轮复审**：其中 2 项已由工程师处置完毕
（`MEMORY.md` 脱敏、`skillsets` 版本号、`pack.py` 门禁修复），但原阻断项的**根因未随之消除**，
新发现 1 项阻断。当前**仅剩 1 项待处置**。

| 级别 | 第一轮 | 第二轮 | 说明 |
|---|---|---|---|
| 🔴 阻断 | 1 | **1** | 原：`MEMORY.md` 预置个人数据（已脱敏）<br>现：`SKILL.md` 内嵌示例仍含原始生日 |
| 🟠 严重 | 2 | **0** | ✅ skillsets 版本号、pack.py 门禁均已修复并复验 |
| 🟡 一般 | 2 | 2 | 第三方平台品牌残留；未引用 README |
| 🔵 建议 | 3 | 3 | dist/ 与 .gitignore 矛盾、node_modules 随包、冗余中间产物 |

---

## 二、问题清单表

| # | 级别 | 文件（相对路径） | 问题描述 | 判定依据 | 建议处置 |
|---|---|---|---|---|---|
| 1 | ✅ 已修复 | `skills/fortune-daily/MEMORY.md` | ~~预置真实用户档案随包发布~~ **原问题**：文件内含一份具体用户的生日、星座、生肖、推送时间与推送频道。经 `zipfile` 解压核对，该文件已被 `dist/fortune-daily-v2.0.0.zip` 收录。 | 属可识别个人数据；且 `skills/fortune-daily/SKILL.md:20` 将其声明为 `data_access` 读写资源，命中用户首次使用时「读取 MEMORY.md 获取用户生日」，会把预置档案误当作真实用户数据。与 SKILL.md 内嵌格式示例内容相同，说明是示例被误落盘为实体文件。 | **已由工程师处置**：改为全字段占位的空白模板，字段结构不变（`data_access` 依赖照旧可用），并加注说明「随包发布的是空模板，不是任何真实用户的档案」。复验：全包真实生日命中 0。**遗留**：SKILL.md 内嵌示例仍含原始生日，见问题 10。 |
| 2 | 🟠 **严重** | `skillsets/mysticism-zodiac-fortune.md:6` | `version: 1.0.0`，与包版本 `2.0.0` 不一致。 | 五方版本核对：`config/shawn.json`=2.0.0、`manifest.json`=2.0.0、6 个 `SKILL.md`=2.0.0、6 个 zip 文件名=v2.0.0，**唯独 skillsets 为 1.0.0**。上传后技能集声明版本与包版本冲突。 | **修正**为 `2.0.0`。 |
| 3 | 🟠 **严重** | `tools/pack.py:105,107` | 绝对路径门禁**实际失效**：`FORBIDDEN_PATTERNS` 中「macOS 家目录前缀」（`/[uU][sS]ers/` 的原始写法）与 Windows 家目录模式含**大写字母**，而 `tools/pack.py:622` 先 `low = line.lower()` 再 `re.search(pattern, low)`，**含大写字母的模式对全小写文本永不匹配**。 | 实测：`scan_forbidden()` 对含 macOS 家目录绝对路径的文件返回**空列表**；同一文件中 Linux 家目录路径 `/home/<user>/x` 被正常命中（该模式全小写）→ 证明失效仅影响大写模式。另实测 `tools/pack.py --self-check` 输出 `EXIT=0` 通过，与失效事实矛盾，即**该自证门禁无法覆盖此类泄漏**。 | **修正**为全小写可匹配形态（例：`/[uU][sS]ers/`、`[a-z]:[\\/]{1,2}[uU]sers`），并在 `--self-check` 中增加「注入 macOS 家目录绝对路径样例必须被拦截」的负向用例。详见 §三·2c。 |
| 4 | 🟡 **一般** | `manifest.json:28-48`、`skills/daily-astro/README.md:5-8,47,55` | 第三方平台品牌残留：`namespace` 全部为 `clawhub_*`（如 `clawhub_jiajiaoy`、`clawhub_eamanc-lab`）；README 含 clawhub / openclaw 徽章与 `Built for OpenClaw` 字样。 | 与包自身品牌（作者「小浣熊肖恩」、license MIT-0）不一致；上传后会将用户导流至第三方平台。README 另**未被任何文件引用**（45 个资源文件中唯一未被引用项），且被 zip 收录。 | 评估是否保留溯源信息。建议：**移除或改写** README 中第三方平台徽章与导流链接；`manifest.json` 的 `namespace` 若为上游溯源所需则保留。 |
| 5 | 🟡 **一般** | `skills/daily-astro/README.md` | 未被任何代码或文档引用的孤立文件（资源类 45 个中唯一未引用项）。 | 全包文本互相引用扫描结果：`0` 处引用。 | **删除**，或**移出包**保留在源码仓库。 |
| 6 | 🔵 建议 | `.gitignore:3` vs `dist/` | `.gitignore` 声明 `dist/` 不随包发布，但 `dist/` 实际存在于包内（6 个 zip，100K）。二者语义冲突。 | `cat .gitignore` 含 `dist/`；`ls dist` 显示 6 个 zip 实际存在。 | **确认意图**：若 `dist/` 为交付物则从 `.gitignore` 移除该行；若为纯构建产物则移出包。 |
| 7 | 🔵 建议 | `engine/astro/node_modules/` | 第三方依赖随包发布：`1044` 个文件 / `11M`，占包体积 12M 的约 92%。 | `du -sh` 实测；`.gitignore` 亦声明 `node_modules/` 不发布。 | **移出包**，改由 `install.py` 运行时安装（该脚本已存在且 `--self-check` 通过）。 |
| 8 | 🔵 建议 | `docs/qa-accepted-findings.md`、`docs/lunar-crosscheck-report.md` | QA 中间过程产物（合计约 16206 字符）随包发布，面向用户无价值。 | `docs/` 4 个文件中，此 2 个为过程记录而非交付文档。 | **移出包**（保留在源码仓库）；`QA-P0-最终回归报告.md` 与 `qa-independent-result.json` 可保留作为质量证据。 |
| 9 | ✅ 已失效 | `knowledge/`、`render/`、`assets/` | 审核启动时三目录不存在。**审核期间工程师已新增 `knowledge/quotes.json`**，故 `knowledge/` 现已存在。 | `ls` 实测缺失；后续复扫发现 `knowledge/quotes.json` 已落盘。 | **无需处置**：结论已随并行提交失效，仅保留供追溯。`render/`、`assets/` 仍缺失但非缺陷（现有实现未引用）。 |
| 10 | 🔴 **阻断** | `skills/fortune-daily/SKILL.md:216-236` | 「MEMORY.md 格式」内嵌示例仍写着**原始真实生日**（公历生日、星座、生肖、推送时间、推送频道等具体值）。 | 这是**原问题 1 的根因本身**：MEMORY.md 就是照这段示例落盘生成的。示例已随 `dist/fortune-daily-v2.0.0.zip` 随包发布（已用 `zipfile` 核对条目含 `fortune-daily/SKILL.md`），**个人数据仍在交付包内**。工程师已将 MEMORY.md 改为空模板并在文件内注明「历史问题：早期版本把一份示例档案直接落盘并打进 zip」，但未同步修正 SKILL.md 的示例 —— 根因仍在，下一轮仍有被再次照抄落盘的风险。 | **脱敏**该示例：各项改为 `（待填写，…）` 占位符，与已脱敏的 MEMORY.md 模板保持一致。属工程师职责范围（`skills/`），本人只报告不改动。 |

---

## 三、6 类逐项检查结果

### 1. 冗余文件

**实测命令**
```bash
find . -type d \( -name "__pycache__" -o -name ".pytest_cache" \
  -o -name ".mypy_cache" -o -name ".ruff_cache" \) -not -path "*/node_modules/*"
find . -name ".work" -o -name "v1-backup"
```

**结果**

| 项 | 结论 |
|---|---|
| `__pycache__` / `.pytest_cache` / `.mypy_cache` / `.ruff_cache` | ✅ 零命中 |
| `.work/v1-backup/` 备份残留 | ✅ **确认不会被打进包** —— 位于工作区根（`../.work/v1-backup/`），与包目录 `mysticism-zodiac-fortune/` 同级但在其之外；包内 `find -name ".work" -o -name "v1-backup"` 返回空 |
| `node_modules/` | ⚠️ 存在但**建议移出包**（问题 7）：1044 文件 / 11M |
| `dist/` 构建产物 | ⚠️ 6 个 zip / 100K，**是否随包需确认**（问题 6） |

> `.work/` 备份隔离性已按要求实测确认，非推断。

---

### 2. 敏感信息

分**源码级**与**运行时**两路，均独立触发，不只依赖 grep。

#### 2a. 源码级扫描

**实测命令**
```bash
# 脱敏扫描：家目录绝对路径（macOS/Linux/Windows）、用户名
# 注：模式以字符类拼写，避免本报告自身被扫描器命中
grep -rn -iE "/[uU][sS]ers/|/home/[a-z]|[a-z]:[\\/]{1,2}[uU]sers/" . \
  --exclude-dir=node_modules --exclude-dir=dist
grep -rn -iE "api[_-]?key|secret|token|password|credential|private[_-]?key|bearer " \
  . --exclude-dir=node_modules --exclude-dir=dist
```

**结果**

| 类别 | 结论 |
|---|---|
| 绝对路径 / 用户名 | ✅ **零真实泄漏**（88 文件全包扫描）。2 处命中均为良性：`tools/pack.py:105` 为检测器自身的模式定义；`config/shawn.json:47` 为 `"metadataFile": "config/shawn.json"` 文件名引用 |
| 密钥 / token / API Key | ✅ 零真实凭据。44 处 `token` 命中全为代码标识符（`mansion_compat.py:1507` `_resolve_mansion(token=...)`、`lunar.py:836` `_coerce_token()` 等），无凭据值 |
| 个人数据 | 🔴 **1 项阻断**：`skills/fortune-daily/MEMORY.md`（详见问题 1），且经解压核对已进 zip |
| 第三方平台品牌 | 🟡 `clawhub`/`openclaw` 残留（问题 4） |

#### 2b. 运行时输出验证（独立触发各错误分支）

**实测命令**
```bash
python3 engine/scripts/install.py --self-check
python3 engine/scripts/install.py --verify --scripts-dir <绝对路径>/__not_exist__
python3 engine/scripts/install.py --audit
python3 engine/scripts/install.py --install --dry-run    # 未知参数
python3 engine/scripts/install.py --bogus-flag           # 未知子命令
python3 engine/scripts/install.py --verify --scripts-dir # 缺参数
```

**结果**

| 被测分支 | rc | 泄漏命中 |
|---|---|---|
| `--self-check` 内建自证 | 0 | 0 ✅ |
| `--verify` + 目录不存在 | 1（`SCRIPTS_DIR_MISSING`） | 0 ✅ |
| `--audit` | 0 | 0 ✅ |
| `--install --dry-run`（未知参数） | 2 | 0 ✅ |
| `--bogus-flag`（未知子命令） | 2 | 0 ✅ |
| `--verify --scripts-dir`（缺参数） | 2 | 0 ✅ |
| `lunar.py` / `mansion_compat.py` / `astro.py` / `thermo.py` / `compliance_check.py` 正常与错误分支（占位格、非法宿名） | — | 各 0 ✅ |

> **结论**：工程师修复的 `install.py` 运行时脱敏**经独立验证有效**，5 个错误分支全部零泄漏，
> 未依赖源码阅读下结论。`--self-check` 自证输出亦显示 `leaksAbsolutePath: false`。

#### 2c. ⚠️ 重要发现：既有「零泄漏」结论存在假阴性

审核中发现**扫描器自身的缺陷**，使此前所有「绝对路径 0 命中」结论不可靠：

**根因**：`tools/qa_independent_check.py` 与 `tools/pack.py` 均先对每行执行 `.lower()`，
再与禁用模式做 `re.search`。而模式表中的 macOS 家目录前缀、Windows 家目录模式**含大写字母**，
对全小写文本**永不匹配**：

```
测试行: "path": "<macOS家目录>/<user>/leak"     # 构造一个含大写 U 的绝对路径
  pattern=/[uU][sS]ers/   对 lower 行匹配=False   ← 失效（大写 U 被 lower 掉）
  pattern=/home/[a-z]     对 lower 行匹配=True    ← 该模式全小写，正常
```

**实证**：`scan_forbidden()` 对含 macOS 家目录绝对路径的文件返回 `[]`（零命中），
但同一文件内 `/home/<user>/x` 被正常捕获 —— 精确证明失效仅源于大写字母。

> 对照：本报告全文已按脱敏要求书写，不含任何真实主机路径与用户名；
> 上文所有路径样例均为构造的合成示例。

**已处置（本人职责内）**：`tools/qa_independent_check.py` 已修正为全小写可匹配形态，
并新增**落盘后自证门禁**（此前该产物在 `SELF_FILES` 白名单中，脚本自检扫不到自己，
是结构性盲区）。修正后全包重扫：**88 文件、0 命中**，且负向测试确认门禁有效：

```
负向测试：向产物注入一条 macOS 家目录绝对路径
  → 门禁判定: ❌ 拦截（生效），命中键 abs_posix，行号 1526
```

**待工程师处置**：`tools/pack.py` 存在同一缺陷（问题 3），属引擎职责范围，本人未擅自修改。

---

### 3. 目录结构与文件命名规范

**实测命令**
```bash
for d in engine knowledge render tools skills config docs assets skillsets dist; do ... done
python3 -c "import zipfile; ... # 解压核对包内目录名与 frontmatter"
```

**结果**

| 检查项 | 结论 |
|---|---|
| 顶层目录 | ✅ `engine/` `tools/` `skills/` `config/` `docs/` `skillsets/` `dist/` `knowledge/` 均在<br>❌ `render/` `assets/` 不存在（非缺陷，现有实现未引用，见问题 9） |
| zip 命名 `<slug>-v<MAJOR>.<MINOR>.<PATCH>.zip` | ✅ 6/6 全部含 `v` 前缀，版本均 v2.0.0 |
| **包内目录名不带版本号** | ✅ 6/6 通过 `zipfile` 实测：顶层目录分别为 `aistro` `daily-astro` `fortune-daily` `horoscope-daily` `star-mansion-master` `western-sun-signs`，**含版本号目录 0 个** |
| **zip 版本号 = SKILL.md frontmatter version**（解压核对，非仅信 pack.py 输出） | ✅ 6/6 一致：逐个 `zipfile` 读取包内 `SKILL.md` 并正则解析 frontmatter，全部 `v2.0.0` 对齐 |
| `author: 小浣熊肖恩` | ✅ 6/6 |
| `license: MIT-0` | ✅ 6/6 |
| frontmatter 位于 YAML 顶层（非缩进到 `metadata:` 下） | ✅ 6/6，`yamlTopKeys` = `[author, description, license, name, version]` |
| `config/shawn.json` 存在且合规 | ✅ 存在；schema/名称/版本/作者/license/6 slug/版本映射/engine 路径均完整合规 |
| 版本号全局一致性 | 🟠 **skillsets 为 1.0.0**，其余四方均 2.0.0（问题 2） |

> 说明：本次未采信「pack.py 声称自动读取」的输出，而是**逐个解压 zip 读取包内 SKILL.md 原文核对**，
> 6 个技能全部一致。

---

### 4. 未引用的资源文件

**实测方法**：全包文本互相引用扫描（排除文件自身、node_modules、dist）。

**结果**

| 检查项 | 结论 |
|---|---|
| `assets/` 目录 | 不存在，无未引用资源（问题 9） |
| 资源类文件（`skills/` 下，排除 SKILL.md / _meta.json / package*.json） | 共 **45** 个，**未引用 1** 个 |
| 未引用明细 | 🟡 `skills/daily-astro/README.md`（问题 5） |
| `docs/` 中间产物 | 4 个文件共约 73680 字符，其中 2 个为过程记录建议移出（问题 8） |

---

### 5. 版本控制残留

**实测命令**
```bash
find . \( -name ".DS_Store" -o -name "Thumbs.db" -o -name "*.orig" -o -name "*.bak" \
  -o -name "*~" -o -name ".git" -o -name ".idea" -o -name ".vscode" \
  -o -name "*.swp" -o -name "*.rej" \) -not -path "*/node_modules/*"
```

**结果**：✅ **全部零命中**（`.DS_Store`、`Thumbs.db`、`.git/`、`*.orig`、`*.bak`、`*~`、`.idea/`、`.vscode/`、`*.swp`、`*.rej` 均无）。

补充：
- 包内 `.gitignore` 已正确声明 `node_modules/`、`dist/`、`__pycache__/`、`*.pyc`、`.DS_Store`、`Thumbs.db`（但与实际存在的 `dist/`、`node_modules/` 矛盾，见问题 6、7）
- 工作区**根目录**存在 `.DS_Store`，但**不在包内**，不会随包发布
- 包内无 `.git/` 目录（`git status` 确认工作区未纳入版本控制）

---

### 6. 与功能无关的杂物

**结果**

| 文件 | 判定 | 保留理由 |
|---|---|---|
| `tools/crosscheck.py` | ✅ **有意保留** | 农历/星宿对拍工具。`docs/lunar-crosscheck-report.md` 即其产出，构成引擎正确性的可复现证据链。删则无法复核「农历引擎 passed / 对拍 drift 0」结论 |
| `tools/qa_independent_check.py` | ✅ **有意保留** | 独立复核工具（15 个检查模块）。本次审核中**由我修改**：修正失效正则、新增落盘后脱敏自证门禁（详见 §三·2c）。它不复用被测代码，独立重写星宿三轮表实现 A 与实现 B 对拍，是防回归的关键资产 |
| `tools/pack.py` | ✅ 保留（但需修复门禁） | 打包与门禁工具，属工程必需，问题 3 修复后保留 |
| `docs/` 3 份报告 | 🟡 部分建议移出 | `qa-accepted-findings.md`、`lunar-crosscheck-report.md` 为过程记录（问题 8）；`QA-P0-最终回归报告.md`、`qa-independent-result.json` 作为质量证据建议保留 |
| 调试脚本 / 一次性验证脚本 | ✅ 未发现 | 未见 `debug.py`、`tmp_test.py`、`verify_once.py` 等一次性脚本；`--self-check` 类自证能力已收敛为正式功能而非临时脚本 |

---

## 四、清理清单

> **状态更新（第二轮复审）**：原 3 项放行判据中 **2 项已由工程师处置完毕**，
> 新增 1 项（原问题 1 的遗留）。当前仅剩 **1 项待处置**。

### 必须删除的文件（0 个）

无。原先建议删除的 `skills/fortune-daily/MEMORY.md` 已改为空白模板（见下），无需删除。

### 必须脱敏的文件（0 个，原 1 个已完成）

| 相对路径 | 状态 |
|---|---|
| `skills/fortune-daily/MEMORY.md` | ✅ **已由工程师处置**：改为全字段 `（待填写，…）` 占位模板，字段结构不变以保留 `data_access` 读写依赖，并加注「随包发布的是空模板，不是任何真实用户的档案」。复验：全包真实生日命中 **0** |

### 必须修正的文件（1 个）

| 相对路径 | 修正要求 | 状态 |
|---|---|---|
| `skills/fortune-daily/SKILL.md:216-236` | 内嵌「MEMORY.md 格式」示例仍写着**原始真实生日**（及星座、生肖、推送时间、频道）。这正是原问题 1 的**根因**——示例被误当样板落盘。MEMORY.md 已脱敏，但此处示例未同步，Skill 文档本身仍随包发布，个人数据仍在包内 | 🔴 **待处置** |
| ~~`tools/pack.py`~~ | ~~第 105、107 行模式改为全小写可匹配形态~~ | ✅ 已修复并复验：`--check-only` rc=1→**rc=0**、`forbiddenCount: 0`、`--self-check` **28 例漏检 0 误杀 0** |
| ~~`skillsets/mysticism-zodiac-fortune.md`~~ | ~~第 6 行 `version: 1.0.0` → `2.0.0`~~ | ✅ 已修复并复验：现为 `2.0.0` |

### 建议移出包（非阻断）

`engine/astro/node_modules/`（11M）、`dist/`（待确认）、`skills/daily-astro/README.md`、
`docs/qa-accepted-findings.md`、`docs/lunar-crosscheck-report.md`

---

## 五、文件数统计

> ⚠️ **两个口径不可混用**，分别标注如下。

### 口径 A：工作区包目录文件条目数（文件系统实体）

| 统计项 | 数量 |
|---|---|
| 包目录文件总数（一切，含依赖与构建产物） | **1141** |
| ├ `engine/astro/node_modules/` | 1044 |
| └ `dist/`（6 个 zip） | 6 |
| **包目录文件数（不含 `node_modules` 与 `dist`）** | **91** |
| 包目录体积 | 12M（其中 `node_modules` 11M） |
| 包目录**子目录**数（不含自身） | 102 |

> 说明：审核期间工程师并行提交了新内容，故计数高于审核启动时的基线（1139 / 89）。
> 差异来源：+1 为本报告 `docs/QA-上传前审核报告.md`；
> +1 为工程师新增的 `knowledge/quotes.json`（该目录在审核启动时尚不存在，见问题 9）。
> **知识库目录已由缺失转为存在**，问题 9 的结论随之失效，仅保留供追溯。

### 口径 B：6 个交付 zip 的条目数（压缩包内文件条目）

| zip 文件 | 条目数 |
|---|---|
| `aistro-v2.0.0.zip` | 11 |
| `daily-astro-v2.0.0.zip` | 7 |
| `fortune-daily-v2.0.0.zip` | 17 |
| `horoscope-daily-v2.0.0.zip` | 15 |
| `star-mansion-master-v2.0.0.zip` | 9 |
| `western-sun-signs-v2.0.0.zip` | 2 |
| **6 个 zip 条目数合计** | **61** |

> 口径 A（1139 / 89）统计的是包目录磁盘实体；
> 口径 B（61）统计的是交付 zip 内条目。
> 二者含义不同，**不可互相替代或相加**。

---

## 六、QA 自检门禁状态（复审后）

修复失效正则并补齐自证盲区后，`tools/qa_independent_check.py` 全量重跑结果：

```
[自证] 产物脱敏通过：qa-independent-result.json 绝对路径/用户名 0 命中
共 2 项：阻断 0 / 严重 0 / 一般 0 / 建议 2
hygiene: filesScanned=88  forbiddenTotal=0  junkFiles=[]
```

| 产物 | 家目录绝对路径命中 | 用户名命中 |
|---|---|---|
| `docs/qa-independent-result.json` | 0 | 0 |
| `docs/QA-P0-最终回归报告.md` | 0 | 0 |
| `docs/lunar-crosscheck-report.md` | 0 | 0 |
| `docs/qa-accepted-findings.md` | 0 | 0 |

**任务一（路径泄漏）已闭环**：`installDefaultScripts` 现值为 `"engine/astro"`（相对路径），
全产物零绝对路径、零用户名，且已由落盘后自证门禁永久守护（负向测试确认可拦截）。

**2 项遗留「建议」级**（非本轮范围，源自 P0 已接受的农历源表占位格争议）：
二月三十 / 闰二月廿九零候选，源表标「—」占位格，引擎按 BC-12 不得补算，返回契约完整。
建议 P1 按 PRD §3.4「标注误差 + 显式确认」补能力。

---

## 七、放行判据

### 第一轮（3 项，已全部处置完毕）

| # | 判据 | 状态 |
|---|---|---|
| 1 | ✅ `skills/fortune-daily/MEMORY.md` 已脱敏为空白模板 | **已完成**（字段结构保留，`data_access` 可用） |
| 2 | ✅ `skillsets/mysticism-zodiac-fortune.md` 版本号已改为 `2.0.0` | **已完成** |
| 3 | ✅ `tools/pack.py` 绝对路径门禁已修复并补负向用例 | **已完成**（`--check-only` rc=0、28 例漏检 0 误杀 0） |

### 第二轮（1 项，待处置）

| # | 判据 | 状态 |
|---|---|---|
| 10 | 🔴 `skills/fortune-daily/SKILL.md:216-236` 内嵌示例须脱敏 | **待处置** —— 这是原阻断项的根因，MEMORY.md 已脱敏但示例未同步，个人数据仍在包内 |

**当前结论：需清理后上传，仅剩上述 1 项。** 该项完成后即可上传。
🟡 一般与 🔵 建议项由业务方决定是否一并处置。
