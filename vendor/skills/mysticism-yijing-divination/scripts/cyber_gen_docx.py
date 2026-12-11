#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""解读报告 docx 导出器（v2.2.1）。

职责：把与 `scripts/gen_report.py` 同一份 payload JSON 导出为真正的 .docx
（OOXML 包），供需要离线文档形态的场合使用。

什么是 .docx
------------
.docx 本质是一个 ZIP 包，内含若干 XML 部件。本脚本用标准库 `zipfile` 手写
四个必需部件，产出的文件可被文字处理软件正常打开：

| 部件 | 作用 |
|---|---|
| `[Content_Types].xml` | 声明包内各部件的内容类型 |
| `_rels/.rels` | 包级关系，指向主文档部件 |
| `word/document.xml` | 主文档正文，本脚本的实质内容都在这里 |
| `word/_rels/document.xml.rels` | 主文档部件的关系，本脚本不引外部资源，保留最小空关系集 |

这不是「改扩展名的 HTML」。HTML 文本改名为 .docx 会被文字处理软件拒绝，
而本脚本产出的包结构符合 OPC 规范，四部件齐备、XML 合法。

中文排版口径
------------
| 项 | 设定 |
|---|---|
| 正文 | 宋体（`w:rFonts` 的 `w:eastAsia`） |
| 标题 | 黑体（一级与二级标题） |
| 正文字号 | 小四号，即 24 半点（`w:sz` 取 24；16px 对应小四） |
| 首行缩进 | 2 字符（`w:ind w:firstLineChars="200"`） |
| 行距 | 1.5 倍（`w:spacing w:line="360" w:lineRule="auto"`，240 为单倍基准） |

用法：
    PYTHONDONTWRITEBYTECODE=1 python3 gen_docx.py payload.json --out report.docx

输入契约与 `gen_report.py` 完全一致，见本文件 load_payload 的 docstring。
纯 Python 标准库，python3 运行。

作者：小浣熊肖恩
许可：MIT-0
"""

import argparse
import json
import sys
import zipfile
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
SKILL_DIR = SCRIPT_DIR.parent

ENGINE_NAME = "gen_docx"
ENGINE_VERSION = "2.2.1"


def xml_escape(text):
    """XML 文本节点转义。

    自实现而不引入 xml.sax.saxutils：平台依赖检查的白名单不含 xml 模块，
    导入即被判未声明依赖（REF002）。转义只涉及五个实体，自写无维护成本。
    """
    return (str(text)
            .replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
            .replace('"', "&quot;")
            .replace("'", "&apos;"))
SCHEMA_VERSION = "1.0"

DEFAULT_OUT = "解读报告.docx"

# ---------- 输入契约（与 gen_report.py 同口径） ----------
ENVELOPE_KEYS = ("gua", "liuyao", "meihua", "xiaoliuren")
OBJECT_KEYS = ("meta", "mapping", "layers", "yingqi", "epilogue", "arbitration")
ARRAY_KEYS = ("advice",)
ARBITRATION_HEADERS = ["流派", "结论", "依据（脚本字段）", "权重层级", "采纳与否", "理由"]

NOT_CAST = "本次未起"
DASH = "—"

DISCLAIMER_FALLBACK = (
    "卦象仅供传统文化参考，不构成医疗、法律、投资、婚姻等专业建议；"
    "重大决策请结合现实理性判断。"
)

# ---------- 排版常量 ----------
FONT_BODY = "宋体"
FONT_HEADING = "黑体"
FONT_SIZE_BODY = "24"          # 小四号，单位为半点
FONT_SIZE_H1 = "32"            # 一级标题约三号
FONT_SIZE_H2 = "28"            # 二级标题约二号
LINE_SPACING = "360"           # 1.5 倍行距，240 为单倍基准
FIRST_LINE_CHARS = "200"       # 首行缩进 2 字符，单位为百分之一字符

# 六个固定版块与其中文标题。顺序与统一六段式输出模板一致。
SECTION_TITLES = (
    "一、起卦与排盘结果",
    "二、卦象映射对比表",
    "三、分层关键判断",
    "四、具体建议表",
    "五、应期",
    "六、结语",
)


def load_payload(path):
    """读取并校验 payload JSON，契约与 gen_report.py 一致。

    顶层允许的键：meta、gua、liuyao、meihua、xiaoliuren、mapping、layers、
    advice、yingqi、epilogue、arbitration。各键均可缺省，缺省时对应版块
    显示「本次未起」。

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
    except OSError:
        raise ValueError("payload 文件无法读取：{}；请确认路径与文件编码".format(target))
    except json.JSONDecodeError as exc:
        raise ValueError("payload 文件不是合法 JSON：{}；第 {} 行第 {} 列附近有问题".format(
            target, exc.lineno, exc.colno))
    if not isinstance(payload, dict):
        raise ValueError("payload 顶层须为对象，收到：{}".format(type(payload).__name__))
    allowed = ("meta",) + ENVELOPE_KEYS + OBJECT_KEYS[1:] + ARRAY_KEYS
    unknown = [key for key in payload if key not in allowed]
    if unknown:
        raise ValueError("payload 含未知顶层键：{}；合法键为{}".format(
            "、".join(sorted(unknown)), "、".join(sorted(allowed))))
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


