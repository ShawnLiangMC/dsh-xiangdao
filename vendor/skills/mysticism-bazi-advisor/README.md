# mysticism-bazi-advisor

传统八字文化分析与命名辅助技能。

作者：小浣熊肖恩

## 主要能力

- 输入标准化与边界检测
- 固定版本权威排盘内核与黄金基准验证
- 藏干、旬空、刑冲合害、起运大运和流年事实
- 真实候选时辰命盘比较
- 可插拔方言与重名数据的起名生成
- 规则 ID 可追溯的派生事实
- 证据、反证和置信度并列的传统解释
- 时辰候选比较
- 起名真实使用评估
- Markdown、HTML 和审计 JSON 多视图输出

## 安全边界

本技能不构成科学预测或专业意见，不用于医疗、投资、法律、招聘、信贷、保险、教育分流或司法决定。

## 验证

```bash
python3 scripts/validate_package.py .
python3 -m unittest discover -s tests -p 'test_*.py'
```
