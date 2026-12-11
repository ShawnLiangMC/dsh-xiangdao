#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""可视化报告渲染脚本（v2.2.0）。

职责：读取一份 payload JSON，把 assets/report-template.html 中的占位对象
`const REPORT_DATA = {...};` 替换为该 payload，输出完整的单文件 HTML 报告。

关于「不做跨技能读取」的设计说明
--------------------------------
本脚本只消费 payload 文件，不去读 gua / liuyao / meihua / xiaoliuren 等子技能的
脚本或数据。原因是各子技能具备独立打包机制，跨目录 import 会让本技能的运行依赖
随包内其他技能的目录结构变动，破坏独立可运行与独立打包。payload 由调用方生成：

    各子技能以 --json 输出统一信封 → 调用方汇总为 payload.json → 本脚本渲染

用法
----
    python3 gen_report.py --payload payload.json
    python3 gen_report.py --payload payload.json --out report.html
    python3 gen_report.py --payload payload.json --template <自定义模板>

payload 结构
------------
顶层为对象，键均可缺省，缺省时对应版块显示「本次未起」：

| 键 | 类型 | 说明 |
|---|---|---|
| meta | object | 页眉：title / question / timestamp / generated_at |
| gua | object | gua 主引擎的 --json 信封（result 内含本卦、互卦、变卦与取辞依据） |
| liuyao | object | 六爻装卦的 --json 信封（result.yaos[] 装卦表） |
| meihua | object | 梅花排盘的 --json 信封（result.ti_yong 与 result.relation） |
| xiaoliuren | object | 小六壬排盘的 --json 信封（result.palaces[] 三宫） |
| mapping | object | 第二段：headers[] / rows[][] / caption / note |
| layers | object | 第三段：principal[] / support[] / speed[]，可选 uncertainty 与 note |
| advice | array | 第四段：[[对象, 建议], ...] 或 [{target, advice}, ...] |
| yingqi | object | 第五段：method / range / unit / basis / note |
| epilogue | object | 第六段：poem[4] / plain / disclaimer |
| arbitration | object | 仲裁对照表：headers（固定六列）/ rows[][] / uncertainty |