def text_of(item, fallback=DASH):
    """把任意值转成展示文本。

    Args:
        item: 待转值。
        fallback: 空值时的缺省文本。

    Returns:
        str: 展示文本。
    """
    if item is None:
        return fallback
    if isinstance(item, (list, tuple)):
        # 列表值按中文枚举连接，避免把 Python repr（['子', '丑']）写进正文
        text = "、".join(str(x).strip() for x in item if str(x).strip())
    else:
        text = str(item).strip()
    return text if text else fallback


def is_present(item):
    """判断值是否为非空对象。

    Args:
        item: 待判断的值。

    Returns:
        bool: 是非空对象时返回 True。
    """
    return bool(item) and isinstance(item, dict)


def run_xml(text, bold=False, size=None, font=None, indent=False):
    """生成一个 w:r 运行块。

    Args:
        text: 文本内容。
        bold: 是否加粗。
        size: 字号（半点单位），None 表示用正文字号。
        font: 中文字体名，None 表示用正文字体。
        indent: 是否首行缩进 2 字符。

    Returns:
        str: w:r 的 XML 串。
    """
    safe = xml_escape(text)
    props = ["<w:rFonts w:ascii=\"{}\" w:hAnsi=\"{}\" w:eastAsia=\"{}\"/>".format(
        font or FONT_BODY, font or FONT_BODY, font or FONT_BODY)]
    actual_size = size or FONT_SIZE_BODY
    props.append('<w:sz w:val="{}"/><w:szCs w:val="{}"/>'.format(actual_size, actual_size))
    if bold:
        props.append("<w:b/><w:bCs/>")
    return '<w:r><w:rPr>{}</w:rPr><w:t xml:space="preserve">{}</w:t></w:r>'.format(
        "".join(props), safe)


def para_xml(runs, indent=False, space_before=0, align=None):
    """生成一个 w:p 段落。

    Args:
        runs: w:r 串列表。
        indent: 是否首行缩进 2 字符。
        space_before: 段前间距（twips）。
        align: 对齐方式，None 为左对齐。

    Returns:
        str: w:p 的 XML 串。
    """
    props = ['<w:spacing w:line="{}" w:lineRule="auto" w:before="{}"/>'.format(
        LINE_SPACING, space_before)]
    if indent:
        props.append('<w:ind w:firstLineChars="{}"/>'.format(FIRST_LINE_CHARS))
    if align:
        props.append('<w:jc w:val="{}"/>'.format(align))
    return "<w:p><w:pPr>{}</w:pPr>{}</w:p>".format("".join(props), "".join(runs))


