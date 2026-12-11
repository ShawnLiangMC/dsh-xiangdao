#!/usr/bin/env python3
"""CSV、ICS、HTML、分享卡导出。作者：小浣熊肖恩。

1.2.0 新增：分享卡（单文件 HTML，内容全量转义，无外链）、双列对照 CSV。
"""
from __future__ import annotations
import csv, html, io, json
from typing import Any, Dict

SHARE_CARD_BOUNDARY = "传统文化参考，不构成结果保证。日子只是参考，准备才是关键。"

def _rows(result: Dict[str, Any]):
    return result.get("decision", {}).get("ranking", [])

def export_csv(result: Dict[str, Any]) -> str:
    stream = io.StringIO(); writer = csv.DictWriter(stream, fieldnames=["rank", "date", "score", "recommendation"]); writer.writeheader()
    for row in _rows(result): writer.writerow({k: row.get(k, "") for k in writer.fieldnames})
    return stream.getvalue()

def export_ics(result: Dict[str, Any]) -> str:
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//mysticism-lunar-almanac//CN"]
    for row in _rows(result):
        day = str(row.get("date", "")).replace("-", "")
        if len(day) != 8: continue
        lines += ["BEGIN:VEVENT", f"UID:{day}-{row.get('rank','')}@lunar-almanac", f"DTSTART;VALUE=DATE:{day}", f"SUMMARY:候选日期 {row.get('recommendation','')}", "DESCRIPTION:仅供民俗文化参考，不构成结果保证", "END:VEVENT"]
    lines += ["END:VCALENDAR", ""]
    return "\r\n".join(lines)

def export_comparison_csv(result: Dict[str, Any]) -> str:
    """双列对照导出：现实理由与民俗理由分列。"""
    rows = result.get("decision", {}).get("comparison", {}).get("rows", [])
    stream = io.StringIO()
    writer = csv.DictWriter(stream, fieldnames=["date", "weekday", "recommendation", "reality_reasons", "folk_reasons"])
    writer.writeheader()
    for row in rows:
        writer.writerow({
            "date": row.get("date", ""),
            "weekday": row.get("weekday", ""),
            "recommendation": row.get("recommendation", ""),
            "reality_reasons": " | ".join(row.get("reality_reasons", [])),
            "folk_reasons": " | ".join(row.get("folk_reasons", [])),
        })
    return stream.getvalue()

