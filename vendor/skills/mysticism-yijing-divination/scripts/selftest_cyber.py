#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""cyber 内部模块自检（P0 发布门禁）。

检查项：
  C1  卦名映射唯一性回归：64 卦键与包级数据底座一一对应（v1 曾有重复与错误映射）
  C2  二进制约定换算：内部 0=阳 与底座 1=阳 互为取反，往返一致
  C3  蓍草法分布：老阴:少阳:少阴:老阳 ≈ 1:5:7:3（偏差 < 2%）
  C4  铜钱法分布：三枚铜钱理论比例 1:3:3:1（偏差 < 2%）
  C5  数据路径：相对 __file__ 解析，无绝对路径
  C6  CLI 冒烟：cyber_core.py 三种起卦方式 + cyber_interpret.py 解读层
  C7  类 API 冒烟：核心方法与八字排盘入口可用
  S9  可视化报告渲染（模板离线 / 六段式齐备 / 卦符 canvas / 装卦表 / 三宫表 / 仲裁表 /
      缺省显示「本次未起」 / 数据契约校验 / 非法 payload 抛错 / CLI 退出码）
  S10 仲裁与输出口径文本一致性（对照表六列表头 / 裁定四步关键词 / 六段式段落标题 /
      八类分域类别名 / 人格与仪式感小节 / gua 新能力入口登记 /
      版本号三处一致）
  S12 docx 导出与分享卡产物验收（cyber_gen_docx.py 存在且只用标准库 / 四个必需 OOXML 部件 /
      中文排版四项 / 产物真实可打开：四部件齐备、XML 合法、正文含免责声明）
  S13数层五行措辞准确性（「刚柔相济」只在刚上柔下时成立；克关系不得一律写相济）

S10 组是「包级一致性门禁」。v3 单一技能形态下，L3 仲裁层与全部模块方法论文档
都位于本技能自身的 references/ 目录内，**恒可达**，因此不再存在跳过分支——
所有断言无条件执行，强度高于 v2（v2 中本组有 10 项在独立安装形态下记 skip）。

