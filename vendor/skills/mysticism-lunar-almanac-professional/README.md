# 黄历择吉专业技能

版本：1.2.0  
作者：**小浣熊肖恩**

这是一个 L4 发布级专业候选技能，通过已授权内嵌历法内核提供农历、干支、节气与
20 类传统富字段（宜忌、冲煞、彭祖百忌、胎神、值神黄黑道、建除十二神、吉神凶煞、
二十八宿、佛道节日等），并以公开权威基准进行工程一致性验证；时辰层提供十二时辰与
黄道吉时，仅作软偏好。它同时完成事项子类型解析、现实硬约束、软偏好排序、术语解读
和导出，不承诺现实结果。

## 核心能力

- 两类规范意图与六个 legacy aliases。
- 九类事项拆为 23 个子类型，婚礼与领证分开择日。
- 20 类历法富字段按 Profile 门禁释放，标准档起展示，快速档不展示。
- 时辰层：十二时辰映射、黄道吉时、日界双口径提示，仅作软偏好。
- 三档输出（quick / standard / professional）。
- 决策轨迹、淘汰原因、反事实与增量重算。
- 候选双列对照：现实理由与民俗理由分列。
- 月份三态分布、生肖冲煞粗筛、多 Profile 对照。
- 31 条术语白话库（三栏：古籍原义、今解、常被误读）。
- 双语受控术语和地区扩展契约。
- 本地插件、诚实降级、CSV/ICS/HTML/分享卡导出。

## 运行与验证

```bash
python3 -B scripts/almanac_core.py --request '{"intent":"date_selection","date_range":{"start":"2026-10-05","end":"2026-10-11"},"matters":["签约"],"soft_preferences":[{"type":"weekday","weight":30}],"mode":"professional"}'
python3 -B -m unittest discover -s tests -p 'test_*.py'
python3 -B scripts/validate_package.py
python3 -B scripts/pre_upload_audit.py
```

## 能力边界

主内核提供公历、农历、年/月/日干支、节气、节日与富字段；2025 闰六月、
2025/2026 春节、2026 节气与 10 条富字段基准已进入工程基准集。富字段口径为
建除通书简化口径，**不构成国家标准符合性认证**。可选第二内核依赖缺失时状态为
unavailable，本期按评估结论不执行运行时切换（见 `qa/second-engine-evaluation.md`）。
`xiejibianfang` 原典规则没有合法版本、卷页、摘录和双签时不得运行；地区扩展规范
不代表已经覆盖任何地区。

## 工程特性

- 功能：日查、范围筛选、事项与子类型解析、约束过滤、评分、时辰建议、术语解读、导出。
- 可用性：渐进式三档输出；无候选时给安全调整路径；子类型优先澄清。
- 性能：缓存公历字段；批量 node 进程；范围上限 366 天。
- 维护：事实、富字段、时辰、决策、渲染、插件、知识、Schema、QA 分层。
- 扩展：统一 Adapter 五接口与地区包契约。
- 兼容：保留 P0/P1 `process_request`、旧意图、六 aliases、四层结构；1.1.0 客户端可忽略新增字段。

## 发布文件

- 主入口：`SKILL.md`
- 运行核心：`scripts/almanac_core.py`
- 历法内核适配：`scripts/calendar_engines.py`
- 时辰层：`scripts/hour_engine.py`
- 上传前审核：`scripts/pre_upload_audit.py`
- 发布门禁：`qa/release-gate.md`
- 第二内核评估：`qa/second-engine-evaluation.md`
- 上传前审核报告：`qa/pre-upload-audit-report.md`
- 三阶段记录：`qa/p0-*`、`qa/p1-*`、`qa/p2-*`