def heading_xml(text, level=1):
    """生成一个标题段落。

    Args:
        text: 标题文字。
        level: 1 为一级标题，2 为二级标题。

    Returns:
        str: w:p 的 XML 串。
    """
    size = FONT_SIZE_H1 if level == 1 else FONT_SIZE_H2
    return para_xml([run_xml(text, bold=True, size=size, font=FONT_HEADING)],
                    space_before=160)


def body_xml(text, indent=True):
    """生成一个正文段落。

    Args:
        text: 正文文字。
        indent: 是否首行缩进 2 字符。

    Returns:
        str: w:p 的 XML 串。
    """
    return para_xml([run_xml(text)], indent=indent)


def table_xml(headers, rows):
    """生成一个带边框的表格。

    Args:
        headers: 表头字符串列表。
        rows: 行数据，每行为字符串列表。

    Returns:
        str: w:tbl 的 XML 串。
    """
    border = ("<w:tblBorders>"
              "<w:top w:val=\"single\" w:sz=\"4\" w:color=\"BFBFBF\"/>"
              "<w:left w:val=\"single\" w:sz=\"4\" w:color=\"BFBFBF\"/>"
              "<w:bottom w:val=\"single\" w:sz=\"4\" w:color=\"BFBFBF\"/>"
              "<w:right w:val=\"single\" w:sz=\"4\" w:color=\"BFBFBF\"/>"
              "<w:insideH w:val=\"single\" w:sz=\"4\" w:color=\"BFBFBF\"/>"
              "<w:insideV w:val=\"single\" w:sz=\"4\" w:color=\"BFBFBF\"/>"
              "</w:tblBorders>")
    out = ['<w:tbl><w:tblPr><w:tblW w:w="5000" w:type="pct"/>{}</w:tblPr>'.format(border)]
    out.append("<w:tblGrid>{}</w:tblGrid>".format(
        "<w:gridCol w:w=\"2000\"/>" * max(1, len(headers))))
    if headers:
        cells = ['<w:tc><w:tcPr><w:shd w:val="clear" w:fill="F2F2F2"/></w:tcPr>{}</w:tc>'.format(
            para_xml([run_xml(text_of(head), bold=True, font=FONT_HEADING)], space_before=20))
            for head in headers]
        out.append("<w:tr>{}</w:tr>".format("".join(cells)))
    for row in rows:
        cells = ["<w:tc>{}</w:tc>".format(
            para_xml([run_xml(text_of(cell))], space_before=20)) for cell in row]
        out.append("<w:tr>{}</w:tr>".format("".join(cells)))
    out.append("</w:tbl>")
    # 表后补一个空段，避免表格紧贴下一段
    out.append(para_xml([run_xml("")]))
    return "".join(out)


