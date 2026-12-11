# 生肖星座运势专家包 · 交付说明

面向拿到这个包的人：想弄清它能做什么、怎么跑起来、哪里靠得住、哪里靠不住。

- 版本：3.1.0
- 作者：小浣熊肖恩
- 许可：MIT-0
- 子技能：1 个（`mysticism-zodiac-fortune`，v3.0.0 起为唯一入口）

---

## 1. 这是什么

一个**离线**的命理文案工具集。它把「西方星座 + 中国生肖 + 二十八星宿」三套符号体系
做成可查询、可渲染、可复现的运势生成器。

**它会做**：判断星座、算农历、映射星宿、生成五维运势卡与文案、渲染成
Markdown / JSON / 图片 / Excel、做相性矩阵与合盘。

**它不会做**：预测未来。运势文案取自预置词库与符号表，是文化符号与话术，
与真实预测能力无关。详见第 6 节。

**运行期零网络请求、零 API Key**。所有计算在本地完成。

### 1.1 v3.0.0 的破坏性变更：统一为单一入口

**v3.0.0 起统一为单一入口，原 6 个 slug 不再单独分发。**

v2.0.0 曾把本包拆成 6 个并列 slug（`daily-astro` / `horoscope-daily` /
`western-sun-signs` / `fortune-daily` / `aistro` / `star-mansion-master`），
由用户或模型自选。v3.0.0 把它们合并为一个入口
`mysticism-zodiac-fortune`，由包内的确定性路由器决定走哪条能力线。

需要知道三件事：

| 项 | v2.0.0 | v3.0.0 |
| --- | --- | --- |
| 可安装的 slug | 6 个，用户自选 | 1 个，用户直接用 |
| 选择责任 | 用户或模型自己判断该选哪个 | 包内路由器按意图判定 |
| 单独安装任一 slug 能否跑起来 | **不能**。6 个 zip 都不含引擎与知识库，单独装任一个都缺依赖 | 不适用，只有一个入口 |

**已经单独安装过那 6 个 slug 中任一个的用户**：请改装本入口包。
旧 slug 不再单独分发，也不会再收到更新。它们的能力全部在入口包内，
按能力线划分见第 4 节。

**为什么是破坏性变更而不是小版本递增**：版本号从 2.0.0 跳到 3.0.0 而非 2.x。
旧 slug 直接消失，属于分发契约的变更，按语义化版本必须走主版本号。

**合并前的原始出处已归档**：6 个 slug 分属 6 个不同的上游 ownerId，
合并后对外只有一个发布主体，包内无法再反查原始出处。原始 `_meta.json`
原件与授权说明见 `docs/upstream-meta/` 与 `docs/来源与授权.md`。

---

## 2. 安装与运行

### 2.1 环境要求

| 项 | 要求 | 说明 |
| --- | --- | --- |
| Python | >= 3.9 | 引擎层只用标准库，无第三方依赖 |
| 引擎层第三方依赖 | 无 | `engine/` 全部为纯标准库实现 |
| 渲染层可选依赖 | Pillow | 缺了只有竖版图片卡片（`render_card.py`）不可用 |
| 字体工具可选依赖 | fontTools | 仅 `build_font.py` 重建字体子集时需要 |
| Node.js | >= 18 | **C 线（西洋本命盘与行运）需要**，用于跑星历脚本 |

**C 线的 node 依赖已随包发布**：`circular-natal-horoscope-js` 与 `dayjs`
两个包（`engine/astro/node_modules/`，v3.5.0 起只带 12 个必需文件，约 0.9 MB）
已打进 zip，**解压即可出本命盘，无需另外执行 `npm install`**。
带的为什么是 12 个文件而不是整包，见 6.2.2。

A 线（星座运势）、B 线（二十八星宿）、D 线（推送编排）、E 线（交付物渲染）、
F 线（术语解释）不依赖 Node.js，纯 Python 实现，缺 Node 也照常工作。

### 2.2 可选依赖缺失时的行为

缺依赖**不会**让整个包不可用，各脚本的具体表现：

| 脚本 | 缺 Pillow | 缺 fontTools |
| --- | --- | --- |
| `tools/route_query.py` | 正常 | 正常 |
| `tools/selftest.py` | 正常 | 正常 |
| `tools/pack.py` | 正常 | 正常 |
| `render/scripts/render_text.py` | 正常（纯文本，无需绘图） | 正常 |
| `render/scripts/report_daily.py` | 正常（纯文本） | 正常 |
| `render/scripts/render_xlsx.py` | 正常（xlsx 写入器为包内自研，不依赖 openpyxl） | 正常 |
| `render/scripts/render_card.py` | 抛结构化错误 `RenderUnavailable`，提示 `pip install Pillow` | 正常 |
| `render/scripts/build_font.py` | 正常 | 无法重建字体子集；随包字体已内置，无需重建 |
| `render/scripts/font_check.py` | 缺字检查不可用 | 正常 |

随包已内置字体子集（`render/assets/fonts/`），**正常使用者不需要跑 `build_font.py`**。

### 2.3 安装位置

解压后把包目录放到任意位置即可，无需写入系统目录、无需注册。
所有脚本用**相对自身位置**解析包根，从任意工作目录调用都能跑。

