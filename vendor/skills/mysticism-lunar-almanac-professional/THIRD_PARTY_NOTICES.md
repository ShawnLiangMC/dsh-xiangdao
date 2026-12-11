# 第三方软件与数据说明

作者：小浣熊肖恩

## lunar-typescript

- 上游：https://github.com/6tail/lunar-typescript
- 内嵌来源：已授权的 `1coos-calendar-cn` 技能包
- 标识版本：1.8.6 source bundle
- 许可证：MIT（用户已确认已获得许可）
- 本包修改：仅将 Bun 入口适配为 Node；增加 JSON 输出参数。历法算法主体未修改。
- 文件：`vendor/calendar-engine.mjs`

## Lao Huangli

- 来源：已授权的 `lao-huangli` 技能包
- 许可证声明：MIT
- 状态：可选第二算法；需要 `skyfield==1.54` 与 `jplephem==2.24`。正式包不在运行时自动安装依赖。
- 文件：`vendor/optional-lao-huangli/`

## 权威基准

- GB/T 33661-2017 官方题录：国家标准化管理委员会。
- 2026 节气分钟级数据：香港天文台公开资料。
- 2025 闰六月等日期：新华社/权威公开报道。

这些基准用于工程一致性验证，不构成国家标准符合性认证。