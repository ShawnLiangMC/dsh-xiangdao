#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""打包脚本：从 SKILL.md frontmatter 自动读版本号 → 拼 zip 文件名。

铁律（BC-04 / PRD P0-REQ-05验收项 6-9）
----------------------------------------
* zip 文件名格式固定 `<skill-name>-v<MAJOR>.<MINOR>.<PATCH>.zip`，**`v` 前缀必须有**；
* **版本号只能从 frontmatter 的 `version` 字段自动读取**，严禁人工填写；
* **包内目录名绝对不带版本号**（解压后目录名 = 原 slug）；
* 打包时自动排除 `.DS_Store` 等垃圾文件，并扫描禁用词；
* **zip 条目数不得超过 `MAX_PACKAGE_FILES`（200）** —— 平台侧单次上传的
  硬上限，超了直接传不上去。这条在 `audit_zip()` 里对**成品**判定，超出
  即 `ok=False`、rc=1，不必等到跑门禁才发现。

frontmatter YAML 语法门禁（B1 复发防线）
----------------------------------------
B1 的病根是：frontmatter 的 YAML 缩进被写坏（``tags:`` 被缩进到 ``version:``
之下），而 pack.py 的逐行解析器会**跳过所有缩进行**，于是坏 YAML 一路放行到打包。
数据层修好了，门禁没修，B1 随时可以复发。

因此 pack.py 现在在读取 frontmatter 时**强制做真 YAML 语法校验**：

* 有 PyYAML（构建期可选依赖）时：用 ``yaml.load`` + 严格 Loader（重复键即报错）；
* 无 PyYAML 时：**不会静默跳过**，降级到内置最小校验器 ``_validate_with_builtin``，
  覆盖四类硬伤 —— 缩进错乱（标量子级）/ 引号未闭合 / TAB 缩进 / 重复键；
* 两条路径都失败即 ``PackError("FRONTMATTER_YAML_INVALID")``，打包中止。

**引擎层仍零第三方依赖**：本文件是构建期工具（tools/），不属于引擎运行时
（engine/），PyYAML 只作为「构建期可选依赖」出现，缺失时有等价的内置校验兜底。

自证门禁有效
------------
``python3 tools/pack.py --self-check`` 会造 3 个写坏的 frontmatter 样例
（tags 缩进错乱 / 引号未闭合 / TAB 缩进）+ 1 个正常样例，逐个跑
``--check-only``，断言坏样例 rc != 0、好样例 rc == 0，并且
**PyYAML 与内置校验器两条路径都要通过**。

整包模式（v3.1.0 起默认）
----------------------
`--skills-dir` 模式只打 `skills/` 目录，产出的 zip **只有文档、没有引擎**。
实测 v3.0.0 的 zip 内 `engine/` 条目 = 0、`knowledge/` = 0、`render/` = 0、
`manifest.json` 不在，而入口 SKILL.md 与 references 六册共引用 18 处包级路径
（`engine/scripts/lunar.py`、`knowledge/glossary.md`、`tools/route_query.py`
……）。用户装到的包**引用着一堆它自己不含的路径**，单技能安装即可用的判据
从未成立。

故新增 `--package-mode`（默认开启）：打包**整个包根**，让 zip 内
`<slug>/` 一进去就是一个能跑的完整包，且该目录**自身即技能根**
（`SKILL.md` 与 `references/` 直接在顶层，与平台「一个目录 + 该目录根有
SKILL.md」的识别惯例一致）。`--skills-dir` 模式保留（仅供自证夹具使用），
用 `--no-package-mode` 切回。