```
mysticism-zodiac-fortune/          ← 解压出来的目录名，不带版本号
├── SKILL.md                       唯一常驻入口（路由判定 + 深度判定 + 红线）
├── references/                    六册能力文档 + 四份 template-*.md
├── manifest.json                包清单（slug、版本、入口 slug、路由声明）
├── engine/                       引擎层（纯标准库，零第三方依赖）
│   ├── scripts/            astro / lunar / fortune_engine / mansion_compat
│   │                             thermo / compliance_check / install
│   ├── data/               4 份数据表（见第 5 节）
│   └── astro/                    C 线星历脚本 + 随包 node 依赖（2 个包，见 2.1）
├── render/                       渲染层（Pillow / fontTools 可选）
│   ├── scripts/            render_text / report_daily / render_card
│   │                             render_xlsx / build_font / font_check
│   └── assets/              视觉系统配置 + 随包字体子集（232 KB）
├── knowledge/                    知识库：术语小抄、话术池、24 节气、12 星座速览
├── tools/                        路由、测试、打包、独立 QA（构建期工具）
├── data/                         运行时目录（profile.json 等）
├── docs/                         QA 报告、交付说明
├── config/                       包元数据
└── skillsets/                    技能集元数据（平台读技能元数据的入口之一）
```

`dist/` 是构建产物目录，v3.1.0 起**不随 zip 发布**，解压出来的包里没有它。

### 2.4 包根即技能根

`SKILL.md` 与 `references/` 直接位于包根，**没有** `skills/<slug>/` 这层
中间目录（v3.1.1 起解散）。这条形态是刻意选的：平台按「一个目录 +
该目录根有 SKILL.md」识别技能，已装的 198 个技能全部符合该形态。入口留在
`skills/<slug>/` 时，按「包根即技能」假设扫描的发布工具读不到入口，会判
`pack_gate: fail`。

带来的取舍如实记录在 2.5。

---

## 3. 命令入口

### 3.1 路由入口 `tools/route_query.py`

三入口路由器的统一 CLI。默认按关键词自动分流到 quick / topic / deep。

```bash
python3 tools/route_query.py "今天运势怎么样"
python3 tools/route_query.py "我 born 1990-06-15 想知道今天运势"
```

| 参数 | 取值 | 说明 |
| --- | --- | --- |
| `query` | 位置参数 | 用户查询原文 |
| `--entry` | `quick` / `topic` / `deep` | 强制入口（演示分流用）；缺省按关键词分类 |
| `--birthday` | `YYYY-MM-DD` 或 `农历1990年五月廿三` | 生日，支持公历与农历 |
| `--sign` | 星座 slug | 显式指定星座，如 `cancer` |
| `--period` | `daily` / `weekly` / `monthly` | 快问快答的周期 |
| `--date` | `YYYY-MM-DD` | 目标日期，缺省今天 |
| `--profile` | 路径 | 档案路径，缺省 `data/profile.json` |
| `--longitude` / `--latitude` | 浮点数 | 出生地坐标，供本命盘用 |
| `--plan-only` | 开关 | 只出路由计划与卡点判定，不执行 |
| `--self-check` | 开关 | 自证三入口分流与两个卡点，165 个用例 |

三个入口的分工：

| 入口 | 何时进| 产出 |
| --- | --- | --- |
| **quick**（快问快答） | 短句、时间范围明确（今天 / 本周） | 单星座速览卡，一屏读完 |
| **topic**（专题深读） | 指定主题：相性、本命年、跨体系 | 专题报告 + 相性矩阵 |
| **deep**（深度咨询） | 本命盘、行运、合盘 | 星历计算 + 多份报告 |

两个卡点：

- **卡点 1 · 公历生日**：首次查询时一次性收集，一次确认同时得出星座 + 生肖 + 星宿，
  写入 `data/profile.json`。后续查询直接读档，不再问。
- **卡点 2 · 误差标注**：遇到闰月外推、源表占位格等不确定情形时显式告知用户并请其确认，
  确认话术留痕在档案的 `notes` 字段。

`--plan-only` 可先看路由与卡点判定再决定是否执行：

```bash
python3 tools/route_query.py "我 born 1990-06-15 想知道今天运势" --plan-only
```

### 3.2 渲染脚本

四个脚本都在 `render/scripts/`，各自输出一种形态。

#### `render_text.py` — 单星座速览卡

```bash
python3 render/scripts/render_text.py --sign cancer --date 2026-04-11
python3 render/scripts/render_text.py --sign cancer --period weekly --format json
```

| 参数 | 说明 |
| --- | --- |
| `--sign` | **必填**，星座 slug，如 `cancer` |
| `--date` | `YYYY-MM-DD`，缺省今天 |
| `--period` | `daily` / `weekly` / `monthly`，缺省 `daily` |
| `--format` | `md` / `json`，缺省 `md` |
| `--out` | 输出文件；缺省打印到标准输出 |

#### `report_daily.py` — 纵览报告与相性矩阵

```bash
python3 render/scripts/report_daily.py --date 2026-04-11
python3 render/scripts/report_daily.py --date 2026-04-11 --sign cancer --days 7
```

| 参数 | 说明 |
| --- | --- |
| `--date` | `YYYY-MM-DD`，缺省今天 |
| `--sign` | 焦点星座 slug；**给了才出相性矩阵**，缺省只出12 星座总览 |
| `--days` | 纵览天数 1-31，缺省 1（单日详情） |
| `--format` | `md` / `json` |
| `--out` | 输出文件；缺省打印 |

#### `render_card.py` — 竖版图片卡片

```bash
python3 render/scripts/render_card.py --sign cancer --out dist/render
python3 render/scripts/render_card.py --all-signs
python3 render/scripts/render_card.py --self-check
```

| 参数 | 说明 |
| --- | --- |
| `--sign` | 星座 slug |
| `--all-signs` | 渲染 12 星座 |
| `--period` | `daily` / `weekly` / `monthly` |
| `--date` | `YYYY-MM-DD` |
| `--out` | 输出目录，缺省 `dist/render` |
| `--self-check` | 渲染层自检，含缺字门禁 |

