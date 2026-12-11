# 依赖清单（Dependency Manifest）

作者：小浣熊肖恩  
用途：声明本技能包的全部外部依赖与包内模块来源，供 RACCOON REF002 等门禁核验。

## 运行时依赖

| 类型 | 名称 | 版本/来源 | 许可 | 用途 |
|---|---|---|---|---|
| 二进制 | python3 | ≥3.9 | 系统自带 | 运行入口与全部脚本 |
| 二进制 | node | 任意 LTS | 系统自带 | 驱动内嵌历法内核 |

## 外部来源（URL）

| URL | 用途 | 许可 | 版本 |
|---|---|---|---|
| https://github.com/6tail/lunar-typescript | 内嵌历法内核上游仓库 | MIT | 1.8.6 |
| https://openstd.samr.gov.cn/bzgk/std/newGbInfo?hcno=E107EA4DE9725EDF819F33C60A44B296 | GB/T 33661-2017 官方题录（工程基准来源） | 公开标准题录 | 2017 |
| https://www.hko.gov.hk/sc/gts/astronomy/Solar_Term.htm | 香港天文台 2026 节气分钟级数据（工程基准来源） | 公开资料 | 2026 |
| https://www.farmer.com.cn/2025/07/24/wap_99993220.html | 2025 闰六月日期报道（工程基准来源） | 权威媒体报道 | 2025 |

## 包内模块（非第三方导入）

`scripts/plugin_registry.py` 通过 `sys.path` 注入 `adapters/` 后导入以下模块，
三者均为本包自有代码，仅作插件契约占位实现，无外部依赖：

- `local_festival`（`adapters/local_festival.py`）：本地固定公历节日标签
- `multi_calendar`（`adapters/multi_calendar.py`）：佛道多历占位（无审校数据时不可用）
- `external_api`（`adapters/external_api.py`）：外部 API 占位（默认关闭，不发请求）

`scripts/` 内其余模块（`almanac_core`、`calendar_engines`、`decision_engine`、
`hour_engine`、`renderers`、`exporters`、`validate_package`、`pre_upload_audit`）
均为包内本地模块，仅使用 Python 标准库。

## 可选依赖（不进入分发包）

| 名称 | 版本 | 用途 | 状态 |
|---|---|---|---|
| skyfield | 1.54 | 可选第二内核 Lao Huangli 天文计算 | 未安装时第二内核 unavailable |
| jplephem | 2.24 | 同上 | 同上 |

可选第二内核源码仅保留在开发工作区，不进入分发包；正式包不自动安装依赖。

## 版本锁定

| 依赖 | 锁定方式 |
|---|---|
| lunar-typescript | 上游仓库 MIT，标识版本 1.8.6 source bundle，随包内嵌 |
| 工程基准 URL | 均为公开权威页面，基准快照已固化在 `knowledge/authoritative-baseline.json` |
| 可选 Python 依赖 | 版本号在 `_meta.json` 的 `optional_dependencies` 中显式锁定 |
