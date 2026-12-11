# 插件契约

作者：小浣熊肖恩

每个 Adapter 实现 `capabilities()`、`health()`、`query(request)`、`provenance()`、`fallback(reason)`。插件不得修改请求原对象，不得覆盖核心事实，不得绕过硬约束。网络插件必须声明 `network_required=true`，默认关闭；失败只影响增强字段。

P2 内置：本地固定公历节日标签、佛道多历不可用占位、外部 API 默认关闭占位。占位插件的价值是稳定契约和诚实降级，不代表已经具备对应内容能力。