**需要 Pillow**。缺字会直接判红，不会静默出豆腐块。

#### `render_xlsx.py` — Excel 工作簿

```bash
python3 render/scripts/render_xlsx.py --out dist/fortune-workbench.xlsx
```

| 参数 | 说明 |
| --- | --- |
| `--out` | **必填**，xlsx 输出路径 |
| `--date` | 示例行基准日期，缺省今天 |

xlsx 写入器是包内自研（`render/scripts/_xlsx.py`），**不依赖 openpyxl**。

### 3.3 推送渠道

> **本节命令已随 v3.0.0 合并失效，照着敲会得到「文件不存在」。**
> 下列 `skills/daily-astro/scripts/*.js` 属 v2.0.0 的 6 slug 形态，
> 随 M4 删除后包内已无对应脚本（全包实测：无 `push-toggle.js` /
> `make-draft.js` / `init_runtime.py`，也无任何推送实现文件）。
>
> **D 线目前只到编排口径与话术，无投递实现代码。** 装上本包**不会**自动
> 推送，也不会定时发送任何消息。渠道能力表与凭据规则仍然有效，用于回答
> 「能不能发到某个渠道」这类问题；`references/capability-push.md` 记录的
> 是口径与规则，该册内的命令同样已失效。
>
> **凭据环境变量表：包内无代码消费方。** 下表的 `DAILY_ASTRO_*` 变量名
> 沿用自 v2.0.0 的 `daily-astro` slug。实测全包**没有任何代码读取这些变量**
> （`os.environ` / `getenv` 在包内零命中）。按表设置环境变量**不会有任何效果**，
> 这一条比命令失效更隐蔽，故在此写明。凭据规则本身仍有效：将来若接入投递
> 实现，凭据一律走环境变量，不硬编码、不落盘、不回显。

渠道的**投递能力并不同质**，分两类：

| 渠道 | 名称 | 投递形态 | 说明 |
| --- | --- | --- | --- |
| `telegram` | Telegram | webhook | 宿主直发 |
| `feishu` | 飞书 | webhook | 宿主直发 |
| `slack` | Slack | webhook | 宿主直发 |
| `discord` | Discord | webhook | 宿主直发 |
| `wecom` | 企业微信 | webhook | 群机器人地址，宿主直发 |
| `wechat_mp` | 微信公众号 | **draft** | 无 webhook 入站地址，只生成待发布草稿 |
| `weibo` | 微博 | **draft** | 无 webhook 入站地址，只生成待发布草稿 |

**公众号与微博为什么不能直发**：两个平台都没有 webhook 入站地址，发布必须走各自的
开放接口，且都受资质与配额约束。

- 公众号：群发需 access_token + 图文素材上传 + 群发接口，要求账号具备相应认证资质；
  群发次数受平台配额限制，图文须经审核。
- 微博：发布走 `statuses/update`，需要用户授权的 access_token；该 token 会过期，
  单账号发布频次受风控限制。

因此本包对这两个渠道**不假装能发**，改为到点生成**待发布草稿**：

```bash
node skills/daily-astro/scripts/make-draft.js wechat_mp <userId> morning
node skills/daily-astro/scripts/make-draft.js weibo <userId> evening
```

产物落盘到 `skills/daily-astro/data/drafts/<渠道>/`，含 `.md` 正文与 `.json` 元信息，
用户复制到平台后台手动发布。

**凭据处理（硬要求）**：所有 token / secret / webhook 地址一律走环境变量，
本包不硬编码、不存储、不读取其值。开启推送前会检查所需变量是否已设置，
**缺失即指名报错并拒绝开启**，不静默降级。检查只看变量在不在，从不回显值。

| 渠道 | 环境变量 |
| --- | --- |
| `telegram` | `DAILY_ASTRO_TELEGRAM_BOT_TOKEN` |
| `feishu` | `DAILY_ASTRO_FEISHU_WEBHOOK_URL` |
| `slack` | `DAILY_ASTRO_SLACK_WEBHOOK_URL` |
| `discord` | `DAILY_ASTRO_DISCORD_WEBHOOK_URL` |
| `wecom` | `DAILY_ASTRO_WECOM_WEBHOOK_URL` |
| `wechat_mp` | `DAILY_ASTRO_WECHAT_MP_APP_ID`、`DAILY_ASTRO_WECHAT_MP_APP_SECRET` |
| `weibo` | `DAILY_ASTRO_WEIBO_ACCESS_TOKEN` |

运行时目录初始化：

```bash
python3 skills/daily-astro/scripts/init_runtime.py          # 建目录 + 写占位说明（幂等）
python3 skills/daily-astro/scripts/init_runtime.py --check  # 只体检不落盘
```

### 3.4 构建期自检工具

| 命令 | 作用 |
| --- | --- |
| `python3 tools/selftest.py` | 17 道门禁全量回归（730 天 × 12 星座 = 8760 张卡，约 1.1 秒） |
| `python3 tools/selftest.py --self-verify` | 变异测试：注入 41 处缺陷，验证门禁能抓住（35 条必须有效，6 条为已登记的已知缺口） |
| `python3 tools/route_query.py --self-check` | 三入口分流与两个卡点自证 |
| `python3 tools/pack.py --check-only` | 只做卫生检查，不产出 zip |
| `python3 tools/pack.py --self-check` | 打包门禁自证（frontmatter YAML + 禁用词 + 个人数据，共 47 用例） |
| `python3 tools/qa_independent_check.py` | 独立 QA 基准，扫描全包 |
| `python3 tools/crosscheck.py` | 农历交叉核对 |
| `python3 engine/scripts/install.py` | Node 依赖的**手动**安装与自验。**正常使用无需运行**，C 线所需的两个依赖已随包发布（见 2.1）；需要固定依赖版本或依赖被破坏时用它 |

