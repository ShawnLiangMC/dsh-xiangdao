"""导出与分享卡：可打印 HTML 与竖版 PNG。

导出件只含面向读者的内容，不含内部字段（规则编号、留痕、闸门、线索载荷）与本机路径。
"""
from __future__ import annotations

from pathlib import Path

FONT_CANDIDATES = (
    "/System/Library/Fonts/PingFang.ttc",
    "/System/Library/Fonts/STHeiti Light.ttc",
    "/System/Library/Fonts/Hiragino Sans GB.ttc",
    "/Library/Fonts/Arial Unicode.ttf",
)
INTERNAL_KEYS = ("rule_id", "audit", "gate", "lines", "iiv", "calibration", "arbitration", "narrative")


def _escape(text: str) -> str:
    return str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def to_html(plan: dict) -> str:
    rows = []
    rows.append(f"<h1>司香 · 用香方案</h1>")
    rows.append(f"<p class=\"meta\">场景 {plan['input_summary']['canonical_scene']}｜用香日期 {plan['input_summary']['use_date']}｜方案编号 {plan['plan_id']}</p>")
    rows.append(f"<h2>今日香意</h2><p>{_escape(plan['summary']['text'])}</p>")
    rows.append("<h2>品种</h2><ul>")
    for m in plan["materials"]:
        note = f"（{_escape(m['ratio_note'])}）" if m.get("ratio_note") else ""
        rows.append(f"<li>{m['role']}位 {_escape(m['name'])}，占比 {int(m['ratio'][0] * 100)}% 至 {int(m['ratio'][1] * 100)}%{note}</li>")
    rows.append("</ul>")
    spec = plan["form"].get("spec") or {}
    spec_text = f"，{spec.get('形态')}，{spec.get('燃烧时长')}" if spec else ""
    rows.append(f"<h2>方式</h2><p>{_escape(plan['form']['name'])}{_escape(spec_text)}</p>")
    if plan["form"].get("note"):
        rows.append(f"<p class=\"note\">{_escape(plan['form']['note'])}</p>")
    rows.append("<h2>器具</h2><ul>")
    for t in plan["tools"]:
        need = "，需补" if t.get("need_to_supply") else ""
        rows.append(f"<li>{_escape(t['name'])}（{'必备' if t['necessity'] == 'required' else '可选'}{need}）</li>")
    rows.append("</ul>")
    rows.append("<h2>流程</h2><ol>")
    for s in plan["flow"]["steps"]:
        rows.append(f"<li>{_escape(s['name'])}（{s['duration_min']} 分钟）：{_escape(s['action'])}</li>")
    rows.append("</ol>")
    if plan.get("traditional"):
        rows.append("<h2>传统文化解读</h2>")
        for item in plan["traditional"]:
            rows.append(f"<p>{_escape(item['label'])}：{_escape(item['text'])}</p>")
        rows.append("<p class=\"note\">传统文化解读，不构成预测、功效或结果承诺。</p>")
    rows.append("<h2>安全边界</h2><ul>")
    for s in plan["safety"]:
        rows.append(f"<li>{_escape(s['message'])}</li>")
    rows.append("</ul>")
    rows.append("<hr>")
    for text in plan.get("disclaimers", []):
        rows.append(f"<p class=\"note\">{_escape(text)}</p>")
    body = "\n".join(rows)
    return f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><title>司香 · 用香方案 {plan['plan_id']}</title>
<style>
body{{font-family:"PingFang SC","Hiragino Sans GB",sans-serif;max-width:720px;margin:0 auto;padding:32px;line-height:1.7;color:#222}}
h1{{font-size:22px}}h2{{font-size:16px;margin-top:22px;border-left:4px solid #2f5d50;padding-left:8px}}
.meta{{color:#666;font-size:13px}}.note{{color:#666;font-size:13px}}
@media print{{body{{padding:0}}}}
</style></head><body>
{body}
</body></html>"""


def _wrap(draw, text, font, width):
    lines, current = [], ""
    for ch in text:
        if draw.textlength(current + ch, font=font) > width:
            lines.append(current)
            current = ch
        else:
            current += ch
    if current:
        lines.append(current)
    return lines


def to_png(plan: dict, path: str) -> str:
    from PIL import Image, ImageDraw, ImageFont

    font_path = next((p for p in FONT_CANDIDATES if Path(p).exists()), None)
    if not font_path:
        raise RuntimeError("未找到可用的中文字体，无法生成分享卡")
    width, height = 1080, 1440
    image = Image.new("RGB", (width, height), "#f7f4ee")
    draw = ImageDraw.Draw(image)
    title_font = ImageFont.truetype(font_path, 54)
    head_font = ImageFont.truetype(font_path, 38)
    body_font = ImageFont.truetype(font_path, 30)
    small_font = ImageFont.truetype(font_path, 24)
    y = 70
    draw.text((70, y), "司香 · 用香方案", font=title_font, fill="#2f5d50")
    y += 80
    draw.text((70, y), f"{plan['input_summary']['canonical_scene']}｜{plan['input_summary']['use_date']}", font=small_font, fill="#666")
    y += 60
    for line in _wrap(draw, plan["summary"]["text"], body_font, width - 140):
        draw.text((70, y), line, font=body_font, fill="#222")
        y += 44
    y += 20
    for label, items in (
        ("品种", [f"{m['role']}位 {m['name']} {int(m['ratio'][0] * 100)}%—{int(m['ratio'][1] * 100)}%" for m in plan["materials"]]),
        ("方式", [plan["form"]["name"]]),
        ("器具", [t["name"] for t in plan["tools"] if t["necessity"] == "required"]),
        ("流程", [f"{s['seq']}. {s['name']} {s['duration_min']} 分钟" for s in plan["flow"]["steps"]]),
    ):
        draw.text((70, y), label, font=head_font, fill="#b08d57")
        y += 52
        for item in items:
            for line in _wrap(draw, item, body_font, width - 140):
                draw.text((90, y), line, font=body_font, fill="#222")
                y += 42
        y += 18
    y = height - 150
    for text in plan.get("disclaimers", []):
        for line in _wrap(draw, text, small_font, width - 140):
            draw.text((70, y), line, font=small_font, fill="#666")
            y += 34
    draw.text((70, height - 60), f"方案编号 {plan['plan_id']}", font=small_font, fill="#999")
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    image.save(path, format="PNG")
    return path
