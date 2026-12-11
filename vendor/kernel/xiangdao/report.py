"""完整报告：把六线解读与用香方案合成一份可阅读、可导出的报告。

报告固定六节：八字、紫微斗数、黄历、易经、星座星宿与本命盘、用香方案。
每条内容带来源与断言等级；不可用的线显式标注原因，不静默省略。
"""
from __future__ import annotations

from datetime import datetime

from .section_digest import incense_digest


def assemble(req: dict, calibration, lines, readings, plan: dict) -> dict:
    incense = {
        "key": "incense",
        "title": "用香方案",
        "available": plan.get("status") == "delivered",
        "summary": plan.get("summary"),
        "materials": plan.get("materials", []),
        "form": plan.get("form", {}),
        "tools": plan.get("tools", []),
        "flow": plan.get("flow", {}),
        "traditional": plan.get("traditional", []),
        "safety": plan.get("safety", []),
        "alternatives": plan.get("alternatives", []),
        "products": plan.get("products", {}),
        "digest": incense_digest(plan),
        "claims": plan.get("claims", []),
    }
    return {
        "report_id": plan.get("plan_id"),
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "input_summary": plan.get("input_summary", {}),
        "question": req.get("question"),
        "calibration": calibration.to_dict() if calibration else None,
        "sections": readings + [incense],
        "confidence": plan.get("arbitration", {}).get("confidence"),
        "divergences": plan.get("arbitration", {}).get("divergences", []),
        "gate": plan.get("gate"),
        "disclaimers": plan.get("disclaimers", []),
        "line_status": [{"line": e.line, "status": e.status, "elapsed_ms": e.elapsed_ms} for e in lines],
    }


def to_markdown(report: dict) -> str:
    out = ["# 司香 · 完整报告", ""]
    summary = report.get("input_summary") or {}
    out.append(f"场景 {summary.get('canonical_scene')}｜用香日期 {summary.get('use_date')}｜报告编号 {report.get('report_id')}")
    if report.get("question"):
        out.append(f"你的问题：{report['question']}")
    out.append("")
    for section in report.get("sections", []):
        out.append(f"## {section.get('title')}")
        if not section.get("available", True):
            out.append(f"本节不可用：{section.get('reason')}")
            out.append("")
            continue
        if section.get("key") == "incense":
            if section.get("summary"):
                out.append(section["summary"]["text"])
            out.append("")
            for block in section.get("digest", []) or []:
                out.append(f"**{block['label']}**")
                if block.get("lead"):
                    out.append(block["lead"])
                if block.get("text"):
                    out.append(block["text"])
                for line in block.get("lines", []):
                    out.append(f"- {line}")
                out.append("")
            products = section.get("products") or {}
            primary = products.get("primary")
            if primary:
                out.append("**推荐香品**")
                line = f"- 主推：{primary['name']}｜构成：{primary['composition']}"
                if primary.get("spec_text"):
                    line += f"｜规格：{primary['spec_text']}"
                out.append(line)
                alt = products.get("alternative")
                if alt:
                    out.append(f"- 备选：{alt['name']}｜构成：{alt['composition']}｜{alt['why']}")
                for tip in products.get("buy", []):
                    out.append(f"- 选购：{tip['text']}")
                if products.get("note"):
                    out.append(f"- 说明：{products['note']}")
                out.append("")
            out.append("**构成与常见占比**")
            for m in section.get("materials", []):
                out.append(f"- {m['role']}位 {m['name']}，占比 {int(m['ratio'][0] * 100)}% 至 {int(m['ratio'][1] * 100)}%")
            form = section.get("form") or {}
            out.append(f"**方式** {form.get('name')}")
            if form.get("note"):
                out.append(f"说明：{form['note']}")
            out.append("**器具** " + "、".join(f"{t['name']}（{'必备' if t['necessity'] == 'required' else '可选'}{'，需补' if t.get('need_to_supply') else ''}）" for t in section.get("tools", [])))
            out.append("**流程**")
            for step in (section.get("flow") or {}).get("steps", []):
                out.append(f"{step['seq']}. {step['name']}（{step['duration_min']} 分钟）{step['action']}")
            if section.get("traditional"):
                out.append("**传统文化解读**")
                for item in section["traditional"]:
                    out.append(f"- {item['label']}：{item['text']}")
            out.append("**安全边界**")
            for s in section.get("safety", []):
                out.append(f"- {s['message']}")
        else:
            for block in section.get("digest", []) or []:
                out.append(f"**{block['label']}**")
                if block.get("lead"):
                    out.append(block["lead"])
                if block.get("text"):
                    out.append(block["text"])
                for line in block.get("lines", []):
                    out.append(f"- {line}")
                if block.get("more"):
                    out.append(f"- 另有 {block['more']} 类条目，见依据")
                out.append("")
            for item in section.get("items", []):
                out.append(f"- **{item['label']}**：{item['value']}　`{item['level']}`")
            for warn in section.get("warnings", []) or []:
                out.append(f"- 提示：{warn}")
        out.append("")
    out.append("---")
    for text in report.get("disclaimers", []):
        out.append(text)
    return "\n".join(out)


