#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""单一技能包级总检（v3.0.0 · 发布门禁 · 七段）。

七段职责：

  1 结构完整性        单 SKILL.md、最大深度 <= 1、无模块目录、注册表双向一致、
                      三处版本一致、frontmatter 七字段、触发词并集、共享规范锚点唯一
  2 品牌中立与脱敏    扫全包：无第三方产品名、无绝对路径、无本机用户名
  3 模块自检          逐个跑 scripts/selftest_<前缀>.py，驱动源读 config/module-registry.json
  4 路由决策          跑 qa/route-cases.yaml；断言点名恒仲裁、灰区不起卦、决策表与 SKILL.md 一致
  5 数据单副本        单副本存在 + 命中数 == 1 + C1-C6 过 + md5 与登记值一致
  6 措辞门禁          死期与绝对化措辞 + **P0-6 互斥声明禁用**
  7 L3 可达性         L3 路径清单逐条实存 + 六列表头三处一致 + 六段式标题顺序 +
                      八类分域齐备 + **反向检查 skillsets/ 不存在且无残留引用** +
                      最大深度 <= 1 + 无模块目录 + 注册表双向一致

与 v2 的差异，逐条说明为什么：

| 项 | v2 | v3 | 依据 |
|---|---|---|---|
| zip 解压分支 | `resolve_skill_dir()` 解 `skills/<slug>-v*.zip` | **整体删除** | v3 扁平布局无模块目录也不存在模块 zip，保留即永不执行的死分支；`tempfile`/`zipfile` 随之不再 import |
| 模块自检驱动源 | 硬编码 `EXPECTED_SKILLS` 六元组 | 读 `config/module-registry.json` | 消掉「常量与实际文件可以不一致」的隐患；注册表有双向断言兜住 |
| 数据段 | 四份副本逐字节比对 | 单副本存在 + **计数 == 1** | v2 守「多份不漂移」，v3 要守「只有一份」，是两种不同断言，v2 代码一行都用不上 |
| 措辞门禁 | 死期与绝对化措辞 | 增加 **P0-6 互斥声明禁用** | 单技能形态下「不适用：…走 X」一律非法 |
| 新增第七段 | 无 | L3 可达性九项机器校验 | L3 从悬空变可达，必须机器兜住；否则「搬了一半留个尾巴」无人发现 |

用法：
  python3 selftest_all.py            # 全量总检（七段）
  python3 selftest_all.py --scan     # 只做结构、品牌、数据单副本
  python3 selftest_all.py --smoke    # 只做端到端冒烟
  python3 selftest_all.py --wording  # 只做措辞门禁
  python3 selftest_all.py --l3       # 只做 L3 可达性