> 独立 QA 脚本会扫 100+ 文件，耗时约 2 分钟。请把它输出重定向到文件再解析，
> 不要指望前台一次跑完。

---

## 4. 六条能力线

v3.0.0 起本包只有**一个入口**（`mysticism-zodiac-fortune`）。用户不需要选技能，
包内的确定性路由器按意图判定走哪条线。

| 线 | 名称 | 负责 | 什么时候走它 |
| --- | --- | --- | --- |
| **A** | 星座运势 | 十二星座与生肖的融合运势。任意日期、任意周期（当日 / 本周 / 本月 / 流年），五维度分数、幸运色数字时段、12 星座日报与相性速配 | 用户只说「运势」，或问的是星座与生肖的综合解读 |
| **B** | 二十八宿 | 中国二十八星宿。查宿、28 宿人格画像、星宿合盘（756 组矩阵查表） | 用户问星宿、二十八宿、命之星，或要星宿合盘配对 |
| **C** | 本命盘与行运 | 西洋本命盘。行星落座、十二宫、上升星座、逆行、月相、行运。需出生日期 + 时间 + 地点坐标，调 Node 脚本算真实星历 | 用户要看本命盘 / 上升星座 / 宫位 / 行运 / 合盘 / 月相 |
| **D** | 每日推送 | 每日定时推送编排。早 08:00 十二星座运势，晚 21:00 明日预告，7 个渠道各自能力不同 | 用户要「每天推给我」，而不是当场查一次 |
| **E** | 交付物（修饰符） | 竖版 1080×1920 分享卡 PNG、12 星座日报、Excel 五表对照 | 用户要「图」「表」「导出」等交付物。**叠加在主线上**，本身不是独立能力 |
| **F** | 术语解释（修饰符） | 元素、形态、宫主星、宿曜经、五行生克等词条，含英文原名与常见误解澄清 | 用户问「什么是…」。**叠加在主线上**，本身不是独立能力 |

另有两档不产出内容的判定：

| 档 | 什么时候进 | 产物 |
| --- | --- | --- |
| 拒答档 | 命中其它命理体系（八字 / 紫微 / 塔罗 / 风水 / 姓名学）、投资与医疗（股票涨跌 / 疾病诊断），或问软件推荐 | 边界说明，不调用任何引擎。投资与医疗属合规红线 |
| 无命中 | 没有任何能力线命中 | 追问话术 + 各线一句话示例。**不兜底成星座运势** |

### 4.1 为什么不用再「选技能」

v2.0.0 的 6 个 slug 需要用户或模型自己判断该选哪个。实测这层判断并不可靠：
概念类问句（「上升星座是什么」「宫位怎么看」「月相如何」）大量落到最浅的一档，
越界体系的问句 16 条负例**全部误接**，其中「今天股票会涨吗」会输出一张星座卡，
用运势暗示涨跌，属合规问题。

合并成单入口后，判定权收进代码，可测、可回归：

```bash
python3 tools/route_query.py --self-check    # 165 条用例，含正例、负例、追问档
python3 tools/route_query.py "<问句>" --plan-only   # 只看路由计划，不执行
```

**路由判据的单一来源是 `tools/route_query.py`**。入口 `SKILL.md` 与
`skillsets/` 都不重复列关键词表，两者冲突时以代码为准。

---

## 5. 数据与运行

### 5.1 数据来源

全部 4 份数据表都在 `engine/data/`，随包发布，可直接读：

| 文件 | 内容 | 来源与口径 |
| --- | --- | --- |
| `birthday-mapping.json` | 30 农历月 × 12 星座 = 360 格生日 → 星座 + 星宿映射 | 引用 `star-mansion-master` 的源表（BC-12：数据不得改动，仅引用）。360 格中 358 格有效，2 格为源表 `—` 占位 |
| `mansion-matrix.json` | 二十八星宿 756 组相性矩阵（荣亲 / 友衰 / 安坏 / 危成 / 业胎） | 由 `engine/scripts/mansion_compat.py` 按「三九法短弧一次查表 + 反转轨道」生成。回归锚点：角 × 亢 = 近荣亲 |
| `solar-terms.json` | 1900-2100 共 201 年、24 节气 | Meeus ch.25 太阳视黄经 + 牛顿迭代定气。时刻误差 < 10 分钟。**仅供审计**，运行期实时求解 |
| `compliance-words.json` | 合规词表（hard 阻断词 / soft 柔化词） | 构建流程与渲染层共同消费，零豁免 |

知识库在 `knowledge/`：

| 文件 | 内容 |
| --- | --- |
| `glossary.md` | 术语小抄，698 行，术语 + 白话解释 |
| `quotes.json` | 话术池，1195 条 |
| `solar-terms.md` | 24 节气说明 |
| `signs/*.md` | 12 星座速览，口径已与 12 宫速览对齐 |

### 5.2 `data/profile.json` 的作用

统一用户档案，位于运行时目录 `data/`。三入口路由器的卡点 1 写入它。

