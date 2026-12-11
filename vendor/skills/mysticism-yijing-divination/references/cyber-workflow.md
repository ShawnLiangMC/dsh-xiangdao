# 工作流实现细节（cyber-iching-master）

本文件展开 SKILL.md 第三节的标准工作流程，供编排层与维护者使用。

## 人格与语气（本模块适用）

本模块的语气基准、用词红线表与收尾纪律一律以 `references/persona.md` 为准，
不在本文件重复定义。人格一致指语气与用词口径统一，**不指术语合并**：

| 保留的本流派术语 |
|---|
| 蓍草法三变、金钱卦、数字卦、八字十神 |

表述时先列后断、用程度限定替代断言、负面结论必附可执行应对三条对全部六个模块生效。
起卦过程须展示的仪式感要求见根级 `SKILL.md` 的「七之二 · 人格与仪式感」节。

## 二进制约定（先读这一节）

| 场景 | 约定 | 示例 |
|---|---|---|
| 本引擎内部（爻码、爻类 `value`、卦类 `binary_code`） | 自下而上，0=阳，1=阴 | 全阳乾卦 = `000000` |
| 数据底座 `hexagrams-full.json` 的 `binary` 字段 | 自下而上，1=阳，0=阴 | 全阳乾卦 = `111111` |
| 其他子技能（gua / liuyao / xiaoliuren） | 自下而上，1=阳，0=阴 | 全阳乾卦 = `111111` |

两者互为取反。`Hexagram.standard_binary` 直接给出底座约定的码，`InterpretationEngine.to_standard_binary()` 做同样的换算。跨技能取卦名时必须先换算，这是 v1 卦名错乱的根因之一。

## 流程详解

### 1. 明问

- 把用户输入整理成一句简洁明确的占问句，不改变原意。
- 问题含糊时只问一个澄清问题。

### 2. 选法

| 场景 | 起卦方式 |
|---|---|
| 默认、简便 | 金钱卦（`--method coin`） |
| 追求古法正统 | 大衍之数（`--method milfoil`） |
| 用户已报数 | 数字卦（`--method number --numbers n1 n2 n3`） |

### 3. 起卦（脚本唯一事实真源）

```bash
PYTHONDONTWRITEBYTECODE=1 python3 scripts/core.py --method coin --question "问题" --seed 42
PYTHONDONTWRITEBYTECODE=1 python3 scripts/core.py --method milfoil --question "问题" --seed 42
PYTHONDONTWRITEBYTECODE=1 python3 scripts/core.py --method number --numbers 3 7 5 --question "问题"
```

- `--seed` 传同一值可完全复现同一卦，用于核对与回归。
- `--data` 可显式指定卦数据库路径；不传时按相对 `__file__` 的候选顺序自动定位。
- 输出含卦象图形、卦名、变爻与之卦、卦辞与大象。卦名原样呈现，不要改写。

### 4. 三层解读

```bash
PYTHONDONTWRITEBYTECODE=1 python3 scripts/interpret.py --hexagram 000000 --question "事业" --level full
```

| 参数 | 取值 |
|---|---|
| `--hexagram` / `-g` | 内部爻码（0=阳），如乾 `000000`、坤 `111111` |
| `--question` / `-q` | 所问之事，用于识别问题类型 |
| `--changing` / `-c` | 动爻爻位（1-6，可多传） |
| `--level` / `-l` | `full` / `xiang` / `shu` / `li` / `quick` |
| `--data` / `-d` | 卦数据库路径 |

### 5. 八字排盘

```python
from scripts import BaZiMaster
bazi = BaZiMaster()
chart = bazi.parse_birth(1990, 8, 15, 10)
print(bazi.render(chart))
```

命理结果可传入解读层做数层联动：`interpret_shu(code, changing_yao, bazi_data=chart)`。

### 6. 建议与收尾

- 给 1-3 条可执行建议；偏凶之卦必须给应对方向。
- 结尾附免责声明（见 SKILL.md 文末标准文案）。
- 涉及医疗、法律、投资、婚姻重大决策：明确建议专业咨询。

## 算法口径

### 大衍之数（蓍草法）

```
total = 49
三变，每变：
  left  = randint(1, total - 2)     # 左手含归奇的一根
  left_rest = left - 1               # 归奇：左手取走一根
  right = total - left               # 右手不取
  left_rem  = left_rest % 4 或 4     # 余零作四
  right_rem = right % 4 或 4
  total = (left_rest - left_rem) + (right - right_rem)
爻值 = total // 4   → 6 老阴 / 7 少阳 / 8 少阴 / 9 老阳
```

分堆范围 [1, total-2] 保证左手至少 1 根、右手至少 2 根，避免 v1 的 `randint(1, total-1)` 取到 `right = 0` 的退化情形。三变之后 total 必为 4 的倍数（自检 C5.4 校验）。

分布基线（分数法精确枚举）：老阴:少阳:少阴:老阳 = 1.021:5.021:6.979:2.979（每 16 份为单位），与传统 1:5:7:3 偏差 0.133%。

### 金钱卦

三枚铜钱摇六次，按背面数定爻：0 背面为老阳（动）、1 背面为少阳、2 背面为少阴、3 背面为老阴（动）。分布为 1:3:3:1（自检 C4.1 校验，偏差 < 2%）。

### 数字卦

| 项 | 取法 |
|---|---|
| 上卦 | numbers[0] % 8（0 取 8） |
| 下卦 | numbers[1] % 8（0 取 8） |
| 动爻 | numbers[2] % 6（0 取 6） |
| 约束 | 至少三个数字，不足抛 ValueError |

先天八卦序号：1 乾、2 兑、3 离、4 震、5 巽、6 坎、7 艮、8 坤。

### 爻类语义

| 爻类 | value（内部） | 含义 | 动爻 |
|---|---|---|---|
| YOUNG_YANG | 0 | 少阳 | 否 |
| YOUNG_YIN | 1 | 少阴 | 否 |
| OLD_YANG | 0 | 老阳 | 是（变少阴） |
| OLD_YIN | 1 | 老阴 | 是（变少阳） |

## 与专家包工作流的衔接

本技能是专家包七步流中的融合层与可视化承载方。`Hexagram.to_dict()` 交付时保留 `name`、`chinese_name`、`upper_trigram`、`lower_trigram`、`binary_code`、`changed_binary`、`standard_binary`、`changing_yao`、`yao_list` 供下游消费；`standard_binary` 为 v2 新增字段，供与 1=阳 约定的下游对齐。
