# D 线 · 每日定时推送编排

> **能力边界（先读这段）**：D 线只到**编排口径与话术**，包内**没有投递实现
> 代码**。装上本包**不会自动推送**，也不会定时发送任何消息。本册的价值是
> 七渠道的能力矩阵与凭据规则，用于回答「某个渠道能不能发」这类问题，
> 以及生成推送文案时该守什么边界。
>
> 下文各节里凡标「**已失效**」的命令块都**不可执行**，照着敲会得到
> 「文件不存在」。这些脚本属 v2.0.0 的 6 slug 形态
> （`skills/daily-astro/scripts/`），随 M4 删除后包内已无对应文件
> （全包实测无 `push-toggle.js` / `make-draft.js` / `init_runtime.py`）。
> 保留它们只为说明当时的编排形态。

> 出处映射：本册内容**复制自** `skills/daily-astro/SKILL.md`（138 行，
> 推送管理与渠道表）与 `skills/daily-astro/scripts/` 下的推送脚本。
> **原文件与脚本已随 M4 删除**（原 `daily-astro` slug 不再单独分发），
> 上述脚本在当前包内不存在。
> **凭据规则骨架同时常驻在入口 SKILL.md 第 6 章**：规则不能靠
> 「读到才守」，所以完整词表在本册，规则本身在正文。

## 1 七渠道能力矩阵

渠道分两类，**投递能力并不同质**：

| 渠道 | 名称 | 投递形态 | 说明 |
|------|------|----------|------|
| `telegram` | Telegram | webhook | 宿主直发 |
| `feishu` | 飞书 | webhook | 宿主直发 |
| `slack` | Slack | webhook | 宿主直发 |
| `discord` | Discord | webhook | 宿主直发 |
| `wecom` | 企业微信 | webhook | 群机器人地址，宿主直发 |
| `wechat_mp` | 微信公众号 | **draft** | 无 webhook 入站地址，只能生成待发布草稿 |
| `weibo` | 微博 | **draft** | 无 webhook 入站地址，只能生成待发布草稿 |

**五个直发 + 两个草稿**，不对称的根源是这两个平台根本没有 webhook
入站地址。

> **下面这条命令已失效**（`scripts/push-toggle.js` 随 M4 删除）：
```bash
node scripts/push-toggle.js channels      # 查看各渠道投递目标、限制与凭据就绪状态
```

## 2 凭据环境变量表

**所有渠道的 token / secret / webhook 地址一律走环境变量。本包不硬编码、
不存储、不读取其值。**

> **本表变量名当前无代码消费方**：实测全包没有任何代码读取这些变量
> （`os.environ` / `getenv` 在包内零命中），变量名沿用自 v2.0.0 的
> `daily-astro` slug。按表设置环境变量**不会产生任何效果**。
> 凭据规则本身仍然有效：将来若接入投递实现，凭据一律走环境变量，
> 不硬编码、不落盘、不回显。

| 渠道 | 环境变量 |
|------|----------|
| `telegram` | `DAILY_ASTRO_TELEGRAM_BOT_TOKEN` |
| `feishu` | `DAILY_ASTRO_FEISHU_WEBHOOK_URL` |
| `slack` | `DAILY_ASTRO_SLACK_WEBHOOK_URL` |
| `discord` | `DAILY_ASTRO_DISCORD_WEBHOOK_URL` |
| `wecom` | `DAILY_ASTRO_WECOM_WEBHOOK_URL` |
| `wechat_mp` | `DAILY_ASTRO_WECHAT_MP_APP_ID`、`DAILY_ASTRO_WECHAT_MP_APP_SECRET` |
| `weibo` | `DAILY_ASTRO_WEIBO_ACCESS_TOKEN` |

开启推送前会检查所需变量是否已设置，**缺失即指名报错并拒绝开启**，
不静默降级。检查只看变量在不在，**从不读取、更从不回显值**。
（该检查属规则口径，当前无代码执行。）

## 3 推送开关

> **本节命令全部已失效**（`scripts/push-toggle.js` 随 M4 删除）。

```bash
node scripts/push-toggle.js on <userId>
node scripts/push-toggle.js on <userId> --morning 08:00 --evening 21:00 --channel feishu
node scripts/push-toggle.js off <userId>
node scripts/push-toggle.js status <userId>
```

早晚两次推送是默认形态，时间可配。关闭推送是明确动作，
执行前确认用户意图，不要因为「聊得开心」就主动关掉。

## 4 公众号与微博为什么不能直发

这两个平台都**没有 webhook 入站地址**，发布必须走各自的开放接口：

- **公众号**：群发需 access_token + 图文素材上传 + 群发接口，
  要求账号具备相应认证资质；群发次数受平台配额限制，图文须经审核。
- **微博**：发布走 `statuses/update`，需要用户授权的 access_token；
  该token 会过期，单账号发布频次受风控限制。

因此本包对这两个渠道**不假装能发**，改为到点生成**待发布草稿**落盘，
由用户手动粘贴发布。

> **下面两条命令已失效**（`scripts/make-draft.js` 随 M4 删除）：

```bash
node scripts/make-draft.js wechat_mp <userId> morning
node scripts/make-draft.js weibo <userId> evening
```

被问「能不能帮我发到公众号」时，如实说明这一点，不要含糊答应。
**做不到的承诺比做不到本身更伤信任。**

## 5 运行时目录初始化

> **下面两条命令已失效**（`scripts/init_runtime.py` 随 M4 删除）：

```bash
python3 scripts/init_runtime.py          # 建目录 + 写占位说明（幂等）
python3 scripts/init_runtime.py --check  # 只体检不落盘
```

目录骨架与「凭据禁止落盘」的规则说明原由该脚本生成（**规则随目录走**：
即使用户从没读过文档，看目录里那份说明也知道不能往里写凭据）。
**该机制随脚本一并删除**，包内不再生成目录说明；「凭据不落盘」这条规则
本身仍然有效（见 §2），将来接入投递实现时继续适用。

## 6 推送内容与常驻内容的边界

推送里装的是**当天的运势卡**，不是本命盘报告。本命盘是深度咨询，
按需展开，不适合定时推。用户在推送设置里选时间与渠道，
**不选内容深度**。

作者：小浣熊肖恩