| 字段 | 含义 | 填写方 |
| --- | --- | --- |
| `birthday` | 公历生日 `YYYY-MM-DD`（解析后的规范值） | 卡点 1 |
| `birthdayInput` | 用户原始入参（公历或农历原话，便于追溯） | 卡点 1 |
| `birthTime` | 出生时间 `HH:MM`（缺省 12:00，精度下降） | 用户补充 |
| `birthPlace` | 出生地（深度咨询星历脚本入参） | 用户补充 |
| `sign` / `signCn` | 星座 slug / 中文名 | 卡点 1 派生 |
| `animal` | 生肖 | 卡点 1 派生 |
| `mansion` | 本命星宿 | 卡点 1 派生 |
| `lunar` | 农历生日短标签（如「闰四月十五」） | 卡点 1 派生 |
| `collectedAt` | 首次收集时间（ISO8601） | 卡点 1 |
| `notes` | 误差标注列表（闰月外推、占位格等确认话术留痕） | 卡点 2 |

**随包只发全字段占位模板，不发真实档案。** 这是刻意的：早期版本把一份含真实生日、
属相、推送频道的示例档案打进 zip，��户安装后若未覆写，技能会把它误当成真实数据，
既泄漏档案内容，也会让首次对话跳过「问用户生日」这一步。现改为全字段 `（待填写，…）`，
占位符同时满足打包门禁的个人数据判据。

### 5.3 首次查询为什么要生日

因为一次生日能同时确定三件事，缺任何一件都会让结果退化成泛泛之谈：

| 缺生日会怎样 | 补上生日后 |
| --- | --- |
| 星座靠猜 | 星座由公历日期经固定算法判定，可用公开万年历交叉验证 |
| 生肖完全无从谈起 | 生肖由农历年推出 |
| 星宿要另查一轮 | 星宿与星座同源于生日映射表，一次查全 |
| 五维分数只能给通用池 | 五维分数按「星座 × 星座」锚点分档 |
| 相性矩阵无焦点星座 | 焦点星座确定后可出相性矩阵 |

所以卡点 1 设计成**一次确认拿全三项**，而不是分三轮追问。

---

## 6. 已知限制

如实列出，不做美化。

### 6.1 农历闰月与源表占位格

`birthday-mapping.json` 的 360 格里，有 2 格是源表的 `—` 占位格：
**二月三十** 与**闰二月廿九**（2023-03-21 与 2023-04-19 各1 天）。

处理方式：

- 引擎**不补算**这两格（BC-12铁律：数据不得改动）；
- 返回契约完整，零候选时明确给出成因判定，不静默返回空；
- 引擎对闰月已做同源外推，因此这两格与外推结果的**判定标准不完全一致**。
  源表的种子循环（奎 → 胃）隐含「二月有 30 天」，与源表自身标占位互相矛盾。

后续改进方向（P1）：按 PRD §3.4「标注误差 + 显式确认」补齐能力。

### 6.2 本命盘星历计算的精度依赖

C 线（西洋本命盘与行运）需要**出生时间**与**出生地点**：

| 情况 | 影响 |
| --- | --- |
| 出生时间缺失 | 缺省按 12:00 推算。上升星座与宫位对时间敏感，12:00 与实际出生时间可能跨宫位，**精度下降且已标注** |
| 出生地点缺失 | 无法定坐标，星历计算精度下降，同样标注 |

星历结果属「计算型 · 高」置信度（有算法、可用公开万年历交叉验证），
但**输入不完整时，输入侧的误差会传导进结果**。看到 `birthTime` 为占位值时，
请把本命盘结论当作粗判。

### 6.2.1 C 线的运行环境边界

C 线（西洋本命盘与行运）依赖 `engine/astro/horoscope.mjs`，运行时需要 Node.js。
**Node.js 必须有，依赖包已随包走**，这两件事要分开看：

| 情形 | 表现 |
| --- | --- |
| Node.js 已装（>= 18） | 随包依赖直接可用，解压即出本命盘 |
| 未装 Node.js | C 线**如实降级**，`degraded` 为 true，`degradedReason` 写明 `node 不可用：星历脚本无法执行`，并提示先装 Node.js |
| 手动 `npm install` 失败，或 `node_modules` 被删 | `degradedReason` 写明 `node 依赖缺失：<包名>`，并指向 `engine/astro/` 下执行 `npm install` |

**降级不会静默编造天文数据**：拿不到星历时给的是带 `degraded` 标记的降级报告，
不会伪装成一份看起来完整、数据却缺的「深度报告」。一份降级报告仍比一份
看起来完整但数据是编的报告诚实。

未装 Node 时受影响的只有 C 线。A 线、B 线、D 线、E 线、F 线不依赖 Node，
纯 Python 实现，照常工作。

若本命盘类问题全部走降级路径，按上表两行依次排查：先确认运行环境有 Node.js，
再确认 `engine/astro/node_modules/` 下那 12 个必需文件还在（清单见 6.2.2）。

### 6.2.2 随包依赖是 12 个文件，不是整个 node_modules（v3.5.0）

**平台约束**：SkillHub 单次上传的文件数上限是 **200**。v3.4.0 的 zip 实测
**585** 个条目，超限近 3 倍，直接传不上去。超出的部分全在
`engine/astro/node_modules/`：那里有 472 个文件，而 C 线实际只调用其中 4 个。

**成因**：v3.1.0 起打包器对 node_modules 用的是「目录级白名单」，把
`dayjs` 与 `circular-natal-horoscope-js` 两个包**整包放行**。当时这么写是
为了让 C 线不至于缺依赖降级，但放行粒度太粗，把两个包的全部附属文件
一起带进了包。

**v3.5.0 的处理**：按代码实际用量裁到 12 个文件，白名单从「包目录」
收到「单个文件」。

