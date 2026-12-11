# 从 v2.2.1 迁移到 v3.0.0

> 面向对象：已经在用 v2.2.1 专家包的老用户
> 结论先说：**装新版一个技能即可，原来「装六包」的做法不再需要**。能力零裁剪，
> 六个引擎的算法、参数、输出结构一个字节都没改，改的只是**外壳形态**。

---

## 一 · 到底变了什么

| 项 | v2.2.1 | v3.0.0 |
|---|---|---|
| 形态 | 专家包：6 个可独立安装的子技能 | 单一技能：1 个技能 + 6 个内部模块 |
| 你要做的事 | 装六个包，按需挑一个用 | 装一个包，说人话，技能自己判断用哪几派 |
| 触发方式 | 宿主在六个子技能里挑 | 宿主在**一个** frontmatter 里选，触发词是六家并集 |
| 仲裁层 | 外挂文档目录，从包外引用 | 内置进 `references/`，随包可达 |
| 入口 | 六处 CLI，自己挑 | 一个入口 `scripts/divine.py`，也可直接调 `scripts/router.py` 看路由 |
| 引擎算法 | 2.0.0 | 2.0.0（**未改**） |
| 数据底座 | 四份副本 | 单份 `references/hexagrams-full.json`，md5 与 v2.2.1 逐字节一致 |
| 授权 | MIT-0 | MIT-0（**未改**） |

**这不是「功能更新」，是形态变更。** v3.0.0 在 `config/shawn.json` 的
`previous_version.note` 与 `manifest.json` 的 `compatibility.breakingChange` 里
都登记为 breaking change。如果你有脚本按 v2 的方式调六个子技能，需要改。

---

## 二 · 老技能名到新路由的对应

六个子技能没消失，变成了六个**内部模块**。它们的能力、参数、输出都没变，
只是不再作为「可独立安装的技能」存在，而是由路由层选路。

| v2 子技能 id | v3 内部模块 id | 什么时候它是主判 | 原CLI（v3 里仍然可用，参数一字未改） |
|---|---|---|---|
| `gua` | `gua` | 起卦本身是主要诉求；其余分域里作卦辞取辞层 | `python3 scripts/gua_qi_gua.py "<占问句>" --json` |
| `liuyao-yijing` | `liuyao` | 单一成败判定、时间窗口分域 | `python3 scripts/liuyao_cast_liuyao.py --ben <爻串> --moving <动爻> --json` |
| `meihua-yishu-divination` | `meihua` | 趋势买卖、合作意向分域 | `python3 scripts/meihua_meihua.py {time\|num\|text} ... --json` |
| `xiaoliuren` | `xiaoliuren` | 日常顺逆分域（速断层唯一主场） | `python3 scripts/xiaoliuren_xiaoliuren.py {num\|time\|gong} ... --json` |
| `yi` | `yi` | 义理决策、哲思反思分域 | `python3 scripts/yi_divination.py {coin\|number\|time}` |
| `cyber-iching-master` | `cyber` | 八字命理十神；可视化交付形态 | `python3 scripts/cyber_core.py --method {milfoil\|coin\|number}` |

**怎么判断该用哪个**：不用你判断了。给一句自然语言，路由层按下表自选。

| 你说 | 会落到 | 起卦法 | 参与层 |
|---|---|---|---|
| 帮我看看这次面试能不能通过 | 单一成败判定 | 铜钱法 | `gua` + `liuyao`（主判） |
| 这次投标什么时候应验 | 时间窗口 | 铜钱法 | `gua` + `liuyao`（主判） |
| 这桩买卖该不该做 | 趋势买卖 | 数字起卦 | `gua` + `meihua`（主判） |
| 今天怎么样 / 东西丢了往哪找 | 日常顺逆 | 报数起卦 | `xiaoliuren`（主判） |
| 要不要换工作 / 拿这个还是拿那个 | 义理决策 | 铜钱法 | `gua` + `yi`（主判） |
| 帮我排八字看日主 | 八字命理 | 不起卦 | `cyber`（只排盘） |
| 最近很迷茫想聊聊 | 哲思反思 | 不占卦 | `yi`（对话） |
| 六爻纳甲起卦，测…… | **点名档** | 按该流派 | 你点名的那个作主判，仲裁照跑 |
| 六爻和梅花分别怎么判 | **强制对照** | 铜钱法 | 全部六层参与 |

**三条与 v2 体验不同的**：

1. **点名不等于关闭仲裁。** 你说「六爻纳甲」，只是把流派选择权交回给你，
   仲裁照跑，对照表照出，只是未参与的层如实填「本次未起」。
2. **灰区先问再起。** 「帮我起一卦」这种只给意图不给事项的输入，
   v3 会先追问你要问什么，不硬起一卦。这不是变笨了——无事项则六爻无用神可取、
   梅花无体用可定，硬起等于给你一个卦形但没法解释。
3. **回执默认可见，但一句话可折叠。** 每次起卦前会输出一行路由回执
   （这次用什么起卦法、哪一派主判、哪些层没起）。折叠它不影响仲裁，
   只影响那一行是否打印。

---

## 三 · 卸载建议（软提示，不强制）

**建议卸载 v2 的六个子技能，但不强制。** 说明理由与操作：

- **理由**：v2 与 v3 的触发词高度重叠（都是「起卦」「六爻」「梅花」这类词）。
  两套同时装着，宿主在挑技能时可能选中旧的那一套，你拿到的是 v2 的行为，
  还以为 v3 没生效——这是最难排查的一类问题。