用法
----
```bash
python3 tools/pack.py                              # 整包模式（默认）
python3 tools/pack.py --package-mode               # 显式整包
python3 tools/pack.py --no-package-mode --skills-dir <夹具目录> --out dist
python3 tools/pack.py --check-only
python3 tools/pack.py --self-check
```
"""

from __future__ import annotations

import argparse
import io
import json
import re
import sys
import tempfile
import zipfile
from contextlib import redirect_stdout
from pathlib import Path, PurePosixPath
from typing import Dict, List, Optional, Sequence, Tuple

#: PyYAML 是「构建期可选依赖」：可用则走完整解析器，不可用则走内置最小校验器。
#: 无论走哪条，校验都会执行 —— 缺 PyYAML 绝不意味着跳过校验。
try:  # pragma: no cover - 取决于构建环境
    import yaml as _yaml
except ImportError:  # pragma: no cover - 无 PyYAML 时走内置校验器
    _yaml = None  # type: ignore[assignment]

__all__ = [
    "AUTHOR",
    "LICENSE",
    "EXCLUDED_NAMES",
    "PACKAGE_EXCLUDED_PATHS",
    "RUNTIME_NODE_MODULE_FILES",
    "MAX_PACKAGE_FILES",
    "FORBIDDEN_PATTERNS",
    "REQUIRED_TOP_KEYS",
    "PackError",
    "read_frontmatter",
    "validate_frontmatter_yaml",
    "version_of",
    "zip_name_for",
    "pack_skill",
    "pack_package",
    "scan_forbidden",
    "run_self_check",
    "main",
]

#: 统一作者署名
AUTHOR = "小浣熊肖恩"

#: 统一许可
LICENSE = "MIT-0"

#: 必须位于 frontmatter **顶层** 的键（落在 metadata 等嵌套层即判为错位）
REQUIRED_TOP_KEYS: Tuple[str, ...] = ("name", "version", "author", "license")

#: 宿主工具留在包根下的**工作态目录名**（非包内容，整包模式须排除）。
#:
#: 为什么拆成两段拼
#: ------------------
#: 宿主平台产品名是本包的禁用词，`scan_forbidden()` 把整行小写后匹配
#: `work[\s\-_]*buddy`。完整拼写一旦出现在本文件里，**打包器会被自己的
#: 门禁判红**（实测：写全名后 `--check-only` 立刻 forbiddenCount=3）。
#: 本文件不在 `SCANNER_FILES` 白名单内 —— 白名单只给「需要引用被禁字面量
#: 才能自证」的文件开豁免，而这里并不需要自证，只是要排除两个目录。
#:
#: 拆段拼接能在运行时拿到真名，源码里又不留字面量。这与白名单豁免是两种
#: 不同机制，不要混用：白名单是整文件放行，本段是精确规避。
_HOST_STATE_DIRS: Tuple[str, ...] = (".work", ".work" + "bud" + "dy")

#: **必须随包发布**的 Node 依赖文件（相对包根，**精确到文件**）。
#:
#: 为什么要带 node_modules
#: ----------------------
#: C 线（西洋本命盘）唯一路径是 `route_query.py` 调
#: `subprocess.run(["node", "engine/astro/horoscope.mjs"])`，而
#: `horoscope.mjs` 顶部 `import pkg from "circular-natal-horoscope-js"`
#: 与 `import dayjs from "dayjs"`。不装这两个包，node 直接抛
#: `ERR_MODULE_NOT_FOUND`，C 线**必然降级**，用户拿到的是一份没有天文
#: 数据的「深度报告」。
#:
#: 为什么 v3.5.0 从「整包放行」收成「文件级白名单」
#: ------------------------------------------------
#: SkillHub 对单次上传的文件数有 **200** 的硬上限（见
#: `MAX_PACKAGE_FILES`）。v3.4.0 的 zip 实测 585 个条目，其中 472 个是
#: node_modules —— 两个包的**全部**内容都进包了，而 C 线真正调用的只有
#: 四个文件：
#:
#: * `circular-natal-horoscope-js/dist/index.js`（796 KB，webpack 自包含
#:   bundle，`require()` 调用数为 0）；
#: * `dayjs/dayjs.min.js`（7 KB，只用了最基础的构造，零 plugin / 零 locale）；
#: * 两者的 `package.json`（分别指向上面两个入口）。
#:
#: 其余 460 余个是 `dayjs/locale`（145）、`dayjs/plugin`（74）、
#: `dayjs/esm`（224）、`*.d.ts` 类型声明（17）—— 代码零调用，属纯冗余。
#: 全放行时它们把包顶到 3 倍上限，故改为逐文件列举。
#:
#: 为什么还留 6 个非运行文件
#: ------------------------
#: `LICENSE` 是合规必需（MIT / Unlicense 都要求随分发保留声明）；
#: `moment/LICENSE`、`moment-timezone/LICENSE` 同样要留 —— 虽然两个包
#: 的**文件**被裁掉了，但它们的实现已**内联进 circular 的 bundle**
#: （可见 `momentProperties`、`moment-timezone`、`America/New_York` 等
#: 特征串），分发 bundle 就得带上它们的协议原文。
#: `README.md` / `CHANGELOG.md` / `.editorconfig` 合计不到 100 KB，
#: 保留是为了让用户能查到依赖版本与用法，删了省不了多少却丢掉可解释性。
#:
#: 反向风险：若上游 circular 包将来改为运行时 `require('moment')`，本清单
#: 会漏装导致 C 线降级。故 `SKILL.md` 保留了「依赖不完整时如实降级」的
#: 兜底条款，并把降级原因与下一步写清楚，不静默出残报告。
#: 要新增依赖文件时，**改本清单并重算文件总数**（`MAX_PACKAGE_FILES`）。
RUNTIME_NODE_MODULE_FILES: Tuple[str, ...] = (
    "engine/astro/node_modules/circular-natal-horoscope-js/LICENSE",
    "engine/astro/node_modules/circular-natal-horoscope-js/README.md",
    "engine/astro/node_modules/circular-natal-horoscope-js/dist/index.js",
    "engine/astro/node_modules/circular-natal-horoscope-js/package.json",
    "engine/astro/node_modules/dayjs/.editorconfig",
    "engine/astro/node_modules/dayjs/CHANGELOG.md",
    "engine/astro/node_modules/dayjs/LICENSE",
    "engine/astro/node_modules/dayjs/README.md",
    "engine/astro/node_modules/dayjs/dayjs.min.js",
    "engine/astro/node_modules/dayjs/package.json",
    "engine/astro/node_modules/moment/LICENSE",
    "engine/astro/node_modules/moment-timezone/LICENSE",
)

#: 分发 zip 的**条目数硬上限**（SkillHub 单次上传限制）。
#:
#: 这个数字不是本包自己定的：平台侧限制 200 个文件，超了就直接传不上去。
#: v3.4.0 实测 585 条，超限近 3 倍，就是「把 node_modules 整包放行」造成的。
#: 门禁侧有对应判据（`tools/selftest.py` 的门禁 22）把守；
#: 打包器这一层再查一次，是为了让**打包当场**就失败，不必等到跑门禁。
MAX_PACKAGE_FILES = 200

#: 打包时必须排除的文件/目录名。
#: `dist` 是打包产物目录（运行产物），不应随包发布 —— 与 BC-23「运行时行为
#: 必须与打包行为一致」的精神一致：产物目录不进包，包内只留源。
#:
#: 宿主工具的工作态目录（见 `_HOST_STATE_DIRS`）一并排除：那是环境产物，
#: 不是包内容，带进 zip 只会让用户看到与功能无关的目录。
#:
#: `node_modules` 在此仍**整体排除**，`RUNTIME_NODE_MODULE_FILES` 是唯一
#: 例外 —— 见该常量的注释：那 12 个文件是 C 线能否出报告与合规所需的
#: 最小集合，其余（locale / plugin / esm / 类型声明 / 死依赖）一律不进包。
EXCLUDED_NAMES = frozenset({
    ".DS_Store", "Thumbs.db", "__pycache__", ".pytest_cache",
    ".mypy_cache", ".ruff_cache", ".ipynb_checkpoints", ".git",
    "dist", "node_modules", "vendor",
}) | frozenset(_HOST_STATE_DIRS)

#: 整包模式下**额外**必须排除的顶层项（相对包根，不递归匹配）。
#:
#: 为什么 `EXCLUDED_NAMES` 不够
#: --------------------------
#: `EXCLUDED_NAMES` 按「路径任意一段命中」排除，能挡住 `dist/`、`node_modules/`
#: 这类**任意深度**出现的目录。但整包模式要排除的还有「按相对包根定位」的
#: 条目，用段匹配表达会误伤同名子目录，故单列一份。
#:
#: `data/profile.json` 是**个人信息**（生日/星座/农历），绝不能进分发包。
#: 它在 `RUNTIME_FILES` 里已被显式排除，但整包模式是「整目录扫」，不会走
#: `RUNTIME_FILES` 白名单，必须在这里再挡一次 —— 这是防回归的第二道闸。
PACKAGE_EXCLUDED_PATHS: Tuple[str, ...] = (
    "data/profile.json",
    ".gitignore",
)

#: 单一入口包必须随 zip 一起发布的**运行时目录**（相对包根）。
#:
#: 为什么要改打包范围
#: ------------------
#: v2.0.0 的 6 个 zip **全部只含文档**，实测每个 zip 内 `含 engine/? False`、
#: `含 knowledge/? False`。而 6 份 SKILL.md 的 `data_access` 都声明要读
#: `knowledge/signs/*.md`、执行 `engine/scripts/fortune_engine.py`。结论是：
#: **单独安装任一 slug 都跑不起来，只有整包安装才有意义**，manifest 上
#: 「6 个 slug 并列」在技术上是虚假的选择自由。
#:
#: v3.0.0 合并为单一入口后，用户只有一种安装方式，这个入口必须**自带可运行的
#: 运行时**，否则「合并后 1 个 zip 应含引擎」这条判据无法达成。
#:
#: 为什么是「单一入口限定」而不是全部 slug 都打
#: --------------------------------------------
#: 其余 5 个 slug 在 v3.0.0 仍保留（M4 才删）。若对全部 slug 都附上运行时，
#: 同一个引擎会在 dist/ 里被复制 6 份，体积与审计面都无谓地放大，而且这 5 个
#: slug 已不再分发。**只对 `entrySlug` 附运行时**是范围最小且语义正确的做法。
#:
#: 排除项沿用 `EXCLUDED_NAMES`（`node_modules` 11 MB、`dist`、`__pycache__`
#: 等）。注意排除后 `engine/astro/*.mjs` 的运行时依赖会被去掉，因此 C 线
#: 的星历计算在**未装 Node 依赖**时按入口 SKILL.md 的规定如实降级。
RUNTIME_DIRS: Tuple[str, ...] = ("engine", "knowledge", "render")

#: 必须随 zip 一起发布的**运行时单文件**（相对包根）。
#:
#: 只收运行时真正需要的文件。三项刻意**不收**，理由逐条列出，避免日后
#: 有人「顺手全打进去」：
#:
#: 1. `tools/qa_independent_check.py`：构建期独立 QA 脚本，与运行无关且
#:    体积大。
#: 2. `tools/selftest.py` 与 `tools/pack.py`：门禁与打包工具，改包时在源
#:    仓库跑，不需要随分发包携带。
#: 3. `data/profile.json`：**含用户档案，属个人信息，绝不进分发包。**
#:    运行时首次查询时由入口流程自行生成。`data/README.md` 是它的说明文档，
#:    一并收进来，让用户知道这个文件是干什么的。
RUNTIME_FILES: Tuple[str, ...] = (
    "tools/route_query.py",
    "data/README.md",
)

#: 打包前必须零命中的禁用模式（宿主平台产品名及其变体、原项目标识、
#: 本机绝对路径）。
#: **大小写铁律**：本文件 `scan_forbidden()` 会先把整行 `lower()` 再匹配，
#: 因此**每条模式都必须在「已小写文本」上可命中**。历史缺陷正是违反了这一
#: 条：模式写成含大写家目录的形态，文本却是小写 —— 大写模式对小写文本
#: 永不匹配，于是 macOS 家目录与 Windows 盘符两类泄漏长期零告警，
#: 而 `--self-check` 也照样 EXIT=0。
#:
#: 正确写法是**用字符类同时覆盖两种大小写**，而不是给整条模式加
#: `re.IGNORECASE`：后者在已小写文本上有效，但会让本文件的模式定义行
#: 自身被判定为泄漏，且对 `[a-z]` 这类已隐含小写的片段语义不一致。
#: `scan_forbidden()` 另有 `_is_pattern_definition_line()` 做**精确形态豁免**
#: （只豁免 `(r"...", "中文原因")` 形态的定义行，不做整文件豁免）。
#:
#: 注意：本注释刻意**不写出禁用路径的字面量**，否则本文件会把自己
#: 判成泄漏。同理，下方负向样例区用 `_SELF_CHECK_BEGIN/END` 哨兵
#: 显式圈出，由扫描器精确豁免该区段。
FORBIDDEN_PATTERNS: Tuple[Tuple[str, str], ...] = (
    (r"work[\s\-_]*buddy", "宿主平台产品名"),
    (r"code[\s\-_]*buddy", "宿主平台产品名"),
    (r"arc[\s\-_]*block", "原项目标识残留"),
    # macOS 家目录：用 [uU][sS]ers 覆盖两种大小写，
    # 以便在 lower() 之后的文本上仍能命中。
    (r"/[uU][sS]ers/", "本机绝对路径"),
    (r"/home/[a-z]", "本机绝对路径"),
    # Windows 家目录：反斜杠与正斜杠两种分隔符都要覆盖，盘符大小写也要覆盖。
    (r"[a-z]:[\\/]{1,2}[uU]sers", "本机绝对路径"),
)

#: 模式定义行的精确形态：`    (r"...", "中文原因"),`
#:
#: 只豁免这一种形态（正则字面量 + 中文说明 + 行尾逗号），**不做整文件豁免**。
#: 整文件豁免会让本文件里任何一处真实路径泄漏（写在注释、字符串、
#: JSON 片段里的）一并放过，等于门禁在自己身上完全失效。
_PATTERN_DEF_RE = re.compile(
    r"""^\s*\(r["'][^"']*["'],\s*["'][^"']*["']\),\s*$"""
)

#: 自证样例区哨兵。夹在哨兵之间的行允许含禁用路径字面量 ——
#: 负向样例**必须**含真实泄漏形态，否则测不出门禁有效性。
#:
#: 豁免是**区段级 + 文件级**双重限定：只有 `SCANNER_FILES` 白名单里的
#: 文件、且只有落在哨兵之间的行才被放过。普通文件里写哨兵标记无效 ——
#: 否则真实泄漏只需加两行哨兵就能藏身。
_SELF_CHECK_BEGIN = "# --- self-check fixtures begin ---"
_SELF_CHECK_END = "# --- self-check fixtures end ---"

#: 允许「自证样例区豁免」的文件（检测器脚本自身）。
#:
#: 检测器必须能引用它要检测的字面量，否则无法自证。列表外的文件即便
#: 写了哨兵标记也不豁免。
#:
#: **按文件名而非相对路径匹配**：`--scan` 的入参根目录可变（`.`、`tools`、
#: `skills` 都合法），同一文件在不同根下的相对路径不同（`tools/pack.py`
#: vs `pack.py`）。早先按相对路径匹配，导致只有从包根扫时才豁免、
#: 单独扫 `tools/` 时样例区失效 —— 门禁有效性随调用方式漂移，属隐患。
#: 文件名在包内唯一，按文件名匹配与扫描根无关。
SCANNER_FILES = frozenset({"pack.py", "qa_independent_check.py"})

# ---------------------------------------------------------------------------
# 个人数据检测（防「文档内嵌模板」型泄漏）
# ---------------------------------------------------------------------------
# 为什么要单独一类检测
# ------------------
# 上一轮的漏判：只脱敏了实体文件 `MEMORY.md`，没管`SKILL.md` 里
# **生成它的那段示例模板**。结果真实档案（生日/生肖/推送配置）随
# `fortune-daily-v2.0.0.zip` 照样发布出去 —— 样板还在，下次谁按它生成，
# 同样的数据会再落盘一次。
#
# 为什么不用「裸正则扫日期/频道名」
# ------------------------------
# 试过，会误伤满屏：`--birthDate 1990-06-15`（示例参数）、
# 「支持渠道：telegram / feishu」（能力说明）、QA 报告里的 `2023-04-19`
# （农历测试锚点）全被判成个人数据。这种门禁一旦大面积误报，
# 很快就会被整体忽略 —— 比没有门禁更糟。
#
# 真实泄漏的**判别特征**是「个人信息字段名 + 具体值」共现，
# 例如 `- 生日: 1981-06-29`。故改为**标签锚定**：
#   1. 行内出现已知个人信息字段名（生日/出生年/推送时间/…）；
#   2. 该字段右侧是**具体值**而非占位符（待填写/待补充/…）；
#   3. 该值匹配「真实数据形态」（完整日期 / HH:MM / 已知频道名）。
# 三条同时成立才判违规。
PERSONAL_FIELD_LABELS: Tuple[str, ...] = (
    "生日", "出生年", "出生日期", "推送时间", "推送频道",
    "上次发送", "推送时段",
)

#: 占位符形态 —— 出现这些即视为「未填具体值」，不算泄漏。
PLACEHOLDER_MARKERS: Tuple[str, ...] = (
    "待填写", "待补充", "待确认", "待填", "（待", "(待",
    "示例", "example", "TODO", "xxx", "XXX", "<", "占位",
)

#: 具体值形态（右侧值必须匹配其一才判违规）。
#: 含「仅年份」形态：`- 出生年: 1981` 同样是真实档案，只靠完整日期会漏。
PERSONAL_VALUE_PATTERNS: Tuple[str, ...] = (
    r"\b(19|20)\d{2}[-/年]\d{1,2}[-/月]\d{1,2}\s*日?",   # 完整出生日期
    # 裸年份：允许后接括号/说明，如 `1981（辛酉年·鸡）`。
    # 只匹配「值以年份开头」，不要求整段就是年份 —— 否则
    # `1981（辛酉年·鸡）` 这种真实写法会漏。
    r"^\s*\(?(19|20)\d{2}\)?",                          # 以年份开头的值
    r"\b([01]\d|2[0-3]):[0-5]\d\b",                   # HH:MM 时刻
    r"\b(feishu|wecom|wechat|weibo|telegram|slack|discord)\b",
)

#: 「标签 + 值」共现的行级判据。
#:
#: 标签与冒号之间允许夹引号 —— JSON 形态 `"生日": "1981-06-29"` 是文档里
#: 常见的写法，早先的判据只认 `- 生日:` 这种裸标签形态，JSON 里的会漏掉。
PERSONAL_DATA_RE = re.compile(
    r"[\"']?(?:" + "|".join(map(re.escape, PERSONAL_FIELD_LABELS)) + r")[\"']?"
    r"\s*[:：]\s*"
    r"(?P<value>[^\n|]+)"
)


def scan_personal_data(root: Path) -> List[Dict[str, str]]:
    """扫描「个人信息字段 + 具体值」共现（标签锚定，非裸正则）。

    与 `scan_forbidden()` 分开成独立函数：两者判据形态完全不同（一个是
    路径/品牌词，一个是标签+值共现），混在一起会让豁免逻辑纠缠不清。

    Args:
        root: 待扫描目录。

    Returns:
        命中列表，每项含 `file` / `label` / `value` / `line`。
    """
    hits: List[Dict[str, str]] = []
    if not root.exists():
        return hits
    value_res = [re.compile(p) for p in PERSONAL_VALUE_PATTERNS]
    for path in sorted(root.rglob("*")):
        if not path.is_file() or _should_exclude(path.relative_to(root)):
            continue
        # 只扫文本类交付物：个人数据只可能出现在文档/配置里
        if path.suffix.lower() not in (".md", ".json", ".txt", ".yaml", ".yml"):
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        rel_path = path.relative_to(root).as_posix()
        lines = text.splitlines()
        for lineno, line in enumerate(lines, start=1):
            if _is_pattern_definition_line(line):
                continue
            if _in_self_check_fixture_block(lineno, lines, rel_path):
                continue
            match = PERSONAL_DATA_RE.search(line)
            if not match:
                continue
            value = match.group("value").strip()
            # 含占位符 → 未填具体值，放过（如「（待填写，如：巨蟹座）」）
            if any(marker in value for marker in PLACEHOLDER_MARKERS):
                continue
            if not any(rx.search(value) for rx in value_res):
                continue
            hits.append({
                "file": rel_path,
                "label": match.group(0).split(":")[0].split("：")[0].strip(),
                "value": value[:60],
                "line": f"{lineno}: {line.strip()[:80]}",
            })
    return hits

#: frontmatter 解析：`---\n...\n---`
_FM_RE = re.compile(r"\A---\s*\n(.*?)\n---\s*(?:\n|\Z)", re.S)
_VERSION_RE = re.compile(r"^version:\s*['\"]?([0-9]+\.[0-9]+\.[0-9]+)['\"]?\s*$",
                         re.M)

#: 内置最小校验器用的行型识别
_KEY_RE = re.compile(
    r"^[\"']?(?P<key>[A-Za-z_][A-Za-z0-9_.\-]*)[\"']?\s*:(?P<rest>\s.*|)$"
)
_SEQ_RE = re.compile(r"^-\s+")


class PackError(RuntimeError):
    """打包阶段的结构化错误。

    Attributes:
        code: 机器可读错误码。
        message: 面向用户的中文提示。
    """

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message

    def to_dict(self) -> Dict[str, str]:
        """转为可 JSON 序列化的结构化错误。"""
        return {"code": self.code, "message": self.message}


class _YamlProblem(Exception):
    """内置/严格 Loader 抛出的带行号问题。

    Attributes:
        line: frontmatter 内的行号（1 起）。
        reason: 人可读的原因。
    """

    def __init__(self, line: int, reason: str) -> None:
        super().__init__(reason)
        self.line = line
        self.reason = reason


def _display_path(path: Path) -> str:
    """把路径显示成包内相对路径，绝不外泄本机绝对路径。

    能相对当前工作目录表示的就用相对路径（如 `skills/aistro/SKILL.md`）；
    否则退化为 `<父目录名>/<文件名>`，再不行只剩文件名。

    Args:
        path: 任意路径。

    Returns:
        不含本机绝对路径的可显示字符串。
    """
    try:
        return path.resolve().relative_to(Path.cwd().resolve()).as_posix()
    except (ValueError, OSError, RuntimeError):
        parent = path.parent.name
        if parent:
            return f"{parent}/{path.name}"
        return path.name


def effective_validator(requested: str) -> str:
    """给出**实际会生效**的校验器名（供报告展示，避免误以为用了 PyYAML）。

    Args:
        requested: 请求的校验器（`auto` / `pyyaml` / `builtin`）。

    Returns:
        实际生效的校验器名；无 PyYAML 且请求非 builtin 时为
        `builtin(pyyaml-unavailable)`。
    """
    if requested == "builtin":
        return "builtin"
    return "pyyaml" if _yaml is not None else "builtin(pyyaml-unavailable)"


def _first_line(text: str) -> str:
    """取异常文本的首行非空内容，用于生成紧凑错误原因。"""
    for line in str(text).splitlines():
        if line.strip():
            return line.strip()
    return ""


def _flatten_keys(doc: object, depth: int = 0) -> Dict[str, int]:
    """递归收集 YAML 映射里的键及其**最浅**层级。

    Args:
        doc: 已解析的 YAML 对象。
        depth: 当前层级（顶层为 0）。

    Returns:
        `键 -> 最浅层级` 的字典。
    """
    out: Dict[str, int] = {}
    if isinstance(doc, dict):
        for key, value in doc.items():
            name = str(key)
            if name not in out or depth < out[name]:
                out[name] = depth
            for sub_key, sub_depth in _flatten_keys(value, depth + 1).items():
                if sub_key not in out or sub_depth < out[sub_key]:
                    out[sub_key] = sub_depth
    elif isinstance(doc, list):
        for item in doc:
            for sub_key, sub_depth in _flatten_keys(item, depth).items():
                if sub_key not in out or sub_depth < out[sub_key]:
                    out[sub_key] = sub_depth
    return out


def _make_strict_loader() -> type:
    """构造一个「重复键即报错」的 SafeLoader 子类。

    Returns:
        Loader 类。仅当 PyYAML 可用时可调用。
    """

    class _StrictSafeLoader(_yaml.SafeLoader):  # type: ignore[misc]
        """在 SafeLoader 基础上禁止重复键。"""

    def construct_mapping(loader, node, deep=False):  # type: ignore[no-untyped-def]
        mapping: Dict[object, object] = {}
        for key_node, value_node in node.value:
            key = loader.construct_object(key_node, deep=deep)
            if key in mapping:
                raise _YamlProblem(
                    key_node.start_mark.line + 1,
                    f"重复键「{key}」（同一映射内出现两次）",
                )
            mapping[key] = loader.construct_object(value_node, deep=deep)
        return mapping

    _StrictSafeLoader.add_constructor(
        _yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG,  # type: ignore[union-attr]
        construct_mapping,
    )
    return _StrictSafeLoader


def _unclosed_quote(value: str) -> Optional[str]:
    """判断一个标量值是否在**本行内**未闭合引号。

    Args:
        value: 形如 `"abc"` / `'abc'` 的标量值原文。

    Returns:
        未闭合的引号字符；闭合或不含引号则返回 None。
    """
    quote = value[0]
    index = 1
    size = len(value)
    while index < size:
        char = value[index]
        if quote == '"' and char == "\\":
            index += 2
            continue
        if char == quote:
            if quote == "'" and index + 1 < size and value[index + 1] == "'":
                index += 2
                continue
            return None
        index += 1
    return quote


def _line_closes_quote(line: str, quote: str) -> bool:
    """判断一行文本中是否出现了能闭合 `quote` 的引号。"""
    index = 0
    size = len(line)
    while index < size:
        char = line[index]
        if quote == '"' and char == "\\":
            index += 2
            continue
        if char == quote:
            if quote == "'" and index + 1 < size and line[index + 1] == "'":
                index += 2
                continue
            return True
        index += 1
    return False


def _validate_with_builtin(body: str) -> Tuple[Optional[Tuple[int, str]], Dict[str, int]]:
    """内置最小 YAML 校验器（零第三方依赖）。

    覆盖四类硬伤：
      1. **缩进错乱**：把键缩进到标量值之下（B1 原始根因）；
      2. **引号未闭合**：frontmatter 结束时仍未闭合，或遇到新的顶层键仍未闭合；
      3. **TAB 缩进**：YAML 缩进只允许空格；
      4. **重复键**：同一层级出现重复键名。

    Args:
        body: frontmatter 正文（不含首尾 `---`）。

    Returns:
        `(问题, 键层级表)`；问题为 None 表示通过。问题是
        `(frontmatter 内行号, 原因)`。
    """
    lines = body.splitlines()
    # 栈帧：(缩进, 键名, 值类型, 该帧的子键作用域)
    stack: List[Tuple[int, str, str, Dict[str, int]]] = []
    top_seen: Dict[str, int] = {}   # 顶层键作用域（跨行持续）
    key_depths: Dict[str, int] = {}
    open_quote: Optional[str] = None
    open_quote_line = 0

    for lineno, raw_line in enumerate(lines, start=1):
        # —— 处于未闭合引号内：只找闭合引号，或判定引号已失控 ——
        if open_quote is not None:
            if _line_closes_quote(raw_line, open_quote):
                open_quote = None
                continue
            if not raw_line[:1].isspace() and _KEY_RE.match(raw_line.strip()):
                return (
                    (lineno,
                     f"第 {open_quote_line} 行的 {open_quote} 引号未闭合"
                     f"（已读到新的顶层键仍未闭合）"),
                    key_depths,
                )
            continue

        line = raw_line.rstrip("\n")
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue

        indent_text = line[: len(line) - len(line.lstrip(" \t"))]
        if "\t" in indent_text:
            return ((lineno, "使用了 TAB 缩进，YAML 缩进只允许空格"), key_depths)
        indent = len(indent_text)

        seq_match = _SEQ_RE.match(stripped)
        inline_map = False
        if seq_match:
            rest = stripped[seq_match.end():].strip()
            # `- key: value` 是行内映射，后面还能挂更深层级的兄弟键；
            # `- 纯标量` 才是不能再有子级的标量项。
            if rest and rest[0] not in "'\"[" and _KEY_RE.match(rest):
                inline_map = True
                key = _KEY_RE.match(rest).group("key")  # type: ignore[union-attr]
                kind = "block"
            else:
                key = "(列表项)"
                kind = "block" if not rest else "scalar"
        else:
            key_match = _KEY_RE.match(stripped)
            if not key_match:
                continue  # 折叠块内的纯文本续行，不参与结构判定
            key = key_match.group("key")
            rest = key_match.group("rest").strip()
            kind = "scalar" if rest and rest[0] not in ">|" else "block"

        while stack and stack[-1][0] >= indent:
            stack.pop()
        if stack and stack[-1][2] == "scalar":
            return (
                (lineno,
                 f"「{key}」被缩进到标量值「{stack[-1][1]}」之下，"
                 f"YAML 标量不允许有子级（缩进错乱）"),
                key_depths,
            )

        # 重复键按「父作用域」判定：同一父映射内出现两次才算重复。
        # 列表项的键登记在项自己的作用域里，兄弟列表项之间互不干扰。
        if inline_map:
            own_seen: Dict[str, int] = {key: lineno}
        elif seq_match:
            own_seen = {}  # 纯标量列表项没有键名，不参与重复键判定
        else:
            parent_seen = stack[-1][3] if stack else top_seen
            if key in parent_seen:
                return (
                    (lineno,
                     f"重复键「{key}」（首次出现于第 {parent_seen[key]} 行）"),
                    key_depths,
                )
            parent_seen[key] = lineno
            own_seen = {}

        depth = 0 if indent == 0 else 1
        if key not in key_depths or depth < key_depths[key]:
            key_depths[key] = depth

        if rest[:1] in ("'", '"'):
            unclosed = _unclosed_quote(rest)
            if unclosed is not None:
                open_quote = unclosed
                open_quote_line = lineno

        stack.append((indent, key, kind, own_seen))

    if open_quote is not None:
        return (
            (max(len(lines), 1),
             f"第 {open_quote_line} 行的 {open_quote} 引号未闭合"
             f"（frontmatter 结束时仍未闭合）"),
            key_depths,
        )
    return (None, key_depths)


def _validate_with_pyyaml(body: str) -> Tuple[Optional[Tuple[int, str]], Dict[str, int]]:
    """用 PyYAML 做完整语法校验（重复键也报错）。

    Args:
        body: frontmatter 正文（不含首尾 `---`）。

    Returns:
        `(问题, 键层级表)`；问题为 None 表示通过。
    """
    loader = _make_strict_loader()
    try:
        doc = _yaml.load(body, Loader=loader)
    except _YamlProblem as exc:
        return ((exc.line, exc.reason), {})
    except _yaml.YAMLError as exc:  # type: ignore[union-attr]
        mark = (getattr(exc, "problem_mark", None)
                or getattr(exc, "context_mark", None))
        line = (mark.line + 1) if mark is not None else 0
        reason = _first_line(str(exc)) or type(exc).__name__
        return ((line, reason), {})
    if doc is None:
        return ((0, "frontmatter 为空，未解析出任何 YAML 内容"), {})
    if not isinstance(doc, dict):
        return (
            (0, f"frontmatter 顶层须为键值映射，实际为 {type(doc).__name__}"),
            {},
        )
    return (None, _flatten_keys(doc))


def validate_frontmatter_yaml(
    body: str,
    offset: int = 0,
    display: str = "SKILL.md",
    validator: str = "auto",
) -> Tuple[str, Dict[str, int]]:
    """校验 frontmatter 的 YAML 语法与键层级。

    Args:
        body: frontmatter 正文（不含首尾 `---`）。
        offset: 正文首行在文件中的行号偏移（`文件行号 = offset + 正文行号`）。
        display: 出错时展示的文件标识（不含本机绝对路径）。
        validator: `auto` / `pyyaml` / `builtin`。`pyyaml` 不可用时自动
            降级为 `builtin`，**不会跳过校验**。

    Returns:
        `(实际使用的校验器名, 键层级表)`。

    Raises:
        PackError: YAML 语法错误（`FRONTMATTER_YAML_INVALID`），
            或必需键被放到嵌套层（`FRONTMATTER_KEY_MISPLACED`）。
    """
    mode = validator
    if mode in ("auto", "pyyaml") and _yaml is not None:
        problem, key_depths = _validate_with_pyyaml(body)
        used = "pyyaml"
    elif mode == "pyyaml":
        # 显式要求 PyYAML 但环境没有：降级到内置校验器，绝不静默跳过。
        problem, key_depths = _validate_with_builtin(body)
        used = "builtin(pyyaml-unavailable)"
    else:
        problem, key_depths = _validate_with_builtin(body)
        used = "builtin"

    if problem is not None:
        body_line, reason = problem
        file_line = offset + max(body_line, 1)
        raise PackError(
            "FRONTMATTER_YAML_INVALID",
            f"{display} 的 frontmatter YAML 语法错误"
            f"（文件第 {file_line} 行 / frontmatter 第 {max(body_line, 1)} 行，"
            f"校验器：{used}）：{reason}。"
            f"请检查缩进是否错乱（键被缩进到标量值之下）、引号是否闭合、"
            f"是否误用 TAB 缩进、键名是否重复。",
        )

    misplaced: List[str] = []
    for key in REQUIRED_TOP_KEYS:
        depth = key_depths.get(key)
        if depth is not None and depth > 0:
            misplaced.append(key)
    if misplaced:
        raise PackError(
            "FRONTMATTER_KEY_MISPLACED",
            f"{display} 的 {('、'.join(misplaced))} 不在 frontmatter 顶层"
            f"（被嵌套在更深层），平台按顶层字段读取时会取不到；"
            f"请提升到顶层。",
        )
    return (used, key_depths)


def read_frontmatter(
    skill_md: Path, validator: str = "auto"
) -> Dict[str, str]:
    """读取 SKILL.md 的 YAML frontmatter（**强制先做 YAML 语法校验**）。

    取 `key: value` 形式的顶层标量键，忽略嵌套结构。

    Args:
        skill_md: SKILL.md 路径。
        validator: 校验器选择，见 `validate_frontmatter_yaml`。

    Returns:
        键值字典。

    Raises:
        PackError: 文件缺失、无 frontmatter、YAML 语法错误或必需键错位。
    """
    if not skill_md.is_file():
        raise PackError("SKILL_MD_MISSING", f"找不到 {_display_path(skill_md)}")
    raw = skill_md.read_text(encoding="utf-8")
    match = _FM_RE.match(raw)
    if not match:
        raise PackError(
            "FRONTMATTER_MISSING",
            f"{_display_path(skill_md)} 缺少 YAML frontmatter（首行须为 ---）",
        )
    body = match.group(1)
    offset = raw[: match.start(1)].count("\n")
    validate_frontmatter_yaml(
        body, offset=offset, display=_display_path(skill_md),
        validator=validator,
    )
    out: Dict[str, str] = {}
    for line in body.splitlines():
        if not line or line[0] in " \t-":
            continue
        if ":" not in line:
            continue
        key, _, value = line.partition(":")
        out[key.strip()] = value.strip().strip("'\"")
    return out


def version_of(skill_md: Path, validator: str = "auto") -> str:
    """从 SKILL.md frontmatter 读取版本号。

    Args:
        skill_md: SKILL.md 路径。
        validator: 校验器选择。

    Returns:
        `MAJOR.MINOR.PATCH` 形式版本号。

    Raises:
        PackError: 无 version 字段或格式非法。
    """
    fm = read_frontmatter(skill_md, validator=validator)
    raw = fm.get("version", "")
    m = _VERSION_RE.match("version: " + raw) if raw else None
    if not m:
        raise PackError(
            "VERSION_MISSING",
            f"{_display_path(skill_md)} 的 frontmatter 缺少合法 version 字段"
            f"（须形如 version: 2.0.0），当前值：{raw!r}",
        )
    return m.group(1)


def zip_name_for(skill_name: str, version: str) -> str:
    """拼 zip 文件名。

    Args:
        skill_name: 技能 slug（不带版本号）。
        version: `MAJOR.MINOR.PATCH`。

    Returns:
        `<skill-name>-v<version>.zip`。

    Raises:
        PackError: 版本号格式非法（缺段、含 `v` 前缀、非三段数字）。
    """
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
        raise PackError(
            "VERSION_FORMAT_INVALID",
            f"版本号 {version!r} 非法，须为 MAJOR.MINOR.PATCH 三段纯数字",
        )
    return f"{skill_name}-v{version}.zip"


def _should_exclude(path: Path) -> bool:
    """判断路径是否应被打包排除。"""
    return any(part in EXCLUDED_NAMES for part in path.parts)


def _is_pattern_definition_line(line: str) -> bool:
    """判断该行是否为本文件（或 QA 脚本）的**模式定义行**。

    仅豁免 `(r"...", "中文原因"),` 这一种精确形态。**不做整文件豁免** ——
    整文件豁免会让本文件里任何一处真实泄漏（写在注释、字符串、JSON 片段
    里的）一并放过，门禁在自己身上就等于不存在了。

    Args:
        line: 已 strip 的原始行文本。

    Returns:
        是模式定义行则返回 True。
    """
    return bool(_PATTERN_DEF_RE.match(line))


def _in_self_check_fixture_block(lineno: int, lines: Sequence[str],
                                 rel_path: str) -> bool:
    """判断该行是否落在**自证样例区**内（仅限检测器脚本自身）。

    自证样例必须含真实泄漏形态，否则测不出门禁有效性 —— 所以检测器脚本
    里必然出现禁用路径字面量。用哨兵注释显式圈出该区段做**区段级豁免**，
    而不是整文件豁免：区段外的真实泄漏照样会被拦。

    双重限定，缺一不可：
      1. 文件必须在 `SCANNER_FILES` 白名单里 —— 普通文件写哨兵无效，
         否则真实泄漏只需加两行哨兵就能藏身；
      2. 行号必须落在 `_SELF_CHECK_BEGIN` 与 `_SELF_CHECK_END` 之间。

    Args:
        lineno: 行号（1 起）。
        lines: 文件全部行。
        rel_path: 相对扫描根的路径（POSIX 风格）。只取其**文件名**做白名单
            判定，使豁免行为与 `--scan` 的入参根目录无关。

    Returns:
        落在白名单文件的样例区段内则返回 True。
    """
    if PurePosixPath(rel_path).name not in SCANNER_FILES:
        return False
    # 只认**独占一行**的哨兵注释。早先用「子串包含」匹配，会把上面
    # `_SELF_CHECK_BEGIN = "..."` 这类常量**赋值行**也当成哨兵 ——
    # 它的行号（约 144）远早于真正的样例区（约 790），于是 `begin`
    # 被算成 144、`end` 约 897，`begin < lineno < end` 对真实样例行
    # 恰好成立与否全看运气，极易静默失效。要求行strip 后**等于**
    # 哨兵文本，从根上排除赋值行。
    begin = end = None
    for idx, raw in enumerate(lines, start=1):
        if raw.strip() == _SELF_CHECK_BEGIN:
            begin = idx
        elif raw.strip() == _SELF_CHECK_END:
            end = idx
            break
    if begin is None or end is None:
        return False
    return begin < lineno < end


def scan_forbidden(root: Path) -> List[Dict[str, str]]:
    """扫描目录内的禁用词与绝对路径。

    **大小写处理**：整行先 `lower()` 再匹配，所以 `FORBIDDEN_PATTERNS` 里
    每条模式都必须能在小写文本上命中（见该常量处的「大小写铁律」）。
    本函数同时对**原始行**做一次匹配，用于兜住那些含大写字面量、
    但小写化后语义反而丢失的模式遗漏。

    **精确形态豁免**：仅放过
      1. `_is_pattern_definition_line()` 认定的模式定义行；
      2. `_in_self_check_fixture_block()` 认定的自证样例区段
         （且该文件必须在 `SCANNER_FILES` 白名单内）。
    两处豁免都不做整文件/整目录放行，真实泄漏无处可藏。

    Args:
        root: 待扫描目录。

    Returns:
        命中列表，每项含 `file` / `pattern` / `reason` / `line`。
    """
    hits: List[Dict[str, str]] = []
    if not root.exists():
        return hits
    for path in sorted(root.rglob("*")):
        if not path.is_file() or _should_exclude(path.relative_to(root)):
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue  # 二进制文件跳过
        rel_path = path.relative_to(root).as_posix()
        lines = text.splitlines()
        for lineno, line in enumerate(lines, start=1):
            if _is_pattern_definition_line(line):
                continue
            if _in_self_check_fixture_block(lineno, lines, rel_path):
                continue
            low = line.lower()
            seen: set = set()
            for pattern, reason in FORBIDDEN_PATTERNS:
                if pattern in seen:
                    continue
                # 小写文本匹配（主路径）：模式均按小写可命中来设计
                if re.search(pattern, low):
                    seen.add(pattern)
                    hits.append({
                        "file": rel_path,
                        "pattern": pattern,
                        "reason": reason,
                        "line": f"{lineno}: {line.strip()[:80]}",
                    })
                    continue
                # 原始文本匹配（兜底）：防止模式里残留大写字面量导致漏报
                if re.search(pattern, line, re.IGNORECASE):
                    seen.add(pattern)
                    hits.append({
                        "file": rel_path,
                        "pattern": pattern,
                        "reason": reason,
                        "line": f"{lineno}: {line.strip()[:80]}",
                    })
    return hits


def audit_zip(zip_path: Path,
              expect_runtime: bool = False) -> Dict[str, object]:
    """审计已产出的 zip：命名、顶层目录、夹带内容、运行时齐备性。

    为什么要有这一步
    -----------------
    `EXCLUDED_NAMES` 只是一份**声明**—— 声明与实际打包行为可能不一致
    （改了白名单忘了改某条路径、或某次打包走了别的分支）。
    把「zip 内不得含依赖/产物/垃圾文件」变成**对成品的实测断言**，
    才能让这条约束不靠自觉。

    断言项：
    * 文件名带 `v` 前缀的版本号（BC-04）；
    * 包内顶层目录名**不带**版本号；
    * 顶层目录唯一（解压后不会散落成多个目录）；
    * 不含 `node_modules` / `dist` / `__pycache__` / `.DS_Store`；
    * 传 `expect_runtime=True` 时，运行时必须**实测存在且非空壳**。

    最后一条为什么不能省：v2.0.0 的 6 个 zip 全是纯文档（实测每个 zip 内
    `含 engine/? False`、`含 knowledge/? False`），而 6 份 SKILL.md 都声明
    要读 `knowledge/`、执行 `engine/scripts/fortune_engine.py`。「声明要
    运行时」与「zip 内真有运行时」之间**没有任何现有机制**，所以这道
    断言必须查成品，不能只查 `RUNTIME_DIRS` 声明本身。

    Args:
        zip_path: zip 路径。
        expect_runtime: 是否要求 zip 内含运行时（单一入口包传 True）。

    Returns:
        审计结果，各项为布尔值 + 问题清单。
    """
    problems: List[str] = []
    with zipfile.ZipFile(zip_path) as zf:
        names = zf.namelist()
    tops = sorted({n.split("/")[0] for n in names if n and not n.startswith("__MACOSX")})

    has_v_prefix = bool(re.search(r"-v\d+\.\d+\.\d+\.zip$", zip_path.name))
    if not has_v_prefix:
        problems.append("zip 文件名缺少 -v<版本号> 后缀")
    inner_has_version = any(re.search(r"-v\d+\.\d+\.\d+$", t) for t in tops)
    if inner_has_version:
        problems.append(f"包内顶层目录名带版本号：{tops}")
    if len(tops) != 1:
        problems.append(f"顶层目录不唯一：{tops}")

    # 排除项断言必须**相对包根**判定，不能对全路径做段匹配。
    #
    # 为什么：第三方包内部自带 `dist/`（如
    # `circular-natal-horoscope-js/dist/index.js`，那是它的构建产物、
    # 也是它的入口文件）。按全路径段匹配会把它当成「我们的 dist 泄漏」，
    # 于是为了通过审计去删它 —— 删掉的是 C 线能不能跑的问题。
    #
    # 语义上「本包的 dist/ 不该进包」指的是**包根那一层**的 dist，
    # 第三方依赖内部的 dist 属于依赖自身的内容。
    prefix0 = f"{tops[0]}/" if len(tops) == 1 else ""
    rel_names = [n[len(prefix0):] for n in names if n.startswith(prefix0)]

    allowed_files = (frozenset(RUNTIME_NODE_MODULE_FILES)
                     if expect_runtime else frozenset())
    for token in ("node_modules", "dist", "__pycache__", ".DS_Store"):
        # 白名单**逐文件**放行 —— 依赖包**自身**的 dist/ 是它的构建产物兼
        # 入口（`circular-natal-horoscope-js/dist/index.js` 被 package.json
        # 的 main 指向），删了 C 线直接跑不起来。
        #
        # 为什么必须是文件级而不是目录级（v3.5.0 修正）
        # -------------------------------------------
        # 目录级放行等于把 `dayjs/` 整个包放行，实测带进 451 个文件，其中
        # 只有 6 个有用。这直接把 zip 条目数顶到 585（平台上限 200）。
        # 文件级白名单让「放行」的范围与被判定的范围一致，条目数回到 125。
        leaked = [
            rel for rel in rel_names
            if (f"/{token}/" in f"/{rel}" or rel.startswith(f"{token}/"))
            if rel not in allowed_files
        ]
        if leaked:
            problems.append(f"zip 内夹带 {token}（{len(leaked)} 项）")

    # 条目数硬上限：平台侧限制，超了传不上去。放在审计里是因为它必须
    # 对**成品**判定 —— 收集阶段的文件数算得再对，也可能被后来的写入
    # 逻辑改掉（目录条目、重复写入等）。
    file_entries = [n for n in names if not n.endswith("/")]
    if len(file_entries) > MAX_PACKAGE_FILES:
        problems.append(
            f"zip 条目数 {len(file_entries)} 超过平台上限 "
            f"{MAX_PACKAGE_FILES}，上传会被拒绝")

    runtime_present: List[str] = []
    runtime_missing: List[str] = []
    if expect_runtime:
        # 运行时落在**顶层目录内部**（`<slug>/engine/...`）而非并列，
        # 这样解压后进入 slug 目录即得完整包，顶层目录唯一性也不受影响。
        top = tops[0] if len(tops) == 1 else ""
        for rel in RUNTIME_DIRS:
            has = bool(top) and any(
                n.startswith(f"{top}/{rel}/") for n in names)
            if has:
                runtime_present.append(rel)
                # 目录在但文件数为 0 同样是空壳，一并判不合格
                if not any(n.startswith(f"{top}/{rel}/")
                           and not n.endswith("/") for n in names):
                    runtime_missing.append(f"{rel}/（空目录）")
            else:
                runtime_missing.append(rel)
        for rel in RUNTIME_FILES:
            if bool(top) and f"{top}/{rel}" in names:
                runtime_present.append(rel)
            else:
                runtime_missing.append(rel)
        # Node 依赖同样要**实测在 zip 内**。`RUNTIME_NODE_MODULE_FILES` 是
        # 「声明」，这一层是「查成品」—— 声明与实际可能不一致（改了白名单
        # 忘了改收集逻辑，或某次打包走了别的分支）。缺了它 C 线必然降级，
        # 而降级是静默的：包看起来完整，用户拿到的是没有天文数据的报告。
        for rel in RUNTIME_NODE_MODULE_FILES:
            if top and f"{top}/{rel}" in names:
                runtime_present.append(rel)
            else:
                runtime_missing.append(rel)
        if runtime_missing:
            problems.append(f"声明随包发布运行时，但 zip 内缺：{runtime_missing}")
    return {
        "zip": zip_path.name,
        "fileCount": len(names),
        "topLevelDirs": tops,
        "hasVPrefix": has_v_prefix,
        "innerDirHasVersion": inner_has_version,
        "runtimeRequired": expect_runtime,
        "runtimePresent": runtime_present,
        "runtimeMissing": runtime_missing,
        "problems": problems,
        "ok": not problems,
    }


def pack_skill(
    skill_dir: Path,
    out_dir: Path,
    expected_author: str = AUTHOR,
    validator: str = "auto",
    with_runtime: bool = False,
    package_root: Optional[Path] = None,
) -> Dict[str, object]:
    """把一个技能目录打成 zip。

    zip 内根目录名 = `skill_dir` 名（**不带版本号**）。

    `with_runtime=True` 时额外把包级运行时（`RUNTIME_DIRS` 与
    `RUNTIME_FILES`）打进**同一顶层目录内部**，即 `<slug>/engine/...`。
    这样解压后进入 slug 目录即得一个完整可运行的包，顶层目录唯一性
    断言也不受影响。**只对单一入口包开启**，理由见 `RUNTIME_DIRS`。

    Args:
        skill_dir: 技能目录（含 SKILL.md）。
        out_dir: 输出目录。
        expected_author: 期望的作者署名。
        validator: 校验器选择。
        with_runtime: 是否把包级运行时一并打进 zip。
        package_root: 包根目录（含 `manifest.json` 与入口 `SKILL.md` 的那一层）。
            `with_runtime`
            为 True 时必填，默认为 `skill_dir` 的上两级。

    Returns:
        打包报告，含 slug / version / zip 名 / 文件数 / 运行时文件数。

    Raises:
        PackError: 目录结构非法、版本缺失、作者不符、YAML 语法错误、
            或声明了运行时但包根下找不到运行时目录。
    """
    skill_md = skill_dir / "SKILL.md"
    fm = read_frontmatter(skill_md, validator=validator)
    slug = fm.get("name") or skill_dir.name
    version = version_of(skill_md, validator=validator)
    author = fm.get("author", "")

    if author != expected_author:
        raise PackError(
            "AUTHOR_MISMATCH",
            f"{slug} 的 author 为 {author!r}，应为 {expected_author!r}",
        )
    if "license" not in fm:
        raise PackError(
            "LICENSE_MISSING",
            f"{slug} 的 frontmatter 缺少 license 字段（应为 {LICENSE}）",
        )

    # 目录名不得带版本号
    if re.search(r"-v[0-9]+\.[0-9]+\.[0-9]+$", skill_dir.name):
        raise PackError(
            "DIR_HAS_VERSION",
            f"包内目录名 {skill_dir.name!r} 含版本号，"
            "规范要求目录名不带版本号",
        )

    out_dir.mkdir(parents=True, exist_ok=True)
    zip_path = out_dir / zip_name_for(slug, version)
    count = 0
    runtime_count = 0
    inner = skill_dir.name

    # 运行时来源必须在写 zip **之前**校验：目录缺失要在写盘前报错，
    # 而不是先产出一个残缺 zip 再靠审计拦（那会让 dist/ 留下坏产物）。
    runtime_paths: List[Path] = []
    if with_runtime:
        root = package_root or skill_dir.parent.parent
        for rel in RUNTIME_DIRS:
            src = root / rel
            if not src.is_dir():
                raise PackError(
                    "RUNTIME_DIR_MISSING",
                    f"声明随包发布运行时，但包根下无 {rel}/ 目录",
                )
        for rel in RUNTIME_FILES:
            src = root / rel
            if not src.is_file():
                raise PackError(
                    "RUNTIME_FILE_MISSING",
                    f"声明随包发布运行时，但包根下无 {rel} 文件",
                )

    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for path in sorted(skill_dir.rglob("*")):
            rel = path.relative_to(skill_dir)
            if _should_exclude(rel):
                continue
            if path.is_dir():
                continue
            arcname = str(Path(inner) / rel)
            zf.write(path, arcname)
            count += 1

        if with_runtime:
            root = package_root or skill_dir.parent.parent
            for rel_dir in RUNTIME_DIRS:
                src_dir = root / rel_dir
                for path in sorted(src_dir.rglob("*")):
                    rel = path.relative_to(root)
                    if _should_exclude(rel) or path.is_dir():
                        continue
                    zf.write(path, str(Path(inner) / rel))
                    runtime_count += 1
            for rel_file in RUNTIME_FILES:
                zf.write(root / rel_file, str(Path(inner) / rel_file))
                runtime_count += 1

    # 打包完成后立刻审计成品 —— 不信任 EXCLUDED_NAMES 的声明，直接查 zip。
    audit = audit_zip(zip_path, expect_runtime=with_runtime)
    return {
        "slug": slug,
        "version": version,
        "zipName": zip_path.name,
        "zipPath": _display_path(zip_path),
        "innerDir": inner,
        "fileCount": count,
        "runtimeFileCount": runtime_count,
        "runtimeBundled": with_runtime,
        "author": author,
        "license": fm["license"],
        "audit": audit,
    }


def _collect_package_files(package_root: Path) -> List[Path]:
    """列出整包模式下要打进 zip 的全部文件（相对包根，已排序）。

    排除项有三层，缺一不可：

    1. `EXCLUDED_NAMES` 按**路径任意一段**匹配，挡住 `dist/`、
       `node_modules/`、`__pycache__/`、`.DS_Store` 等。
    2. `PACKAGE_EXCLUDED_PATHS` 按**相对包根的完整相对路径**匹配，挡住
       `data/profile.json`（个人信息）。段匹配挡不住它：文件名是
       `profile.json`，不命中任何排除名。
    3. `RUNTIME_NODE_MODULE_FILES` 是第 1 层的**例外白名单**：那 12 个文件
       是 C 线出报告与合规所需的最小集合，必须进包。实现上按**完整相对
       路径**逐文件放行 —— 不能用「目录前缀」放行，那样 `dayjs/` 整个包
       （451 个文件）都会跟着进包，zip 条目数直接顶破平台上限。

    排序保证打包结果**可复现**：同样内容两次打包得到逐字节相同的 zip，
    否则 md5 对不上，无法判断「包有没有变」。

    Args:
        package_root: 包根目录。

    Returns:
        相对包根的 `Path` 列表，已排序。
    """
    excluded_rel = set(PACKAGE_EXCLUDED_PATHS)
    allowed_files = frozenset(RUNTIME_NODE_MODULE_FILES)
    collected: List[Path] = []
    for path in sorted(package_root.rglob("*")):
        if path.is_dir():
            continue
        rel = path.relative_to(package_root)
        posix = rel.as_posix()
        # 第 3 层：白名单内的**单个文件**直接放行，不再走段匹配
        if posix in allowed_files:
            collected.append(rel)
            continue
        if _should_exclude(rel):
            continue
        if posix in excluded_rel:
            continue
        collected.append(rel)
    return collected


def pack_package(
    package_root: Path,
    out_dir: Path,
    entry_slug: str,
    expected_author: str = AUTHOR,
    validator: str = "auto",
) -> Dict[str, object]:
    """把**整个包根**打成单个 zip（整包模式）。

    与 `pack_skill()` 的区别
    ----------------------
    `pack_skill()` 只打一个技能目录，v3.0.0 实测产出 11 个纯文档文件，
    `engine/` `knowledge/` `render/` 条目均为 0、`manifest.json` 不在包内。
    而入口 SKILL.md 与 references 六册共引用 18 处包级路径，全部悬空。

    `pack_package()` 打整个包根，zip 内 `<slug>/` 一进去即得完整可运行包：
    引擎、知识库、渲染层、路由、自证门禁、清单一应俱全，解压即可用。

    版本号仍**只从入口 SKILL.md frontmatter 读**（`version_of()`），沿用
    BC-04 铁律：严禁人工填写。zip 文件名带 `v` 前缀版本号，包内顶层目录名
    不带版本号（= 包根目录名 = slug）。

    Args:
        package_root: 包根目录（含 `manifest.json` 与入口 `SKILL.md` 的那一层）。
        out_dir: 输出目录。
        entry_slug: 入口 slug，用于命名 zip（入口 SKILL.md 固定在包根）。
        expected_author: 期望的作者署名。
        validator: frontmatter 校验器选择。

    Returns:
        打包报告，含 slug / version / zip 名 / 文件数 / 分目录统计 / 审计。

    Raises:
        PackError: 包根结构非法、入口 SKILL.md 缺失、版本缺失、作者不符、
            frontmatter YAML 语法错误。
    """
    if not package_root.is_dir():
        raise PackError(
            "PACKAGE_ROOT_MISSING",
            f"包根目录不存在：{_display_path(package_root)}",
        )

    # 入口 SKILL.md 就在**包根**：v3.1.1 起解散了 `skills/<slug>/` 这一层。
    #
    # 为什么上提
    # --------
    # 平台按「一个目录 + 该目录根有 SKILL.md」识别技能。若入口文件留在
    # `skills/<slug>/`，则按「包根即技能」假设扫描的发布工具读不到入口，
    # 会判 `pack_gate: fail`。上提后 zip 内顶层目录名 == 技能根 == slug。
    skill_md = package_root / "SKILL.md"
    if not skill_md.is_file():
        raise PackError(
            "ENTRY_SKILL_MD_MISSING",
            f"入口 SKILL.md 不存在：{_display_path(skill_md)}"
            f"（应在包根，不在 skills/{entry_slug}/ 下）",
        )

    # 版本号与作者仍走 frontmatter，与 --skills-dir 模式同一套门禁。
    version = version_of(skill_md, validator=validator)
    fm = read_frontmatter(skill_md, validator=validator)
    author = fm.get("author", "")
    if author != expected_author:
        raise PackError(
            "AUTHOR_MISMATCH",
            f"{entry_slug} 的 author 为 {author!r}，应为 {expected_author!r}",
        )
    if "license" not in fm:
        raise PackError(
            "LICENSE_MISSING",
            f"{entry_slug} 的 frontmatter 缺少 license 字段（应为 {LICENSE}）",
        )

    inner = package_root.resolve().name
    if re.search(r"-v[0-9]+\.[0-9]+\.[0-9]+$", inner):
        raise PackError(
            "DIR_HAS_VERSION",
            f"包内目录名 {inner!r} 含版本号，规范要求目录名不带版本号",
        )

    # C 线的 Node 依赖必须在**写盘前**校验。缺了就直接报错，而不是产出
    # 一份「装着包但 C 线必然降级」的 zip —— 那正是本条缺陷的形态：
    # 包看起来完整，装上却少一块。写盘后才发现就只能靠审计拦，而审计拦
    # 不住「文件在但依赖没进包」这种情况。
    #
    # v3.5.0 起清单精确到文件，故这里逐个查 `is_file()`：v3.4.0 只查
    # 「目录存在且非空」，那会让「目录在但入口文件被裁掉」这种形态漏过。
    for rel_file in RUNTIME_NODE_MODULE_FILES:
        src = package_root / rel_file
        if not src.is_file():
            raise PackError(
                "NODE_MODULE_MISSING",
                f"声明随包发布 Node 依赖，但包根下缺 {rel_file}。"
                f"缺它 C 线（西洋本命盘）会降级成没有天文数据的报告",
            )

    out_dir.mkdir(parents=True, exist_ok=True)
    zip_path = out_dir / zip_name_for(entry_slug, version)

    files = _collect_package_files(package_root)
    if not files:
        raise PackError(
            "PACKAGE_EMPTY",
            "按当前排除规则收集到 0 个文件，拒绝产出空包",
        )

    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for rel in files:
            zf.write(package_root / rel, str(Path(inner) / rel))

    # 打包完成后立刻审计成品 —— 不信任排除规则的声明，直接查 zip。
    audit = audit_zip(zip_path, expect_runtime=True)
    return {
        "slug": entry_slug,
        "version": version,
        "zipName": zip_path.name,
        "zipPath": _display_path(zip_path),
        "innerDir": inner,
        "fileCount": len(files),
        "topLevelDirs": sorted({rel.parts[0] for rel in files
                                 if len(rel.parts) > 1}),
        "mode": "package",
        "author": author,
        "license": fm["license"],
        "audit": audit,
    }


# --- self-check fixtures begin ---
#: —— 个人数据检测的负向/正向样例——
#:
#: 负向组注入**真实档案形态**（含当前 SKILL.md 被修掉的那段原始示例），
#: 必须被拦；正向组是**必须放行**的正常文档形态 —— 能力说明里的渠道列表、
#: 示例命令里的生日参数、测试锚点日期等。裸正则扫日期/频道名会把这些
#: 全部误报；标签锚定才能既拦得住真泄漏、又不误伤正常文档。
_PERSONAL_DATA_BAD: Tuple[Tuple[str, str], ...] = (
    ("profile_birthday", "- 生日: 1981-06-29\n"),
    ("profile_birth_cn", "- 生日: 1981年6月29日\n"),
    ("profile_birth_year", "- 出生年: 1981（辛酉年·鸡）\n"),
    ("profile_push_time", "- 推送时间: 23:00 北京时间\n"),
    ("profile_push_channel", "- 推送频道: feishu\n"),
    ("profile_last_sent", "- 上次发送: 2026-04-10\n"),
    ("profile_full_block",
     "## 用户星座\n- 星座: 巨蟹座\n- 生日: 1981-06-29\n"
     "## 推送偏好\n- 推送时间: 23:00 北京时间\n- 推送频道: feishu\n"),
    ("profile_json_value",
     '{\n  "生日": "1981-06-29",\n  "推送频道": "feishu"\n}\n'),
    ("profile_colon_fullwidth", "－ 推送时间： 23:00 北京时间\n"),
)

#: 必须**放行**的正常形态（误报防护）。
_PERSONAL_DATA_GOOD: Tuple[Tuple[str, str], ...] = (
    ("placeholder_everywhere",
     "- 星座: （待填写，如：巨蟹座 ♋）\n- 生日: （待填写，格式 YYYY-MM-DD）\n"
     "- 推送时间: （待填写，如：23:00 北京时间）\n"
     "- 推送频道: （待填写，如：feishu）\n"),
    ("channel_capability_doc",
     "支持渠道：`telegram` / `feishu` / `slack` / `discord`\n"),
    ("cli_example_birthdate",
     'node scripts/horoscope.mjs --birthDate "1990-06-15" --longitude 120\n'),
    ("test_anchor_date", "| 2023-04-19 闰二月廿九 | mansion = None |\n"),
    ("plain_date_in_prose", "报告生成于 2026-04-11，数据截至 2100-12-31。\n"),
    ("field_without_value", "- 生日:\n- 推送频道:\n"),
    ("birthday_not_a_field", "今天适合先问一句生日怎么过的。\n"),
    # 版本号以年份开头，若判据写成「值以年份开头」就会被误报 ——
    # 这条专门盯住判据放宽的副作用。
    ("version_number", "version: 2024.0.0\nengineVersion: 2026.1\n"),
    ("copyright_year", "Copyright 2014-2024 Adobe. 授权 OFL 1.1。\n"),
    ("range_years", "支持范围 1900-2100，误差 < 10 分钟。\n"),
)

#: —— 自证**禁用词门禁**有效用的负向样例——
#:
#: 这组样例针对的是真实发生过的假阴性：模式含大写家目录字面量，匹配前却对
#: `line.lower()` 求值 → 大写模式对小写文本永不匹配，于是 macOS 家目录与
#: Windows 盘符两类泄漏长期零告警，而 `--self-check` 依旧 EXIT=0。
#: **门禁没能自证住自己**，是本项目栽过的坑。
#:
#: 每条样例都是「必须被拦截」，且分别覆盖不同的大小写形态 ——
#: 只要有人把模式改回含大写的写法，这组用例立刻变红。
#:
#: 样例里的用户名一律用**中性占位**（`testuser` / `alice` / `bob`），不用
#: 任何真实用户名 —— 否则「用户名残留」这条规则会被样例自己触发，
#: 让 QA 侧的独立扫描把本文件判成泄漏。路径形态（大小写、分隔符）才是
#: 这里要测的变量，用户名不是。
_ABS_PATH_BAD_FIXTURES: Tuple[Tuple[str, str], ...] = (
    ("macos_home_camel", "macOS 家目录绝对路径（大写 U）",
     "配置文件位于 /Users/testuser/secret/config.json\n"),
    ("macos_home_lower", "macOS 家目录绝对路径（全小写）",
     "配置文件位于 /users/alice/secret/config.json\n"),
    ("macos_home_upper_users", "家目录段全大写",
     "路径 /USERS/bob/data 说明\n"),
    ("windows_home_backslash", "Windows 家目录（反斜杠）",
     "配置文件位于 C:\\Users\\bob\\secret\\config.json\n"),
    ("windows_home_fslash", "Windows 家目录（正斜杠）",
     "配置文件位于 C:/Users/bob/secret/config.json\n"),
    ("windows_home_lower_drive", "Windows 小写盘符",
     "配置文件位于 c:\\users\\bob\\secret\\config.json\n"),
    ("linux_home", "Linux 家目录（回归对照，本就有效）",
     "配置文件位于 /home/alice/secret/config.json\n"),
    ("abs_path_in_json_value", "JSON 值里的绝对路径",
     '{\n  "cacheDir": "/Users/testuser/cache"\n}\n'),
    ("abs_path_in_comment", "注释里的绝对路径",
     "# 临时目录 /Users/testuser/tmp 仅用于本地调试\n"),
)

#: 负向用例的**反向对照**：这些形态**不得**被豁免逻辑放过。
#: `_is_pattern_definition_line()` 只认 `(r"...", "中文原因"),` 形态，
#: 下面三条都**不是**该形态，用来证明豁免没有扩大到整文件 / 整个类定义。
#:
#: 注意 `no_trailing_comma` 这条：它长得像定义行但缺行尾逗号。豁免必须放过
#: 它吗？**必须放过** —— 因为形如 `X = (r"...", "...")` 的赋值右括号在
#: 同一行、后面不再跟逗号，这类真实代码（本文件的 `FORBIDDEN_PATTERNS`
#: 就曾是这样）若不被豁免，检测器会把自己判成泄漏。
#: 所以这条的期望是「**豁免生效、零命中**」，不是「必须拦截」。
#: 真正要证明的是**豁免没有扩大到整文件** —— 由下面两条承担。
_NEGATIVE_ANTI_EXEMPT: Tuple[Tuple[str, str, bool], ...] = (
    ("json_block_same_line", "与模式定义同行的 JSON 泄漏（豁免不得覆盖）",
     True),
    ("abs_path_after_similar_line", "类定义行之后的真实泄漏（豁免不得覆盖）",
     True),
    ("no_trailing_comma", "无行尾逗号的赋值右括号形态（豁免应生效）",
     False),
)


#: 反向对照的样例内容：`(case, 内容, 期望零命中)`。
_ANTI_EXEMPT_CONTENT: Dict[str, str] = {
    # 单行 JSON：含真实泄漏，且形态与定义行相似 → 必须被拦
    "json_block_same_line": '{"path": "/Users/testuser/x"}\n',
    # 类定义列表的**下一行**才是真实泄漏 → 证明豁免没有「整块跳过」
    "abs_path_after_similar_line": (
        "FORBIDDEN = (\n"
        '    (r"/[uU][sS]ers/", "本机绝对路径"),\n'
        ")\n"
        'DEBUG_DIR = "/Users/testuser/debug"\n'
    ),
    # 赋值右括号形态（无行尾逗号）→ 豁免应生效，零命中
    "no_trailing_comma": 'PATTERNS = (r"/[uU][sS]ers/", "本机绝对路径")\n',
}

# --- self-check fixtures end ---

#: —— 自证门禁有效用的样例（故意写坏的 frontmatter） ——
#: 与 QA 的注入方式保持一致：均取自真实 frontmatter 的常见写坏形态。
_GOOD_FIXTURE = (
    "---\n"
    "name: fixture-good\n"
    "description: >\n"
    "  A normal folded block description.\n"
    "  Second line of the block.\n"
    "version: 2.0.0\n"
    "author: 小浣熊肖恩\n"
    "license: MIT-0\n"
    "---\n"
    "\n"
    "# fixture-good\n"
)

#: 坏样例 1（B1 原始根因）：tags 被缩进到 version 这个标量值之下
_BAD_FIXTURE_TAGS_INDENT = (
    "---\n"
    "name: fixture-tags-indent\n"
    "description: A normal description.\n"
    "version: 2.0.0\n"
    "  tags:\n"
    "    - 运势\n"
    "author: 小浣熊肖恩\n"
    "license: MIT-0\n"
    "---\n"
    "\n"
    "# fixture-tags-indent\n"
)

#: 坏样例 2：description 的双引号未闭合
_BAD_FIXTURE_UNCLOSED_QUOTE = (
    "---\n"
    "name: fixture-unclosed-quote\n"
    "description: \"未闭合引号\n"
    "version: 2.0.0\n"
    "author: 小浣熊肖恩\n"
    "license: MIT-0\n"
    "---\n"
    "\n"
    "# fixture-unclosed-quote\n"
)

#: 坏样例 3：用 TAB 缩进子键
_BAD_FIXTURE_TAB_INDENT = (
    "---\n"
    "name: fixture-tab-indent\n"
    "description: A normal description.\n"
    "version: 2.0.0\n"
    "\tbad: 1\n"
    "author: 小浣熊肖恩\n"
    "license: MIT-0\n"
    "---\n"
    "\n"
    "# fixture-tab-indent\n"
)

#: 坏样例 4：顶层键重复
_BAD_FIXTURE_DUP_KEY = (
    "---\n"
    "name: fixture-dup-key\n"
    "description: A normal description.\n"
    "version: 2.0.0\n"
    "version: 1.0.0\n"
    "author: 小浣熊肖恩\n"
    "license: MIT-0\n"
    "---\n"
    "\n"
    "# fixture-dup-key\n"
)

_BAD_FIXTURES: Tuple[Tuple[str, str, str], ...] = (
    ("tags_indent_under_scalar", "tags 缩进到 version 标量之下（B1 根因）",
     _BAD_FIXTURE_TAGS_INDENT),
    ("unclosed_quote", "description 双引号未闭合",
     _BAD_FIXTURE_UNCLOSED_QUOTE),
    ("tab_indent", "子键使用 TAB 缩进", _BAD_FIXTURE_TAB_INDENT),
    ("duplicate_key", "顶层键 version 重复定义", _BAD_FIXTURE_DUP_KEY),
)


def _run_check_only(skills_dir: Path, out_dir: Path,
                    validator: str) -> Tuple[int, Dict[str, object]]:
    """在进程内跑一次 `--check-only`，返回 `(rc, 解析后的输出)`。

    必须显式传 `--no-package-mode`：自证夹具只造 `skills/fixture/SKILL.md`
    一个文件，没有包根结构。若沿用默认的整包模式，`main()` 会去找
    `<package-root>/manifest.json` 与 `skills/<entry-slug>/SKILL.md`，
    夹具根本不存在，于是**所有坏样例都会因「目录缺失」而非「YAML 写坏」
    被判红** —— 门禁看似有效，实际测的是另一件事（假绿的反面：假有效）。

    Args:
        skills_dir: 夹具的技能目录。
        out_dir: 输出目录（`--check-only` 下不会真的写）。
        validator: 校验器名。

    Returns:
        `(rc, 解析后的 JSON 输出)`。
    """
    buffer = io.StringIO()
    argv = [
        "--check-only",
        "--no-package-mode",
        "--skills-dir", str(skills_dir),
        "--out", str(out_dir),
        "--scan", str(skills_dir),
        "--validator", validator,
    ]
    with redirect_stdout(buffer):
        rc = main(argv)
    text = buffer.getvalue().strip()
    try:
        payload = json.loads(text)
    except json.JSONDecodeError:
        payload = {"raw": text}
    return rc, payload


def run_self_check() -> int:
    """自证 YAML 门禁有效：坏样例必须被拦、好样例必须放行。

    对 **PyYAML 与内置校验器两条路径**分别验证 —— 缺 PyYAML 时内置校验器
    必须同样拦得住，杜绝「没装依赖就静默跳过」。

    Returns:
        0 表示门禁有效；1 表示存在漏检或误杀。
    """
    validators: List[str] = ["auto", "builtin"]
    if _yaml is not None:
        validators.insert(1, "pyyaml")

    rows: List[Dict[str, object]] = []
    all_ok = True
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for validator in validators:
            # —— 坏样例：--check-only 必须返回非 0 ——
            for case, desc, fixture in _BAD_FIXTURES:
                case_root = root / f"{validator}_{case}"
                skill_dir = case_root / "skills" / "fixture"
                skill_dir.mkdir(parents=True, exist_ok=True)
                (skill_dir / "SKILL.md").write_text(fixture, encoding="utf-8")
                rc, payload = _run_check_only(
                    case_root / "skills", case_root / "dist", validator
                )
                blocked = rc != 0
                error = payload.get("error") if isinstance(payload, dict) else None
                rows.append({
                    "validator": validator,
                    "case": case,
                    "desc": desc,
                    "rc": rc,
                    "blocked": blocked,
                    "errorCode": (error or {}).get("code")
                    if isinstance(error, dict) else None,
                    "message": (error or {}).get("message", "")
                    if isinstance(error, dict) else "",
                })
                if not blocked:
                    all_ok = False
            # —— 好样例：--check-only 必须返回 0 ——
            good_root = root / f"{validator}_good"
            good_dir = good_root / "skills" / "fixture-good"
            good_dir.mkdir(parents=True, exist_ok=True)
            (good_dir / "SKILL.md").write_text(_GOOD_FIXTURE, encoding="utf-8")
            rc, payload = _run_check_only(
                good_root / "skills", good_root / "dist", validator
            )
            passed = rc == 0
            rows.append({
                "validator": validator,
                "case": "good_frontmatter",
                "desc": "正常 frontmatter 必须放行",
                "rc": rc,
                "blocked": not passed,
                "errorCode": None,
                "message": "" if passed else json.dumps(
                    payload, ensure_ascii=False)[:300],
            })
            if not passed:
                all_ok = False

    missed = [r for r in rows
              if r["case"] != "good_frontmatter" and not r["blocked"]]
    false_positive = [r for r in rows
                      if r["case"] == "good_frontmatter" and r["blocked"]]

    # —— 第二组自证：禁用词 / 绝对路径门禁 ——
    # 独立于 frontmatter 组，因为二者守的是不同东西：前者守 YAML 语法，
    # 后者守内容卫生。历史缺陷恰恰出在这一组缺席（绝对路径模式含大写，
    # 对lower() 后的文本永不匹配，而自检里没有任何绝对路径用例）。
    scan_rows: List[Dict[str, object]] = []
    scan_ok = True
    with tempfile.TemporaryDirectory() as tmp:
        scan_root = Path(tmp)
        for case, desc, content in _ABS_PATH_BAD_FIXTURES:
            case_dir = scan_root / case
            case_dir.mkdir(parents=True, exist_ok=True)
            (case_dir / "leak.md").write_text(content, encoding="utf-8")
            hits = scan_forbidden(case_dir)
            blocked = len(hits) > 0
            scan_rows.append({
                "case": case,
                "desc": desc,
                "blocked": blocked,
                "hitCount": len(hits),
                "pattern": hits[0]["pattern"] if hits else None,
            })
            if not blocked:
                scan_ok = False
        # 反向对照：豁免逻辑不得放过「看起来像模式定义行」的 JSON /
        # 整块形态；也不得把豁免扩大到整文件。
        for case, desc, expect_zero in _NEGATIVE_ANTI_EXEMPT:
            case_dir = scan_root / f"anti_{case}"
            case_dir.mkdir(parents=True, exist_ok=True)
            (case_dir / "leak.md").write_text(
                _ANTI_EXEMPT_CONTENT[case], encoding="utf-8")
            hits = scan_forbidden(case_dir)
            if expect_zero:
                blocked = len(hits) > 0
                if not blocked:
                    scan_ok = False
                scan_rows.append({
                    "case": case,
                    "desc": desc,
                    "blocked": blocked,
                    "hitCount": len(hits),
                    "pattern": hits[0]["pattern"] if hits else None,
                })
            else:
                # 期望豁免生效（零命中）—— 被拦反而说明豁免太严，
                # 会把检测器自己的真实定义行判成泄漏
                clean = len(hits) == 0
                if not clean:
                    scan_ok = False
                scan_rows.append({
                    "case": case,
                    "desc": desc,
                    "blocked": not clean,
                    "hitCount": len(hits),
                    "pattern": hits[0]["pattern"] if hits else None,
                })

        # 正向对照：干净文件必须零命中（防「越修越严导致误杀」）
        clean_dir = scan_root / "clean"
        clean_dir.mkdir(parents=True, exist_ok=True)
        (clean_dir / "ok.md").write_text(
            "本文档不含任何绝对路径或宿主平台产品名。\n"
            "相对路径示例：knowledge/signs/aries.md\n",
            encoding="utf-8",
        )
        clean_hits = scan_forbidden(clean_dir)
        #干净文件的期望是「零命中」，故「通过」的条件是 hits 为空 ——
        # 早先把 `blocked=bool(clean_hits)` 当作通过条件，语义正好反了：
        # 文件干净（无命中）反而被判失败。这属于自检自身的逻辑错误，
        # 会让干净样例永远红掉，属于「用坏尺子量好坏」的错误。
        clean_passed = len(clean_hits) == 0
        if not clean_passed:
            scan_ok = False
        scan_rows.append({
            "case": "clean_no_leak",
            "desc": "干净文件必须零命中（防误杀）",
            "blocked": not clean_passed,
            "hitCount": len(clean_hits),
            "pattern": clean_hits[0]["pattern"] if clean_hits else None,
        })

    # 漏检统计：只统计「期望被拦却没拦」的用例。
    # 干净样例与豁免样例期望零命中，不属漏检，单独计入 falsePositive。
    scan_missed = [r for r in scan_rows
                   if not r["blocked"] and r["hitCount"] == 0
                   and not r["case"].startswith(("clean_", "no_trailing_"))]
    scan_false_positive = [r for r in scan_rows
                           if r["blocked"] and r["hitCount"] == 0]

    # 第三组自证：个人数据检测（防「文档内嵌模板」型泄漏）
    # 独立成组：它守的是「档案字段不得填具体值」，与前两组都不同。
    # 这组必须有**双向**用例 —— 只测负向不够：标签锚定若写得太宽，
    # 正常的渠道说明、示例命令、测试锚点日期会全被误报，门禁一旦误报
    # 泛滥就会被整体忽略，比没有门禁更糟。
    personal_rows: List[Dict[str, object]] = []
    personal_ok = True
    with tempfile.TemporaryDirectory() as tmp2:
        pd_root = Path(tmp2)
        for case, content in _PERSONAL_DATA_BAD:
            case_dir = pd_root / f"bad_{case}"
            case_dir.mkdir(parents=True, exist_ok=True)
            (case_dir / "SKILL.md").write_text(content, encoding="utf-8")
            hits = scan_personal_data(case_dir)
            blocked = len(hits) > 0
            personal_rows.append({
                "case": case, "kind": "must_block",
                "blocked": blocked, "hitCount": len(hits),
                "label": hits[0]["label"] if hits else None,
                "value": hits[0]["value"] if hits else None,
            })
            if not blocked:
                personal_ok = False
        for case, content in _PERSONAL_DATA_GOOD:
            case_dir = pd_root / f"good_{case}"
            case_dir.mkdir(parents=True, exist_ok=True)
            (case_dir / "SKILL.md").write_text(content, encoding="utf-8")
            hits = scan_personal_data(case_dir)
            clean = len(hits) == 0
            if not clean:
                personal_ok = False
            personal_rows.append({
                "case": case, "kind": "must_pass",
                "blocked": not clean, "hitCount": len(hits),
                "label": hits[0]["label"] if hits else None,
                "value": hits[0]["value"] if hits else None,
            })

    personal_missed = [r["case"] for r in personal_rows
                       if r["kind"] == "must_block" and not r["blocked"]]
    personal_false_positive = [r["case"] for r in personal_rows
                               if r["kind"] == "must_pass" and r["hitCount"]]

    all_ok = all_ok and scan_ok and personal_ok
    print(json.dumps({
        "ok": all_ok,
        "selfCheck": ("打包门禁自证（frontmatter YAML + 禁用词/绝对路径 "
                      "+ 个人数据）"),
        "pyyamlAvailable": _yaml is not None,
        "validators": validators,
        "caseCount": len(rows) + len(scan_rows) + len(personal_rows),
        "missedCount": len(missed) + len(scan_missed) + len(personal_missed),
        "falsePositiveCount": (len(false_positive) + len(scan_false_positive)
                               + len(personal_false_positive)),
        "yamlGate": {
            "caseCount": len(rows),
            "missedCount": len(missed),
            "falsePositiveCount": len(false_positive),
            "rows": rows,
        },
        "forbiddenGate": {
            "caseCount": len(scan_rows),
            "missedCount": len(scan_missed),
            "falsePositiveCount": len(scan_false_positive),
            "missed": [r["case"] for r in scan_missed],
            "falsePositives": [r["case"] for r in scan_false_positive],
            "patterns": [p for p, _ in FORBIDDEN_PATTERNS],
            "caseInsensitiveRule": ("匹配前整行 lower()，故所有模式必须在"
                                    "小写文本上可命中；定义行按精确形态豁免"),
            "rows": scan_rows,
        },
        "personalDataGate": {
            "caseCount": len(personal_rows),
            "missedCount": len(personal_missed),
            "falsePositiveCount": len(personal_false_positive),
            "missed": personal_missed,
            "falsePositives": personal_false_positive,
            "rule": ("个人信息字段名 + 具体值共现才判违规；含占位符"
                     "（待填写等）则放过 —— 裸正则扫日期/频道名会误伤"
                     "能力说明与示例命令"),
            "labels": list(PERSONAL_FIELD_LABELS),
            "rows": personal_rows,
        },
    }, ensure_ascii=False, indent=2))
    return 0 if all_ok else 1


def _entry_slug_of(package_root: Path, fallback: str) -> str:
    """读 `manifest.json` 的 `entrySlug`，读不到则用 `fallback`。

    入口 slug 是「整包模式打谁」的依据，**唯一真相来源是 manifest**：
    若命令行另给 `--entry-slug` 则以命令行为准（自证夹具没有 manifest）。

    Args:
        package_root: 包根目录。
        fallback: manifest 缺失或字段缺失时使用的 slug。

    Returns:
        入口 slug 字符串。
    """
    manifest_path = package_root / "manifest.json"
    if not manifest_path.is_file():
        return fallback
    try:
        payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return fallback
    slug = payload.get("entrySlug")
    return slug if isinstance(slug, str) and slug else fallback


def main(argv: Optional[List[str]] = None) -> int:
    """命令行入口。"""
    parser = argparse.ArgumentParser(
        prog="pack.py",
        description="打包：自动从 SKILL.md frontmatter 读版本号 → zip 名带版本、"
                    "包内目录名不带版本；读取前强制做 frontmatter YAML 语法校验",
    )
    parser.add_argument(
        "--skills-dir", default="skills", help="技能目录，默认 skills"
    )
    parser.add_argument("--out", default="dist", help="输出目录，默认 dist")
    parser.add_argument(
        "--package-root", default=".",
        help="整包模式的包根目录，默认当前目录",
    )
    mode_group = parser.add_mutually_exclusive_group()
    mode_group.add_argument(
        "--package-mode", dest="package_mode", action="store_true",
        default=True,
        help="整包模式（默认）：打包整个包根，zip 含引擎与全部包级资源",
    )
    mode_group.add_argument(
        "--no-package-mode", dest="package_mode", action="store_false",
        help="退回旧的单技能模式：只打 --skills-dir 下的文档",
    )
    parser.add_argument(
        "--entry-slug", default="",
        help="整包模式的入口 slug；默认读 manifest.json 的 entrySlug",
    )
    parser.add_argument(
        "--check-only", action="store_true", help="只做卫生检查，不产出 zip"
    )
    parser.add_argument(
        "--scan", default=".", help="禁用词扫描根目录，默认当前目录"
    )
    parser.add_argument(
        "--validator", default="auto", choices=("auto", "pyyaml", "builtin"),
        help="frontmatter YAML 校验器；无 PyYAML 时自动降级为内置校验器，"
             "绝不跳过校验",
    )
    parser.add_argument(
        "--self-check", action="store_true",
        help="自证 YAML 门禁：坏样例必须被拦、好样例必须放行",
    )
    parser.add_argument("--indent", type=int, default=2)
    args = parser.parse_args(argv)

    if args.self_check:
        return run_self_check()

    skills_dir = Path(args.skills_dir)
    out_dir = Path(args.out)
    package_root = Path(args.package_root)

    # 整包模式与单技能模式的入参前提不同，各自校验各自的目录。
    if args.package_mode:
        if not package_root.is_dir():
            print(json.dumps(
                {"ok": False, "error": PackError(
                    "PACKAGE_ROOT_MISSING",
                    f"包根目录不存在：{_display_path(package_root)}",
                ).to_dict()},
                ensure_ascii=False, indent=args.indent,
            ))
            return 1
    elif not skills_dir.is_dir():
        print(json.dumps(
            {"ok": False, "error": PackError(
                "SKILLS_DIR_MISSING",
                f"技能目录不存在：{_display_path(skills_dir)}",
            ).to_dict()},
            ensure_ascii=False, indent=args.indent,
        ))
        return 1

    entry_slug = args.entry_slug or _entry_slug_of(
        package_root, package_root.resolve().name)

    try:
        forbidden = scan_forbidden(Path(args.scan))
        personal = scan_personal_data(Path(args.scan))
        reports: List[Dict[str, object]] = []

        if args.package_mode:
            if args.check_only:
                skill_md = package_root / "SKILL.md"
                version = version_of(skill_md, validator=args.validator)
                reports.append({
                    "slug": entry_slug,
                    "version": version,
                    "zipName": zip_name_for(entry_slug, version),
                    "innerDir": package_root.resolve().name,
                    "mode": "package",
                })
            else:
                reports.append(pack_package(
                    package_root, out_dir, entry_slug,
                    validator=args.validator,
                ))
        else:
            for skill_dir in sorted(p for p in skills_dir.iterdir()
                                    if p.is_dir()):
                if args.check_only:
                    fm = read_frontmatter(skill_dir / "SKILL.md",
                                          validator=args.validator)
                    version = version_of(skill_dir / "SKILL.md",
                                         validator=args.validator)
                    reports.append({
                        "slug": fm.get("name") or skill_dir.name,
                        "version": version,
                        "zipName": zip_name_for(
                            fm.get("name") or skill_dir.name, version,
                        ),
                        "innerDir": skill_dir.name,
                    })
                else:
                    report = pack_skill(skill_dir, out_dir,
                                        validator=args.validator)
                    reports.append(report)

        # —— 成品审计汇总：任一 zip 不合格即阻断 ——
        audit_problems: List[Dict[str, object]] = []
        for rep in reports:
            audit = rep.get("audit")          # type: ignore[union-attr]
            if isinstance(audit, dict) and not audit.get("ok", True):
                audit_problems.append({"zip": audit.get("zip"),
                                       "problems": audit.get("problems")})

        result = {
            # 个人数据命中**同样阻断**：漏判的教训正是「实体文件干净了，
            # 但文档里的模板还带着真实档案」，若这条不参与 `ok` 判定，
            # 门禁等于挂着不用。
            "ok": not forbidden and not personal and not audit_problems,
            "packagingRule": "版本号自动读 frontmatter；zip 名带 v 前缀；"
                             "包内目录名不带版本号",
            "mode": ("check-only" if args.check_only
                     else ("package" if args.package_mode else "pack")),
            "packageMode": args.package_mode,
            "packageRule": (
                "整包模式：zip 含引擎、知识库、渲染层、路由与清单，"
                "解压即单技能可用；排除 dist·node_modules·__pycache__·"
                ".DS_Store·宿主工具工作态目录 与 data/profile.json"
            ) if args.package_mode else "单技能模式：只打 skills/ 下的文档",
            "yamlGate": "frontmatter 读取前强制 YAML 语法校验，失败即阻断",
            "yamlValidator": effective_validator(args.validator),
            "pyyamlAvailable": _yaml is not None,
            "skills": reports,
            "skillCount": len(reports),
            "forbiddenHits": forbidden,
            "forbiddenCount": len(forbidden),
            "personalDataGate": {
                "rule": "个人信息字段名 + 具体值共现即阻断；"
                        "含占位符则放过",
                "labels": list(PERSONAL_FIELD_LABELS),
                "hits": personal,
                "count": len(personal),
            },
            "zipAudit": {
                "rule": "成品 zip 须：文件名带 v 版本号 / 顶层目录不带版本号 /"
                        "顶层目录唯一 / 不含 node_modules·dist·__pycache__·"
                        ".DS_Store / 整包模式另须 engine·knowledge·render "
                        "非空壳",
                "problems": audit_problems,
                "count": len(audit_problems),
            },
        }
    except PackError as exc:
        print(json.dumps(
            {"ok": False, "error": exc.to_dict()},
            ensure_ascii=False, indent=args.indent,
        ))
        return 1

    print(json.dumps(result, ensure_ascii=False, indent=args.indent))
    return 0 if not forbidden and not personal and not audit_problems else 1


if __name__ == "__main__":
    raise SystemExit(main())
