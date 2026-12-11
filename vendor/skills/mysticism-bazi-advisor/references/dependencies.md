# 依赖与外部引用清单

作者：小浣熊肖恩

本文件是 `scripts/` 下全部第三方依赖的**唯一声明源**。新增依赖必须在此登记，
否则结构预检（REF002）会阻断上架。

---

## 一、随包内置的依赖（vendored）

| 模块 | 版本 | 许可 | 位置 | 是否必需 | 缺失后果 |
|---|---|---|---|---|---|
| `lunar_python` | 1.4.8 | MIT（Copyright 2020 6tail） | `<包根>/lunar_python/` | **必需** | 无法排盘，内核直接报错 |

`lunar_python` 是本技能的唯一权威历法事实源，负责公农历互转、四柱推定与藏干十神。
它不接受任何替代实现——替换即意味着事实层口径改变。

许可证原文见 `<包根>/LICENSE-lunar_python`。

安装元数据（METADATA / RECORD / WHEEL 等）位于 `<包根>/vendor/`。

### 导入方式

`canonical_engine.py` 自举挂载路径，同时兼容两种布局：

```python
for _p in (ROOT, ROOT/'vendor'):
    if _p.is_dir() and str(_p) not in sys.path:
        sys.path.insert(0,str(_p))
```

---

## 二、Python 标准库依赖

| 模块 | 用途 |
|---|---|
| `zoneinfo` | IANA 时区解析（Python 3.9+ 标准库，需系统时区数据库） |

---

## 三、可选依赖

| 模块 | 版本 | 许可 | 用途 | 缺失时行为 |
|---|---|---|---|---|
| `yaml` (PyYAML) | >=5.0 | MIT | 读取 `.yaml` 知识资产与配置 | 各模块内置最小解析器回退，功能降级但不中断 |

---

## 四、本地模块（不计入外部依赖）

`bazi_rules`、`canonical_engine`、`derive_facts`、`cache_key`、`safety_gate`、
`solar_terms`、`strength_analysis`、`router` 等均为包内模块，位于 `scripts/`。

---

## 五、外部引用登记

以下 URL 均为**数据来源登记**，用于溯源与口径核对，不含可执行外链：

| URL | 用途 | 性质 |
|---|---|---|
| https://json-schema.org/draft/2020-12/schema | JSON Schema 2020-12 规范，schemas/ 依据 | 规范引用 |
| https://www.hko.gov.hk/sc/gts/astronomy/Solar_Term.htm | 香港天文台二十四节气表，黄金基准比对源 | 权威数据源 |
| https://www.iana.org/time-zones | IANA 时区数据库，`zoneinfo` 依据 | 规范引用 |
| https://openstd.samr.gov.cn/ | 国家标准全文公开系统，术语口径核查 | 权威数据源 |

**声明**：本技能运行时不发起任何网络请求。上述 URL 仅用于人工溯源核对。

---

## 六、权限声明

| 权限 | 用途 | 边界 |
|---|---|---|
| `read` | 读取出生输入、知识资产、配置 | 仅包内路径 |
| `write` | 生成报告与缓存 | 缓存写系统临时目录，不写包内 |
| `execute` | 运行包内Python 脚本 | 仅 `scripts/` 下本技能脚本 |

**禁止**：读取用户主目录、私钥、凭据文件；发起网络请求；执行包外命令。

---

## 七、变更登记要求

新增或移除依赖时，必须同步更新：

1. 本文件的第一 / 三节
2. `SKILL.md` frontmatter 的 `dependencies`
3. `manifest.json` 的 `runtime.dependencies`
4. `CHANGELOG.md`

四处不一致将被结构预检或包审核阻断。
