# 日查 Playbook

作者：小浣熊肖恩

1. 将意图映射为 `daily_query`。
2. 校验 `date=YYYY-MM-DD` 和时区；默认 Asia/Shanghai。
3. 执行 Profile 状态门禁，不复制敏感原始资料。
4. 调用已授权主内核，输出公历、农历、年/月/日干支、节气和节日。
5. 写入内核版本、第二内核状态和冲突列表。
6. 主内核不可用时返回 unavailable；双内核稳定字段冲突时返回 conflicting。
7. 按 quick/standard/professional 组装四层输出。
8. 明确工程基准不等于国家标准认证，传统规则不等于现实结果保证。

错误：缺日期返回 `MISSING_DATE`；日期非法返回 `INVALID_DATE`；内核错误显式降级。