| 类别 | 文件 | 为什么保留 |
| --- | --- | --- |
| 运行必需 | `circular-natal-horoscope-js/dist/index.js` | C 线的星历计算本体（796 KB，webpack 自包含 bundle） |
| 运行必需 | `circular-natal-horoscope-js/package.json` | `main` 指向 `dist/index`，缺它 node 解析不到入口 |
| 运行必需 | `dayjs/dayjs.min.js` | `horoscope.mjs` 用它把生日字符串转成年月日时分秒 |
| 运行必需 | `dayjs/package.json` | `main` 指向 `dayjs.min.js` |
| 合规必需 | `dayjs/LICENSE`（MIT） | 分发第三方代码须随带协议原文 |
| 合规必需 | `circular-natal-horoscope-js/LICENSE`（Unlicense） | 同上 |
| 合规必需 | `moment/LICENSE`、`moment-timezone/LICENSE`（均 MIT） | 两个包的实现已内联进 circular 的 bundle，分发 bundle 就得带上它们的协议原文 |
| 说明 | `dayjs/README.md`、`dayjs/CHANGELOG.md`、`dayjs/.editorconfig`、`circular-natal-horoscope-js/README.md` | 合计不到 100 KB，留着能查到依赖版本与用法 |

**裁掉了什么、共 1032 个文件**：

| 位置 | 文件数 | 依据 |
| --- | --- | --- |
| `dayjs/locale/` | 145 | 代码零 locale 调用 |
| `dayjs/plugin/` | 74 | 代码零 plugin 调用 |
| `dayjs/esm/` | 224 | `dayjs/package.json` 的 `module` 字段为空，node 走 CJS 的 `main`，ESM 目录无用 |
| `dayjs/index.d.ts`、`dayjs/locale.json` | 2 | TypeScript 类型产物与 locale 数据表，运行时都不读 |
| `circular-natal-horoscope-js/dist/types/` | 17 | `.d.ts` 是开发期类型声明，运行时不需要 |
| `moment/`（保留 LICENSE） | 538 | 运行时无人引用，实现已内联进 circular 的 bundle |
| `moment-timezone/`（保留 LICENSE） | 21 | 同上 |
| `tz-lookup/` | 10 | 实现未出现在 bundle 内（特征串命中 0 次），整体删除 |
| `.package-lock.json` | 1 | npm 内部记账文件，不进包 |

**依据不是按包名猜，是逐条实测的**：

- `engine/astro/horoscope.mjs` 全文只有两处 `dayjs`：第 13 行
  `import dayjs from "dayjs"`、第 40 行 `const d = dayjs(birthDate);`。
  没有 `.extend()`、没有 `locale()`，所以 plugin 与 locale 都不会被加载。
- `circular-natal-horoscope-js/dist/index.js` 里 `require("moment")`、
  `require("moment-timezone")`、`require("tz-lookup")` 的出现次数**都是 0**，
  说明它是自包含 bundle；而 `momentProperties`、`moment-timezone`、
  `America/New_York` 三个特征串都能在 bundle 里找到，说明 moment 系的实现
  确实已经内联进去了。`tz-lookup` 则一条都找不到，所以那个包整体删掉。

**验证方式（这是精简的正当性依据）**：拿 v3.4.0 的原件与本轮精简后的包，
各跑 6 组日期与经纬度的本命盘，`horoscope.mjs` 的 stdout **逐字节比对**：

| 日期时间 | 经度 / 纬度 | 半球 | 精简后 md5 | 与原件一致 |
| --- | --- | --- | --- | --- |
| 1990-06-15 08:30 | 116.4 / 39.9 | 北 / 东 | `c8eadbd3…` | 一致 |
| 1975-12-31 23:10 | -0.13 / 51.5 | 北 / 西 | `4988b352…` | 一致 |
| 2000-01-01 06:05 | -74.0 / 40.7 | 北 / 西 | `60435110…` | 一致 |
| 1960-07-20 12:00 | 139.7 / 35.7 | 北 / 东 | `0319f9c0…` | 一致 |
| 1985-03-03 14:20 | 151.2 / -33.87 | 南 / 东 | `366410ac…` | 一致 |
| 1978-09-09 03:45 | -58.4 / -34.6 | 南 / 西 | `76b4ea92…` | 一致 |

六组全部逐字节相同（`diff -r` 无输出），行星落座、宫位、逆行标记、
`chartData` 的小数位一字不差。也就是说：裁掉的 1032 个文件对 C 线的输出
**没有任何影响**。

**结果**：zip 条目数从 585 降到 125（上限 200，余量 75）。

**将来的扩展方式**：若某天需要用到 dayjs 的某个 plugin 或 locale，
不要在包内手写实现，也不要把整个包塞回来。正确做法是：

1. 在 `engine/astro/` 下 `npm install dayjs`，取回需要的文件；
2. 把取回的文件逐个加进 `tools/pack.py` 的 `RUNTIME_NODE_MODULE_FILES` 与
   `tools/selftest.py` 的 `SPEC_DIST_NODE_MODULE_FILES`（两处各写一份，
   故意不互相 import，避免一处改动同时放宽门禁）；
3. 重算 zip 条目数。门禁 22 会盯着 200 这个上限，超出即判红。

**为什么这个上限要由门禁守**：条目膨胀是「只增不减」的退化，它不会让任何
引用落空，也不会让依赖缺失，所以门禁 16（引用路径在不在）与门禁 17
（依赖在不在）在膨胀时**只会更容易通过**。平台上限是外部约束，必须有一条
专门判据盯住，不能靠人工记得。门禁 22 的判据钉在常量
`SPEC_MAX_PACKAGE_FILES = 200` 上，不从打包器读，避免被测实现自己定义判据。

### 6.3 出生地不在内置坐标表时不猜测