def _esc(text) -> str:
    return str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def to_html(report: dict) -> str:
    blocks = []
    summary = report.get("input_summary") or {}
    blocks.append("<h1>司香 · 完整报告</h1>")
    blocks.append(f"<p class=\"meta\">场景 {_esc(summary.get('canonical_scene'))}｜用香日期 {_esc(summary.get('use_date'))}｜报告编号 {_esc(report.get('report_id'))}｜置信度 {_esc(report.get('confidence'))}</p>")
    if report.get("question"):
        blocks.append(f"<p class=\"meta\">你的问题：{_esc(report['question'])}</p>")
    for section in report.get("sections", []):
        blocks.append(f"<h2>{_esc(section.get('title'))}</h2>")
        if not section.get("available", True):
            blocks.append(f"<p class=\"note\">本节不可用：{_esc(section.get('reason'))}</p>")
            continue
        if section.get("key") == "incense":
            if section.get("summary"):
                blocks.append(f"<p>{_esc(section['summary']['text'])}</p>")
            for block in section.get("digest", []) or []:
                blocks.append(f"<h3>{_esc(block['label'])}</h3>")
                if block.get("lead"):
                    blocks.append(f"<p>{_esc(block['lead'])}</p>")
                if block.get("text"):
                    blocks.append(f"<p>{_esc(block['text'])}</p>")
                if block.get("lines"):
                    blocks.append("<ul>")
                    for line in block["lines"]:
                        blocks.append(f"<li>{_esc(line)}</li>")
                    blocks.append("</ul>")
            products = section.get("products") or {}
            primary = products.get("primary")
            if primary:
                blocks.append("<h3>推荐香品</h3><ul>")
                line = f"主推：{_esc(primary['name'])}｜构成：{_esc(primary['composition'])}"
                if primary.get("spec_text"):
                    line += f"｜规格：{_esc(primary['spec_text'])}"
                blocks.append(f"<li>{line}</li>")
                alt = products.get("alternative")
                if alt:
                    blocks.append(f"<li>备选：{_esc(alt['name'])}｜构成：{_esc(alt['composition'])}｜{_esc(alt['why'])}</li>")
                for tip in products.get("buy", []):
                    blocks.append(f"<li>选购：{_esc(tip['text'])}</li>")
                if products.get("note"):
                    blocks.append(f"<li>说明：{_esc(products['note'])}</li>")
                blocks.append("</ul>")
            blocks.append("<h3>构成与常见占比</h3><ul>")
            for m in section.get("materials", []):
                blocks.append(f"<li>{_esc(m['role'])}位 {_esc(m['name'])}，占比 {int(m['ratio'][0] * 100)}% 至 {int(m['ratio'][1] * 100)}%</li>")
            blocks.append("</ul>")
            form = section.get("form") or {}
            blocks.append(f"<h3>方式</h3><p>{_esc(form.get('name'))}</p>")
            if form.get("note"):
                blocks.append(f"<p class=\"note\">{_esc(form['note'])}</p>")
            blocks.append("<h3>器具</h3><ul>")
            for t in section.get("tools", []):
                blocks.append(f"<li>{_esc(t['name'])}（{'必备' if t['necessity'] == 'required' else '可选'}{'，需补' if t.get('need_to_supply') else ''}）</li>")
            blocks.append("</ul>")
            blocks.append("<h3>流程</h3><ol>")
            for step in (section.get("flow") or {}).get("steps", []):
                blocks.append(f"<li>{_esc(step['name'])}（{step['duration_min']} 分钟）：{_esc(step['action'])}</li>")
            blocks.append("</ol>")
            if section.get("traditional"):
                blocks.append("<h3>传统文化解读</h3>")
                for item in section["traditional"]:
                    blocks.append(f"<p>{_esc(item['label'])}：{_esc(item['text'])}</p>")
                blocks.append("<p class=\"note\">传统文化解读，不构成预测、功效或结果承诺。</p>")
            blocks.append("<h3>安全边界</h3><ul>")
            for s in section.get("safety", []):
                blocks.append(f"<li>{_esc(s['message'])}</li>")
            blocks.append("</ul>")
        else:
            for block in section.get("digest", []) or []:
                blocks.append(f"<h3>{_esc(block['label'])}</h3>")
                if block.get("lead"):
                    blocks.append(f"<p>{_esc(block['lead'])}</p>")
                if block.get("text"):
                    blocks.append(f"<p>{_esc(block['text'])}</p>")
                if block.get("lines"):
                    blocks.append("<ul>")
                    for line in block["lines"]:
                        blocks.append(f"<li>{_esc(line)}</li>")
                    if block.get("more"):
                        blocks.append(f"<li>另有 {block['more']} 类条目，见依据</li>")
                    blocks.append("</ul>")
            blocks.append("<table><thead><tr><th>项</th><th>内容</th><th>等级</th></tr></thead><tbody>")
            for item in section.get("items", []):
                blocks.append(f"<tr><td>{_esc(item['label'])}</td><td>{_esc(item['value'])}</td><td>{_esc(item['level'])}</td></tr>")
            blocks.append("</tbody></table>")
            for warn in section.get("warnings", []) or []:
                blocks.append(f"<p class=\"note\">提示：{_esc(warn)}</p>")
    blocks.append("<hr>")
    for text in report.get("disclaimers", []):
        blocks.append(f"<p class=\"note\">{_esc(text)}</p>")
    body = "\n".join(blocks)
    return f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><title>司香 · 完整报告 {_esc(report.get('report_id'))}</title>
<style>
body{{font-family:"PingFang SC","Hiragino Sans GB",sans-serif;max-width:860px;margin:0 auto;padding:32px;line-height:1.7;color:#222}}
h1{{font-size:24px}}h2{{font-size:18px;margin-top:28px;border-left:4px solid #2f5d50;padding-left:10px}}
h3{{font-size:15px;margin-top:16px;color:#2f5d50}}
table{{width:100%;border-collapse:collapse;margin:8px 0}}th,td{{border:1px solid #e0e0e0;padding:6px 8px;text-align:left;font-size:14px}}
th{{background:#f4f8f6}}.meta{{color:#666;font-size:13px}}.note{{color:#666;font-size:13px}}
@media print{{body{{padding:0}}}}
</style></head><body>
{body}
</body></html>"""