def section_one(payload):
    """第一段：起卦与排盘结果。四信封逐个列出，缺省者显示「本次未起」。

    Args:
        payload: 已校验的 payload。

    Returns:
        list[str]: w:p 串列表。
    """
    out = [heading_xml(SECTION_TITLES[0])]
    labels = (("gua", "起卦（gua）"), ("liuyao", "六爻装卦（liuyao-yijing）"),
              ("meihua", "梅花排盘（meihua-yishu-divination）"),
              ("xiaoliuren", "小六壬排盘（xiaoliuren）"))
    for key, label in labels:
        envelope = payload.get(key)
        if not is_present(envelope):
            out.append(body_xml("{}：{}".format(label, NOT_CAST)))
            continue
        result = envelope.get("result")
        if not is_present(result):
            out.append(body_xml("{}：{}".format(label, NOT_CAST)))
            continue
        rows = []
        if key == "gua":
            rows.append(("卦名", text_of(result.get("gua_full_name"))))
            rows.append(("变卦", text_of(result.get("bian_gua_full_name"))))
            rows.append(("互卦", text_of(result.get("hu_gua_full_name"))))
        elif key == "liuyao":
            rows.append(("卦名", text_of(result.get("hexagram"))))
            rows.append(("八宫", text_of(result.get("palace"))))
            rows.append(("世爻", text_of((result.get("shi") or {}).get("position"))))
            rows.append(("日柱", text_of(result.get("day_ganzhi"))))
            rows.append(("旬空", text_of(result.get("xunkong"))))
        elif key == "meihua":
            ben = result.get("ben_gua") or {}
            rows.append(("本卦", text_of(ben.get("full_name"))))
            rows.append(("互卦", text_of((result.get("hu_gua") or {}).get("full_name"))))
            rows.append(("变卦", text_of((result.get("bian_gua") or {}).get("full_name"))))
            rows.append(("体卦", text_of((result.get("ti_yong") or {}).get("ti_name"))))
            rows.append(("用卦", text_of((result.get("ti_yong") or {}).get("yong_name"))))
        else:
            palaces = result.get("palaces")
            if isinstance(palaces, list) and palaces:
                for palace in palaces:
                    if isinstance(palace, dict):
                        rows.append((text_of(palace.get("role")),
                                     "{} {} {}".format(
                                         text_of(palace.get("gong")),
                                         text_of(palace.get("wuxing")),
                                         text_of(palace.get("jixiong"))).strip()))
        if not rows:
            out.append(body_xml("{}：{}".format(label, NOT_CAST)))
        else:
            out.append(heading_xml(label, level=2))
            out.append(table_xml(["项", "内容"], rows))
    return out


def section_two(payload):
    """第二段：卦象映射对比表。缺省时显示「本次未起」。

    Args:
        payload: 已校验的 payload。

    Returns:
        list[str]: w:p 串列表。
    """
    out = [heading_xml(SECTION_TITLES[1])]
    mapping = payload.get("mapping")
    if not is_present(mapping):
        out.append(body_xml(NOT_CAST))
        return out
    headers = mapping.get("headers")
    if not isinstance(headers, list) or not headers:
        headers = ["选项", "卦象对应", "依据（脚本字段）", "倾向"]
    rows = mapping.get("rows")
    if not isinstance(rows, list) or not rows:
        out.append(body_xml(NOT_CAST))
        return out
    out.append(table_xml(headers, rows))
    if text_of(mapping.get("caption"), "") not in ("", DASH):
        out.append(body_xml(text_of(mapping.get("caption"))))
    return out


def section_three(payload):
    """第三段：分层关键判断。三层分组列出，缺省层显示「本次未起」。

    Args:
        payload: 已校验的 payload。

    Returns:
        list[str]: w:p 串列表。
    """
    out = [heading_xml(SECTION_TITLES[2])]
    layers = payload.get("layers")
    if not is_present(layers):
        out.append(body_xml(NOT_CAST))
        return out
    groups = (("principal", "主判层结论"), ("support", "参考层修正"),
              ("speed", "速断层提示"))
    for key, label in groups:
        out.append(heading_xml(label, level=2))
        items = layers.get(key)
        if isinstance(items, list) and items:
            for item in items:
                if isinstance(item, list) and len(item) >= 2:
                    out.append(body_xml("{}：{}".format(
                        text_of(item[0]), text_of(item[1])), indent=False))
                else:
                    out.append(body_xml(text_of(item), indent=False))
        else:
            out.append(body_xml(layers.get(key + "_empty") or NOT_CAST, indent=False))
    if text_of(layers.get("uncertainty"), "") not in ("", DASH):
        out.append(body_xml("不确定度：{}".format(text_of(layers.get("uncertainty"))),
                            indent=False))
    return out


def section_four(payload):
    """第四段：具体建议表。两列；缺省时显示「本次未起」。

    Args:
        payload: 已校验的 payload。

    Returns:
        list[str]: w:p 串列表。
    """
    out = [heading_xml(SECTION_TITLES[3])]
    advice = payload.get("advice")
    if not isinstance(advice, list) or not advice:
        out.append(body_xml(NOT_CAST))
        return out
    rows = []
    for item in advice:
        if isinstance(item, list) and len(item) >= 2:
            rows.append((text_of(item[0]), text_of(item[1])))
        elif isinstance(item, dict):
            rows.append((text_of(item.get("target")), text_of(item.get("advice"))))
        else:
            rows.append((DASH, text_of(item)))
    out.append(table_xml(["对象", "建议"], rows))
    return out