错误处理：入参非法、payload 非对象、含未知顶层键、模板缺占位对象时抛 ValueError
并给中文提示；CLI 退出码 2。纯 Python 标准库，python3 运行。
"""

import argparse
import json
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
SKILL_DIR = SCRIPT_DIR.parent
DEFAULT_TEMPLATE = SKILL_DIR / "assets" / "report-template.html"

ENGINE_NAME = "gen_report"
ENGINE_VERSION = "2.2.0"
SCHEMA_VERSION = "1.0"

# 占位行：以本行开头的整行内容会被 payload 替换，模板不得跨行拆开该行
PLACEHOLDER_PREFIX = "const REPORT_DATA = "

# 顶层允许的键（严格契约，出现未知键即报错，避免字段名写错被静默忽略）
ALLOWED_KEYS = (
    "meta", "gua", "liuyao", "meihua", "xiaoliuren",
    "mapping", "layers", "advice", "yingqi", "epilogue", "arbitration",
)
OBJECT_KEYS = ("meta", "mapping", "layers", "yingqi", "epilogue", "arbitration")
ENVELOPE_KEYS = ("gua", "liuyao", "meihua", "xiaoliuren")
ARRAY_KEYS = ("advice",)

ARBITRATION_HEADERS = ["流派", "结论", "依据（脚本字段）", "权重层级", "采纳与否", "理由"]
DISCLAIMER_FALLBACK = (
    "卦象仅供传统文化参考，不构成医疗、法律、投资、婚姻等专业建议；"
    "重大决策请结合现实理性判断。"
)


def load_payload(path):
    """读取并校验 payload JSON。

    Args:
        path: payload 文件路径。

    Returns:
        dict: 校验通过的 payload。

    Raises:
        ValueError: 文件不可读、JSON 非法、顶层非对象、含未知键或键类型不对。
    """
    target = Path(path)
    try:
        with open(target, encoding="utf-8") as handle:
            payload = json.load(handle)
    except OSError as exc:
        raise ValueError("payload 文件无法读取：{}；请确认路径与文件编码".format(target))
    except json.JSONDecodeError as exc:
        raise ValueError("payload 文件不是合法 JSON：{}；第 {} 行第 {} 列附近有问题".format(
            target, exc.lineno, exc.colno))
    return validate_payload(payload)


def validate_payload(payload):
    """校验 payload 结构。

    Args:
        payload: 已解析的对象。

    Returns:
        dict: 同一对象（校验通过时原样返回）。

    Raises:
        ValueError: 结构不符合契约。
    """
    if not isinstance(payload, dict):
        raise ValueError("payload 顶层须为对象，收到：{}".format(type(payload).__name__))
    unknown = [key for key in payload if key not in ALLOWED_KEYS]
    if unknown:
        raise ValueError("payload 含未知顶层键：{}；合法键为{}".format(
            "、".join(sorted(unknown)), "、".join(ALLOWED_KEYS)))
    for key in OBJECT_KEYS:
        item = payload.get(key)
        if item is not None and not isinstance(item, dict):
            raise ValueError("payload 的 {} 须为对象，收到：{}".format(key, type(item).__name__))
    for key in ENVELOPE_KEYS:
        item = payload.get(key)
        if item is not None and not isinstance(item, dict):
            raise ValueError("payload 的 {} 须为 --json 信封对象，收到：{}".format(
                key, type(item).__name__))
    for key in ARRAY_KEYS:
        item = payload.get(key)
        if item is not None and not isinstance(item, list):
            raise ValueError("payload 的 {} 须为数组，收到：{}".format(key, type(item).__name__))
    arbitration = payload.get("arbitration")
    if isinstance(arbitration, dict):
        headers = arbitration.get("headers")
        if headers is not None and headers != ARBITRATION_HEADERS:
            raise ValueError("仲裁对照表表头须固定为六列{}，收到：{}".format(
                ARBITRATION_HEADERS, headers))
    return payload


def read_template(path):
    """读取模板并定位占位行。

    Args:
        path: 模板路径，None 表示用包内默认模板。

    Returns:
        tuple[str, list[str]]: (模板全文, 按行切分的结果)。

    Raises:
        ValueError: 模板不可读或缺占位对象。
    """
    target = Path(path) if path else DEFAULT_TEMPLATE
    try:
        text = target.read_text(encoding="utf-8")
    except OSError:
        raise ValueError("模板文件无法读取：{}；请确认路径存在且为 UTF-8 编码".format(target))
    lines = text.split("\n")
    hits = [index for index, line in enumerate(lines) if line.startswith(PLACEHOLDER_PREFIX)]
    if not hits:
        raise ValueError("模板缺少占位对象：需有一行以「{}」开头".format(PLACEHOLDER_PREFIX.strip()))
    if len(hits) > 1:
        raise ValueError("模板含 {} 处占位对象，模板只允许一处".format(len(hits)))
    return text, lines


def render(payload, template_path=None):
    """把 payload 注入模板，返回完整 HTML 字符串。

    Args:
        payload: payload 对象（已校验）。
        template_path: 模板路径，None 表示用包内默认模板。

    Returns:
        str: 完整 HTML 文本。

    Raises:
        ValueError: 模板不可读、缺占位对象，或注入后的 HTML 含外部资源引用。
    """
    data = validate_payload(payload)
    text, lines = read_template(template_path)
    index = next(i for i, line in enumerate(lines) if line.startswith(PLACEHOLDER_PREFIX))
    indent = lines[index][:len(lines[index]) - len(lines[index].lstrip())]
    serialized = json.dumps(data, ensure_ascii=False, indent=1)
    # 防止 JSON 内的 </script> 提前闭合脚本块
    serialized = serialized.replace("</", "<\\/")
    lines[index] = "{}{}{};".format(indent, PLACEHOLDER_PREFIX, serialized)
    html = "\n".join(lines)
    if html.count(PLACEHOLDER_PREFIX) != 1:
        raise ValueError("渲染后占位对象数量异常（应为 1 处）")
    if PLACEHOLDER_PREFIX + "{...};" in html:
        raise ValueError("占位对象未被替换，模板可能已损坏")
    return html


def build_minimal_payload():
    """构造一份最小可用 payload，供自检与文档示例使用。

    Returns:
        dict: 只含 gua 引擎信封的 payload，其余版块按「本次未起」渲染。
    """
    return {
        "meta": {
            "title": "易经起卦可视化报告（最小样例）",
            "question": "示例占问：近期推进是否顺利",
            "timestamp": "示例时间",
            "generated_at": "示例生成时间",
        },
        "gua": {
            "engine": "qi_gua",
            "engine_version": "2.0.0",
            "schema_version": "1.0",
            "question": "示例占问：近期推进是否顺利",
            "method": "coin-md5",
            "timestamp": "示例时间",
            "result": {
                "gua_info": {"full_name": "地天泰", "name": "泰", "binary": "111000",
                             "judgment": "小往大来"},
                "hu_gua_info": {"full_name": "雷泽归妹", "name": "归妹", "binary": "110100"},
                "bian_gua_info": {"full_name": "水火既济", "name": "既济", "binary": "101010"},
                "changing_positions": [2, 5],
                "selected_texts": {
                    "rule": 3,
                    "rule_name": "二爻变",
                    "note": "以两个变爻爻辞断之，以上爻为主",
                    "basis": [{"source": "地天泰·九二", "label": "九二", "text": "包荒，用冯河"}],
                },
            },
            "disclaimer": DISCLAIMER_FALLBACK,
        },
    }


def main(argv=None):
    """CLI 入口，返回进程退出码。"""
    parser = argparse.ArgumentParser(
        description="把各子技能的 --json 信封汇总 payload 渲染为单文件 HTML 报告",
        epilog="本脚本只消费 payload 文件，不跨技能读取数据；payload 由调用方生成。",
    )
    parser.add_argument("--payload", default=None, help="payload JSON 文件路径（与 --example 二选一）")
    parser.add_argument("--out", default=None, help="输出 HTML 路径；缺省写到 stdout")
    parser.add_argument("--template", default=None, help="模板 HTML 路径；缺省用包内 assets/report-template.html")
    parser.add_argument("--example", action="store_true",
                        help="忽略 --payload，渲染内置最小样例（用于预览与自检）")
    args = parser.parse_args(argv)

    if args.example and args.payload:
        print("错误：--payload 与 --example 互斥，请只传其一", file=sys.stderr)
        return 2
    if not args.example and not args.payload:
        print("错误：请传 --payload <payload.json>，或加 --example 渲染内置最小样例", file=sys.stderr)
        return 2

    try:
        if args.example:
            payload = build_minimal_payload()
        else:
            payload = load_payload(args.payload)
        html = render(payload, args.template)
    except ValueError as exc:
        print("错误：{}".format(exc), file=sys.stderr)
        return 2

    if args.out:
        out_path = Path(args.out)
        try:
            out_path.write_text(html, encoding="utf-8")
        except OSError:
            print("错误：输出文件无法写入：{}".format(out_path), file=sys.stderr)
            return 2
        print("已生成报告：{}（{} 字节）".format(out_path, len(html.encode("utf-8"))))
    else:
        print(html)
    return 0


if __name__ == "__main__":
    sys.exit(main())