# dsh-xiangdao

DeepSeek Harness（DSH）插件：把 **司香 · 香道历法用香方案智能体** 装进 DSH，提供六个模型可调用的工具。

司香把八字、紫微斗数、黄历择吉、易经起卦、生肖星座与中式香六个技能包合成一条链路：输入出生信息与用香日期，输出品种、方式、器具、流程四要素齐全的用香方案。内核是 Python，只用标准库；本插件是它的 DSH 适配层。

插件是自包含的：Python 内核与六个技能包都在包里，装上即可用，不需要再指定任何本地路径。

> 所有输出是传统文化与用香参考，不构成医疗、法律、投资建议。

## 工具

| 工具 | 用途 | 必填参数 |
|---|---|---|
| `xiangdao_chat` | 对话式渐进解读，一次传一句用户原话 | `message` |
| `xiangdao_plan` | 一次性用香方案 | `birth_datetime`、`use_date`、`scene`、`consent` |
| `xiangdao_report` | 把报告编号换成 Markdown 或 HTML 全文 | `report_id` |
| `xiangdao_date_select` | 择吉：区间内挑适合用香的日子（最长 60 天） | `start`、`end` |
| `xiangdao_capabilities` | 能力清单、触发词与所需信息 | 无 |
| `xiangdao_doctor` | 环境自检：逐项返回缺什么、怎么补 | 无 |

`xiangdao_chat` 的用法：首次调用 `session_id` 留空，之后把返回的 `session_id` 原样回传。返回的 `replies` 里 `kind` 为 `stage` 的卡片含 `digest`（通俗解读）与 `items`（依据），照原文讲给用户，不要改数字。六节讲完后返回 `report_id`，交给 `xiangdao_report` 导出。

默认开启自动会话（`autoSession: true`）：同一对话内不传 `session_id` 也会沿用上一轮会话；用户明确要重来时传 `new_session: true`。

## 前置条件

| 项 | 说明 |
|---|---|
| DSH | `>=0.2.1-rc.5 <0.3.0`。已在 0.2.2-rc.5（桌面端自带 CLI）实测 |
| Node | 22.19+ 或 24+（DSH 自身要求） |
| Python | 3.10 及以上，只用标准库 |
| Node（内核侧） | 紫微与星座本命盘需要；DSH 桌面端若未把 `node` 放进 PATH，需显式配置 `nodePath` |

包内已含：

- `vendor/kernel/`：Python 内核（`xiangdao/` 与 `content/`，约 0.5 MB）
- `vendor/skills/`：六个技能包及其运行期依赖（约 23 MB，2708 个文件）

## 安装

```bash
# GitHub（SkillHub 插件广场的安装方式，会锁定到具体 commit）
dsh plugin --profile <profile> add github:ShawnLiangMC/dsh-xiangdao#<commit>

# tarball（不需要构建授权）
dsh plugin --profile <profile> add ./dsh-xiangdao-0.2.1.tgz

# 本地目录（本机开发）
dsh plugin --profile <profile> add /绝对路径/dsh-xiangdao
```

仓库自带 `vendor/`，从 GitHub 安装同样不需要构建授权（包里没有 `prepare` 脚本），也不需要再配置任何路径。

安装后重启对应的 DSH 进程。验证配置层是否生效：

```bash
dsh --profile <profile> --dump-config | grep -A3 xiangdao
```

排查启动问题时设置 `XIANGDAO_DEBUG=1`，插件会在加载阶段做一次真实握手并打印内核工具清单。

卸载：`dsh plugin --profile <profile> remove dsh-xiangdao`。本插件的 `cordis.patch.yml` 只插入一行，卸载即干净移除。

## 配置

默认不需要任何配置。要覆盖默认行为时，在自己的 profile 里按 `id` 写一行：

```yaml
# ~/.dsh/profiles/<profile>/cordis.patch.yml
- id: xiangdao
  config:
    # skillsRoot: /path/to/skills        # 不填则用随包 vendor/skills
    # kernelPath: /path/to/xiangdao-agent
    # pythonPath: /usr/bin/python3
    # nodePath: /usr/local/bin/node
    # callTimeoutMs: 180000
    # startupTimeoutMs: 30000
    # autoSession: true
```

路径类配置按 **插件 config > 环境变量 > 随包 vendor** 的顺序解析。