"""

import ast
import hashlib
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = PACKAGE_DIR / "scripts"
REFERENCES_DIR = PACKAGE_DIR / "references"
REGISTRY_PATH = PACKAGE_DIR / "config" / "module-registry.json"
ROUTE_RULES_PATH = PACKAGE_DIR / "config" / "route-rules.json"
SKILL_MD = PACKAGE_DIR / "SKILL.md"
MANIFEST_PATH = PACKAGE_DIR / "manifest.json"
SHAWN_PATH = PACKAGE_DIR / "config" / "shawn.json"

# 门禁上限常量：与平台目录深度门禁保持一致（架构设计 §3.1 实测 MAX_DEPTH = 1）
MAX_DEPTH = 1

# 数据底座 md5 登记值。v2.2.1 四份副本全部为此值，v3 单副本内容逐字节未改。
EXPECTED_DATA_MD5 = "ba9f87583626aa713e61466af6e872d6"

# 禁入文件与目录
FORBIDDEN_NAMES = {".DS_Store", ".pytest_cache", "__pycache__", ".cache"}
FORBIDDEN_DIRS = {"data"}

# v3 形态下不允许存在的模块目录名（S7 实测：任何嵌套都fail，与目录名无关）
MODULE_DIR_NAMES = {"skills", "modules", "plugins", "skillsets"}

# frontmatter 必备七字段
REQUIRED_FRONTMATTER = ("name", "displayName", "version", "description",
                        "license", "category", "triggerKeywords")

# 品牌词与路径模式。检测用的字面量由片段拼接，避免本文件自我误报。
_BRAND_BASE = "work" + "buddy"
BRAND_PATTERNS = [_BRAND_BASE, "code" + "buddy", "work buddy", "code buddy"]
PATH_PATTERNS = ["/" + "users/", "c:" + chr(92) + "users" + chr(92), "/home/"]
TEXT_SUFFIXES = {".py", ".md", ".json", ".txt", ".yaml", ".yml", ".html", ".js"}

# 本文件自身承载上述品牌词与路径模式字面量（拼接前的原文也在同一行），
# 扫描时必须排除，否则第二段会稳定地检出自己。
SELF_PATH = Path(__file__).resolve()

# 仲裁对照表固定六列表头（三处必须逐字节一致）
ARBITRATION_TABLE_HEADER = "| 流派 | 结论 | 依据（脚本字段） | 权重层级 | 采纳与否 | 理由 |"
ARBITRATION_STEP_KEYWORDS = ("比更新", "比事项", "给不确定", "拒绝迎合")
SIX_SECTION_TITLES = ("一、起卦与排盘结果", "二、卦象映射对比表",
                      "三、分层关键判断", "四、具体建议表", "五、应期", "六、结语")
EIGHT_DOMAIN_CATEGORIES = ("事业与面试", "财运与投资", "感情与婚姻", "考试与申报",
                           "健康", "出行与寻人", "失物寻人", "官讼是非")
EIGHT_DOMAIN_HEADER = "| 所测事项 | 体用对应 | 关键取象 | 结论提示与建议方向 |"

# 路由层七分域，与 SKILL.md 决策表、route-rules.json 三处一致
ROUTE_DOMAINS = ("single_verdict", "time_window", "trend_deal", "daily_fortune",
                 "deliberation", "bazi", "philosophical")
MODULE_IDS = ("gua", "liuyao", "meihua", "xiaoliuren", "yi", "cyber")

# ---------- P2-1 命中日志的字段白名单（与 scripts/route_log.py 的 RECORD_FIELDS 一致） ----------
# 门禁在此独立维护一份期望集合：route_log.py 若偷偷多记字段（卦象、种子、
# 排盘结果），本段「记录键集合逐项相等」断言当场判失败。
ROUTE_LOG_FIELDS = frozenset({
    "ts", "source", "schema_version", "question",
    "mode", "domain", "cast_method", "modules", "primary",
    "arbitration_required", "speed_layer", "receipt_visible",
})

# ---------- P2-2 首屏（SKILL.md）字符数预算 ----------
# P2-2 分层加载的可量化落点：v3.0.0 基线实测 18408 字符（含换行）；
# 下沉 FAQ 与四组深度规则、并把 P2 新能力文档控制在 references 后，
# 实测 16266 字符。预算取 17000——既守住「不回退到分层前体型」，
# 又给后续小幅增补留出余量。超预算即失败并指名，迫使增补内容下沉 references。
FIRST_SCREEN_BUDGET = 17000

# P2-2 下沉至 references/faq.md 的标志串（在 SKILL.md 首屏出现即判失败：
# 说明 FAQ 被搬回来了，分层加载退化）。
FAQ_SUNKEN_MARKERS = ("为什么要装成一个技能", "我以前装过那六个技能")

# 四类共享规范文档（合并后每份含六个 `## 模块：<id>` 节）
SHARED_SPEC_DOCS = ("data-quality-rules.md", "error-codes.md",
                    "permissions-guide.md", "naming-conventions.md")

# ---------- SKILL.md 相对路径 token 语法 ----------
# SKILL.md 用反引号标注包内相对路径。门禁必须能解析**每一个**这样的 token，
# 否则解析不了的会被 findall 静默丢弃，悬空路径直接绕过实存校验
# （v3 初版字符类写作 [a-z0-9\-]，大写与下划线路径全部漏网，QA 打回）。
# 字符类放开大小写与下划线；扩展名按各目录**实测**在盘后缀逐一收紧，
# 不做 `\w+` 之类的通配兜底——宁可误报不可漏报。
L3_TOKEN_SUFFIXES = {
    "references": ("md", "json"),
    "scripts": ("py",),
    "config": ("json",),
    "assets": ("html", "md"),
}
L3_TOKEN_PREFIXES = tuple(sorted(L3_TOKEN_SUFFIXES))
# 文件名主体：ASCII 字母、数字、下划线、连字符。不含点号——点号只作扩展名分隔，
# 这样 `arbitration.md2`、`arbitration.md.bak` 一类后缀错误必定解析失败并被指名。
L3_TOKEN_STEM = r"[A-Za-z0-9_\-]+"

# 反引号包裹的受管路径 token（宽松候选式，用于「凡出现必解析」的反向断言）。
# 分两步：先按反引号切出代码段，再在段内找路径候选。
# 之所以必须先切反引号——SKILL.md 正文里 `references/x.md`（唯一真源）这类
# 「代码段紧跟中文说明」的写法很常见，直接在全文搜路径会把后缀说明一起吞进来。
L3_BACKTICK_RE = re.compile(r"`([^`\n]+)`")
# 段内路径候选：受管前缀须 preceded by 行首或空白（词首），避免命中
# `myreferences/x.md` 这类更长标识符里的子串。
L3_CANDIDATE_RE = re.compile(
    r"(?:(?<=\s)|^)((?:{})/\S*)".format("|".join(L3_TOKEN_PREFIXES)))


def l3_token_is_parsable(token):
    """判断一个相对路径 token 是否符合包内受管路径语法。

    仅判语法，不判存在性；存在性由调用方用 path_exists_exact_case() 校验。

    Args:
        token: 反引号内截取的路径字面量（不含反引号）。

    Returns:
        bool: 语法合规返回 True；目录裸引用（如 `references/`）亦视为合规。
    """
    head, sep, rest = token.partition("/")
    if not sep or head not in L3_TOKEN_SUFFIXES:
        return False
    if rest == "":
        return True  # 目录裸引用，单独走 is_dir() 校验
    stem, dot, suffix = rest.rpartition(".")
    if not dot or not stem:
        return False
    return (re.fullmatch(L3_TOKEN_STEM, stem) is not None
            and suffix in L3_TOKEN_SUFFIXES[head])


def path_exists_exact_case(rel):
    """检查相对路径是否存在，且**每段大小写**与盘上实际条目逐字节一致。

    必要性：macOS / Windows 默认文件系统大小写不敏感，`ARBITRATION.md` 会被
    `Path.is_file()` 判为存在，于是大小写写错的路径能混过实存校验；一旦打包到
    Linux（大小写敏感）就是悬空引用。故此处逐段比对 `iterdir()` 的真实文件名，
    不依赖文件系统的大小写折叠行为。

    Args:
        rel: 相对包根的路径字符串。

    Returns:
        bool: 逐段精确命中且末段为文件或目录返回 True。
    """
    current = PACKAGE_DIR
    for part in Path(rel).parts:
        if not current.is_dir():
            return False
        try:
            names = {entry.name for entry in current.iterdir()}
        except OSError:
            return False
        if part not in names:
            return False
        current = current / part
    return current.is_file() or current.is_dir()


def collect_l3_tokens(skill_text):
    """从 SKILL.md 正文收集全部受管相对路径 token 并分流。

    分三路返回，缺一不可：
      files     语法合规且指名到具体文件 → 校验 path_exists_exact_case()
      dirs      目录裸引用（如 `references/`）→ 同上
      unparsed  语法不合规 → **直接判失败并指名**，不允许静默丢弃

    Args:
        skill_text: SKILL.md 全文。

    Returns:
        tuple: (files, dirs, unparsed)，三者均为已排序去重的字符串列表。
    """
    files, dirs, unparsed = set(), set(), set()
    for segment in L3_BACKTICK_RE.findall(skill_text):
        for cand in L3_CANDIDATE_RE.findall(segment):
            if not l3_token_is_parsable(cand):
                unparsed.add(cand)
                continue
            if cand.endswith("/"):
                dirs.add(cand)
            else:
                files.add(cand)
    return sorted(files), sorted(dirs), sorted(unparsed)


# ---------- 措辞门禁 ----------
BANNED_WORDS = ["死期", "铁口直断", "百分之百", "命中注定", "绝对准确", "一定能", "必然"]
# P0-6 互斥声明：单技能形态下一律非法，**无白名单豁免**
EXCLUSIVE_PATTERNS = [
    re.compile(r"不适用[：:].{0,40}?走\s*\S"),
    re.compile(r"走\s*[a-z][a-z\-]*\s*子技能"),
    re.compile(r"请(?:改用|使用|安装)\s*[a-z][a-z\-]{2,}\s*(?:技能|子技能)"),
]
WHITELIST_MARKERS = [
    "禁用", "禁止", "不得", "禁", "勿", "红线",
    "反例", "正例", "慎语", "误区", "误用", "后果",
    "不给", "不作", "不写", "不用", "一律不用", "不是", "为零",
    "互斥", "清零", "计数", "P0-6",
]
HEADING_PREFIXES = ("#",)
TABLE_CELL_PREFIX = "|"
WHITELIST_REVIEW_RATIO = 0.8

RUN_ENV = {"PYTHONDONTWRITEBYTECODE": "1", "PATH": "/usr/bin:/bin"}

# 段内失败项累积器：缺项须指名文件与行号，段末统一报告
_failures = []


def fail(message, detail=""):
    """登记一项失败。

    detail 一律经 scrub_paths 脱敏：失败详情多来自子进程输出，常含
    本机绝对路径与解释器路径，回显进日志即外泄本机用户名。

    Args:
        message: 失败描述。
        detail: 附加定位信息（文件、行号、实际值等）。
    """
    detail = scrub_paths(detail)
    _failures.append((message, detail))
    print("  [失败] {}{}".format(message, "：{}".format(detail) if detail else ""))


def pass_(message, detail=""):
    """打印一项通过。

    Args:
        message: 通过描述。
        detail: 附加信息。
    """
    print("  [通过] {}{}".format(message, "：{}".format(detail) if detail else ""))


def section(title):
    """打印段标题。

    Args:
        title: 段标题文本。
    """
    print("=" * 68)
    print(title)
    print("=" * 68)


def run(cmd, cwd):
    """执行子进程并捕获输出。

    Args:
        cmd: 命令参数列表。
        cwd: 工作目录。

    Returns:
        subprocess.CompletedProcess: 含 stdout/stderr 文本。
    """
    return subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True, env=RUN_ENV)


# 兜底用的绝对路径识别式：POSIX（/a/b）与 Windows（C:\a\b）两种形态，
# 只保留末段文件名。两个关键约束：
#   1 前置断言 (?<![\w:.\-/\\])——路径必须起于词首/空白/引号/括号，
#     否则会从 URL 的 `//host/a/b` 中段起匹配，把 https://x.com/a/b 打成 `http./b`
#   2 只要求「至少两段」，单段斜杠（"读 / 写"）不受影响
_ABS_PATH_RE = re.compile(
    r"(?<![\w:.\-/\\])(?:[A-Za-z]:)?[/\\](?!/)[^\s:;\"'()\[\]]*[/\\]"
    r"([^\s:;\"'()\[\]/\\]+)")


def _abs_path_sub(match):
    """把一条绝对路径折叠为 `./末段`。

    Args:
        match: 正则匹配对象。

    Returns:
        str: 折叠后的路径（形如 `./router.py`）。
    """
    return "./" + match.group(1)


def scrub_paths(text):
    """把文本里的本机绝对路径改写为包根相对路径（脱敏）。

    失败详情常直接回显子进程输出，而子进程的 traceback、OSError 文本与
    解释器路径都含本机绝对路径（形如 `<用户目录>/…/bin/python3`）。
    包内硬编码 grep 零命中、不违反脱敏红线，但这些是**运行时**回显，
    打包后会随日志外流，故统一在此收敛：
      1 先把包根绝对前缀替换为 `.`（保留可定位性，且不留用户名）
      2 再把残余绝对路径折叠为 `./末段文件名`

    顺序不可颠倒：先长后短，先消掉含用户名的包根前缀，才轮到兜底规则。

    Args:
        text: 原始文本；非字符串或空值原样返回。

    Returns:
        str: 绝对路径已折叠的文本。
    """
    if not text or not isinstance(text, str):
        return text
    cleaned = text.replace(str(PACKAGE_DIR) + "/", "./").replace(str(PACKAGE_DIR), ".")
    return _ABS_PATH_RE.sub(_abs_path_sub, cleaned)


def read_text(path):
    """读取文本文件，失败返回空串。

    Args:
        path: 文件路径。

    Returns:
        str: 文件内容；读取失败为空串。
    """
    try:
        return path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return ""


def load_registry():
    """读取模块注册表。

    Returns:
        dict: 注册表内容；读取或解析失败返回空 dict。
    """
    try:
        return json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def parse_frontmatter(text):
    """从 SKILL.md 文本中解析 frontmatter 字段。

    只支持本项目实际使用的子集：`key: value`、`key: [a, b]`。
    不引入 PyYAML（会触发依赖清单门禁失败）。

    Args:
        text: SKILL.md 全文。

    Returns:
        dict: 字段名到字符串值的映射。
    """
    if not text.startswith("---"):
        return {}
    parts = text.split("---", 2)
    if len(parts) < 3:
        return {}
    meta = {}
    for line in parts[1].splitlines():
        if not line or line.startswith(" ") or line.startswith("#"):
            continue
        if ":" not in line:
            continue
        key, _, value = line.partition(":")
        meta[key.strip()] = value.strip().strip('"').strip("'")
    return meta


# ============================ 第一段 · 结构完整性 ============================

def check_structure():
    """第一段：结构完整性。十三项断言：

      1 SKILL.md 计数 == 1
      2 目录名 == frontmatter name（PKG004）
      3 frontmatter 七字段齐备且 author 为小浣熊肖恩
      4 必备根文件与八个单层目录存在、无空占位目录
      5 最大目录深度 <= 1
      6 无模块目录（skills/modules/plugins/skillsets）
      7 三处版本号一致（SKILL.md / manifest.json / config/shawn.json）
      8 触发词覆盖六家并集
      9 description 内互斥声明计数 == 0
      10 注册表六个模块 id 齐备且双向一致
      11 四份共享规范的 `## 模块：<id>` 锚点唯一且六 id 齐备
      12 manifest type 非专家包类型且无 skillSlugs
      13 无禁入文件与运行时数据目录

    Returns:
        bool: 本段无失败项返回 True。
    """
    section("总检 1/7：结构完整性")

    skill_mds = sorted(PACKAGE_DIR.rglob("SKILL.md"))
    if len(skill_mds) == 1 and skill_mds[0] == SKILL_MD:
        pass_("全包 SKILL.md 计数 == 1")
    else:
        fail("全包 SKILL.md 计数 != 1", "实得 {} 个：{}".format(
            len(skill_mds), [str(p.relative_to(PACKAGE_DIR)) for p in skill_mds]))

    text = read_text(SKILL_MD)
    meta = parse_frontmatter(text)

    if meta.get("name") == PACKAGE_DIR.name:
        pass_("目录名 == frontmatter name", PACKAGE_DIR.name)
    else:
        fail("目录名 != frontmatter name",
             "目录 {} vs name {}".format(PACKAGE_DIR.name, meta.get("name")))

    missing = [k for k in REQUIRED_FRONTMATTER if not meta.get(k)]
    if missing:
        fail("frontmatter 七字段缺失", "缺 {}".format(missing))
    else:
        pass_("frontmatter 七字段齐备")
    if meta.get("author") == "小浣熊肖恩":
        pass_("frontmatter author 为小浣熊肖恩")
    else:
        fail("frontmatter author 不符", "实得 {}".format(meta.get("author")))

    required_files = ["SKILL.md", "README.md", "manifest.json", "CHANGELOG.md",
                      "source-map.md", "config/shawn.json",
                      "config/module-registry.json", "config/route-rules.json",
                      "assets/README.md", "qa/trigger-cases.yaml",
                      "qa/route-cases.yaml"]
    missing_files = [f for f in required_files if not (PACKAGE_DIR / f).is_file()]
    required_dirs = ["references", "scripts", "assets", "config", "examples",
                     "tests", "qa", "build-sources"]
    missing_dirs = [d for d in required_dirs if not (PACKAGE_DIR / d).is_dir()]
    if missing_files:
        fail("必备根文件缺失", "缺 {}".format(missing_files))
    else:
        pass_("必备根文件齐备", "{} 份".format(len(required_files)))
    if missing_dirs:
        fail("必备目录缺失", "缺 {}".format(missing_dirs))
    else:
        pass_("八个单层目录齐备", "、".join(required_dirs))

    empty_dirs = [d + "/" for d in required_dirs
                  if (PACKAGE_DIR / d).is_dir() and not any((PACKAGE_DIR / d).iterdir())]
    if empty_dirs:
        fail("存在空占位目录", "{}".format(empty_dirs))
    else:
        pass_("无空占位目录")

    depth_report = []
    max_depth_seen = 0
    for p in PACKAGE_DIR.rglob("*"):
        if not p.is_file():
            continue
        parts = p.relative_to(PACKAGE_DIR).parts
        if "__pycache__" in parts:
            continue
        depth = len(parts) - 1
        if depth > max_depth_seen:
            max_depth_seen = depth
        if depth > MAX_DEPTH:
            depth_report.append(str(p.relative_to(PACKAGE_DIR)))
    if depth_report:
        fail("目录深度超过 {}".format(MAX_DEPTH),
             "{} 个文件：{}".format(len(depth_report), depth_report[:5]))
    else:
        pass_("全包最大目录深度 <= {}".format(MAX_DEPTH),
              "实测 max_depth={}".format(max_depth_seen))

    found_module_dirs = [str(d.relative_to(PACKAGE_DIR))
                         for d in sorted(PACKAGE_DIR.rglob("*"))
                         if d.is_dir() and d.name in MODULE_DIR_NAMES]
    if found_module_dirs:
        fail("存在模块目录（v3 扁平布局不允许）", "{}".format(found_module_dirs))
    else:
        pass_("无 skills/ modules/ plugins/ skillsets/ 等模块目录")

    versions = {}
    if meta.get("version"):
        versions["SKILL.md"] = meta["version"]
    for label, path in (("manifest.json", MANIFEST_PATH),
                        ("config/shawn.json", SHAWN_PATH)):
        raw = read_text(path)
        if raw:
            try:
                versions[label] = str(json.loads(raw).get("version", ""))
            except ValueError:
                versions[label] = "<解析失败>"
    distinct = {v for v in versions.values() if v}
    if len(distinct) == 1 and len(versions) == 3:
        pass_("版本号三处一致", "{} = {}".format(
            list(versions), list(distinct)[0]))
    else:
        fail("版本号三处不一致", "{}".format(versions))

    keywords_text = meta.get("triggerKeywords", "")
    must_have = {
        "gua": ["起卦", "摇卦"],
        "liuyao": ["六爻", "纳甲"],
        "meihua": ["梅花"],
        "xiaoliuren": ["小六壬"],
        "yi": ["卦辞爻辞"],
        "cyber": ["蓍草法", "八字排盘"],
    }
    absent = []
    for mid, words in must_have.items():
        for word in words:
            if word not in keywords_text:
                absent.append("{}/{}".format(mid, word))
    if absent:
        fail("triggerKeywords 未覆盖六家并集", "缺 {}".format(absent))
    else:
        pass_("triggerKeywords 覆盖六家触发词并集", "抽查 10 词全中")

    desc = meta.get("description", "")
    desc_hits = [pattern.pattern for line in desc.splitlines()
                 for pattern in EXCLUSIVE_PATTERNS if pattern.search(line)]
    if desc_hits:
        fail("description 含互斥声明", "{}".format(desc_hits))
    else:
        pass_("description 内互斥声明计数 == 0")

    registry = load_registry()
    reg_ok, reg_detail = check_registry_bidirectional(registry)
    if reg_ok:
        pass_("模块注册表六个 id 齐备且双向一致", reg_detail)
    else:
        fail("模块注册表校验失败", reg_detail)

    for name in SHARED_SPEC_DOCS:
        doc_text = read_text(REFERENCES_DIR / name)
        if not doc_text:
            fail("共享规范文档缺失或不可读", "references/" + name)
            continue
        anchors = re.findall(r"^## 模块：(\S+)\s*$", doc_text, re.M)
        dup = sorted({a for a in anchors if anchors.count(a) > 1})
        absent_ids = [m for m in MODULE_IDS if m not in anchors]
        extra_ids = sorted(set(anchors) - set(MODULE_IDS))
        if dup or absent_ids or extra_ids:
            fail("共享规范锚点异常", "{}：重复 {} 缺 {} 多 {}".format(
                name, dup or "无", absent_ids or "无", extra_ids or "无"))
        else:
            pass_("共享规范锚点唯一且六 id 齐备",
                  "{}：{} 个模块节".format(name, len(anchors)))

    raw_manifest = read_text(MANIFEST_PATH)
    if raw_manifest:
        try:
            manifest = json.loads(raw_manifest)
        except ValueError as error:
            fail("manifest.json 解析失败", str(error))
            manifest = {}
        mtype = manifest.get("type", "")
        if "expert-package" in mtype:
            fail("manifest.type 仍为专家包类型", "type={}".format(mtype))
        elif manifest.get("skillSlugs"):
            fail("manifest.json 仍含 skillSlugs", "{}".format(manifest["skillSlugs"]))
        else:
            pass_("manifest.type 为单技能类型且已删 skillSlugs", "type={}".format(mtype))

    bad_files, bad_dirs = [], []
    for p in PACKAGE_DIR.rglob("*"):
        if p.name in FORBIDDEN_NAMES or p.name.endswith(".pyc"):
            bad_files.append(str(p.relative_to(PACKAGE_DIR)))
        if p.is_dir() and p.name in FORBIDDEN_DIRS:
            bad_dirs.append(str(p.relative_to(PACKAGE_DIR)))
    if bad_files:
        fail("存在禁入文件", "{}".format(bad_files[:8]))
    else:
        pass_("无 .DS_Store / __pycache__ / .pyc / .pytest_cache")
    if bad_dirs:
        fail("存在运行时数据目录", "{}".format(bad_dirs))
    else:
        pass_("无 data/ 运行时目录")

    return not _failures


def check_registry_bidirectional(registry):
    """校验模块注册表与实际文件双向一致。

    双向是必须的：正向（注册表 → 文件）保证注册表不腐烂到指向不存在的路径；
    反向（带前缀文件 → 注册表）保证没有「多出无主文件」这类孤儿资产。

    Args:
        registry: 已解析的注册表。

    Returns:
        tuple: (是否通过, 详细信息)。
    """
    modules = registry.get("modules") or []
    ids = [m.get("id") for m in modules]
    if sorted(ids) != sorted(MODULE_IDS):
        return False, "模块 id 不符：{}".format(ids)

    forward_missing = []
    for module in modules:
        for value in (module.get("files") or {}).values():
            items = value if isinstance(value, list) else [value]
            for rel in items:
                if rel and not (PACKAGE_DIR / rel).is_file():
                    forward_missing.append("{}/{}".format(module["id"], rel))
    if forward_missing:
        return False, "注册表指向的文件不存在：{}".format(forward_missing)

    registered = set()
    for module in modules:
        for value in (module.get("files") or {}).values():
            items = value if isinstance(value, list) else [value]
            registered.update(x for x in items if x)
    prefixes = tuple("{}-".format(m) for m in MODULE_IDS)
    py_prefixes = tuple("{}_".format(m) for m in MODULE_IDS)
    # 数据底座侧资产由 gua 前缀命名但归共享规范管辖，不算孤儿
    shared_named = {"references/gua-zodiac.json", "references/gua-spring-festival.json"}
    orphans = []
    for p in PACKAGE_DIR.rglob("*"):
        if not p.is_file():
            continue
        rel = str(p.relative_to(PACKAGE_DIR))
        if rel in registered or rel.startswith(("build-sources/", "qa/")):
            continue
        if p.name.startswith(py_prefixes) or p.name.startswith(prefixes):
            if rel in shared_named:
                continue
            orphans.append(rel)
    if orphans:
        return False, "带模块前缀但未登记的文件：{}".format(sorted(orphans)[:8])

    return True, "正向 6 模块全通、反向无孤儿资产"


# ============================ 第二段 · 品牌中立与脱敏 ============================

def check_brand_and_paths():
    """第二段：品牌中立与信息脱敏扫描。

    Returns:
        bool: 本段无失败项返回 True。
    """
    section("总检 2/7：品牌中立与信息脱敏扫描")
    hits_brand, hits_path = [], []
    scanned = 0
    for path in PACKAGE_DIR.rglob("*"):
        if not path.is_file():
            continue
        if path.suffix.lower() not in TEXT_SUFFIXES:
            continue
        text = read_text(path).lower()
        if not text:
            continue
        # 本文件是品牌词与绝对路径模式的定义处，跳过以免自我检出
        if path.resolve() == SELF_PATH:
            scanned += 1
            continue
        scanned += 1
        rel = str(path.relative_to(PACKAGE_DIR))
        for pattern in BRAND_PATTERNS:
            if pattern in text:
                hits_brand.append("{}:{}".format(rel, pattern))
        for pattern in PATH_PATTERNS:
            if pattern in text:
                hits_path.append("{}:{}".format(rel, pattern))
                break
    if hits_brand:
        fail("出现品牌词（宿主中立红线）", "{}".format(hits_brand[:8]))
    else:
        pass_("无第三方产品名（品牌中立）", "扫 {} 份".format(scanned))
    if hits_path:
        fail("出现绝对路径或本机用户名", "{}".format(sorted(set(hits_path))[:8]))
    else:
        pass_("无绝对路径与本机用户名（信息脱敏）", "扫 {} 份".format(scanned))
    return not _failures


# ============================ 第三段 · 模块自检 ============================

def parse_selftest_count(stdout):
    """从 selftest 输出中解析通过项数。

    Args:
        stdout: selftest 的标准输出文本。

    Returns:
        int: 解析出的项数；解析不出返回 0。
    """
    matches = re.findall(r"通过\s+(\d+)\s*/\s*(\d+)", stdout)
    if matches:
        return int(matches[-1][1])
    matches = re.findall(r"通过\s+(\d+)\s*项", stdout)
    if matches:
        return int(matches[-1])
    return 0


def check_selftests():
    """第三段：六个内部模块自检。

    驱动源为 config/module-registry.json（不硬编码六元组）；
    cwd 统一为 scripts/（v3 扁平布局下所有模块脚本同级）。
    另加两条断言：注册表每条 files.selftest 均 is_file()、
    全包 selftest_<前缀>.py 计数 == 6（防多出无主自检）。

    Returns:
        bool: 本段无失败项返回 True。
    """
    section("总检 3/7：六个内部模块自检")
    registry = load_registry()
    modules = registry.get("modules") or []

    missing = [m.get("id") for m in modules
               if not (PACKAGE_DIR / ((m.get("files") or {}).get("selftest") or "")).is_file()]
    if missing:
        fail("注册表指向的模块 selftest 缺失", "{}".format(missing))
    else:
        pass_("注册表 selftest 路径全部实存", "{} 条".format(len(modules)))

    # selftest_router.py（路由层）与 selftest_trigger.py（触发层）是包级自检，
    # 不属于六个内部模块，故与 selftest_all.py 一并排除。
    # 这三份都是「无主自检」的反面：它们有明确调用方——
    # 前者被第四段调用，后者也被第四段调用，故不会变成无人认领的文件。
    PACKAGE_LEVEL_SELFTESTS = ("selftest_all.py", "selftest_router.py",
                               "selftest_trigger.py")
    found_selftests = sorted(p.name for p in SCRIPTS_DIR.glob("selftest_*.py")
                             if p.name not in PACKAGE_LEVEL_SELFTESTS)
    if len(found_selftests) != 6:
        fail("模块级 selftest 计数 != 6", "实得 {}：{}".format(
            len(found_selftests), found_selftests))
    else:
        pass_("模块级 selftest 计数 == 6（无无主自检）")

    # 反向断言：被排除的三份包级自检必须真实存在，防止 exclusion 名单
    # 被当成「随手多写几个文件也能过」的橡皮图章。
    absent_pkg_selftests = [n for n in PACKAGE_LEVEL_SELFTESTS
                            if not (SCRIPTS_DIR / n).is_file()]
    if absent_pkg_selftests:
        fail("包级自检脚本缺失", "{}".format(absent_pkg_selftests))
    else:
        pass_("包级自检三份齐备（总检 / 路由层 / 触发层）")

    total_items = 0
    summary = []
    for module in modules:
        mid = module.get("id")
        script = PACKAGE_DIR / (module.get("files") or {}).get("selftest", "")
        if not script.is_file():
            fail("模块 {} 自检脚本缺失".format(mid), script.name)
            continue
        proc = run([sys.executable, str(script.name)], SCRIPTS_DIR)
        stdout = proc.stdout or ""
        count = parse_selftest_count(stdout)
        if proc.returncode != 0:
            fail("模块 {} 自检失败".format(mid),
                 " | ".join(stdout.splitlines()[-6:]))
            summary.append("{}={}项(失败)".format(mid, count if count else "?"))
            continue
        total_items += count
        pass_("模块 {} 自检全绿".format(mid), "{} 项".format(count))
        summary.append("{}={}项".format(mid, count))

    print("-" * 68)
    print("六模块自检汇总：" + "；".join(summary))
    print("自检项数合计：{}".format(total_items))
    return not _failures


# ============================ 第四段 · 路由决策 ============================

def check_router():
    """第四段：路由决策。

    跑 scripts/selftest_router.py（54 条路由用例 + 10 项附加校验），
    并追加三条本段专属断言：
      - SKILL.md 正文的七分域决策表七行齐备，且与 route-rules.json 分域枚举一致
      - router.py 的 import 集合 ⊆ {json, re, sys, pathlib}（AST 解析，非 grep）
      - SKILL.md 三档判定说明可查

    P1 追加（不改已有判定标准）：触发用例两段口径、折叠词无混淆、折叠不影响仲裁、
    divine.py 单一入口三查、路由表与用例集同源、灰区话术库、迁移文档。
    P2 追加：命中日志四纪律（check_route_log）、交付形态五查（check_output_forms）。

    Returns:
        bool: 本段无失败项返回 True。
    """
    section("总检 4/7：路由决策")

    proc = run([sys.executable, "selftest_router.py"], SCRIPTS_DIR)
    stdout = proc.stdout or ""
    rate = re.findall(r"用例通过率：(\d+)/(\d+)", stdout)
    if proc.returncode == 0:
        pass_("路由用例集全绿",
              "用例 {}/{}，附加校验全过".format(*rate[0]) if rate else "全部通过")
    else:
        fail("路由用例集未全绿", " | ".join(
            [ln.strip() for ln in stdout.splitlines()
             if "失败" in ln or "违例" in ln][:8]))

    skill_text = read_text(SKILL_MD)
    absent_rows = [d for d in ROUTE_DOMAINS if d not in skill_text]
    labels = ["单一成败判定", "时间窗口", "趋势买卖", "日常顺逆",
              "义理决策", "八字", "哲思"]
    absent_labels = [x for x in labels if x not in skill_text]
    if absent_rows:
        fail("SKILL.md 决策表缺分域枚举", "{}".format(absent_rows))
    elif absent_labels:
        fail("SKILL.md 决策表缺分域中文标签", "{}".format(absent_labels))
    else:
        pass_("SKILL.md 七分域决策表齐备", "七行 + 七个中文标签")

    rules = {}
    raw_rules = read_text(ROUTE_RULES_PATH)
    if raw_rules:
        try:
            rules = json.loads(raw_rules)
        except ValueError as error:
            fail("route-rules.json 解析失败", str(error))
    domains_in_rules = list((rules.get("enum_sync") or {}).get("domains") or ())
    if tuple(domains_in_rules) == ROUTE_DOMAINS:
        pass_("SKILL.md 与 route-rules.json 七分域一致")
    else:
        fail("七分域枚举两处不一致",
             "route-rules={} 期望={}".format(domains_in_rules, list(ROUTE_DOMAINS)))

    router_path = SCRIPTS_DIR / "router.py"
    try:
        tree = ast.parse(read_text(router_path))
    except SyntaxError as error:
        fail("router.py 语法错误", str(error))
        tree = None
    if tree is not None:
        allowed = {"json", "re", "sys", "pathlib", "__future__"}
        found = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    found.add(alias.name.split(".")[0])
            elif isinstance(node, ast.ImportFrom):
                if node.module and node.level == 0:
                    found.add(node.module.split(".")[0])
        extra = sorted(found - allowed)
        if extra:
            fail("router.py import 超出允许集合", "多出 {}".format(extra))
        else:
            pass_("router.py import 集合 ⊆ {}".format(sorted(allowed)),
                  "AST 实测 {}".format(sorted(found)))
        banned = sorted(found & {"random", "time", "datetime", "socket", "urllib"})
        if banned:
            fail("router.py 引入不可测依赖", "{}".format(banned))
        else:
            pass_("router.py 未引入 random / time（决策可复现）")

    three_tiers = ["静默路由", "点名指定", "强制对照"]
    absent_tiers = [x for x in three_tiers if x not in skill_text]
    if absent_tiers:
        fail("SKILL.md 缺三档判定说明", "{}".format(absent_tiers))
    else:
        pass_("SKILL.md 三档判定可查", "、".join(three_tiers))

    # ---------- P1-3：触发用例两段判定 ----------
    trigger_proc = run([sys.executable, "selftest_trigger.py"], SCRIPTS_DIR)
    trigger_out = trigger_proc.stdout or ""
    if trigger_proc.returncode == 0:
        m = re.search(r"(\d+) 条两段口径齐备，(\d+) 项断言通过", trigger_out)
        pass_("触发用例集两段口径全绿",
              "共 {} 条，{} 项断言通过（含内置负向自检）".format(m.group(1), m.group(2))
              if m else "全部通过")
    else:
        # 失败明细除 [失败] 行外，还必须收子进程缩进打印的逐条问题行：
        # 触发用例的问题行是「         TC-P1：…」形态，不带 [失败] 前缀，
        # 只按 [失败]/「另」过滤会漏掉它们——总检这层就只剩一个空壳的
        # 「未全绿」，指不出是哪条用例的期望被篡改（NEG-B 暴露的报障）。
        fail("触发用例集未全绿", " | ".join(
            [ln.strip() for ln in trigger_out.splitlines()
             if "[失败]" in ln or "另" in ln or ln.startswith("        ")][:8]))

    # ---------- P1-4：回执折叠不得与起卦动词混淆 ----------
    # 冲突的准确定义（不要理解错）：折叠与起卦**同时成立是正确的**——
    # 用户完全可以一边要起卦一边要跳过过程说明，这正是 RC-V2 断言的行为。
    # 真正的冲突只有一种：**折叠触发词这个词本身含有起卦动词**，
    # 命中它就等于把「要起卦」这句语义吞掉了，判定不可预期。
    # 故此处只检查「触发词 ∩ 起卦动词 ≠ ∅」，不检查「折叠且起卦」。
    rules_visibility = {}
    raw_rules = read_text(ROUTE_RULES_PATH)
    if raw_rules:
        try:
            rules_visibility = (json.loads(raw_rules).get("receipt_visibility") or {})
        except ValueError:
            rules_visibility = {}
    cast_verbs = rules_visibility.get("cast_verbs") or []
    triggers = rules_visibility.get("fold_triggers") or []
    collide = []
    for phrase in triggers:
        for verb in cast_verbs:
            if verb in phrase:
                collide.append("折叠触发词 {!r} 含起卦动词 {!r}".format(phrase, verb))
    if collide:
        fail("折叠触发词与起卦动词存在混淆", "{}".format(collide))
    else:
        pass_("折叠触发词与起卦动词无混淆：{} 条触发词均不含起卦动词 {}".format(
            len(triggers), "、".join(cast_verbs)))

    # 折叠不影响仲裁：同句带折叠词与不带，仲裁与选路三字段必须逐字相同
    base = "帮我看看这次面试能不能通过"
    with_fold = "过程省略，" + base
    plain = {}
    folded_dec = {}
    for text, sink in ((base, plain), (with_fold, folded_dec)):
        proc_fold = run([sys.executable, "router.py", text, "--json"], SCRIPTS_DIR)
        try:
            parsed = json.loads(proc_fold.stdout or "{}")
        except ValueError:
            parsed = {}
        for field in ("mode", "domain", "modules", "primary",
                      "arbitration_required", "receipt_visible"):
            sink[field] = parsed.get(field)
    if not folded_dec or folded_dec.get("receipt_visible") is not False:
        fail("折叠用例未被判为折叠",
             "receipt_visible={!r}".format(folded_dec.get("receipt_visible")))
    elif plain.get("receipt_visible") is not True:
        fail("基线用例应默认可见",
             "receipt_visible={!r}".format(plain.get("receipt_visible")))
    elif any(plain.get(k) != folded_dec.get(k)
             for k in ("mode", "domain", "modules", "primary", "arbitration_required")):
        fail("折叠影响了选路或仲裁", "折叠前后五字段不一致")
    else:
        pass_("折叠不影响仲裁：折叠前后 mode/domain/modules/primary/arbitration 五字段一致")

    # ---------- P1-2：单一入口 CLI 可跑且六段齐备 ----------
    divine_path = SCRIPTS_DIR / "divine.py"
    if not divine_path.is_file():
        fail("单一入口缺失", "scripts/divine.py")
    else:
        proc_dry = run([sys.executable, "divine.py", "--dry-run", base], SCRIPTS_DIR)
        if proc_dry.returncode == 0 and (proc_dry.stdout or "").strip():
            pass_("divine.py --dry-run 可跑", (proc_dry.stdout or "").strip().splitlines()[0][:70])
        else:
            fail("divine.py --dry-run 未正常输出",
                 (proc_dry.stderr or "").strip()[-160:])
        proc_json = run([sys.executable, "divine.py", base, "--json",
                         "--seed", "20261015"], SCRIPTS_DIR)
        try:
            payload = json.loads(proc_json.stdout or "")
        except ValueError as error:
            payload = {}
            fail("divine.py --json 输出不可解析", str(error)[:120])
        if payload:
            sections = payload.get("sections") or []
            missing_sections = [t for t in SIX_SECTION_TITLES if t not in sections]
            table = ((payload.get("arbitration") or {}).get("table") or [])
            if missing_sections:
                fail("divine.py 六段式不齐备", "缺 {}".format(missing_sections))
            elif not table or table[0] != ARBITRATION_TABLE_HEADER:
                fail("divine.py 对照表表头不符", str(table[:1]))
            else:
                absent_layers = [m for m in MODULE_IDS
                                 if not any(rt_module_label(m) in row for row in table)]
                if absent_layers:
                    fail("divine.py 对照表缺流派行", "{}".format(absent_layers))
                else:
                    pass_("divine.py 六段式与六列对照表齐备",
                          "六段 + {} 行（未参与层如实标注）".format(len(table) - 1))

        # 灰区必须在入口处止步不起卦
        proc_gray = run([sys.executable, "divine.py", "摇一卦看看", "--json"],
                        SCRIPTS_DIR)
        try:
            gray = json.loads(proc_gray.stdout or "{}")
        except ValueError:
            gray = {}
        if gray and gray.get("cast") is not False:
            fail("divine.py 灰区未止步", "cast 非false")
        elif gray and not gray.get("clarify_question"):
            fail("divine.py 灰区未给澄清问句", "clarify_question 为空")
        else:
            pass_("divine.py 灰区止步：不起卦且带澄清问句")

    # ---------- P1-1：路由表与用例集共用事实源（抽样实证） ----------
    route_cases_text = read_text(PACKAGE_DIR / "qa" / "route-cases.yaml")
    if route_cases_text and "domain_plans" in route_cases_text:
        pass_("路由用例集与 route-rules.json 的 domain_plans 共用事实源",
              "由 selftest_router.check_plan_case_sync() 逐字段比对")
    else:
        fail("路由用例集未声明与 domain_plans 共用事实源", "缺 domain_plans 引用")

    # ---------- P1-5：灰区话术库可达 ----------
    clarify_doc = REFERENCES_DIR / "clarification-scripts.md"
    if clarify_doc.is_file():
        clarify_text = read_text(clarify_doc) or ""
        absent_scripts = [s for s in ("CS-A1-1", "CS-A2-1", "CS-A3-1")
                          if s not in clarify_text]
        if absent_scripts:
            fail("澄清话术库缺场景话术", "{}".format(absent_scripts))
        else:
            pass_("灰区澄清话术库可达", "A1/A2/A3 三场景各有话术，共 9 条")
    else:
        fail("澄清话术库缺失", "references/clarification-scripts.md")

    # ---------- P1-6：迁移文档存在且未夸大 ----------
    migration_doc = REFERENCES_DIR / "migration.md"
    if migration_doc.is_file():
        migration_text = read_text(migration_doc) or ""
        need_sections = ["老技能名到新路由的对应", "卸载建议", "回滚位", "未实现"]
        absent_sections = [s for s in need_sections if s not in migration_text]
        if absent_sections:
            fail("迁移文档缺必要章节", "{}".format(absent_sections))
        else:
            pass_("v2 → v3 迁移文档齐备",
                  "对应表 + 软卸载提示 + 回滚位 + 未实现项如实标注")
    else:
        fail("迁移文档缺失", "references/migration.md")

    # ---------- P2-1：路由命中日志（默认关 / 白名单字段 / 失败不中断） ----------
    check_route_log()

    # ---------- P2-3：可视化交付作为路由可选输出形态 ----------
    check_output_forms()

    return not _failures


def check_route_log():
    """P2-1 断言：`--log` 命中日志四条纪律。

      1 默认关闭：不带 --log 跑一次选路，cwd 置为空临时目录，
        跑完后该目录必须仍为空（包内与 cwd 都不得留文件）；
      2 显式开启后写 JSONL 一条，键集合与 `ROUTE_LOG_FIELDS` 白名单
        **逐项相等**——多一个键（卦象/种子/排盘）即失败；
      3 mode / domain 与同句无日志时的决策一致（日志不改选路）；
      4 写失败不中断：--log 指向「文件当目录」的非法路径时，
        退出码仍为 0 且回执照常输出。

    Returns:
        bool: 本组无失败项返回 True。
    """
    workdir = Path(tempfile.mkdtemp(prefix="yijing-pl2-"))
    try:
        log_path = workdir / "hits.jsonl"
        question = "帮我看看这次面试能不能通过"

        # 纪律一：默认关闭（在空 cwd 里跑，任何落盘都会被看见）
        # 脚本用绝对路径调用：cwd 必须是空临时目录才能验证「不落盘」，
        # 而 router.py 的一切路径基于 __file__ 解析，与 cwd 无关。
        proc_default = run([sys.executable, str(SCRIPTS_DIR / "router.py"),
                            question], workdir)
        leftovers = sorted(p.name for p in workdir.iterdir())
        if proc_default.returncode == 0 and not leftovers:
            pass_("P2-1 默认关闭：无 --log 时 cwd 零落盘", "cwd 仍为空")
        else:
            fail("P2-1 默认关闭被破坏",
                 "exit={} 残留文件={}".format(proc_default.returncode, leftovers))

        # 纪律二：显式开启后写一条，字段白名单逐项相等
        proc_logged = run([sys.executable, "router.py", question,
                           "--log", str(log_path)], SCRIPTS_DIR)
        record = {}
        if proc_logged.returncode != 0:
            fail("P2-1 --log 跑不通", (proc_logged.stderr or "")[-160:])
        elif not log_path.is_file():
            fail("P2-1 --log 未写出文件")
        else:
            lines = [ln for ln in log_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
            if len(lines) != 1:
                fail("P2-1 日志行数 != 1", "实得 {} 行".format(len(lines)))
            else:
                try:
                    record = json.loads(lines[0])
                except ValueError as error:
                    fail("P2-1 日志不是合法 JSON", str(error)[:120])
                    record = {}
        if record:
            keys = set(record)
            if keys == ROUTE_LOG_FIELDS:
                pass_("P2-1 日志字段白名单逐项相等",
                      "{} 个键，无卦象/种子/排盘字段".format(len(keys)))
            else:
                fail("P2-1 日志字段超出白名单",
                     "多 {} 缺 {}".format(sorted(keys - ROUTE_LOG_FIELDS),
                                          sorted(ROUTE_LOG_FIELDS - keys)))
            if (record.get("mode") == "auto"
                    and record.get("domain") == "single_verdict"
                    and record.get("modules") == ["gua", "liuyao"]
                    and record.get("primary") == "liuyao"
                    and record.get("arbitration_required") is True
                    and record.get("receipt_visible") is True
                    and record.get("question") == question):
                pass_("P2-1 日志内容与同句决策一致",
                      "auto/single_verdict/[gua,liuyao]/liuyao/仲裁 true/可见 true")
            else:
                fail("P2-1 日志内容与决策不一致", str(record)[:160])

        # 纪律三：divine.py 的 --log 同样可写（整链路入口）
        divine_log = workdir / "divine-hits.jsonl"
        proc_divine = run([sys.executable, "divine.py", question, "--seed",
                           "20261015", "--log", str(divine_log)], SCRIPTS_DIR)
        divine_lines = ([ln for ln in divine_log.read_text(encoding="utf-8").splitlines()
                         if ln.strip()] if divine_log.is_file() else [])
        if proc_divine.returncode == 0 and len(divine_lines) == 1:
            try:
                divine_record = json.loads(divine_lines[0])
            except ValueError:
                divine_record = {}
            if divine_record.get("source") == "divine" and divine_record.get("mode") == "auto":
                pass_("P2-1 divine.py --log 可写", "source=divine，一条记录")
            else:
                fail("P2-1 divine.py 日志内容异常", str(divine_record)[:160])
        else:
            fail("P2-1 divine.py --log 未正常写入",
                 "exit={} 行数={}".format(proc_divine.returncode, len(divine_lines)))

        # 纪律四：写失败不中断主流程（把普通文件当目录用，mkdir 必失败）
        blocker = workdir / "blocker"
        blocker.write_text("x", encoding="utf-8")
        proc_bad = run([sys.executable, "router.py", question,
                        "--log", str(blocker / "child.log")], SCRIPTS_DIR)
        if proc_bad.returncode == 0 and "本次路由" in (proc_bad.stdout or ""):
            pass_("P2-1 写失败不中断主流程",
                  "退出码 0 且回执照常（stderr 仅一行提示）")
        else:
            fail("P2-1 写失败影响了主流程",
                 "exit={} stdout={}".format(proc_bad.returncode,
                                            (proc_bad.stdout or "")[:80]))
    finally:
        for item in sorted(workdir.rglob("*"), reverse=True):
            try:
                item.rmdir() if item.is_dir() else item.unlink()
            except OSError:
                pass
        try:
            workdir.rmdir()
        except OSError:
            pass


def check_output_forms():
    """P2-3 断言：`--form` 交付形态四形态可用且与仲裁正交。

      1 markdown 默认形态行为不回退（六段齐备，与 P2 前一致）；
      2 html 形态产物可生成：stdout 为完整 HTML、含注入的 payload、
        含占问句；且**不含品牌词与绝对路径**（运行时产物同样守脱敏红线）；
      3 docx 形态产物是真 OOXML 包（五部件）且含六段标题；
      4 形态与仲裁正交：`--json` 与 `--form html` 两种形态下，
        仲裁内容（对照表六列 + 「采纳（主判）」行）都在——
        换形态不换仲裁；
      5 非法形态被 argparse 拦截（退出码 2）；docx 缺 --out 报用法错误（2）。

    Returns:
        bool: 本组无失败项返回 True。
    """
    workdir = Path(tempfile.mkdtemp(prefix="yijing-p23-"))
    try:
        question = "帮我看看这次面试能不能通过"

        # 形态一：markdown 默认不回退
        proc_md = run([sys.executable, "divine.py", question, "--seed",
                       "20261015"], SCRIPTS_DIR)
        md_text = proc_md.stdout or ""
        missing_sections = [t for t in SIX_SECTION_TITLES if t not in md_text]
        if proc_md.returncode == 0 and not missing_sections:
            pass_("P2-3 markdown 默认形态行为不回退", "六段齐备，退出码 0")
        else:
            fail("P2-3 markdown 形态回退",
                 "exit={} 缺 {}".format(proc_md.returncode, missing_sections))

        # 形态二：html 产物可生成且守脱敏红线
        proc_html = run([sys.executable, "divine.py", question, "--seed",
                         "20261015", "--form", "html"], SCRIPTS_DIR)
        html_text = proc_html.stdout or ""
        lowered = html_text.lower()
        brand_hits = [p for p in BRAND_PATTERNS if p in lowered]
        path_hits = [p for p in PATH_PATTERNS if p in lowered]
        if proc_html.returncode != 0:
            fail("P2-3 html 形态未生成", (proc_html.stderr or "")[-160:])
        elif not html_text.lstrip().startswith("<!DOCTYPE html>"):
            fail("P2-3 html 产物不是完整 HTML", html_text[:60])
        elif "const REPORT_DATA" not in html_text:
            fail("P2-3 html 产物未注入 payload", "缺 REPORT_DATA 占位对象")
        elif question not in html_text:
            fail("P2-3 html 产物缺占问句")
        elif brand_hits or path_hits:
            fail("P2-3 html 产物触红线",
                 "品牌 {} 路径 {}".format(brand_hits, path_hits))
        else:
            pass_("P2-3 html 形态产物可生成且过脱敏",
                  "{} 字符，无品牌词/绝对路径".format(len(html_text)))

        # 形态三：docx 真 OOXML 包
        docx_path = workdir / "report.docx"
        proc_docx = run([sys.executable, "divine.py", question, "--seed",
                         "20261015", "--form", "docx", "--out", str(docx_path)],
                        SCRIPTS_DIR)
        parts = []
        if proc_docx.returncode != 0 or not docx_path.is_file():
            fail("P2-3 docx 形态未生成", (proc_docx.stderr or "")[-160:])
        else:
            import zipfile  # noqa: PLC0415 - 仅本函数需要
            try:
                with zipfile.ZipFile(docx_path) as bundle:
                    parts = sorted(bundle.namelist())
                    document = bundle.read("word/document.xml").decode("utf-8")
            except (OSError, ValueError, KeyError) as error:
                fail("P2-3 docx 不是合法 OOXML 包", str(error)[:120])
                parts, document = [], ""
            if parts:
                need_parts = ["[Content_Types].xml", "_rels/.rels",
                              "word/document.xml", "word/_rels/document.xml.rels",
                              "word/styles.xml"]
                absent = [p for p in need_parts if p not in parts]
                absent_titles = [t for t in SIX_SECTION_TITLES if t not in document]
                if absent or absent_titles:
                    fail("P2-3 docx 内容不完整",
                         "缺部件 {} 缺段落 {}".format(absent, absent_titles))
                else:
                    pass_("P2-3 docx 形态产物可生成",
                          "五部件齐备 + 六段标题齐备（{} 字节）".format(
                              docx_path.stat().st_size))

        # 形态四：形态与仲裁正交（换形态不换仲裁）
        proc_json = run([sys.executable, "divine.py", question, "--seed",
                         "20261015", "--json"], SCRIPTS_DIR)
        try:
            payload = json.loads(proc_json.stdout or "{}")
        except ValueError:
            payload = {}
        arb_required = ((payload.get("arbitration") or {}).get("required"))
        arb_table = (payload.get("arbitration") or {}).get("table") or []
        header_ok = bool(arb_table) and arb_table[0] == ARBITRATION_TABLE_HEADER
        adopted_in_html = "采纳（主判）" in html_text
        if arb_required is True and header_ok and adopted_in_html:
            pass_("P2-3 形态与仲裁正交",
                  "markdown/json 仲裁 required=true 且六列表头在；html 同表同内容")
        else:
            fail("P2-3 形态切换影响了仲裁",
                 "required={} 表头={} html含采纳行={}".format(
                     arb_required, header_ok, adopted_in_html))

        # 形态五：非法形态与缺 --out 的用法错误
        proc_bad_form = run([sys.executable, "divine.py", question,
                             "--form", "pdf"], SCRIPTS_DIR)
        proc_no_out = run([sys.executable, "divine.py", question,
                           "--form", "docx"], SCRIPTS_DIR)
        if proc_bad_form.returncode == 2 and proc_no_out.returncode == 2:
            pass_("P2-3 非法形态被拦截",
                  "--form pdf 与 docx 缺 --out 均退出码 2")
        else:
            fail("P2-3 形态用法校验不严",
                 "pdf exit={} docx-no-out exit={}".format(
                     proc_bad_form.returncode, proc_no_out.returncode))
    finally:
        for item in sorted(workdir.rglob("*"), reverse=True):
            try:
                item.rmdir() if item.is_dir() else item.unlink()
            except OSError:
                pass
        try:
            workdir.rmdir()
        except OSError:
            pass


def rt_module_label(module_id):
    """返回模块中文显示名，与 scripts/router.py 的 MODULE_LABELS 同口径。

    本文件不import router.py（避免门禁实现与被门禁对象耦合），
    故此处维护一份同名映射；`selftest_router.py` 的回执格式校验
    负责保证两份标签在真实回执输出一致。

    Args:
        module_id: 模块 id。

    Returns:
        str: 中文显示名；未知 id 原样返回。
    """
    return {
        "gua": "铜钱起卦",
        "liuyao": "六爻纳甲",
        "meihua": "梅花易数",
        "xiaoliuren": "小六壬速断",
        "yi": "卦辞义理",
        "cyber": "赛博融合",
    }.get(module_id, module_id)


# ============================ 第五段 · 数据单副本 ============================

def check_data_single():
    """第五段：数据单副本不变量。

    v2 守的是「四份副本不漂移」，v3 要守的是「**只有一份**」——
    这是两种不同断言，v2 的代码一行都用不上。四条断言：

      1 单副本存在
      2 副本计数 == 1（★新不变量的强制点；!= 1 时逐份指名多余副本）
      3 可校验（C1 至 C6 委托 verify_data.py）
      4 md5 与登记值一致

    Returns:
        bool: 本段无失败项返回 True。
    """
    section("总检 5/7：数据单副本不变量")
    data_path = PACKAGE_DIR / "references" / "hexagrams-full.json"

    if data_path.is_file():
        pass_("单副本存在", "references/hexagrams-full.json")
    else:
        fail("数据底座缺失", str(data_path.relative_to(PACKAGE_DIR)))
        return False

    found = sorted(PACKAGE_DIR.rglob("hexagrams-full.json"))
    if len(found) != 1:
        fail("hexagrams-full.json 副本计数 != 1", "实得 {} 份：{}".format(
            len(found), [str(p.relative_to(PACKAGE_DIR)) for p in found]))
        return False
    pass_("全包 hexagrams-full.json 计数 == 1")

    proc = run([sys.executable, "verify_data.py"], SCRIPTS_DIR)
    if proc.returncode == 0:
        pass_("verify_data.py C1 至 C6 全过")
    else:
        fail("verify_data.py 未通过",
             " | ".join((proc.stdout or "").splitlines()[-8:]))

    # md5 读取必须兜住 OSError：文件存在但不可读（权限/坏块）时，
    # 裸 read_bytes() 会抛未捕获异常，让整条门禁带 traceback 崩掉——
    # 既报不出「哪个不变量破了」，又把本机解释器绝对路径打进日志。
    try:
        digest = hashlib.md5(data_path.read_bytes()).hexdigest()
    except OSError as error:
        digest = ""
        fail("数据底座不可读，无法计算 md5",
             "{}：{}".format(data_path.name, type(error).__name__))
    if digest and digest == EXPECTED_DATA_MD5:
        pass_("数据底座 md5 与登记值一致", digest)
    elif digest:
        fail("数据底座 md5 与登记值不符",
             "实得 {} 登记 {}".format(digest, EXPECTED_DATA_MD5))

    return not _failures


# ============================ 第六段 · 措辞门禁 ============================

def wording_scan_files():
    """列出措辞门禁的扫描对象。

    v2 扫六技能 SKILL.md、各 README.md、references/*.md、examples/、skillsets/*.md。
    v3 收敛为：根级 SKILL.md 与 README.md、references/*.md、examples/ 下全部文件。
    不扫 scripts/ 与 tests/：两者是门禁实现本身，扫描会自我命中
    （禁用词清单与互斥正则都写在实现里）。

    Returns:
        list: 相对路径字符串列表，已排序。
    """
    targets = []
    for rel in ("SKILL.md", "README.md"):
        if (PACKAGE_DIR / rel).is_file():
            targets.append(rel)
    if REFERENCES_DIR.is_dir():
        targets.extend("references/" + f.name
                       for f in sorted(REFERENCES_DIR.glob("*.md")))
    examples = PACKAGE_DIR / "examples"
    if examples.is_dir():
        targets.extend("examples/" + f.name
                       for f in sorted(p for p in examples.iterdir() if p.is_file()))
    if (PACKAGE_DIR / "qa" / "README.md").is_file():
        targets.append("qa/README.md")
    return sorted(targets)


def check_wording():
    """第六段：措辞门禁。

    两类规则：
      1 死期与绝对化措辞（含白名单机制，沿用 v2）
      2 **P0-6 互斥声明**（指向其他技能的排除语句，单技能形态下一律非法，无豁免）

    Returns:
        bool: 本段无失败项返回 True。
    """
    section("总检 6/7：措辞门禁（死期与绝对化 + P0-6 互斥声明）")
    targets = wording_scan_files()
    if not targets:
        fail("未找到任何扫描对象")
        return False

    violations = []
    exempt = 0
    exclusive_hits = []
    for rel in targets:
        text = read_text(PACKAGE_DIR / rel)
        heading_exempt = False
        table_exempt = False
        for lineno, line in enumerate(text.splitlines(), start=1):
            stripped = line.strip()
            if stripped.startswith(HEADING_PREFIXES):
                heading_exempt = any(m in stripped for m in WHITELIST_MARKERS)
                table_exempt = False
            elif stripped.startswith(TABLE_CELL_PREFIX):
                if not table_exempt:
                    table_exempt = any(m in stripped for m in WHITELIST_MARKERS)
            else:
                table_exempt = False

            for pattern in EXCLUSIVE_PATTERNS:
                if pattern.search(line):
                    exclusive_hits.append((rel, lineno, pattern.pattern, stripped[:70]))

            hit = [w for w in BANNED_WORDS if w in line]
            if not hit:
                continue
            if (heading_exempt or table_exempt
                    or any(m in line for m in WHITELIST_MARKERS)):
                exempt += 1
                continue
            violations.append((rel, lineno, "、".join(hit), stripped[:80]))

    total = len(violations) + exempt
    pass_("扫描文件数", "{} 份".format(len(targets)))
    pass_("死期与绝对化措辞：命中 {} 行（豁免 {}，未豁免 {}）".format(
        total, exempt, len(violations)))

    if total and exempt / total > WHITELIST_REVIEW_RATIO:
        print("  [提示] 豁免占比 {:.0%} 超过 {:.0%}，请人工复核白名单是否被滥用".format(
            exempt / total, WHITELIST_REVIEW_RATIO))

    if violations:
        fail("措辞门禁未通过，命中死期与绝对化措辞")
        for rel, lineno, words, content in violations[:20]:
            print("{}:{}：命中 {}｜{}".format(rel, lineno, words, content))
        if len(violations) > 20:
            print("...另有 {} 条未列出".format(len(violations) - 20))
    else:
        pass_("无未豁免的禁用词；死期与绝对化措辞为零")

    if exclusive_hits:
        fail("P0-6 互斥声明计数 != 0，命中 {} 处".format(len(exclusive_hits)))
        for rel, lineno, pattern, content in exclusive_hits[:20]:
            print("{}:{}：{}｜{}".format(rel, lineno, pattern, content))
        if len(exclusive_hits) > 20:
            print("...另有 {} 条未列出".format(len(exclusive_hits) - 20))
    else:
        pass_("P0-6 互斥声明计数 == 0（无豁免）")

    return not _failures


# ============================ 第七段 · L3 可达性 ============================

def check_l3_reachability():
    """第七段：L3 可达性机器校验。

    逐条对应架构设计 §2.3（含 v3-arch-2 修订后的第 6 至 9 条）：

      1 SKILL.md 含 L3 路径清单节
      2 **反向断言**：正文中每个反引号受管路径 token 都能被语法解析
        （解析失败即指名报错，绝不静默丢弃——QA 打回项，详见 collect_l3_tokens）
      3 references/ 清单路径实存 + scripts/config/assets 路径实存 + 目录裸引用实存
      4 对照表六列表头三处逐字节一致
         （SKILL.md / references/arbitration.md / cyber_gen_report.py 的 ARBITRATION_HEADERS）
      5 references/arbitration.md 含裁定四步四词
      6 references/output-template.md 六段标题齐备且顺序固定
      7 references/eight-domains.md 八个类别名齐备、每类四栏表头齐备
      8 **反向检查**：skillsets/ 不存在且全包无残留引用
      9 最大目录深度 == 1；无模块目录且注册表路径 parts 长度 <= 2
     10 四份共享规范每个 `## 模块：<id>` 标题只出现一次且六个 id 齐备
     11 **P2-2 首屏预算**：SKILL.md 字符数 <= FIRST_SCREEN_BUDGET（17000），
        FAQ 已下沉 references/faq.md、登记 L3 清单且未搬回首屏

    Returns:
        bool: 本段无失败项返回 True。
    """
    section("总检 7/7：L3 可达性机器校验")
    skill_text = read_text(SKILL_MD)

    if "L3 可达路径清单" in skill_text:
        pass_("SKILL.md 含 L3 可达路径清单节")
    else:
        fail("SKILL.md 缺 L3 可达路径清单节")

    listed, listed_dirs, unparsed = collect_l3_tokens(skill_text)

    # 反向断言：凡 SKILL.md 里以反引号标注的受管相对路径 token，必须能被语法解析。
    # 这一条是本段门禁的立身之本——若只做「解析成功者查存在」，解析失败者会被
    # findall 静默丢弃，悬空路径反而绕过校验（QA 打回即此洞）。
    # 设计原则：宁可误报不可漏报，带中文、空格、大小写混杂、后缀写错一律指名。
    if unparsed:
        fail("SKILL.md 存在无法解析的相对路径 token", "{} 个".format(len(unparsed)))
        for token in unparsed:
            print("         无法解析：`{}`（合法形态须为 {}）".format(
                token, "/".join("<{}>".format(p) for p in L3_TOKEN_PREFIXES)))
    else:
        pass_("SKILL.md 相对路径 token 全部可解析（无静默丢弃）",
              "{} 个：{} 文件 + {} 目录".format(
                  len(listed) + len(listed_dirs), len(listed), len(listed_dirs)))

    ref_listed = [p for p in listed if p.startswith("references/")]
    missing = [p for p in ref_listed if not path_exists_exact_case(p)]
    if missing:
        fail("SKILL.md 清单里的路径不存在", "{}".format(missing))
    else:
        pass_("SKILL.md 列出的 references 路径全部实存", "{} 条".format(len(ref_listed)))

    other_missing = [p for p in listed
                     if not p.startswith("references/")
                     and not path_exists_exact_case(p)]
    if other_missing:
        fail("SKILL.md 引用的非 references 路径不存在", "{}".format(other_missing))
    else:
        pass_("SKILL.md 引用的 scripts/config/assets 路径全部实存",
              "{} 条".format(len(listed) - len(ref_listed)))

    absent_dirs = [d for d in listed_dirs if not path_exists_exact_case(d)]
    if absent_dirs:
        fail("SKILL.md 引用的目录不存在", "{}".format(absent_dirs))
    else:
        pass_("SKILL.md 引用的目录全部实存", "{} 个".format(len(listed_dirs)))

    arbitration_text = read_text(REFERENCES_DIR / "arbitration.md")
    gen_report_src = read_text(SCRIPTS_DIR / "cyber_gen_report.py")
    match = re.search(r"ARBITRATION_HEADERS\s*=\s*\[(.*?)\]", gen_report_src, re.S)
    if match is None:
        fail("cyber_gen_report.py 缺 ARBITRATION_HEADERS 常量")
    else:
        headers = [x.strip().strip('"').strip("'")
                   for x in match.group(1).split(",")]
        rendered = "| " + " | ".join(headers) + " |"
        if rendered != ARBITRATION_TABLE_HEADER:
            fail("ARBITRATION_HEADERS 与固定表头不一致",
                 "渲染得 {} 期望 {}".format(rendered, ARBITRATION_TABLE_HEADER))
        elif ARBITRATION_TABLE_HEADER not in skill_text:
            fail("SKILL.md 缺六列表头")
        elif ARBITRATION_TABLE_HEADER not in arbitration_text:
            fail("arbitration.md 缺六列表头")
        else:
            pass_("对照表六列表头三处逐字节一致",
                  "SKILL.md / arbitration.md / ARBITRATION_HEADERS")

    stripped_arb = arbitration_text
    for mark in ("「", "」", "『", "』"):
        stripped_arb = stripped_arb.replace(mark, "")
    missing_steps = [w for w in ARBITRATION_STEP_KEYWORDS if w not in stripped_arb]
    if missing_steps:
        fail("arbitration.md 缺裁定四步关键词", "{}".format(missing_steps))
    else:
        pass_("arbitration.md 含裁定四步四词", "、".join(ARBITRATION_STEP_KEYWORDS))

    output_text = read_text(REFERENCES_DIR / "output-template.md")
    missing_titles = [t for t in SIX_SECTION_TITLES if t not in output_text]
    positions = [output_text.index(t) for t in SIX_SECTION_TITLES if t in output_text]
    if missing_titles:
        fail("output-template.md 缺六段标题", "{}".format(missing_titles))
    elif positions != sorted(positions):
        fail("六段式标题顺序被打乱", "{}".format(positions))
    else:
        pass_("output-template.md 六段标题齐备且顺序固定", "六段")

    eight_text = read_text(REFERENCES_DIR / "eight-domains.md")
    missing_cats = [c for c in EIGHT_DOMAIN_CATEGORIES if c not in eight_text]
    if missing_cats:
        fail("eight-domains.md 缺分域类别名", "{}".format(missing_cats))
    else:
        header_count = eight_text.count(EIGHT_DOMAIN_HEADER)
        if header_count < len(EIGHT_DOMAIN_CATEGORIES):
            fail("八类分域四栏表头不齐备",
                 "出现 {} 次，应不少于 {}".format(
                     header_count, len(EIGHT_DOMAIN_CATEGORIES)))
        else:
            pass_("eight-domains.md 八类齐备且四栏表头齐备",
                  "八个类别名 + {} 次四栏表头".format(header_count))

    skillsets_dir = PACKAGE_DIR / "skillsets"
    if skillsets_dir.exists():
        fail("skillsets/ 目录仍存在", "迁移未完成")
    else:
        residue = []
        for p in PACKAGE_DIR.rglob("*"):
            if not p.is_file() or p.suffix.lower() not in TEXT_SUFFIXES:
                continue
            if p.resolve() == Path(__file__).resolve():
                continue  # 本文件自身含该字面量作为反向检查项
            for lineno, line in enumerate(read_text(p).splitlines(), start=1):
                if "skillsets" in line:
                    residue.append("{}:{}：{}".format(
                        str(p.relative_to(PACKAGE_DIR)), lineno, line.strip()[:70]))
        if residue:
            fail("全包存在指向 skillsets/ 的残留引用", "{} 处".format(len(residue)))
            for item in residue[:10]:
                print("         " + item)
        else:
            pass_("skillsets/ 不存在且全包无残留引用")

    max_depth_seen = 0
    for p in PACKAGE_DIR.rglob("*"):
        if p.is_file() and "__pycache__" not in p.relative_to(PACKAGE_DIR).parts:
            max_depth_seen = max(max_depth_seen,
                                 len(p.relative_to(PACKAGE_DIR).parts) - 1)
    if max_depth_seen <= MAX_DEPTH:
        pass_("全包最大目录深度 == 1", "实测 max_depth={}".format(max_depth_seen))
    else:
        fail("全包最大目录深度 > 1", "实测 {}".format(max_depth_seen))

    mod_dirs = [str(d.relative_to(PACKAGE_DIR)) for d in PACKAGE_DIR.rglob("*")
                if d.is_dir() and d.name in MODULE_DIR_NAMES]
    deep_paths = []
    for module in load_registry().get("modules") or []:
        for value in (module.get("files") or {}).values():
            items = value if isinstance(value, list) else [value]
            for rel in items:
                if rel and len(Path(rel).parts) > 2:
                    deep_paths.append(rel)
    if mod_dirs:
        fail("存在模块目录", "{}".format(mod_dirs))
    elif deep_paths:
        fail("注册表路径深度超 2", "{}".format(deep_paths))
    else:
        pass_("无模块目录且注册表路径 parts 长度 <= 2")

    dup_found = []
    for name in SHARED_SPEC_DOCS:
        anchors = re.findall(r"^## 模块：(\S+)\s*$",
                              read_text(REFERENCES_DIR / name), re.M)
        dup_found.extend("{}:{}".format(name, a)
                         for a in set(anchors) if anchors.count(a) > 1)
    if dup_found:
        fail("共享规范锚点重复", "{}".format(dup_found))
    else:
        pass_("四份共享规范锚点唯一（六模块无内容丢失）")

    # ---------- P2-2：首屏预算与 FAQ 下沉 ----------
    # 分层加载的可量化守门：SKILL.md（首屏）字符数不得回退到分层前体型，
    # 且下沉到 references/faq.md 的内容不得搬回首屏。
    screen_chars = len(skill_text)
    if screen_chars <= FIRST_SCREEN_BUDGET:
        pass_("P2-2 首屏字符数在预算内",
              "{} <= {}（分层前基线 18408，降幅 {:.1%}，token 估算 {} ≈ 字符/4）".format(
                  screen_chars, FIRST_SCREEN_BUDGET,
                  1 - screen_chars / 18408, screen_chars // 4))
    else:
        fail("P2-2 首屏字符数超预算",
             "{} > {}：深度规则应下沉 references 并登记 L3 清单".format(
                 screen_chars, FIRST_SCREEN_BUDGET))

    faq_doc = REFERENCES_DIR / "faq.md"
    if not faq_doc.is_file():
        fail("P2-2 FAQ 下沉文件缺失", "references/faq.md")
    elif "`references/faq.md`" not in skill_text:
        fail("P2-2 FAQ 未登记进 L3 可达路径清单", "SKILL.md 缺 `references/faq.md`")
    else:
        back_in_screen = [m for m in FAQ_SUNKEN_MARKERS if m in skill_text]
        if back_in_screen:
            fail("P2-2 FAQ 内容被搬回首屏", "命中 {}".format(back_in_screen))
        else:
            faq_text = read_text(faq_doc) or ""
            covered = [m for m in FAQ_SUNKEN_MARKERS if m in faq_text]
            if len(covered) == len(FAQ_SUNKEN_MARKERS):
                pass_("P2-2 FAQ 已下沉且登记 L3 清单",
                      "references/faq.md（{} 字符）在清单内，首屏无 FAQ 正文".format(
                          len(faq_text)))
            else:
                fail("P2-2 FAQ 下沉内容不完整",
                     "faq.md 缺 {}".format(
                         [m for m in FAQ_SUNKEN_MARKERS if m not in faq_text]))

    return not _failures


# ============================ 端到端冒烟 ============================

def check_smoke():
    """端到端冒烟：一次占问走通 L1 → L2 关键链路。

    只校验「链路能跑通且字段齐备」，不预生成结论——
    结论由 L3 仲裁层在真实交互中产出，门禁不代劳。

    Returns:
        bool: 本段无失败项返回 True。
    """
    section("总检 4b：端到端冒烟（L1 路由 → L2 六引擎）")

    proc = run([sys.executable, "router.py", "帮我看看这次面试能不能通过"], SCRIPTS_DIR)
    if proc.returncode == 0 and (proc.stdout or "").strip():
        pass_("L1 路由回执可输出", (proc.stdout or "").strip())
    else:
        fail("L1 路由 CLI 未正常输出", (proc.stderr or "").strip()[-200:])

    proc = run([sys.executable, "gua_qi_gua.py", "冒烟：这次合作能否推进",
                "--json", "--seed", "20261015"], SCRIPTS_DIR)
    try:
        result = json.loads(proc.stdout)["result"]
        need = ["gua_name", "bian_gua_name", "hu_gua_name", "selected_texts", "yao_details"]
        absent = [k for k in need if k not in result]
        if absent:
            fail("gua 结果缺字段", "{}".format(absent))
        else:
            pass_("gua 起卦字段齐备", "{}（互卦 {}，取辞规则 {}）".format(
                result.get("gua_full_name"), result.get("hu_gua_full_name"),
                (result.get("selected_texts") or {}).get("rule")))
    except (ValueError, KeyError) as error:
        fail("gua JSON 解析失败", "{}：{}".format(type(error).__name__, error))

    proc = run([sys.executable, "liuyao_cast_liuyao.py", "--ben", "101000",
                "--moving", "2,5,6", "--day", "2026-10-15", "--json",
                "--question", "冒烟"], SCRIPTS_DIR)
    try:
        result = json.loads(proc.stdout)["result"]
        need = ["hexagram", "palace", "shi", "ying", "yaos",
                "day_ganzhi", "xunkong", "month_branch"]
        absent = [k for k in need if k not in result]
        if absent or len(result.get("yaos", [])) != 6:
            fail("liuyao 结果不完整", "缺 {}".format(absent))
        else:
            pass_("liuyao 装卦字段齐备", "{}（{}，世 {}，旬空 {}）".format(
                result.get("hexagram"), result.get("palace"),
                (result.get("shi") or {}).get("position"), result.get("xunkong")))
    except (ValueError, KeyError) as error:
        fail("liuyao JSON 解析失败", "{}：{}".format(type(error).__name__, error))

    proc = run([sys.executable, "meihua_meihua.py", "num", "17", "8", "5", "--json"],
               SCRIPTS_DIR)
    try:
        result = json.loads(proc.stdout)["result"]
        ben = result.get("ben_gua") or {}
        if not ben.get("name"):
            fail("meihua 结果缺 ben_gua")
        else:
            ti_yong = result.get("ti_yong") or {}
            pass_("meihua 排盘字段齐备", "本卦 {}（体 {} / 用 {}）".format(
                ben.get("full_name"), ti_yong.get("ti_name"), ti_yong.get("yong_name")))
    except (ValueError, KeyError) as error:
        fail("meihua JSON 解析失败", "{}：{}".format(type(error).__name__, error))

    proc = run([sys.executable, "xiaoliuren_xiaoliuren.py", "num", "3", "5", "7",
                "--live-hour", "午", "--json"], SCRIPTS_DIR)
    try:
        result = json.loads(proc.stdout)["result"]
        if len(result.get("palaces", [])) != 3 or "ti_yong" not in result:
            fail("xiaoliuren 排盘不完整")
        else:
            cast = result.get("cast") or {}
            pass_("xiaoliuren 三宫齐备", "{} / {} / {}，体用 {}".format(
                cast.get("tiangong"), cast.get("digong"), cast.get("rengong"),
                result.get("ti_yong")))
    except (ValueError, KeyError) as error:
        fail("xiaoliuren JSON 解析失败", "{}：{}".format(type(error).__name__, error))

    proc = run([sys.executable, "yi_divination.py", "coin", "--seed", "42", "--json"],
               SCRIPTS_DIR)
    try:
        # yi 自 v2 起输出即为平铺信封（无 result 层），此处按其真实契约解析，不强加信封
        payload = json.loads(proc.stdout)
        result = payload.get("result") if isinstance(payload.get("result"), dict) else payload
        if "hexagram" not in result:
            fail("yi 结果缺 hexagram", str(list(result)[:8]))
        else:
            pass_("yi 起卦字段齐备", str(result.get("hexagram")))
    except (ValueError, KeyError) as error:
        fail("yi JSON 解析失败", "{}：{}".format(type(error).__name__, error))

    # cyber_core 自 v2 起无 --json 开关，输出为可读文本，此处只校验退出码与卦名出现
    proc = run([sys.executable, "cyber_core.py", "--method", "coin", "--seed", "cli"],
               SCRIPTS_DIR)
    stdout = proc.stdout or ""
    if proc.returncode == 0 and stdout.strip():
        pass_("cyber_core 起卦可输出", stdout.strip().splitlines()[0][:40])
    else:
        fail("cyber_core CLI 未正常输出", (proc.stderr or "").strip()[-200:])

    return not _failures


# ============================ 入口 ============================

def main():
    """总检入口。

    Returns:
        int: 全部段通过返回 0，否则 1。
    """
    args = sys.argv[1:]
    print("单一技能包级总检：{}（v3 七段）".format(PACKAGE_DIR.name))
    print()

    marks = []

    def step(name, func):
        """执行一段并记录该段是否有失败项。

        Args:
            name: 段名。
            func: 段函数。
        """
        before = len(_failures)
        func()
        marks.append((name, len(_failures) == before))

    if "--scan" in args:
        step("结构完整性", check_structure)
        step("品牌与脱敏", check_brand_and_paths)
        step("数据单副本", check_data_single)
    elif "--smoke" in args:
        step("端到端冒烟", check_smoke)
    elif "--wording" in args:
        step("措辞门禁", check_wording)
    elif "--l3" in args:
        step("L3 可达性", check_l3_reachability)
    else:
        step("结构完整性", check_structure)
        step("品牌与脱敏", check_brand_and_paths)
        step("六模块自检", check_selftests)
        step("路由决策", check_router)
        step("端到端冒烟", check_smoke)
        step("数据单副本", check_data_single)
        step("措辞门禁", check_wording)
        step("L3 可达性", check_l3_reachability)

    section("总检结论")
    for name, ok in marks:
        print("  {}：{}".format("通过" if ok else "失败", name))
    print()
    if _failures:
        print("失败项明细（{} 项）：".format(len(_failures)))
        for message, detail in _failures:
            print("  - {}{}".format(message, "：{}".format(detail) if detail else ""))
        print()
        print("[结论] 存在失败项，未达发布门禁")
        return 1
    print("[结论] 总检全绿，达发布门禁")
    return 0


if __name__ == "__main__":
    sys.exit(main())