星历脚本要求经纬度入参。包内只内置四个常见城市（北京 / 上海 / 纽约 / 伦敦）。
**出生地不在内置表时，技能会显式询问用户坐标，不做地理猜测，也不做按经度就近匹配。**

同理，本命盘所需的上升星座、宫位等高阶概念，入口 SKILL.md 明确要求
在缺少出生时间与地点时向用户说明这一点。

### 6.4 随包字体是子集

`render/assets/fonts/MysticFortuneSans-Regular.ttf`（232 KB）是 Noto Sans SC
的**子集**，只含本包文案实际用到的字形。

后果：

- 用它渲染本包产出的文案，缺字为零（缺字由门禁 10 与 `render_card.py` 的缺字检查兜住）；
- **若自行改了文案且引入子集外的字**，可能出现缺字。改文案后请跑
  `python3 render/scripts/font_check.py` 确认；
- 需要完整字形时用 `build_font.py` 重建（需要 fontTools）。

授权：SIL Open Font License 1.1，见 `render/assets/fonts/LICENSE.txt`。

### 6.4.1 RACCOON S7 判红（已知且已接受的取舍）

对包根跑 RACCOON 评测（`raccoon_precheck.py`）时，**S7 会判红**。
如实记录在此，不隐瞒。

**判红原因。** S7 的判据是「包内文件相对包根的深度不超过 1」，即只允许
`根/文件` 与 `根/一级子目录/文件` 两层。本包是**含引擎的工程化技能**，
`engine/scripts/fortune_engine.py`、`knowledge/signs/aries.md`、
`render/scripts/render_card.py` 都在第二层，因此必然超限。实测判红原文：

```
S7: directory depth exceeds 1 for N file(s): docs/upstream-meta/...,
engine/scripts/fortune_engine.py, ...
```

**为什么接受。** S7 假设「技能目录 = 扁平文档目录」，而本包是
「技能目录 = 含引擎、知识库、渲染层的完整包」。两者是不同形态，S7 只
覆盖前者。实测同一套判据下，平台已装技能里有 **15 个**同样超S7
（含用于审计技能本身的 `skill-creator-optimized-pro`，20 个深文件），
它们正常使用。S7 是 RACCOON 这套评测体系的严判据，不是平台的硬约束。

**为什么不摊平硬凑。** 逐层实测过，剔掉 `node_modules`、`docs/`、`render/`
之后 S7 **依然判红**（仍余 27 个超限文件，全在 `engine/` 与 `knowledge/`）。
而随包发布的两个 npm 依赖（`circular-natal-horoscope-js`、`dayjs`）
内部结构由它们自己的 `package.json` 的 `main` 字段决定，本包无权改写，
拍平会让 C 线（西洋本命盘）跑不起来。摊平会破坏已通过的其他门禁，
换来的只是一个评测指标变绿，不值。

**结论**：S7 红是形态差异的如实反映，不是缺陷。本包自身的 17 道门禁
与 `validate-skill.py` 的 `pack_gate` 均为pass。

### 6.5 运势文案不具备预测能力

这是最需要讲清的一条。

运势文案、建议、幸运色 / 数字 / 方位，取自预置词库与符号表。
它们是**文化符号与话术**，与真实预测能力无关。分数 1-5 的外观
（数字、星级、五维并排）容易让人误以为存在预测效力。

引擎对该级内容的置信度定义里，「与真实预测能力无关」这句是**硬要求**：
必须原样出现在给用户的文本里，不能删。

### 6.6 推送渠道的能力差异

**先说边界：D 线只到编排口径与话术，包内无投递实现代码**（见 3.3）。
下表是渠道侧的**设计口径**，用于回答「某个渠道能不能发」，
不代表装上本包就能自动推送。

7 个渠道的投递能力**不等价**：

| 渠道 | 设计口径上的能力 |
| --- | --- |
| telegram / 飞书 / Slack / Discord | 有 webhook 入站地址，设计上可直发 |
| 企业微信 | 群机器人地址，设计上可直发 |
| 公众号 / 微博 | **没有 webhook 入站地址**。设计上只生成待发布草稿，不假装能发 |

被问「能不能帮我发到公众号」时如实说明这一点，不要含糊过去。

凭据规则（三条硬约束，缺一不可）：所有渠道的 token、secret、webhook
地址一律走环境变量，**不硬编码、不落盘、不回显**；开启推送前检查所需变量，
未设置就指名报错并拒绝开启，不静默降级成「假装开启成功」。这三条是**规则**，
当前无代码执行；表中变量名亦无代码消费方，见 3.3。

### 6.7 其他

| 限制 | 说明 |
| --- | --- |
| 门禁 4 存在已知覆盖缺口 | `selftest.py --self-verify` 的 5 条诊断变异（抽掉不撞句①③、话题②④、单层兜底、同档正文全同）当前**不被任何门禁拦住**。这5 条是已登记的已知缺口，不参与「变异必须有效」的判定 |
| 门禁只覆盖内容质量，不覆盖路由 | 17 道门禁全部只吃引擎产物，对 `route_query.py` **零引用**。把 `classify_entry` 篡改成永远返回 `deep`，17 道门禁仍全绿。**路由的唯一验证链是 `route_query.py --self-check`**，两者不可互相替代 |
| 门禁 13 是空壳检测器 | 第 13 道门禁判据只有行数。分册与模板的内容质量由各册开头的「出处映射」自证，那部分不在门禁判据内 |
| 路由判据单一来源在代码 | `route_query.py` 是唯一事实源。改判据只改它，改完必须跑 `--self-check`；入口 SKILL.md 与 `skillsets/` 不重复列关键词表 |
| 太阳黄经时刻误差 | < 10 分钟（`solar-terms.json` 的 `precisionNote`）。仅供审计，运行期实时求解 |
| 星座交界日 | 交界日当天返回**双候选**，不替用户二选一 |
| 运行期无网络 | 所有计算本地完成，不发任何请求；但也因此**拿不到实时外部数据**（如实时星历 API、汇率） |