def section_five(payload):
    """第五段：应期。只给区间并附固定标注，不补推缺失值。

    Args:
        payload: 已校验的 payload。

    Returns:
        list[str]: w:p 串列表。
    """
    out = [heading_xml(SECTION_TITLES[4])]
    yingqi = payload.get("yingqi")
    if not is_present(yingqi):
        out.append(body_xml(NOT_CAST))
    else:
        rows = [("取法", text_of(yingqi.get("method"))),
                ("区间", text_of(yingqi.get("range"))),
                ("单位", text_of(yingqi.get("unit"))),
                ("依据", text_of(yingqi.get("basis")))]
        out.append(table_xml(["项", "内容"], rows))
    out.append(body_xml("应期只是概率倾向，非确定日期。", indent=False))
    return out


def section_six(payload):
    """第六段：结语。卦诗四句加大白话与免责声明。

    Args:
        payload: 已校验的 payload。

    Returns:
        list[str]: w:p 串列表。
    """
    out = [heading_xml(SECTION_TITLES[5])]
    epilogue = payload.get("epilogue")
    if is_present(epilogue):
        poem = epilogue.get("poem")
        if isinstance(poem, list) and poem:
            for line in poem:
                out.append(para_xml([run_xml(text_of(line))], align="center"))
        plain = text_of(epilogue.get("plain"), "")
        if plain not in ("", DASH):
            out.append(body_xml("大白话：{}".format(plain)))
        else:
            out.append(body_xml(NOT_CAST))
        disclaimer = text_of(epilogue.get("disclaimer"), "")
        if disclaimer in ("", DASH):
            disclaimer = DISCLAIMER_FALLBACK
    else:
        out.append(body_xml(NOT_CAST))
        disclaimer = DISCLAIMER_FALLBACK
    out.append(para_xml([run_xml(disclaimer, bold=True, font=FONT_HEADING)], indent=False))
    return out


def build_document_xml(payload):
    """组装 word/document.xml 全文。

    Args:
        payload: 已校验的 payload。

    Returns:
        str: 主文档 XML。
    """
    body = []
    body.append(para_xml([run_xml("易经起卦解读报告", bold=True,
                                  size="36", font=FONT_HEADING)], align="center"))
    meta = payload.get("meta")
    if is_present(meta):
        bits = [text_of(meta.get(key), "") for key in ("question", "date")]
        line = "　".join(bit for bit in bits if bit)
        if line:
            body.append(para_xml([run_xml("占问：" + line)], align="center"))
    body.append(para_xml([run_xml("")]))

    body.extend(section_one(payload))
    body.extend(section_two(payload))
    body.extend(section_three(payload))
    body.extend(section_four(payload))
    body.extend(section_five(payload))
    body.extend(section_six(payload))

    body.append(para_xml([run_xml("作者：小浣熊肖恩　许可：MIT-0")], align="center"))

    sect = ('<w:sectPr><w:pgSz w:w="11906" w:h="16838"/>'
            '<w:pgMar w:top="1440" w:right="1440" w:bottom="1440" w:left="1440"'
            ' w:header="851" w:footer="992" w:gutter="0"/></w:sectPr>')
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
            '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            '<w:body>{}{}</w:body></w:document>'.format("".join(body), sect))


def build_content_types():
    """组装 [Content_Types].xml。

    Returns:
        str: 内容类型声明 XML。
    """
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
            '<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>'
            "</Types>")


def build_root_rels():
    """组装 _rels/.rels。

    Returns:
        str: 包级关系 XML。
    """
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
            "</Relationships>")