| 配置字段 | 环境变量 | 默认值 | 说明 |
|---|---|---|---|
| `kernelPath` | `XIANGDAO_KERNEL_ROOT` | 随包 `vendor/kernel` | 含 `xiangdao/` 与 `content/` 的目录 |
| `skillsRoot` | `XIANGDAO_SKILLS_ROOT` | 随包 `vendor/skills` | 六个技能包的根目录 |
| `pythonPath` | `XIANGDAO_PYTHON` | PATH 里的 `python3`/`python`，再退到 DSH 自带 Python | 内核解释器 |
| `nodePath` | `BOX_AGENT_NODE` | PATH 里的 `node`，再退到当前进程 | 内核侧 Node |
| `callTimeoutMs` | — | 180000 | 单次工具调用超时 |
| `startupTimeoutMs` | — | 30000 | 内核握手超时 |
| `autoSession` | — | `true` | 按对话自动绑定会话 |

环境不完整时插件照常加载、工具照常注册，首次调用会给出可执行的报错，并提示先调 `xiangdao_doctor`。也可以在终端直接体检：

```bash
node bin/doctor.mjs
```

## 数据与合规

- 出生信息只在单次调用内使用，内核不落盘、不写日志；会话保存在内核进程内存里，进程退出即消失。
- **DSH 的会话日志会记录工具调用的入参与结果**，出生日期时间会进入宿主的会话记录。当前留存只在宿主本机，暂无真实个人信息；对外发布或接入真实用户前，需要重新评估留存范围与删除路径。
- 插件卸载、热替换或内核崩溃时会结束内核进程，内存里的会话与报告随之消失，需要重新对话。
- 取消或超时后，若内核在 1.5 秒内仍未返回，插件会结束内核进程以免后续调用排队卡死；这同样会清空会话。
- 澳门个资法适用、命理解读是否构成敏感资料、跨境转移等事项见 `xiangdao-agent/docs/deployment-public.md`，均需法务确认，本插件不改变这些结论。

## 已知限制

- DSH 处于开发者预览阶段，官方明示会有破坏性变更；`engines.dsh` 锁定了当前验证过的范围。
- 工具输出以 JSON 文本形式回给模型（`output.schema` 为开放对象或字符串），PTC 模式下程序可读结构化值，但模型侧看到的是 JSON 文本。
- 插件形态没有香席界面，术语卡与下载链接由宿主渲染。
- 用香事项的黄历择吉、香材五行归属等缺口沿用内核的既有结论，见 `xiangdao-agent/docs/gap-closure.md`。
- 用本地目录（`link:`）安装时 pnpm 会提示 peerDependencies 不会从目标 `node_modules` 解析；实测在 DSH 0.2.2-rc.5 下插件从运行时解析到 `@deepseek-ai/dsh-tools` 与 `@deepseek-ai/schemastery`，可正常加载。

## 目录

| 路径 | 内容 |
|---|---|
| `index.js` | 插件入口，只用具名导出 |
| `src/plugin.js` | `name` / `inject` / `Config` / `apply`，注册工具并管理内核进程生命周期 |
| `src/tools.js` | 六个工具的参数、输出与校验 |
| `src/bridge.js` | 与 Python 内核的 stdio JSON-RPC 桥 |
| `src/doctor.js` | 环境自检 |
| `src/settings.js` | 配置、环境变量与 vendor 目录的解析 |
| `cordis.patch.yml` | 组合包配置层 |
| `scripts/vendor.mjs` | 把内核与技能包复制进 `vendor/` |
| `bin/doctor.mjs` | 终端版自检 |
| `test/` | 插件契约测试与真实内核集成测试 |
| `vendor/kernel/` | 随包的 Python 内核快照 |
| `vendor/skills/` | 随包的六个技能包与许可汇总 |

## 开发与测试

```bash
npm test                 # 契约测试 + 真实内核集成测试（技能包已随包，无需环境变量）
XIANGDAO_E2E=1 npm test  # 再加端到端：对话走到出报告，并断言六节全部可用
DSH_TOOLS_LIB=/path/to/dsh-tools/lib/index.js npm test   # 用真实 dsh-tools 校验 schema（可选）
```

测试不需要安装依赖：`test/helpers/` 里用解析钩子把 `@deepseek-ai/dsh-tools` 与 `@deepseek-ai/schemastery` 映射到本地替身；设置 `DSH_TOOLS_LIB` 时改用真实实现。

内核或技能包更新后重新打包（会连同 `node_modules` 一起复制，运行期依赖不能省）：

```bash
npm run vendor -- --kernel /path/to/xiangdao-agent --skills /path/to/skills
```

## 许可

本插件为 MIT，见 `LICENSE`。第三方组件与许可见 `THIRD_PARTY_NOTICES.md`。
