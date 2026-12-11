# 已知阻断项与接受记录

作者：小浣熊肖恩｜日期：2026-10-12

本文件记录**已识别但当前不做处理**的阻断项，供后续复核与上架决策使用。
**列出即承认存在**，不得以「未提及」掩盖。

---

## KB-1 · S7 目录层级（硬阻断）

### 事实

`lunar_python/eightchar/`（8 个文件）与 `lunar_python/util/`（7 个文件）共 **15 个文件**相对包根深度为 2，平台规则要求 ≤ 1。

违反文件：

```
lunar_python/eightchar/DaYun.py
lunar_python/eightchar/LiuNian.py
lunar_python/eightchar/LiuYue.py
lunar_python/eightchar/XiaoYun.py
lunar_python/eightchar/Yun.py
lunar_python/eightchar/Yun.py
lunar_python/eightchar/__init__.py
lunar_python/eightchar/YunUtils.py
lunar_python/util/__init__.py
lunar_python/util/LunarUtil.py
lunar_python/util/SolarUtil.py
lunar_python/util/ShouXingUtil.py
lunar_python/util/HolidayUtil.py
lunar_python/util/FotoUtil.py
lunar_python/util/TaoUtil.py
```

### 根因：规则与 Python 包结构的根本冲突

S7 规则要求「包内任意文件相对包根深度 ≤ 1」。但 Python 包**必须保留子目录**，
否则 `from lunar_python.eightchar import Yun` 无法解析——这不是风格偏好，是
Python 的导入机制。

已验证的豁免机制（读 `raccoon_precheck.py` 与 `rule_table.py` 源码确认）：

```python
def is_fixture_path(parts):
    """Only the first segment is examined..."""
```

豁免**仅按路径首段判断且只覆盖 fixture 目录**，`vendor/` 与包根下的第三方包
无法纳入。因此对 vendored 依赖而言，**S7 是死结**。

### 已尝试的缓解（均不足以通过）

| 尝试 | 结果 |
|---|---|
| 把 `lunar_python/` 从 `vendor/` 提到包根 | 深度 3 → 2，**仍 fail** |
| 把 `dist-info/licenses/LICENSE` 提到包根 | 已完成，合规（该文件本身必要） |
| 压平 `dist-info` 安装元数据至深度 1 | 已完成，合规 |

### 决策：维持现状

**已确认选择方案 C——维持现状。**

理由：

1. 保留 vendored 自包含能力，用户解压即用，无需运行时安装
2. 方案 A（改运行时安装）会失去自包含，SkillHub 分发场景下可能直接不可用
3. 方案 B（合并第三方子模块）需改动第三方库源码，违反其完整性且风险高
4. 方案 D（咨询平台豁免）依赖外部确认，不确定

**代价**：当前状态下无法通过平台 G0 的S7 校验。

### 触发重新评估的条件

出现以下任一情况时应重新评估本决策：

- 平台发布 vendored 依赖的层级豁免规则
- 出现可自包含且无子目录的同类历法库
- 分发场景改为可运行时安装依赖的环境

---

## KB-2 · REF002 第三方 import 判定

### 事实

`raccoon_precheck.py` 报 `lunar_python`、`yaml`、`zoneinfo` 三个 import 未声明。

### 已核实为工具侧逻辑问题

读该脚本第 520–545 行，判定逻辑为：

```python
local_modules = {p.stem for p in (skill_dir / "scripts").glob("*.py")}
if has_script_dir:
    imports = set()
    for sp in (skill_dir / "scripts").glob("*.py"):
        for mod in extract_imports(sp.read_text(encoding="utf-8")):
            if mod in local_modules: continue
            if mod not in STDLIB_MODULES:
                imports.add(mod)
    if imports:
        findings.append({"level":"error","code":"REF002",
            "msg":"third-party imports must be declared in references/: ..."})
```

**该逻辑只要 `scripts/*.py` 出现非白名单 import 就无条件报 ERROR，不检查
`references/` 是否已声明。** 报错文案（「must be declared in references/」）与
实际判定逻辑不符。

补充事实：`zoneinfo` 是 Python 3.9+ **标准库**，但不在该脚本的 `STDLIB_MODULES`
白名单内（白名单硬编码于第 44–53 行）。

### 已做的正确处理

| 位置 | 内容 |
|---|---|
| `SKILL.md` frontmatter | `dependencies` 声明 lunar-python 1.4.8（vendored）与 PyYAML |
| `references/dependencies.md` | 依赖清单唯一真源，含许可、位置、缺失后果、导入方式 |
| `SKILL.md` frontmatter | `urls` 登记 4 个数据来源URL |

### 状态

判定为工具侧逻辑问题，但**按 RACCOON 红线如实标为阻断**，未自行绕过。
若平台确认工具口径有误，此项自然解除。

---

## 复核方式

```bash
cd <包根目录>
python3 scripts/version_sync.py --check     # 版本一致性
python3 scripts/validate-skill.py          # 自建七项门禁
```

外部评测口径需另行运行 `raccoon_precheck.py`，其结果以平台工具为准。

> 本文件如实记录已知缺陷。列出即承认存在，不得以未提及掩盖。