def export_share_card(result: Dict[str, Any]) -> str:
    """竖版单文件分享卡。内容全量转义，无外链、无可执行脚本。"""
    decision = result.get("decision", {})
    ranking = decision.get("ranking", [])
    comparison = decision.get("comparison", {}).get("rows", [])
    summary = result.get("layers", {}).get("summary", {})
    top = ranking[0] if ranking else {}
    activity = ""
    activities = decision.get("activities", [])
    if activities:
        activity = activities[0].get("name", "")
    subtitle = "现实约束优先，民俗理由仅供参考"
    rows = ""
    for row in comparison[:5]:
        reality = html.escape("、".join(row.get("reality_reasons", [])))
        folk = html.escape("、".join(row.get("folk_reasons", [])) or "—")
        tier = html.escape(str(row.get("recommendation", "")))
        rows += (f"<tr><td>{html.escape(str(row.get('date','')))}</td>"
                 f"<td>{reality}</td><td>{folk}</td><td><span class='tier'>{tier}</span></td></tr>")
    if not rows:
        rows = "<tr><td colspan='4'>当前范围没有满足硬约束的候选日</td></tr>"
    range_text = html.escape(f"{summary.get('range', {}).get('start','')} 至 {summary.get('range', {}).get('end','')}")
    caliber = html.escape("建除通书简化口径（市场通行口径）")
    guidance = html.escape("已淘汰的日期见完整报告；现实条件如场地、许可、人员档期请优先核实。")
    top_date = html.escape(str(top.get("date", "—")))
    top_tier = html.escape(str(top.get("recommendation", "—")))
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>黄历择吉分享卡</title>
<style>
  :root{{--ink:#24352f;--paper:#f7f2e8;--accent:#7b2f2f;--line:#b8aa8d;--soft:#5f5e5a}}
  *{{box-sizing:border-box}}
  body{{margin:0;padding:20px;background:#eee8dc;font-family:system-ui,-apple-system,"PingFang SC",sans-serif;color:var(--ink)}}
  .card{{max-width:420px;margin:0 auto;background:var(--paper);border:1px solid var(--line);border-radius:12px;padding:24px}}
  h1{{font-size:20px;margin:0 0 4px;font-weight:500}}
  .sub{{color:var(--soft);font-size:13px;margin-bottom:18px}}
  .row{{display:flex;justify-content:space-between;padding:8px 0;border-bottom:1px dashed var(--line);font-size:14px}}
  .row:last-of-type{{border-bottom:none}}
  .label{{color:var(--soft);font-size:13px}}
  .tier{{font-size:12px;padding:2px 8px;border-radius:10px;border:1px solid var(--accent);color:var(--accent)}}
  table{{width:100%;border-collapse:collapse;margin:12px 0;font-size:13px}}
  th,td{{border:1px solid var(--line);padding:6px;text-align:left}}
  th{{background:var(--accent);color:#fff;font-weight:400}}
  .note{{margin-top:16px;padding:12px;background:#fff;border:1px solid var(--line);font-size:12px;line-height:1.6;color:var(--soft)}}
  .foot{{margin-top:12px;font-size:11px;color:var(--soft);text-align:center}}
  @media print{{body{{background:#fff}}.card{{border-none}}}}
</style>
</head>
<body>
<main class="card" role="main">
  <h1>黄历择吉候选卡</h1>
  <p class="sub">{subtitle}</p>
  <div class="row"><span class="label">事项</span><span>{html.escape(activity)}</span></div>
  <div class="row"><span class="label">时间范围</span><span>{range_text}</span></div>
  <div class="row"><span class="label">首选日期</span><span><strong>{top_date}</strong> <span class="tier">{top_tier}</span></span></div>
  <div class="row"><span class="label">采用口径</span><span>{caliber}</span></div>
  <table>
    <thead><tr><th>日期</th><th>现实理由</th><th>民俗理由</th><th>档位</th></tr></thead>
    <tbody>{rows}</tbody>
  </table>
  <div class="note">{guidance}<br>{SHARE_CARD_BOUNDARY}</div>
  <p class="foot">传统文化参考，不构成结果保证。</p>
</main>
</body>
</html>
"""

def export_html(result: Dict[str, Any]) -> str:
    title = html.escape("黄历择吉候选卡")
    rows = "".join(f"<tr><td>{html.escape(str(r.get('rank','')))}</td><td>{html.escape(str(r.get('date','')))}</td><td>{html.escape(str(r.get('recommendation','')))}</td><td>{html.escape(str(r.get('score','')))}</td></tr>" for r in _rows(result))
    safe_json = html.escape(json.dumps(result.get("layers", {}).get("guidance", {}), ensure_ascii=False))
    return f"<!doctype html><html lang='zh-CN'><meta charset='utf-8'><meta name='viewport' content='width=device-width'><title>{title}</title><style>body{{font-family:system-ui;max-width:960px;margin:auto;padding:24px;background:#f7f2e8;color:#24352f}}table{{width:100%;border-collapse:collapse}}th,td{{border:1px solid #b8aa8d;padding:8px}}th{{background:#7b2f2f;color:white}}.note{{margin-top:16px;padding:12px;background:#fff}}</style><h1>{title}</h1><table><thead><tr><th>排名</th><th>日期</th><th>建议</th><th>内部排序分</th></tr></thead><tbody>{rows}</tbody></table><div class='note'>仅供民俗文化参考，不构成结果保证。<br><small>{safe_json}</small></div></html>"
