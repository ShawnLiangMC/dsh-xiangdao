# cyber 仲裁细则指针（v3）

> 层级：L2 cyber 模块的指针文件 · 供 `scripts/selftest_cyber.py` S10.1 作比对对象

## 指针

cyber 模块的仲裁细则**全文已并入包级唯一仲裁规则**：`references/arbitration.md` 第五章。

本文件按决策 Q16 保留，内容为一行指针。保留理由：cyber 自检的 S10.1 需要一个
可读的仲裁细则文件作为比对对象，若删除该文件须改写 S10.1 的断言逻辑；
而扁平布局下不存在模块目录，一行指针文件的维护成本低于改写门禁。

## 比对锚点

| 项 | 值 |
|---|---|
| 仲裁规则唯一事实真源 | `references/arbitration.md` |
| 本文件在自检中的角色 | S10.1 的存在性检查与指向检查 |
| 对照表六列表头 | 与 `references/arbitration.md`、`scripts/cyber_gen_report.py` 的 `ARBITRATION_HEADERS` 常量三处逐字节一致 |

## 纪律

仲裁细则只以 `references/arbitration.md` 为准。本文件不承载任何规则条文，
不得在此新增、修改、删减仲裁规则——两处并存会造成口径分叉。