- **不强制的原因**：v2 侧的能力与 v3 完全一致，留着不会出错，
  只是可能抢触发。真出现抢触发，按下条处理即可。
- **怎么做**：在你的技能管理界面上卸载 v2 的六个子技能，只留
  `mysticism-yijing-divination`。不需要先装 v3——两者可共存，
  你可以在共存状态下先验证 v3 行为符合预期，再卸载 v2。

**如果卸载后不习惯**：把 v3 的入口 `scripts/divine.py` 加进你的常用入口，
它接受一句自然语言并输出六段式报告，等价于「一句话代替挑技能」。

---

## 四 · 路由表要改，改哪里

v3 的路由决策表是**数据**，不是代码常量。改路由只改一个文件：

```
config/route-rules.json
```

| 想改什么 | 改哪个键 |
|---|---|
| 某个分域用哪种起卦法、哪些流派参与、谁是主判 | `domain_plans.table.<分域>` |
| 点名某一派时带哪些对照层 | `named_plans.table.<模块>` |
| 回执折叠触发词 | `receipt_visibility.fold_triggers` |
| 同分时的分域裁决顺序 | `domain_tie_break` |
| 增删选路关键词 | `named_keywords` / `domain_keywords` / `clarify_keywords` |

改完跑一次门禁确认没写坏：

```bash
PYTHONDONTWRITEBYTECODE=1 python3 scripts/router.py --explain   # 看决策表
PYTHONDONTWRITEBYTECODE=1 python3 scripts/router.py --selftest  # 跑路由用例集
```

**路由表与测试用例共用一份事实源**：`qa/route-cases.yaml` 里七分域用例的
期望值逐字段等于 `route-rules.json` 里的决策计划。只改一边会被门禁判失败——
这是故意的，防止「改了路由忘了改用例」或反之。

---

## 五 · 迁移自检清单

逐条核对，任何一条不符就是迁移没完成：

| # | 检查项 | 判据 |
|---|---|---|
| 1 | 新版一个技能装上即可 | 不需要装六个 |
| 2 | 一句话说人话能出六段式 | `python3 scripts/divine.py "<一句问话>"` |
| 3 | 只想看路由不想起卦 | 加 `--dry-run`，输出一行回执不起卦 |
| 4 | 程序消费结构化结果 | 加 `--json` |
| 5 | 回执可折叠 | 含「过程省略」「直接给结论」等短语时不打印回执，仲裁照跑 |
| 6 | 灰区不硬起卦 | 说「帮我起一卦」得到的是追问，不是卦象 |
| 7 | 六个原 CLI 仍能单独调 | 参数与输出结构一字未改 |
| 8 | v2 已卸载或确认共存无抢触发 | 见第三节 |
| 9 | 包级总检全绿 | `PYTHONDONTWRITEBYTECODE=1 python3 scripts/selftest_all.py` 退出码 0 |

---

## 六 · v2.2.1 作为回滚位

**`mysticism-yijing-divination-v2/` 目录在本次改造中未被改动**，保留为回滚位。
若 v3 在你的环境里出问题：

1. 停用 v3 的技能；
2. 重新启用 v2 目录里的六个子技能；
3. v2.2.1 的行为与升级前完全一致——算法 2.0.0、数据底座 md5
   `ba9f87583626aa713e61466af6e872d6`、引擎参数均未变。

回滚不需要迁移数据：v3 不写任何运行时数据文件，占问内容只在会话内处理，
会话结束即弃，因此不存在需要回灌的数据。

---

## 七 · 未实现的部分（如实标注，不得当已交付）

以下是 v2.2.1 就已登记为未实现、**v3 仍未实现**的项。
遇到时不要当它不存在，也不要按「已交付」理解：

| 项 | 状态 | 说明 |
|---|---|---|
| 罗盘寻物 | **未实现** | 叠加它会把小六壬的倾向说成确定方位，违反应期与方向只给区间的纪律。v3 维持未实现 |
| 宿主首轮会话实测 | **未执行** | `qa/trigger-cases.yaml` 的 `meta.tested` 为 false。路由决策已机器断言，但「宿主在真实会话里会不会选中本技能」尚未在真实会话验证 |
| 可视化输出的路由层自动选形 | **部分实现** | HTML 报告、分享卡、docx 三种形态的生成脚本都在（`scripts/cyber_gen_report.py`、`assets/share-card.html`、`scripts/cyber_gen_docx.py`），但「按路由决策自动选哪种交付形态」这条编排规则尚未在 `divine.py` 里实现，当前由调用方指定 |
| 首屏 token 预算量化 | **待测** | 尚未测量 v2 与 v3 的 SKILL.md token 量对比，故不宣称首屏下降 |

---

## 八 · 相关文件

| 想了解 | 看哪份 |
|---|---|
| 路由决策表（人读版） | `python3 scripts/selftest_router.py` 跑 `--explain`，或读 `config/route-rules.json` |
| 路由用例集 | `qa/route-cases.yaml` |
| 触发用例集（两段判定） | `qa/trigger-cases.yaml` |
| 灰区澄清话术库 | `references/clarification-scripts.md` |
| 仲裁四步与三层权重 | `references/arbitration.md` |
| 六段式输出模板 | `references/output-template.md` |
| 边界、权限与数据合规 | `references/permissions-guide.md`、`references/data-quality-rules.md` |
| 版本变更史 | `CHANGELOG.md` |