---

## 7. 免责声明

### 7.1 分级置信度

引擎对每张卡的每个字段标注置信度，**分三级并存，不做统一声明**。
统一声明等于没说：用户要么以为整张卡都可信，要么以为整张卡都不可信，
两个都是错的，且前者会让真正可信的部分（星座判定）被误信。

| 级别 | 档位 | 适用内容 | 依据 | 边界 |
| --- | --- | --- | --- | --- |
| **计算型** | 高 | 农历日期、星宿映射、星座判定、命宫落座、本命年干支 | 算法确定性输出，由公历日期经固定算法推出，同输入必得同结果，可用公开万年历交叉验证 | 仅描述历法与星座事实本身，**不含对未来的预判** |
| **解读型** | 中 | 五维分数、档案解读、相性评分 | 规则库与知识库映射，由日期锚点与星座档案按既定规则推导，**不是天文观测或统计预测** | 仅描述规则映射结果，**不构成对个人处境的判断依据** |
| **流年** | 低 | 运势文案、每日建议、幸运色 / 数字 / 方位 | **本质是文化符号与话术库**，与真实预测能力无关 | 仅供文化参考与娱乐，**请勿据此做出任何决策** |

标注粒度：

- **整卡级**：三级逐项说明，缺一不可。只标一级等于没标；
- **维度级**：逐字段标注，维度自身取**最低**（最不可信）的那一档。
  一个维度里分数是解读型、文案是流年，故整体按流年计；
  维度上带提示：分数不代表预测效力。

标注级别与内容类型的对应表是标注的**唯一事实来源**。
把流年内容（`fortuneText`）标成计算型（`computed`）会被门禁 11 判红，
因为那是把话术吹成了算法。

### 7.2 使用边界

- 本包输出**仅供娱乐与文化参考，不构成专业建议**；
- 星座与生肖是**文化符号**，不是科学分类。它们没有因果效力；
- 五维分数**没有预测效力**，请勿用它做决策依据；
- 健康、财运、事业等维度的文案**不构成医疗、财务、法律或投资建议**；
- 涉及上述领域，请咨询有资质的专业人士。

### 7.3 数据与隐私

- 运行期**零网络请求**，不采集、不上传任何数据；
- 用户档案只落在本地 `data/profile.json`，不进 zip；
- 包内**不含任何真实用户档案**，随包档案全字段为占位符；
- 推送渠道的凭据走环境变量或包外配置，**不写进包内任何文件**。

### 7.4 授权

- 代码与文案：MIT-0，作者 小浣熊肖恩；
- 随包字体：SIL Open Font License 1.1，见 `render/assets/fonts/LICENSE.txt`。

---

## 8. 出问题先看哪里

先判断问题出在哪一层，再按表排查。**引擎层、路由层、文档层是三个独立子系统，
各自的验证工具互不替代**：门禁全绿不代表路由判对，路由自证全绿不代表文档索引没悬空。

| 层 | 现象 | 先查 |
| --- | --- | --- |
| 文档 | 模型按入口索引去读扑空 | `python3 tools/selftest.py` 第 13 道门禁（入口行数 + 六册 + 四份模板的齐备与非空壳） |
| 路由 | 走错能力线、该拒答却硬答、该追问却兜底 | `python3 tools/route_query.py --self-check`（165 条用例，含正例、负例、追问档）。这是路由的**唯一**验证链 |
| 路由 | 想看某句具体怎么判 | `python3 tools/route_query.py "<问句>" --plan-only` |
| 引擎 | 卡上出现方框、缺字 | `python3 render/scripts/font_check.py`；子集外字形见 6.4 |
| 引擎 | 图片卡片报 `RenderUnavailable` | 缺 Pillow，见 2.2 |
| 引擎 | 农历转换结果对不上 | `python3 tools/crosscheck.py`；源表占位格见 6.1 |
| 引擎 | 想校验引擎产物质量 | `python3 tools/selftest.py`（17 道门禁）|
| 门禁 | 想验证门禁本身有效 | `python3 tools/selftest.py --self-verify`（变异用例含 6.7 所列的已知缺口）|
| 打包 | 打包被拦 | `python3 tools/pack.py --check-only`，错误码见 `PackError` |
| 打包 | 想知道包有没有夹带垃圾 | `python3 tools/pack.py` 的 `zipAudit` 段 |

### 8.1 v2.0.0 用户迁移到 v3.0.0

| 旧用法 | v3.0.0 怎么做 |
| --- | --- |
| 装 `horoscope-daily` 取十二星座运势 | 装入口包，走 A 线 |
| 装 `fortune-daily` 取星座 × 生肖融合 | 装入口包，走 A 线（融合是 A 线的默认口径） |
| 装 `star-mansion-master` 取星宿 | 装入口包，走 B 线 |
| 装 `aistro` 取本命盘 / 行运 / 合盘 / 月相 | 装入口包，走 C 线 |
| 装 `daily-astro` 做定时推送 | 装入口包，走 D 线。渠道能力差异见 6.6 |
| 装 `western-sun-signs` 取纯太阳星座口径 | 装入口包。元素与形态口径已并入 A 线与 `knowledge/glossary.md` |
| 按旧 slug 名找能力 | 看第 4 节的能力线表 |