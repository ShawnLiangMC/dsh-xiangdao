# 第三方组件与许可

## 运行时从宿主解析、不随本包分发

| 组件 | 用途 | 许可 |
|---|---|---|
| `@deepseek-ai/dsh-tools` | `defineTool` 与工具注册契约（peerDependency） | MIT（DeepSeek Harness） |
| `@deepseek-ai/schemastery` | 插件配置 schema（peerDependency） | MIT（DeepSeek Harness） |
| DeepSeek Harness（DSH） | 宿主运行时 | MIT |

## 随包分发

| 组件 | 路径 | 许可 | 权利人 |
|---|---|---|---|
| 司香 Python 内核（`xiangdao/` 与 `content/`） | `vendor/kernel/` | MIT | 闻香识中国 小浣熊肖恩 |
| `mysticism-bazi-advisor` | `vendor/skills/` | MIT-0 | 小浣熊肖恩 |
| `ziwei-doushu` | `vendor/skills/` | MIT | 小浣熊肖恩 |
| `mysticism-lunar-almanac-professional` | `vendor/skills/` | MIT | 小浣熊肖恩 |
| `mysticism-zodiac-fortune` | `vendor/skills/` | MIT-0 | 小浣熊肖恩 |
| `mysticism-yijing-divination` | `vendor/skills/` | MIT-0 | 小浣熊肖恩 |
| `scent-of-china` | `vendor/skills/` | MIT-0 | 小浣熊肖恩 |

说明：

- 六个技能包与本插件同属一位作者，许可字段取自各包的 `manifest.json` / `package.json` / `SKILL.md`，汇总见 `vendor/skills/LICENSES.md`。
- `mysticism-bazi-advisor` 与 `mysticism-lunar-almanac-professional` 自带 LICENSE 文本；`ziwei-doushu` 的源包只有许可声明，随包时按作者授权补写了标准 MIT 文本，建议同步补进源包。
- 四个 MIT-0 包不带许可文本属正常：MIT-0 不要求署名。
- `mysticism-bazi-advisor` 另附 `LICENSE-lunar_python`，对应其内置的 lunar_python 1.4.8。

## 技能包内的第三方依赖

随包保留了两个技能包运行期必需的 `node_modules`，各依赖自带 LICENSE 文件：

| 依赖 | 所属技能包 | 许可 | 版权人 |
|---|---|---|---|
| `iztro` | `ziwei-doushu` | MIT | All Contributors（2023） |
| `lunar-lite` | `ziwei-doushu` | MIT | Sylar（2023） |
| `lunar-typescript` | `ziwei-doushu` | MIT | 6tail（2020） |
| `i18next` | `ziwei-doushu` | MIT | i18next（2024） |
| `dayjs` | 两个包都用 | MIT | iamkun |
| `@babel/runtime` | `ziwei-doushu` | MIT | Sebastian McKenzie 等 |
| `circular-natal-horoscope-js` | `mysticism-zodiac-fortune` | Unlicense（公有领域） | — |
| `moment`、`moment-timezone` | `mysticism-zodiac-fortune` | MIT | JS Foundation 等 |
| `tz-lookup` | `mysticism-zodiac-fortune` | CC0 1.0 | — |
| Noto Sans SC 字体 | `mysticism-zodiac-fortune` | SIL OFL 1.1 | Adobe |

许可类型取自各依赖 LICENSE 文件首段；如需对外商业分发，建议逐个复核全文。