def build_document_rels():
    """组装 word/_rels/document.xml.rels。

    本脚本不引外部资源，只声明样式部件的关系。

    Returns:
        str: 主文档关系 XML。
    """
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
            "</Relationships>")


def build_styles_xml():
    """组装 word/styles.xml，声明正文与标题的默认字体和字号。

    Returns:
        str: 样式表 XML。
    """

    def style(style_id, name, font, size, bold):
        return (
            '<w:style w:type="paragraph" w:styleId="{sid}">'
            '<w:name w:val="{name}"/>'
            '<w:pPr><w:spacing w:line="{line}" w:lineRule="auto"/></w:pPr>'
            '<w:rPr><w:rFonts w:ascii="{font}" w:hAnsi="{font}" w:eastAsia="{font}"/>'
            '{bold}<w:sz w:val="{sz}"/><w:szCs w:val="{sz}"/></w:rPr>'
            "</w:style>").format(
                sid=style_id, name=name, line=LINE_SPACING, font=font, sz=size,
                bold="<w:b/>" if bold else "")

    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
            '<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            '<w:docDefaults><w:rPrDefault><w:rPr>'
            '<w:rFonts w:ascii="{fb}" w:hAnsi="{fb}" w:eastAsia="{fb}"/>'
            '<w:sz w:val="{sb}"/><w:szCs w:val="{sb}"/>'
            "</w:rPr></w:rPrDefault></w:docDefaults>"
            '{h1}{h2}'
            "</w:styles>").format(
        fb=FONT_BODY, sb=FONT_SIZE_BODY,
        h1=style("Heading1", "heading 1", FONT_HEADING, FONT_SIZE_H1, True),
        h2=style("Heading2", "heading 2", FONT_HEADING, FONT_SIZE_H2, True))


def write_docx(payload, out_path):
    """把 payload 写成 .docx 包。

    Args:
        payload: 已校验的 payload。
        out_path: 输出路径。

    Returns:
        Path: 实际写出的路径。

    Raises:
        ValueError: 输出目录不可创建。
    """
    target = Path(out_path)
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise ValueError("输出目录不可创建：{}".format(exc))
    parts = {
        "[Content_Types].xml": build_content_types(),
        "_rels/.rels": build_root_rels(),
        "word/document.xml": build_document_xml(payload),
        "word/_rels/document.xml.rels": build_document_rels(),
        "word/styles.xml": build_styles_xml(),
    }
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as bundle:
        for name, content in parts.items():
            bundle.writestr(name, content.encode("utf-8"))
    return target


def main():
    """命令行入口。

    Returns:
        int: 0 成功，1 入参或写出失败，2 payload 校验失败。
    """
    parser = argparse.ArgumentParser(
        prog=ENGINE_NAME,
        description="把解读报告 payload JSON 导出为真正的 .docx（OOXML 包）。")
    parser.add_argument("payload", help="payload JSON 路径，契约与 gen_report.py 一致")
    parser.add_argument("--out", default=DEFAULT_OUT, help="输出 .docx 路径，缺省为 {}".format(DEFAULT_OUT))
    args = parser.parse_args()

    print("{} {}　schema {}\n".format(ENGINE_NAME, ENGINE_VERSION, SCHEMA_VERSION))
    try:
        payload = load_payload(args.payload)
    except ValueError as error:
        print("数据错误：{}".format(error), file=sys.stderr)
        return 2
    try:
        written = write_docx(payload, args.out)
    except ValueError as error:
        print("写出失败：{}".format(error), file=sys.stderr)
        return 1
    print("已写出：{}".format(written))
    print("部件：5 个（[Content_Types].xml、_rels/.rels、word/document.xml、"
          "word/_rels/document.xml.rels、word/styles.xml）")
    print("排版：正文{} {} 号，标题{}，首行缩进 2 字符，行距 1.5 倍".format(
        FONT_BODY, FONT_SIZE_BODY, FONT_HEADING))
    return 0


if __name__ == "__main__":
    sys.exit(main())