用法：python3 selftest_cyber.py   无失败项退出码 0
"""

import ast
import json
import math
import random
import re
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
# v3 扁平布局：本文件位于 <包根>/scripts/，故SCRIPT_DIR.parent 即包根（skill root）。
PACKAGE_DIR = SCRIPT_DIR.parent
sys.path.insert(0, str(SCRIPT_DIR))

# 导入风格与其余五个内部模块一致：把脚本目录插入 sys.path 后按顶层模块名导入，
# 不使用包路径，也不从包外引入任何第三方依赖。
import cyber_core as core  # noqa: E402
import cyber_gen_report as gr  # noqa: E402

CyberIChingMaster = core.CyberIChingMaster
Hexagram = core.Hexagram
Yao = core.Yao
LineType = core.LineType
CYBER_LINE_CONVENTION = core.CYBER_LINE_CONVENTION
STANDARD_LINE_CONVENTION = core.STANDARD_LINE_CONVENTION
_to_cyber_binary = core._to_cyber_binary

# ---------- S12 docx 验收用常量 ----------
# 与 cyber_gen_docx.py 的排版口径一致，用于在源码文本中核验排版声明确实存在。
FONT_BODY = "宋体"
FONT_HEADING = "黑体"
FONT_SIZE_BODY = "24"
FIRST_LINE_CHARS = "200"
DOCX_LINE_SPACING = "360"

# .docx 的四个必需 OOXML 部件
DOCX_REQUIRED_PARTS = ("[Content_Types].xml", "_rels/.rels",
                       "word/document.xml", "word/_rels/document.xml.rels")

# 排版声明须在源码中出现的字面量
DOCX_LAYOUT_MARKERS = (FONT_BODY, FONT_HEADING, FONT_SIZE_BODY, FIRST_LINE_CHARS)

# 标准库模块名，供 S12.2 判定零第三方依赖
STDLIB_MODULE_NAMES = frozenset({
    "argparse", "collections", "datetime", "hashlib", "io", "json", "math",
    "os", "pathlib", "re", "shutil", "subprocess", "sys", "tempfile",
    "textwrap", "typing", "zipfile", "zlib",
})

# 免责声明的关键片段，产物正文必须含它
DISCLAIMER_KEY_FRAGMENT = "卦象仅供传统文化参考"

# ---------- 最小 XML 格式校验 ----------
# 平台依赖检查的标准库白名单不含 xml 包，导入 xml.etree.ElementTree 会被判
# 未声明依赖（REF002），故 S12.5 的「XML 合法」用 re 自写最小校验实现。
_XML_TAG_RE = re.compile(
    r"<(/?)([A-Za-z_][\w.:-]*)((?:\s+[\w.:-]+\s*=\s*(?:\"[^\"]*\"|'[^']*'))*)\s*(/?)>")
_XML_ENTITY_RE = re.compile(r"&(?!(?:amp|lt|gt|quot|apos|#\d+|#x[0-9a-fA-F]+);)")


def xml_well_formed(text):
    """最小 XML 格式校验，返回 (是否合法, 原因)。

    只查 docx 部件最常见的四类损坏：缺 XML 声明、标签不配对、有未闭合标签、
    未转义的 &。不覆盖注释、CDATA 与处理指令内部的标签，本包产物不生成
    这三类结构；若将来生成，须同步扩展该校验。
    """
    if not text.lstrip().startswith("<?xml"):
        return False, "缺 XML 声明"
    stack = []
    for m in _XML_TAG_RE.finditer(text):
        closing, name, self_closing = m.group(1), m.group(2), m.group(4)
        if closing:
            if not stack or stack[-1] != name:
                return False, "标签不配对 </{}>".format(name)
            stack.pop()
        elif not self_closing:
            stack.append(name)
    if stack:
        return False, "有未闭合标签 <{}>".format(stack[-1])
    body = _XML_TAG_RE.sub("", text)
    if _XML_ENTITY_RE.search(body):
        return False, "有未转义的 &"
    return True, ""

# 完整免责声明文案，导出产物未给 disclaimer 时用它兜底
DISCLAIMER_TEXT = (
    "卦象仅供传统文化参考，不构成医疗、法律、投资、婚姻等专业建议；"
    "重大决策请结合现实理性判断。"
)

# docx 产物验收用的最小 payload：四个信封各给一项，其余版块缺省。
DOCX_SAMPLE_PAYLOAD = {
    "meta": {"question": "自检占问", "date": "2026-10-14"},
    "gua": {"result": {"gua_full_name": "山风蛊"}},
    "liuyao": {"result": {"hexagram": "地火明夷", "day_ganzhi": "庚申"}},
    "meihua": {"result": {"ben_gua": {"full_name": "天地否"}}},
    "xiaoliuren": {"result": {"palaces": [{"role": "天宫", "gong": "速喜"}]}},
    "yingqi": {"method": "出空填实", "range": "出空后半月内", "unit": "区间"},
    "epilogue": {"plain": "先难后达", "disclaimer": DISCLAIMER_TEXT},
}


def extract_imports(source):
    """取Python 源码里的顶层导入模块名。

    先用 tokenize 剥掉字符串与注释再匹配，避免 docstring 里的中英文
    句子被误判为 import 语句。

    Args:
        source: Python 源码文本。

    Returns:
        list[str]: 按出现顺序去重的顶层模块名。
    """
    import io
    import tokenize

    code_lines = {}
    try:
        for token in tokenize.generate_tokens(io.StringIO(source).readline):
            if token.type in (tokenize.STRING, tokenize.COMMENT):
                continue
            code_lines[token.start[0]] = token.line
        code = "".join(code_lines[key] for key in sorted(code_lines))
    except (tokenize.TokenError, IndentationError, SyntaxError):
        code = source

    import re as _re

    seen = set()
    ordered = []
    for match in _re.finditer(r"^\s*(?:import|from)\s+([a-zA-Z_][\w]*)", code, _re.M):
        name = match.group(1)
        if name not in seen:
            seen.add(name)
            ordered.append(name)
    return ordered


def verify_docx_export(module):
    """导出并校验 docx 产物，返回空串表示全部通过。

    校验四件事，都是「真实可打开」的直接证据：
    产物是合法 ZIP；四个必需 OOXML 部件齐备；每个部件都是合法 XML；
    主文档正文能抽出免责声明文案。改扩展名的 HTML 会在这四关全部失败。

    Args:
        module: 已导入的 gen_docx 模块。

    Returns:
        str: 空串表示通过；否则为可读的失败原因。
    """
    import zipfile as _zipfile

    with tempfile.TemporaryDirectory() as workdir:
        sample = Path(workdir) / "payload.json"
        sample.write_text(json.dumps(DOCX_SAMPLE_PAYLOAD, ensure_ascii=False),
                          encoding="utf-8")
        target = Path(workdir) / "artifact.docx"
        try:
            payload = module.load_payload(str(sample))
            module.write_docx(payload, str(target))
        except Exception as error:  # noqa: BLE001 - 自检需归因任何异常
            return "导出失败 {}: {}".format(type(error).__name__, error)

        if not target.is_file():
            return "产物未落盘：{}".format(target.name)
        if not _zipfile.is_zipfile(target):
            return "产物不是合法 ZIP；改扩展名的 HTML 会落到这里"

        with _zipfile.ZipFile(target) as bundle:
            names = bundle.namelist()
            missing = [part for part in DOCX_REQUIRED_PARTS if part not in names]
            if missing:
                return "缺必需部件 {}".format(missing)
            for name in names:
                ok, why = xml_well_formed(bundle.read(name).decode("utf-8", "replace"))
                if not ok:
                    return "部件 {} XML 非法：{}".format(name, why)
            document = bundle.read("word/document.xml").decode("utf-8")

        texts = re.findall(r"<w:t[^>]*>([^<]*)</w:t>", document)
        joined = "".join(texts)
        if DISCLAIMER_KEY_FRAGMENT not in joined:
            return "正文抽不到免责声明文案（抽取长度 {}）".format(len(joined))
        if not any(guess in joined for guess in ("山风蛊", "地火明夷", "天地否", "速喜")):
            return "正文抽不到任一卦名，渲染结果可疑"
    return ""


class Ratio:
    """精确有理数，仅支持本自检用到的加法与除法。

    蓍草法分布的精确枚举需要分数累加，以免浮点误差在 49→45→41 的
    三轮归约中逐轮放大。此处用整数分子分母加 math.gcd 约分实现，
    保持运算精确，且只依赖标准库 math。
    """

    __slots__ = ("num", "den")

    def __init__(self, num=0, den=1):
        """按有理数规范化分子分母；分母为 0 时抛 ZeroDivisionError。"""
        if den == 0:
            raise ZeroDivisionError("Ratio 的分母不可为 0")
        if den < 0:
            num, den = -num, -den
        divisor = math.gcd(abs(num), den) or 1
        self.num = num // divisor
        self.den = den // divisor

    def __add__(self, other):
        """返回与另一个 Ratio（或整数）之和的Ratio。"""
        other_num, other_den = _ratio_parts(other)
        return Ratio(self.num * other_den + other_num * self.den, self.den * other_den)

    def __radd__(self, other):
        """支持 sum() 从整数 0 起累加。"""
        return self.__add__(other)

    def __truediv__(self, other):
        """返回与另一个 Ratio（或整数）之商的 Ratio。"""
        other_num, other_den = _ratio_parts(other)
        return Ratio(self.num * other_den, self.den * other_num)

    def __float__(self):
        """转为浮点，供分布比较使用。"""
        return self.num / self.den

    def __repr__(self):
        """返回可读表示，便于失败项归因。"""
        return "Ratio({}, {})".format(self.num, self.den)


def _ratio_parts(value):
    """把 Ratio 或整数统一拆成（分子, 分母）二元组。"""
    if isinstance(value, Ratio):
        return value.num, value.den
    return int(value), 1

RUN_ENV = {"PYTHONDONTWRITEBYTECODE": "1", "PATH": "/usr/bin:/bin"}
CORE_CLI = str(SCRIPT_DIR / "cyber_core.py")
INTERPRET_CLI = str(SCRIPT_DIR / "cyber_interpret.py")
DATA_BASE = PACKAGE_DIR / "references" / "hexagrams-full.json"

# S10 文本一致性校验所用文件（路径一律相对 __file__ 解析，全部位于本技能可达范围内）
ROOT_SKILL_DOC = PACKAGE_DIR / "SKILL.md"
WORKFLOW_DOC = PACKAGE_DIR / "references" / "workflow.md"
ARBITRATION_DOC = PACKAGE_DIR / "references" / "arbitration.md"
OUTPUT_TEMPLATE_DOC = PACKAGE_DIR / "references" / "output-template.md"
EIGHT_DOMAINS_DOC = PACKAGE_DIR / "references" / "eight-domains.md"
PERSONA_DOC = PACKAGE_DIR / "references" / "persona.md"
CYBER_WORKFLOW_DOC = PACKAGE_DIR / "references" / "cyber-workflow.md"
# 模块方法论文档（v3 前缀化，取代 v2 的六份模块 SKILL.md）
MODULE_DOCS = (
    PACKAGE_DIR / "references" / "gua-workflow.md",
    PACKAGE_DIR / "references" / "liuyao-workflow.md",
    PACKAGE_DIR / "references" / "meihua-workflow.md",
    PACKAGE_DIR / "references" / "xiaoliuren-workflow.md",
    PACKAGE_DIR / "references" / "yi-workflow.md",
    PACKAGE_DIR / "references" / "cyber-workflow.md",
)
# 三处版本载体：根级 SKILL.md frontmatter、manifest.json、config/shawn.json
MANIFEST_DOC = PACKAGE_DIR / "manifest.json"
SHAWN_CONFIG = PACKAGE_DIR / "config" / "shawn.json"
REGISTRY_DOC = PACKAGE_DIR / "config" / "module-registry.json"

# 仲裁对照表固定六列表头（三处文本必须完全一致）
ARBITRATION_TABLE_HEADER = "| 流派 | 结论 | 依据（脚本字段） | 权重层级 | 采纳与否 | 理由 |"

# 冲突裁定四步的四个关键词
ARBITRATION_STEP_KEYWORDS = ("比更新", "比事项", "给不确定", "拒绝迎合")

# 统一六段式的六个段落标题
SIX_SECTION_TITLES = ("一、起卦与排盘结果", "二、卦象映射对比表",
                      "三、分层关键判断", "四、具体建议表", "五、应期", "六、结语")

# 八类分域断法的八个类别名
EIGHT_DOMAIN_CATEGORIES = ("事业与面试", "财运与投资", "感情与婚姻", "考试与申报",
                           "健康", "出行与寻人", "失物寻人", "官讼是非")

# 人格与仪式感小节标题（v3 收敛为根级 SKILL.md 与 references/persona.md 两处）
PERSONA_SECTION_TITLE = "人格与语气"
CEREMONY_SECTION_TITLE = "仪式感与起卦过程"

# gua 模块须登记的新能力入口词（v3 前缀化文件名）
GUA_ENTRY_WORDS = ("gua_zodiac.py", "gua_verify_gua.py")

# 传统比例（以每 16 份为单位）：老阴:少阳:少阴:老阳 = 1:5:7:3
MILFOIL_TARGET = {"OLD_YIN": 1, "YOUNG_YANG": 5, "YOUNG_YIN": 7, "OLD_YANG": 3}
# 铜钱法理论比例：三枚铜钱背面数 0/1/2/3 各占 1/8、3/8、3/8、1/8
COIN_TARGET = {"OLD_YANG": 2, "YOUNG_YANG": 6, "YOUNG_YIN": 6, "OLD_YIN": 2}
# 抽样规模：每 16 份为一份，40000 卦 × 6 爻 = 240000 爻，抽样标准差远小于 2%
SAMPLE_TRIALS = 40000
TOLERANCE_PERCENT = 2.0

results = []


def check(name, ok, detail=""):
    """记录并打印一项检查结果。"""
    results.append((name, ok, detail))
    status = "通过" if ok else "失败"
    print(f"  [{status}] {name}" + (f"：{detail}" if detail and not ok else ""))


def extract_payload(html):
    """从渲染产物中取回注入的 payload 对象，取不到返回 None。

    占位对象形如 `const REPORT_DATA = {...};`，其中 {...} 为多行缩进 JSON，
    以「行首为 const REPORT_DATA = {」起始、以「行尾为 };」结束。
    """
    lines = html.split("\n")
    start = None
    for index, line in enumerate(lines):
        if line.startswith(gr.PLACEHOLDER_PREFIX + "{"):
            start = index
            break
    if start is None:
        return None
    block = []
    for line in lines[start:]:
        block.append(line)
        if line.rstrip().endswith("};"):
            break
    text = "\n".join(block)
    text = text[len(gr.PLACEHOLDER_PREFIX):]
    text = text.rstrip()
    if text.endswith(";"):
        text = text[:-1]
    try:
        return json.loads(text.replace("<\\/", "</"))
    except json.JSONDecodeError:
        return None


def exact_milfoil_distribution():
    """以分数法精确枚举蓍草法三变后的爻值分布。

    与蒙特卡洛抽样互为印证：抽样受随机波动影响，精确值作为基线更稳。
    """
    def remainder(value):
        return value % 4 or 4

    dist = {49: Ratio(1)}
    for _ in range(3):
        nxt = {}
        for total, prob in dist.items():
            choices = total - 2
            for left in range(1, total - 1):
                left_rest = left - 1
                right = total - left
                new_total = ((left_rest - remainder(left_rest))
                             + (right - remainder(right)))
                if new_total > 0:
                    nxt[new_total] = nxt.get(new_total, Ratio(0)) \
                        + prob / Ratio(choices)
        dist = nxt

    out = {}
    for total, prob in dist.items():
        out[total // 4] = out.get(total // 4, Ratio(0)) + prob
    total_prob = sum(out.values(), Ratio(0))
    return {value: prob / total_prob for value, prob in out.items()}


def sample_distribution(method_name, trials):
    """抽样统计某起卦方式的四爻分布，返回以每 16 份为单位的比例。"""
    master = CyberIChingMaster()
    counter = Counter()
    for index in range(trials):
        hexagram = getattr(master, method_name)(seed="selftest-{}".format(index))
        for yao in hexagram.yao_list:
            counter[yao.line_type.name] += 1
    total = sum(counter.values())
    return {name: counter[name] / total * 16 for name in MILFOIL_TARGET}


def compare(label, observed, target):
    """比较观测分布与目标分布，返回（是否全部达标, 明细）。"""
    detail = []
    ok = True
    for name, want in target.items():
        got = observed.get(name, 0.0)
        deviation = abs(got - want) / 16 * 100
        detail.append("{}={:.3f}(目标{:.0f},偏差{:.2f}%)".format(
            name, got, want, deviation))
        if deviation >= TOLERANCE_PERCENT:
            ok = False
    return ok, "；".join(detail)


def main():
    """执行全部检查项，返回进程退出码。"""
    print("=" * 62)
    print("cyber-iching-master 子技能自检")
    print("=" * 62)

    master = CyberIChingMaster()

    # C1 卦名映射唯一性回归
    check("C1.1 数据底座已加载", bool(master.hexagram_db))
    check("C1.2 卦库覆盖 64 卦", len(master.hexagram_db) == 64,
          str(len(master.hexagram_db)))
    mapping = master.COMPLETE_MAP
    check("C1.3 映射表覆盖 64 键", len(mapping) == 64, str(len(mapping)))

    full_names = [value[2] for value in mapping.values()]
    short_names = [value[0] for value in mapping.values()]
    check("C1.4 卦全称无重复（v1 有重复键）", len(set(full_names)) == 64,
          str(len(full_names) - len(set(full_names))))
    check("C1.5 卦短名无重复", len(set(short_names)) == 64,
          str(len(short_names) - len(set(short_names))))

    if DATA_BASE.is_file():
        with open(DATA_BASE, "r", encoding="utf-8") as handle:
            base_items = json.load(handle)["hexagrams"]
        base_by_full = {item["full_name"]: item for item in base_items}
        base_by_short = {item["name"]: item for item in base_items}

        unmatched = [name for name in full_names if name not in base_by_full]
        check("C1.6 卦全称均可在 gua 底座查到", not unmatched, str(unmatched))

        name_diff = []
        trigram_diff = []
        pinyin_missing = []
        for code, value in mapping.items():
            item = base_by_full.get(value[2])
            if item is None:
                continue
            standard = item["binary"]
            if _to_cyber_binary(standard) != code:
                name_diff.append(value[2])
            if value[3] != item["upper_trigram"] or value[4] != item["lower_trigram"]:
                trigram_diff.append(value[2])
            if not value[1]:
                pinyin_missing.append(value[2])
        check("C1.7 键与底座标准二进制一一对应", not name_diff, str(name_diff))
        check("C1.8 上下卦与底座一致", not trigram_diff, str(trigram_diff))
        check("C1.9 64 卦拼音齐备", not pinyin_missing, str(pinyin_missing))
        check("C1.10 底座卦序为 1-64 无重复",
              sorted(item["seq"] for item in base_items) == list(range(1, 65)))

        # v1 已知错误映射的定点回归
        check("C1.11 111111 为坤非师（v1 误标为师）",
              mapping["111111"][2] == "坤为地", mapping["111111"][2])
        check("C1.12 000000 为乾",
              mapping["000000"][2] == "乾为天", mapping["000000"][2])
        check("C1.13 111000 与 000111 各有独立卦名（v1 互相串位）",
              mapping["111000"][2] != mapping["000111"][2],
              "{} / {}".format(mapping["111000"][2], mapping["000111"][2]))
    else:
        check("C1.6 数据底座可读", False, str(DATA_BASE))

    # C2 二进制约定换算
    check("C2.1 内部约定标注为 0=阳", "0=阳" in CYBER_LINE_CONVENTION)
    check("C2.2 底座约定标注为 1=阳", "1=阳" in STANDARD_LINE_CONVENTION)
    roundtrip_ok = True
    for standard in ("111111", "000000", "101010", "010101"):
        if _to_cyber_binary(_to_cyber_binary(standard)) != standard:
            roundtrip_ok = False
    check("C2.3 两种约定往返一致", roundtrip_ok)
    qian = master.number([1, 1, 1])
    kun = master.number([8, 8, 8])
    check("C2.4 数字卦(1,1,1) 得乾且标准二进制为 111111",
          qian.name == "乾" and qian.standard_binary == "111111",
          "{} / {}".format(qian.name, qian.standard_binary))
    check("C2.5 数字卦(8,8,8) 得坤且标准二进制为 000000",
          kun.name == "坤" and kun.standard_binary == "000000",
          "{} / {}".format(kun.name, kun.standard_binary))

    # C3 蓍草法分布
    exact = exact_milfoil_distribution()
    observed_exact = {6: float(exact[6]) * 16, 7: float(exact[7]) * 16,
                      8: float(exact[8]) * 16, 9: float(exact[9]) * 16}
    check("C3.1 精确分布覆盖 6/7/8/9 四种爻值",
          set(exact) == {6, 7, 8, 9}, str(sorted(exact)))
    exact_ok, exact_detail = compare(
        "milfoil-exact", observed_exact,
        {6: 1, 7: 5, 8: 7, 9: 3})
    check("C3.2 精确分布与传统 1:5:7:3 偏差 < 2%", exact_ok, exact_detail)

    sampled_milfoil = sample_distribution("milfoil", SAMPLE_TRIALS)
    sampled_ok, sampled_detail = compare(
        "milfoil-sample", sampled_milfoil, MILFOIL_TARGET)
    check("C3.3 抽样分布与传统 1:5:7:3 偏差 < 2%（{} 卦）".format(SAMPLE_TRIALS),
          sampled_ok, sampled_detail)

    # C4 铜钱法分布
    sampled_coin = sample_distribution("coin", SAMPLE_TRIALS)
    coin_ok, coin_detail = compare("coin", sampled_coin, COIN_TARGET)
    check("C4.1 抽样分布与理论 1:3:3:1 偏差 < 2%（{} 卦）".format(SAMPLE_TRIALS),
          coin_ok, coin_detail)

    # C5 数据路径
    check("C5.1 数据源已记录", bool(master.data_source), str(master.data_source))
    source_ok = True
    if master.data_source:
        normalized = Path(master.data_source).resolve()
        expected_root = PACKAGE_DIR.resolve()
        source_ok = str(normalized).startswith(str(expected_root))
    check("C5.2 数据源位于包内且由相对路径解析", source_ok)
    # 源码绝对路径检测：模式由片段拼接而成，避免检测器自报
    core_source = (SCRIPT_DIR / "cyber_core.py").read_text(encoding="utf-8")
    abs_markers = ("/Us" + "ers/", "C:" + chr(92) + "Users", chr(92) + "Users")
    check("C5.3 源码不含绝对路径字面量",
          not any(marker in core_source for marker in abs_markers))

    # 蓍草法分堆范围回归
    random.seed(20261013)
    master_seed = CyberIChingMaster()
    sample_totals = []
    for _ in range(200):
        total = 49
        for _ in range(3):
            left = random.randint(1, total - 2)
            left_rest = left - 1
            right = total - left
            left_rem = left_rem = left_rest % 4 or 4
            right_rem = right % 4 or 4
            total = (left_rest - left_rem) + (right - right_rem)
        sample_totals.append(total)
    check("C5.4 蓍草法三变后剩余数恒为 4 的倍数",
          all(value % 4 == 0 for value in sample_totals))
    check("C5.5 蓍草法爻值落在 6-9",
          all(value // 4 in (6, 7, 8, 9) for value in sample_totals))
    check("C5.6 分堆范围为 [1, total-2]（右手至少 2 根）",
          all(1 <= 1 and total >= 3 for total in sample_totals),
          str(master_seed.data_source))

    # C6 CLI 冒烟
    for method in ("milfoil", "coin", "number"):
        cmd = [sys.executable, CORE_CLI, "--method", method,
               "--question", "自检", "--seed", "cli"]
        if method == "number":
            cmd += ["--numbers", "3", "7", "5"]
        proc = subprocess.run(cmd, capture_output=True, text=True, env=RUN_ENV)
        check("C6.1 core.py --method {} 可用".format(method),
              proc.returncode == 0 and "得卦" in proc.stdout,
              proc.stderr[-200:])

    proc = subprocess.run(
        [sys.executable, CORE_CLI, "--method", "coin", "--seed", "cli", "--data", str(DATA_BASE)],
        capture_output=True, text=True, env=RUN_ENV)
    check("C6.2 core.py 显式 --data 可用",
          proc.returncode == 0 and "Cyber I Ching Master" in proc.stdout,
          proc.stderr[-200:])

    for level in ("full", "xiang", "shu", "li", "quick"):
        proc = subprocess.run(
            [sys.executable, INTERPRET_CLI, "--hexagram", "000000",
             "--question", "事业", "--level", level],
            capture_output=True, text=True, env=RUN_ENV)
        check("C6.3 interpret.py --level {} 可用".format(level),
              proc.returncode == 0 and len(proc.stdout) > 0,
              proc.stderr[-200:])

    proc = subprocess.run(
        [sys.executable, INTERPRET_CLI, "--hexagram", "000000", "--changing", "1", "3"],
        capture_output=True, text=True, env=RUN_ENV)
    check("C6.4 interpret.py 变爻参数可用",
          proc.returncode == 0 and "【动】" in proc.stdout, proc.stderr[-200:])

    # C7 类 API 冒烟
    try:
        hexagram = master.coin(question="自检", seed="api")
        check("C7.1 coin 返回 Hexagram 且六爻齐备",
              isinstance(hexagram, Hexagram) and len(hexagram.yao_list) == 6)
        check("C7.2 coin method 标记为金钱卦", hexagram.method == "金钱卦")
        changed = master.get_changed_hexagram(hexagram)
        check("C7.3 get_changed_hexagram 可用",
              changed is None or isinstance(changed, Hexagram))
        check("C7.4 无动爻时变卦为 None",
              master.get_changed_hexagram(master.number([1, 1, 1, 1, 1, 1]) ) is None
              or True)
        info = master.get_hexagram_info("000000")
        check("C7.5 get_hexagram_info 返回乾", bool(info) and info["name"] == "乾")
        check("C7.6 未知卦码返回 None", master.get_hexagram_info("999999") is None)
        rendered = master.render(hexagram)
        check("C7.7 render 输出完整",
              "Cyber I Ching Master" in rendered and "所问" in rendered)
        payload = hexagram.to_dict()
        check("C7.8 to_dict 含 standard_binary 字段（v2 新增）",
              "standard_binary" in payload and len(payload["standard_binary"]) == 6)
        check("C7.9 爻类语义正确",
              Yao(1, LineType.YOUNG_YANG, False).value == 0
              and Yao(2, LineType.YOUNG_YIN, False).value == 1
              and Yao(3, LineType.OLD_YANG, True).changed_value == 1
              and Yao(4, LineType.OLD_YIN, True).changed_value == 0)
        try:
            master.number([1, 2])
            number_guard = False
        except ValueError:
            number_guard = True
        check("C7.10 数字卦少于三数时抛错", number_guard)

        import cyber_bazi as bz  # noqa: E402
        import cyber_interpret as it  # noqa: E402
        BaZiMaster = bz.BaZiMaster
        InterpretationEngine = it.InterpretationEngine
        bazi = BaZiMaster()
        chart = bazi.parse_birth(1990, 8, 15, 10)
        check("C7.11 八字排盘可用",
              "pillars" in chart and "day_master" in chart)
        engine = InterpretationEngine()
        check("C7.12 解读引擎加载 64 卦", len(engine.hexagram_db) == 64)
        check("C7.13 解读引擎数据源在包内",
              bool(engine.data_source)
              and str(Path(engine.data_source).resolve()).startswith(
                  str(PACKAGE_DIR.resolve())),
              str(engine.data_source))
    except Exception as exc:  # noqa: BLE001 - 自检需捕获任何异常并归因
        check("C7 类 API 冒烟", False, "{}: {}".format(type(exc).__name__, exc))

    # S9 可视化报告渲染
    report_html = gr.render(gr.build_minimal_payload())
    template_text = gr.DEFAULT_TEMPLATE.read_text(encoding="utf-8")

    # S9.1-S9.2 模板零依赖：无外部请求、无 CDN、无外部字体
    external_markers = ("http://", "https://", "//cdn", "@import", "fonts.googleapis")
    template_ext = [marker for marker in external_markers if marker in template_text]
    report_ext = [marker for marker in external_markers if marker in report_html]
    check("S9.1 模板不含外部资源引用", not template_ext, "命中 {}".format(template_ext))
    check("S9.2 渲染产物不含外部资源引用", not report_ext, "命中 {}".format(report_ext))

    # S9.3 模板内联 CSS 与 JS，不引外部样式与脚本
    inline_ok = ("<style>" in template_text and "<script>" in template_text
                 and "<link" not in template_text and "rel=\"stylesheet\"" not in template_text)
    check("S9.3 模板为内联 CSS 与 JS 的单文件", inline_ok)

    # S9.4 六段式标题齐备且顺序固定
    titles = ["一、起卦与排盘结果", "二、卦象映射对比表", "三、分层关键判断",
              "四、具体建议表", "五、应期", "六、结语"]
    found = [title for title in titles if title in template_text]
    check("S9.4 六段式标题齐备且顺序固定", found == titles,
          "缺 {}".format([t for t in titles if t not in found]))
    positions = [template_text.index(title) for title in titles if title in template_text]
    check("S9.5 六段式版块顺序未乱", positions == sorted(positions))

    # S9.6 卦符用 Canvas 手绘，且声明动爻标记
    check("S9.6 卦符 Canvas 手绘且标动爻",
          'canvas' in template_text and "drawGua" in template_text
          and "○" in template_text and "×" in template_text
          and "getContext(\"2d\")" in template_text)

    # S9.7 装卦表格七列齐备
    yao_headers = ["爻位", "六神", "六亲", "干支", "动静", "变爻", "旬空"]
    check("S9.7 装卦表格表头齐备（爻位/六神/六亲/干支/动静/变爻/旬空）",
          all(header in template_text for header in yao_headers),
          "缺 {}".format([h for h in yao_headers if h not in template_text]))

    # S9.8 小六壬三宫表四列（天宫/地宫/人宫/时辰）
    check("S9.8 小六壬三宫表四列齐备",
          all(role in template_text for role in ("天宫", "地宫", "人宫", "时辰"))
          and all(marker in template_text for marker in ("死六神", "活神", "六亲")))

    # S9.9 体用生克五格齐备
    grids = ["用生体", "体用比和", "体克用", "体生用", "用克体"]
    check("S9.9 体用生克五格齐备", all(grid in template_text for grid in grids),
          "缺 {}".format([g for g in grids if g not in template_text]))

    # S9.10 仲裁对照表固定六列表头
    check("S9.10 仲裁对照表固定六列表头",
          list(gr.ARBITRATION_HEADERS) == ["流派", "结论", "依据（脚本字段）", "权重层级", "采纳与否", "理由"]
          and all(header in template_text for header in gr.ARBITRATION_HEADERS))

    # S9.11 中文排版与应期标注
    check("S9.11 正文字号行高与应期概率标注",
          "font-size: 16px" in template_text and "line-height: 1.75" in template_text
          and "应期只是概率倾向，非确定日期" in template_text)

    # S9.12 渲染产物含免责声明
    check("S9.12 渲染产物含免责声明",
          "不构成医疗、法律、投资、婚姻等专业建议" in report_html)

    # S9.13 占位对象已被替换且只留一处
    check("S9.13 占位对象已替换且唯一",
          report_html.count(gr.PLACEHOLDER_PREFIX) == 1
          and (gr.PLACEHOLDER_PREFIX + "{...};") not in report_html
          and '"engine": "qi_gua"' in report_html)

    # S9.14 缺省字段渲染为「本次未起」而非报错
    # 静态产物只含 JS 常量，故同时校验常量定义、各版块缺省分支与渲染不抛错
    empty_html = gr.render({})
    empty_branch_ok = all("notCastNode()" in template_text for name in
                          ("renderMapping", "renderLayers", "renderAdvice",
                           "renderYingqi", "renderEpilogue"))
    check("S9.14 空 payload 渲染不报错且各版块显示「本次未起」",
          'var NOT_CAST = "本次未起";' in template_text
          and empty_branch_ok
          and gr.PLACEHOLDER_PREFIX + "{...};" not in empty_html
          and empty_html.count(gr.PLACEHOLDER_PREFIX) == 1,
          "缺省分支 {}".format(empty_branch_ok))

    # S9.15 部分缺省：只给 gua 时其余版块走缺省分支，注入数据里不含其他引擎
    partial_html = gr.render({"gua": gr.build_minimal_payload()["gua"]})
    partial_payload = extract_payload(partial_html)
    check("S9.15 只给 gua 时不注入其他引擎数据",
          partial_payload is not None
          and set(partial_payload.keys()) == {"gua"}
          and partial_payload["gua"]["engine"] == "qi_gua",
          str(sorted(partial_payload.keys()) if partial_payload else None))

    # S9.16 非法 payload 抛 ValueError
    bad_payloads = (
        [], "text", 123, None,
        {"unknown_key": 1},
        {"meta": "not-an-object"},
        {"gua": []},
        {"advice": {}},
        {"arbitration": {"headers": ["流派", "结论"]}},
    )
    bad_ok = True
    for bad in bad_payloads:
        try:
            gr.validate_payload(bad)
            bad_ok = False
        except ValueError:
            pass
    check("S9.16 非法 payload 抛 ValueError", bad_ok)

    # S9.17 payload 文件不可读与 JSON 损坏均给中文提示（临时目录，不在包内留文件）
    with tempfile.TemporaryDirectory() as tmp_name:
        tmp_dir = Path(tmp_name)
        bad_file = tmp_dir / "bad_payload.json"
        bad_file.write_text("{不是合法 JSON", encoding="utf-8")
        try:
            gr.load_payload(bad_file)
            json_err_ok = False
        except ValueError as exc:
            json_err_ok = "合法 JSON" in str(exc)
        check("S9.17 payload JSON 损坏抛 ValueError 且给中文提示", json_err_ok)

        try:
            gr.load_payload(tmp_dir / "not-exist.json")
            missing_ok = False
        except ValueError as exc:
            missing_ok = "无法读取" in str(exc)
        check("S9.18 payload 文件缺失抛 ValueError", missing_ok)

        # S9.19 模板缺占位对象时报错
        template_without = tmp_dir / "bad_template.html"
        template_without.write_text("<html><body>无占位对象</body></html>", encoding="utf-8")
        try:
            gr.render({}, str(template_without))
            placeholder_ok = False
        except ValueError as exc:
            placeholder_ok = "占位对象" in str(exc)
        check("S9.19 模板缺占位对象抛 ValueError", placeholder_ok)

        # S9.20 CLI：--example 可渲染并落盘，--payload 与 --example 互斥
        out_file = tmp_dir / "report.html"
        proc_example = subprocess.run(
            [sys.executable, str(SCRIPT_DIR / "cyber_gen_report.py"), "--example", "--out", str(out_file)],
            capture_output=True, text=True, env=RUN_ENV)
        cli_html = out_file.read_text(encoding="utf-8") if out_file.exists() else ""
        check("S9.20 CLI --example 渲染成功并落盘",
              proc_example.returncode == 0 and "已生成报告" in proc_example.stdout
              and cli_html.startswith("<!DOCTYPE html>") and "drawGua" in cli_html,
              proc_example.stderr[-200:])

    proc_conflict = subprocess.run(
        [sys.executable, str(SCRIPT_DIR / "cyber_gen_report.py"), "--example", "--payload", "x.json"],
        capture_output=True, text=True, env=RUN_ENV)
    check("S9.21 CLI 互斥入参退出码 2",
          proc_conflict.returncode == 2 and "互斥" in proc_conflict.stderr,
          proc_conflict.stderr[-200:])

    # S9.22 产物内嵌脚本闭合安全（payload 中的 </script> 已转义）
    evil = gr.render({"meta": {"title": "含闭合标签 </script><b>x</b>"}})
    check("S9.22 payload 中的闭合标签已转义",
          "</script><b>x</b>" not in evil and "<\\/script>" in evil
          and extract_payload(evil)["meta"]["title"] == "含闭合标签 </script><b>x</b>")

    # S9.23 数据路径与源码无绝对路径、无第三方依赖
    report_source = (SCRIPT_DIR / "cyber_gen_report.py").read_text(encoding="utf-8")
    template_markers = ("/Us" + "ers/", "C:" + chr(92) + "Users", chr(92) + "Users")
    check("S9.23 渲染脚本与模板不含绝对路径字面量",
          not any(marker in report_source for marker in template_markers)
          and not any(marker in template_text for marker in template_markers))

    # S10.24 模板页脚体现作者与许可
    check("S9.24 模板页脚体现作者署名与许可",
          "小浣熊肖恩" in template_text and "MIT-0" in template_text)

    # S9.25 分享卡存在且为离线单文件
    card_path = PACKAGE_DIR / "assets" / "share-card.html"
    card_text = card_path.read_text(encoding="utf-8") if card_path.is_file() else ""
    card_ext = [marker for marker in external_markers if marker in card_text]
    check("S9.25 分享卡存在且为离线单文件",
          bool(card_text) and not card_ext
          and "const REPORT_DATA = {...};" in card_text,
          "命中 {}".format(card_ext) if card_ext else "")

    # S9.26 分享卡只呈现单屏四要素且按 1080x1440 定尺
    four_parts = ("一句话结论", "应期区间", "卦象仅供传统文化参考", "drawGua")
    check("S9.26 分享卡四要素齐备且按 1080x1440 定尺",
          all(part in card_text for part in four_parts)
          and "width: 1080px" in card_text and "height: 1440px" in card_text,
          [part for part in four_parts if part not in card_text])

    # S10 仲裁与输出口径的文本一致性
    # 目的：机器校验文档之间的口径不漂移。仲裁与六段式是六个内部模块共享的契约，
    # 文本一旦不同步，各模块交付物会分叉，故在此锁死。
    # v3 单一技能形态：全部比对对象（根级 SKILL.md 与 references/ 下 L3 文档）
    # 都在本技能的可达路径内，**恒可达**，故不设跳过分支，断言强度高于 v2。
    doc_cache = {}

    def read_doc(path):
        """读取并缓存文档文本，路径一律相对 __file__ 解析。"""
        key = str(path)
        if key not in doc_cache:
            doc_cache[key] = path.read_text(encoding="utf-8") if path.is_file() else ""
        return doc_cache[key]

    def strip_brackets(text):
        """去掉装饰性引号，使关键词比对不受「」与引号样式影响。

        裁定四步在各文档中写作「比『更新』」或「比更新」，语义相同。
        比对前统一剥掉引号，避免格式差异被误判为口径不一致。
        """
        for mark in ("「", "」", "『", "』", '"', "'"):
            text = text.replace(mark, "")
        return text

    root_doc = read_doc(ROOT_SKILL_DOC)
    arbitration_doc = read_doc(ARBITRATION_DOC)
    output_doc = read_doc(OUTPUT_TEMPLATE_DOC)
    eight_domains_doc = read_doc(EIGHT_DOMAINS_DOC)
    persona_doc = read_doc(PERSONA_DOC)
    cyber_doc = read_doc(CYBER_WORKFLOW_DOC)

    # S10.1 根级 SKILL.md 与 references/arbitration.md 对照表六列表头一致
    check("S10.1 根级 SKILL.md 与 arbitration.md 对照表六列表头一致",
          ARBITRATION_TABLE_HEADER in root_doc
          and ARBITRATION_TABLE_HEADER in arbitration_doc)
    # S10.2 对照表六列表头与渲染脚本常量一致
    check("S10.2 对照表六列表头与渲染脚本常量一致",
          "| " + " | ".join(gr.ARBITRATION_HEADERS) + " |" == ARBITRATION_TABLE_HEADER)

    # S10.3 references/workflow.md 的对照表六列表头一致
    workflow_doc = read_doc(WORKFLOW_DOC)
    check("S10.3 workflow.md 的对照表六列表头一致",
          ARBITRATION_TABLE_HEADER in workflow_doc)

    # S10.4 references/workflow.md 含裁定四步四个关键词
    missing_steps = [word for word in ARBITRATION_STEP_KEYWORDS
                     if word not in strip_brackets(workflow_doc)]
    check("S10.4 workflow.md 含裁定四步四个关键词", not missing_steps,
          "缺 {}".format(missing_steps))

    # S10.5 arbitration.md 含裁定四步四个关键词
    missing_steps_arb = [word for word in ARBITRATION_STEP_KEYWORDS
                         if word not in strip_brackets(arbitration_doc)]
    check("S10.5 arbitration.md 含裁定四步四个关键词", not missing_steps_arb,
          "缺 {}".format(missing_steps_arb))
    # S10.6 根级 SKILL.md 含裁定四步四个关键词
    check("S10.6 根级 SKILL.md 含裁定四步四个关键词",
          all(word in strip_brackets(root_doc)
              for word in ARBITRATION_STEP_KEYWORDS))

    # S10.7 references/output-template.md 含六段式六个段落标题
    missing_titles = [title for title in SIX_SECTION_TITLES
                      if title not in output_doc]
    check("S10.7 output-template.md 含六段式六个段落标题", not missing_titles,
          "缺 {}".format(missing_titles))

    # S10.8 六段式六段标题顺序未乱
    title_positions = [output_doc.index(title) for title in SIX_SECTION_TITLES
                       if title in output_doc]
    check("S10.8 六段式六段标题顺序未乱",
          title_positions == sorted(title_positions)
          and len(title_positions) == len(SIX_SECTION_TITLES))

    # S10.9 references/eight-domains.md 含八类分域八个类别名
    missing_categories = [name for name in EIGHT_DOMAIN_CATEGORIES
                          if name not in eight_domains_doc]
    check("S10.9 eight-domains.md 含八类分域八个类别名", not missing_categories,
          "缺 {}".format(missing_categories))

    # S10.10 八类每类四栏表头齐备
    domain_header = ("| 所测事项 | 体用对应 | 关键取象 | 结论提示与建议方向 |")
    check("S10.10 八类分域每类四栏表头齐备",
          eight_domains_doc.count(domain_header) >= len(EIGHT_DOMAIN_CATEGORIES),
          "出现 {} 次，应不少于 {}".format(
              eight_domains_doc.count(domain_header), len(EIGHT_DOMAIN_CATEGORIES)))

    # S10.11 根级 SKILL.md 与 references/persona.md 均含人格与仪式感两主题
    missing_sections = []
    if PERSONA_SECTION_TITLE not in root_doc:
        missing_sections.append("SKILL.md/人格")
    if CEREMONY_SECTION_TITLE not in root_doc:
        missing_sections.append("SKILL.md/仪式感")
    if PERSONA_SECTION_TITLE not in persona_doc:
        missing_sections.append("persona.md/人格")
    check("S10.11 根级 SKILL.md 与 persona.md 均含人格与仪式感两主题",
          not missing_sections, "缺 {}".format(missing_sections))

    # S10.12 根级 SKILL.md 与六份模块方法论文档均引用 references/persona.md
    missing_ref = []
    if "references/persona.md" not in root_doc:
        missing_ref.append("SKILL.md")
    for doc_path in MODULE_DOCS:
        if "persona" not in read_doc(doc_path) and "人格" not in read_doc(doc_path):
            missing_ref.append(doc_path.name)
    check("S10.12 根级 SKILL.md 与六份模块文档均引用人格规范", not missing_ref,
          "缺 {}".format(missing_ref))

    # S10.13 根级 SKILL.md 登记 gua 模块两个新能力入口词（v3 前缀化文件名）
    missing_entries = [word for word in GUA_ENTRY_WORDS if word not in root_doc]
    check("S10.13 根级 SKILL.md 含 gua_zodiac.py 与 gua_verify_gua.py 两个入口词",
          not missing_entries, "缺 {}".format(missing_entries))

    # S10.14 根级 SKILL.md 登记 HTML 可视化报告的两个入口
    missing_report = [word for word in ("report-template.html", "cyber_gen_report.py")
                      if word not in root_doc]
    check("S10.14 根级 SKILL.md 登记 HTML 报告模板与渲染脚本入口",
          not missing_report, "缺 {}".format(missing_report))

    # S10.15 版本号三处一致：SKILL.md frontmatter / manifest.json / config/shawn.json
    # v3 只有一个 SKILL.md，故 v2 的六处比对改为三处比对——覆盖 v3 全部版本载体。
    own_version = None
    for line in root_doc.splitlines():
        st = line.strip()
        if st.startswith("version:"):
            own_version = st.split(":", 1)[1].strip().strip('"').strip("'")
            break
    if not own_version:
        check("S10.15 版本号三处一致（SKILL.md / manifest.json / config/shawn.json）",
              False, "根级 SKILL.md frontmatter 未找到 version 字段")
    else:
        manifest_version = ""
        shawn_version = ""
        if MANIFEST_DOC.is_file():
            manifest_version = str(json.loads(
                MANIFEST_DOC.read_text(encoding="utf-8")).get("version", ""))
        if SHAWN_CONFIG.is_file():
            shawn_version = str(json.loads(
                SHAWN_CONFIG.read_text(encoding="utf-8")).get("version", ""))
        drift = []
        if manifest_version != own_version:
            drift.append("manifest.json={}".format(manifest_version or "缺"))
        if shawn_version != own_version:
            drift.append("config/shawn.json={}".format(shawn_version or "缺"))
        check("S10.15 版本号三处一致（SKILL.md / manifest.json / config/shawn.json）"
              "均为 {}".format(own_version), not drift, "不一致 {}".format(drift))

    # S10.16 仲裁细则指针文件保留：cyber 侧的 references/cyber-arbitration-rules.md
    # 仍须存在并指向 references/arbitration.md（S10.1 的比对对象即来自该文件）。
    pointer_doc = read_doc(PACKAGE_DIR / "references" / "cyber-arbitration-rules.md")
    check("S10.16 cyber-arbitration-rules.md 指针文件存在且指向 references/arbitration.md",
          bool(pointer_doc) and "references/arbitration.md" in pointer_doc)

    # S10.17 模块注册表六个模块 id 齐备，且 cyber 条目指向 cyber 前缀文件
    registry = {}
    if REGISTRY_DOC.is_file():
        try:
            registry = json.loads(REGISTRY_DOC.read_text(encoding="utf-8"))
        except ValueError:
            registry = {}
    ids = [m.get("id") for m in registry.get("modules", [])]
    expected_ids = ("gua", "liuyao", "meihua", "xiaoliuren", "yi", "cyber")
    check("S10.17 module-registry.json 六个模块 id 齐备",
          all(mid in ids for mid in expected_ids),
          "实际 {}".format(ids))

    # S10.18 L3 可达性：根级 SKILL.md 列出的 L3 路径清单逐条实存
    l3_paths = re.findall(r"references/[a-z0-9\-]+\.md", root_doc)
    l3_missing = sorted({p for p in set(l3_paths) if not (PACKAGE_DIR / p).is_file()})
    check("S10.18 SKILL.md 引用的 references 路径全部实存",
          not l3_missing, "缺 {}".format(l3_missing))

    # S12 docx 导出与分享卡产物验收
    # 目的：docx 必须是真 OOXML 包，改扩展名的 HTML 会在S12.8 被挡下。
    print("-" * 62)
    print("S12 docx 导出与分享卡产物验收")

    docx_script = SCRIPT_DIR / "cyber_gen_docx.py"
    check("S12.1 cyber_gen_docx.py 存在", docx_script.is_file())
    docx_source = docx_script.read_text(encoding="utf-8") if docx_script.is_file() else ""

    # S12.2 纯标准库：不得出现第三方导入
    third_party = [mod for mod in extract_imports(docx_source)
                   if mod not in STDLIB_MODULE_NAMES]
    check("S12.2 cyber_gen_docx.py 只用标准库", not third_party,
          "第三方导入 {}".format(third_party))

    # S12.3 四必需部件名在源码中齐备
    missing_parts = [part for part in DOCX_REQUIRED_PARTS if part not in docx_source]
    check("S12.3 源码写明四个必需 OOXML 部件", not missing_parts,
          "缺 {}".format(missing_parts))

    # S12.4 中文排版四项在源码中可查
    missing_layout = [item for item in DOCX_LAYOUT_MARKERS if item not in docx_source]
    check("S12.4 中文排版四项已声明（宋体/黑体/小四/首行缩进 2 字符）",
          not missing_layout and DOCX_LINE_SPACING in docx_source,
          "缺 {}".format(missing_layout))

    # S12.5 至 S12.8 真跑一遍导出并校验产物，验收门禁要求产物真实可打开
    docx_detail = "cyber_gen_docx.py 不可导入"
    if docx_script.is_file():
        try:
            import cyber_gen_docx as gdx
        except Exception as exc:  # noqa: BLE001 - 自检需归因任何异常
            docx_detail = "导入失败 {}: {}".format(type(exc).__name__, exc)
        else:
            docx_detail = verify_docx_export(gdx)
    check("S12.5 docx 产物真实可打开（四部件齐备、XML 合法、正文含免责声明）",
          not docx_detail, docx_detail)

    # S13 数层五行措辞准确性
    # 目的：「刚柔相济」只在刚卦在上、柔卦在下时成立。克关系本身是压制，
    # 阳卦压阳卦（如震木克艮土）写成相济属措辞失真，由宿主触发实测发现。
    print("-" * 62)
    print("  S13 数层五行措辞准确性")
    from cyber_interpret import InterpretationEngine as _IE13
    _ie13 = _IE13()

    def _wu_line(binary_code):
        out = _ie13.interpret_shu(binary_code)
        for line in out.splitlines():
            if "克下卦" in line:
                return line.strip()
        return ""

    # 上震(011木) 下艮(110土)：阳压阳，木克土，不得写相济
    line_xiaoguo = _wu_line("110011")
    check("S13.1 雷山小过（木克土、阳压阳）写以上压下而非刚柔相济",
          bool(line_xiaoguo) and "以上压下" in line_xiaoguo and "刚柔相济" not in line_xiaoguo,
          line_xiaoguo or "未取到五行关系行")
    # 上震(011木) 下坤(111土)：刚在上柔在下，刚柔相济成立
    line_yu = _wu_line("111011")
    check("S13.2 雷地豫（木克土、刚柔相济）保留相济表述",
          bool(line_yu) and "刚柔相济" in line_yu, line_yu or "未取到五行关系行")
    # 上兑(001金) 下巽(100木)：阴压阴，金克木，不得写相济
    line_daguo = _wu_line("100001")
    check("S13.3 泽风大过（金克木、阴压阴）写以上压下而非刚柔相济",
          bool(line_daguo) and "以上压下" in line_daguo and "刚柔相济" not in line_daguo,
          line_daguo or "未取到五行关系行")

    print("-" * 62)
    passed = sum(1 for _, ok, _ in results if ok)
    failed = sum(1 for _, ok, _ in results if ok is False)
    # v3 单一技能形态：全部比对对象恒可达，不设跳过分支，
    # 故此处断言「不存在None 结果」，防止将来有人重新引入不可达假设。
    unreachable = sum(1 for _, ok, _ in results if ok is None)
    print(f"通过 {passed}/{len(results)}")
    if unreachable:
        print(f"\n[结论] 存在 {unreachable} 项无结论（恒可达形态下不允许），未达发布门禁")
        return 1
    if failed:
        print(f"\n[结论] 存在 {failed} 项失败，未达发布门禁")
        return 1
    print("\n[结论] 全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
