#!/usr/bin/env python3
"""
交付层：单文件 HTML 报告渲染

设计约束（三条硬性）：
    1. 零外部依赖 —— 不引 CDN / 框架 / 外链字体，离线双击可开
    2. 单文件自包含 —— CSS/SVG 全内联，可微信转发、可打印 PDF
    3. 移动端优先 —— 375px 可读，命盘图在小屏降级为宫位卡片列表

CLI：stdin 读 {chart, analysis}，stdout 写 HTML
"""

# 说明：http://www.w3.org/2000/svg 与 http://www.w3.org/1999/xhtml 是 XML 命名空间标识符，
#       用于让内联 foreignObject 正确渲染，不是网络请求，不产生任何外部依赖。

from __future__ import annotations

import html
import json
import sys
from typing import Any, Dict, List

BRANCHES = ["子", "丑", "寅", "卯", "辰", "巳", "午", "未", "申", "酉", "戌", "亥"]

# 十二宫配色（按五行为主色组，暗色文字保证对比度）
PALETTE = {
    "命宫": ("#f6e3dc", "#8f4b38"),
    "兄弟宫": ("#f4e7d8", "#8f5f2f"),
    "夫妻宫": ("#f3e2e9", "#8b3f5d"),
    "子女宫": ("#f3e6d2", "#86521d"),
    "财帛宫": ("#f2ebd8", "#83611f"),
    "疾厄宫": ("#ece3d8", "#6b4c2d"),
    "迁移宫": ("#dfecee", "#2f6a6e"),
    "交友宫": ("#e0e8f2", "#365d8b"),
    "仆役宫": ("#e0e8f2", "#365d8b"),
    "官禄宫": ("#e0e9f0", "#325874"),
    "田宅宫": ("#e6ecda", "#5a6a2f"),
    "福德宫": ("#e1eae8", "#4c5f5c"),
    "父母宫": ("#e9e2ec", "#6f546c"),
}

THEMES = {
    "classic": {"bg": "#f5efe1", "card": "#fffdf7", "text": "#3a3226", "sub": "#7a6f5c", "accent": "#8f4b38"},
    "minimal": {"bg": "#ffffff", "card": "#ffffff", "text": "#1f2328", "sub": "#6b7280", "accent": "#2563eb"},
    "dark": {"bg": "#1a1d21", "card": "#24282d", "text": "#e8e6e3", "sub": "#9aa0a6", "accent": "#c9a227"},
}

MUTAGEN_COLOR = {"禄": "#2e7d32", "权": "#1565c0", "科": "#6a1b9a", "忌": "#c62828"}


def esc(s: Any) -> str:
    return html.escape(str(s), quote=True)


def stars_html(stars: List[Dict[str, Any]], compact: bool = False) -> str:
    """渲染星曜列表，四化以颜色标注，亮度以小字呈现。"""
    if not stars:
        return '<span class="empty">—</span>'
    out = []
    for s in stars:
        name = esc(s.get("name", ""))
        mut = s.get("mutagen")
        cls = "star"
        if mut:
            cls = f"star mut-{esc(mut)}"
        br = s.get("brightness")
        if compact:
            out.append(f'<span class="{cls}">{name}</span>')
        else:
            br_html = f'<i class="br">{esc(br)}</i>' if br else ""
            out.append(f'<span class="{cls}">{name}{br_html}</span>')
    return "".join(out)


def render_chart_svg(chart: Dict[str, Any]) -> str:
    """渲染标准十二宫命盘图（四方四正布局，中心宫显示命身与五行局）。"""
    palaces = {p["name"]: p for p in chart.get("palaces", [])}
    order = ["命宫", "兄弟宫", "夫妻宫", "子女宫", "财帛宫", "疾厄宫",
             "迁移宫", "交友宫", "仆役宫", "官禄宫", "田宅宫", "福德宫", "父母宫"]
    order = [n for n in order if n in palaces]
    # 仆役/交友 归一
    if "仆役宫" in palaces and "交友宫" not in palaces:
        order = ["仆役宫" if n == "交友宫" else n for n in order]

    # 四方布局坐标：上排从右到左为 巳午未申，下排从左到右为 辰卯寅丑
    layout = {
        "巳": (2, 0), "午": (3, 0), "未": (4, 0), "申": (5, 0),
        "辰": (0, 1), "卯": (1, 1), "寅": (2, 1), "丑": (3, 1),
        "亥": (0, 0), "子": (1, 0), "丑2": (4, 1), "寅2": (5, 1),
    }
    # 标准紫微盘：寅起，顺时针排十二宫
    ring = ["寅", "卯", "辰", "巳", "午", "未", "申", "酉", "戌", "亥", "子", "丑"]
    cells = {
        "巳": (2, 0), "午": (3, 0), "未": (4, 0), "申": (5, 0),
        "辰": (0, 1), "卯": (1, 1), "寅": (2, 1), "丑": (3, 1),
        "酉": (4, 1), "戌": (5, 1), "亥": (0, 2), "子": (1, 2),
    }
    del layout, ring

    cw, ch = 108, 74
    W, H = cw * 6 + 2, ch * 3 + 2
    parts = [
        f'<svg viewBox="0 0 {W} {H}" class="zwsvg" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="紫微斗数命盘图">'
    ]

    for name in order:
        p = palaces[name]
        br = p.get("earthly_branch")
        if br not in cells:
            continue
        col, row = cells[br]
        x, y = 1 + col * cw, 1 + row * ch
        bg, fg = PALETTE.get(name, ("#eee", "#333"))
        body = p.get("is_body_palace")
        stroke_w = 2 if name == "命宫" else (1.5 if body else 1)
        parts.append(
            f'<rect x="{x}" y="{y}" width="{cw}" height="{ch}" fill="{bg}" '
            f'stroke="{fg}" stroke-width="{stroke_w}"/>'
        )
        label = esc(name.replace("宫", ""))
        badge = "◆身" if body else ""
        parts.append(
            f'<text x="{x+4}" y="{y+12}" font-size="10" fill="{fg}" font-weight="600">{label}{badge}</text>'
        )
        parts.append(
            f'<text x="{x+cw-4}" y="{y+12}" font-size="9" fill="{fg}" text-anchor="end" opacity=".7">'
            f'{esc(p.get("heavenly_stem",""))}{esc(br)}</text>'
        )
        major = p.get("major_stars", [])
        text = stars_html(major, compact=True)
        parts.append(
            f'<foreignObject x="{x+3}" y="{y+16}" width="{cw-6}" height="34">'
            f'<div xmlns="http://www.w3.org/1999/xhtml" style="font-size:10.5px;line-height:1.35;color:{fg}">{text}</div>'
            f'</foreignObject>'
        )
        minor = (p.get("minor_stars", []) + p.get("adjective_stars", []))[:4]
        if minor:
            mt = stars_html(minor, compact=True)
            parts.append(
                f'<foreignObject x="{x+3}" y="{y+48}" width="{cw-6}" height="22">'
                f'<div xmlns="http://www.w3.org/1999/xhtml" style="font-size:8.5px;line-height:1.3;opacity:.75;color:{fg}">{mt}</div>'
                f'</foreignObject>'
            )

    # 中心区
    cx, cy = 1 + 2 * cw, 1 + ch
    parts.append(
        f'<rect x="{cx}" y="{cy}" width="{2*cw}" height="{ch}" fill="#fff" stroke="#999" stroke-dasharray="3 2"/>'
    )
    soul = chart.get("soul_palace", {})
    body_p = chart.get("body_palace", {})
    center = [
        f'<div style="font-size:11px">命宫 {esc(soul.get("earthly_branch",""))} · 身宫 {esc(body_p.get("earthly_branch",""))}</div>',
        f'<div style="font-size:10.5px;margin-top:2px">五行局 {esc(chart.get("five_elements_class","—"))}</div>',
    ]
    parts.append(
        f'<foreignObject x="{cx+4}" y="{cy+14}" width="{2*cw-8}" height="{ch-20}">'
        f'<div xmlns="http://www.w3.org/1999/xhtml" style="color:#444;line-height:1.5">{"".join(center)}</div>'
        f'</foreignObject>'
    )
    parts.append("</svg>")
    return "".join(parts)


def render_palace_cards(chart: Dict[str, Any]) -> str:
    """移动端降级视图：宫位卡片列表。"""
    out = ['<div class="cards">']
    for p in chart.get("palaces", []):
        name = p.get("name", "")
        bg, fg = PALETTE.get(name, ("#eee", "#333"))
        body = '<span class="tag">身宫</span>' if p.get("is_body_palace") else ""
        out.append(
            f'<div class="card-p" style="border-left-color:{fg}">'
            f'<div class="card-h"><b>{esc(name)}</b>'
            f'<span class="muted">{esc(p.get("heavenly_stem",""))}{esc(p.get("earthly_branch",""))}</span>{body}</div>'
            f'<div class="card-b"><b>主星</b> {stars_html(p.get("major_stars", []))}</div>'
            f'<div class="card-b"><b>辅星</b> {stars_html((p.get("minor_stars", []) + p.get("adjective_stars", []))[:6])}</div>'
            f'<div class="card-b"><b>大限</b> {esc((p.get("decadal", {}) or {}).get("range") and str(p["decadal"]["range"]) or "—")}</div>'
            f'</div>'
        )
    out.append("</div>")
    return "".join(out)


def render_decadal_timeline(chart: Dict[str, Any]) -> str:
    """大限时间轴。"""
    items = []
    for p in chart.get("palaces", []):
        rng = (p.get("decadal") or {}).get("range")
        if not rng or len(rng) < 2:
            continue
        items.append((rng[0], rng[1], p.get("name", ""), p.get("earthly_branch", "")))
    if not items:
        return '<p class="muted">本盘未生成大限区间</p>'
    items.sort()
    lo = min(i[0] for i in items)
    hi = max(i[1] for i in items)
    span = max(hi - lo, 1)
    bars = []
    for start, end, name, br in items:
        left = (start - lo) / span * 100
        width = max((end - start) / span * 100, 3)
        bg, fg = PALETTE.get(name, ("#eee", "#333"))
        bars.append(
            f'<div class="dl-bar" style="left:{left:.1f}%;width:{width:.1f}%;'
            f'background:{bg};border-color:{fg}" title="{esc(name)} {start}-{end}岁">'
            f'<span>{esc(name.replace("宫",""))}{start}</span></div>'
        )
    return f'<div class="timeline">{"".join(bars)}<div class="dl-axis"><span>{lo}岁</span><span>{hi}岁</span></div></div>'


def render_calibration_block(chart: Dict[str, Any]) -> str:
    """口径声明区块——本包的独特优势：告诉用户这份报告用了哪套算法。"""
    cal = chart.get("calibration", {})
    tp = cal.get("time_policy", {})
    lon = cal.get("longitude", {})
    ts = (chart.get("birth_info") or {}).get("true_solar_time", {}) or {}
    eng = cal.get("engine", {}) or {}
    rows = [
        ("排盘引擎", f"{eng.get('name','—')} {eng.get('version','—')}（确定性计算，非模型臆测）"),
        ("子时口径", f"{tp.get('rule','—')}｜{tp.get('note','—')}"),
        ("时辰来源", "真太阳时校正后" if tp.get("hour_source") == "true_solar" else "钟表时间"),
        ("真太阳时校正", f"{ts.get('original_time','—')} → {ts.get('corrected_time','—')}"
                        f"（偏移 {ts.get('total_delta_minutes',0)} 分钟"
                        + ("，跨时辰" if ts.get("crosses_hour_boundary") else "") + "）"),
        ("经度来源", f"{lon.get('value','—')}°E（{lon.get('source','—')}"
                     + (f"，匹配「{lon.get('matched')}」" if lon.get("matched") else "") + "）"),
        ("流年起点", "农历正月初一换日"),
        ("闰月策略", cal.get("lunar_leap_month_policy", "—")),
        ("引擎自检", "通过（12 宫 / 14 主星）" if (chart.get("self_check") or {}).get("ok") else "未通过"),
    ]
    out = ['<div class="calib"><h4>本次报告的算法口径</h4><table>']
    for k, v in rows:
        out.append(f"<tr><th>{esc(k)}</th><td>{esc(v)}</td></tr>")
    out.append("</table></div>")
    return "".join(out)


def render_audit_block(analysis: Dict[str, Any]) -> str:
    findings = analysis.get("consistency_audit", [])
    cov = analysis.get("coverage", {})
    out = ['<div class="audit">']
    out.append(f'<h4>一致性自审 <span class="badge {"ok" if analysis.get("audit_passed") else "warn"}">'
               f'{"通过" if analysis.get("audit_passed") else "存在矛盾"}</span></h4>')
    if not findings:
        out.append('<p class="muted">未检测到结构性矛盾。</p>')
    else:
        out.append("<ul>")
        for f in findings:
            sev = f.get("severity", "")
            out.append(f'<li><span class="sev sev-{esc(sev)}">{esc(sev)}</span>'
                       f'<b>{esc(f.get("module",""))}</b>：{esc(f.get("reason",""))}</li>')
        out.append("</ul>")
    if cov:
        out.append(f'<p class="muted">解读视角覆盖：{cov.get("facets_available",0)}/{cov.get("facets_total",0)}'
                   + (f'；本盘无内容视角：{"、".join(cov.get("unavailable",[]))}' if cov.get("unavailable") else "")
                   + '</p>')
    out.append("</div>")
    return "".join(out)


CSS = """
*{box-sizing:border-box}
body{margin:0;padding:16px;background:var(--bg);color:var(--text);
 font-family:-apple-system,BlinkMacSystemFont,"PingFang SC","Hiragino Sans GB","Microsoft YaHei",sans-serif;
 line-height:1.65;font-size:15px}
.wrap{max-width:860px;margin:0 auto}
header{text-align:center;padding:20px 0 12px;border-bottom:2px solid var(--accent)}
h1{font-size:22px;margin:0 0 6px;color:var(--accent)}
h2{font-size:17px;margin:26px 0 10px;padding-left:9px;border-left:4px solid var(--accent)}
h3{font-size:15px;margin:16px 0 6px}
h4{font-size:14px;margin:0 0 8px}
.card{background:var(--card);border:1px solid rgba(128,128,128,.18);border-radius:10px;
 padding:14px 16px;margin:12px 0;box-shadow:0 1px 3px rgba(0,0,0,.04)}
.muted{color:var(--sub);font-size:12.5px}
.empty{color:var(--sub)}
.star{display:inline-block;margin-right:5px;font-weight:600}
.br{font-style:normal;font-size:.78em;opacity:.65;margin-left:1px}
.mut-禄{color:#2e7d32}.mut-权{color:#1565c0}.mut-科{color:#6a1b9a}.mut-忌{color:#c62828}
.zwsvg{width:100%;height:auto;background:var(--card);border-radius:8px}
.cards{display:none}
@media(max-width:640px){.zwsvg{display:none}.cards{display:block}
 .card-p{background:var(--card);border:1px solid rgba(128,128,128,.18);border-left:4px solid #999;
  border-radius:8px;padding:10px 12px;margin:8px 0}
 .card-h{display:flex;justify-content:space-between;align-items:center;margin-bottom:4px}
 .card-b{font-size:13px;color:var(--text);margin:2px 0}}
.tag{background:var(--accent);color:#fff;font-size:10px;padding:1px 6px;border-radius:8px}
.timeline{position:relative;height:58px;margin:10px 0 4px;background:var(--card);
 border-radius:8px;border:1px solid rgba(128,128,128,.15)}
.dl-bar{position:absolute;top:8px;height:26px;border:1px solid;border-radius:5px;
 font-size:10px;line-height:24px;text-align:center;overflow:hidden;white-space:nowrap}
.dl-axis{display:flex;justify-content:space-between;font-size:11px;color:var(--sub);padding:0 4px}
table{width:100%;border-collapse:collapse;font-size:13px}
th,td{border:1px solid rgba(128,128,128,.2);padding:6px 8px;text-align:left}
th{background:rgba(128,128,128,.08);font-weight:600;white-space:nowrap}
.calib,.audit{background:var(--card);border-radius:10px;padding:12px 14px;margin:12px 0;
 border:1px solid rgba(128,128,128,.18)}
.badge{font-size:11px;padding:2px 8px;border-radius:9px;margin-left:6px}
.badge.ok{background:#2e7d32;color:#fff}
.badge.warn{background:#c62828;color:#fff}
.sev{display:inline-block;font-size:11px;padding:1px 7px;border-radius:8px;margin-right:6px}
.sev-矛盾{background:#c62828;color:#fff}
.sev-注意{background:#ef6c00;color:#fff}
.sev-提示{background:#1565c0;color:#fff}
footer{margin-top:30px;padding:16px;border-top:1px solid rgba(128,128,128,.2);
 font-size:12px;color:var(--sub)}
.notice{background:#fff8e1;border-left:4px solid #ef6c00;padding:9px 12px;margin:10px 0;
 border-radius:6px;font-size:13px;color:#5d4037}
@media print{body{background:#fff;padding:0}.card,.calib,.audit{box-shadow:none}}
"""

def render_confidence_block(confidence: Dict[str, Any]) -> str:
    """置信度区块——主动暴露不确定性，让用户知道哪些结论没把握。"""
    if not confidence:
        return ""
    level = confidence.get("level", "")
    label = confidence.get("label", "")
    cls = {"high": "ok", "medium": "warn", "low": "bad"}.get(level, "warn")
    out = ['<div class="conf">']
    out.append(f'<h4>结论置信度 <span class="badge {cls}">{esc(label)}</span></h4>')
    out.append(f'<p class="muted">{esc(confidence.get("basis",""))}</p>')
    if confidence.get("downgrade_reason"):
        out.append(f'<p class="muted">降级原因：{esc(confidence["downgrade_reason"])}</p>')
    sigs = confidence.get("signals") or []
    if sigs:
        out.append('<ul class="sig">')
        for s in sigs:
            mark = "−" if s.get("is_negative") else "+"
            out.append(f'<li><span class="sig-mark {"neg" if s.get("is_negative") else "pos"}">{mark}</span>'
                       f'<b>{esc(s.get("label",""))}</b>　{esc(s.get("detail",""))}</li>')
        out.append("</ul>")
    out.append("</div>")
    return "".join(out)


def render_school_block(analysis: Dict[str, Any]) -> str:
    """流派说明——三派差异结构化呈现，不做单方面裁决。"""
    feihua = analysis.get("feihua_chain") or {}
    out = ['<div class="schools">']
    out.append('<h4>本盘飞化结构</h4><table>')
    rows = [
        ("自化", len(feihua.get("self_mutagen") or []), "化星落于本宫，含向心与离心两种"),
        ("互化", len((feihua.get("mutual_lu") or []) + (feihua.get("mutual_ji") or [])), "两宫互化，双禄交流或双忌交战"),
        ("化忌连锁", len(feihua.get("ji_chains") or []), "忌气层层传递"),
        ("化禄流通", len(feihua.get("lu_flow") or []), "禄气依次流通"),
    ]
    for k, v, d in rows:
        out.append(f"<tr><th>{esc(k)}</th><td>{v} 处</td><td class=\"muted\">{esc(d)}</td></tr>")
    fp = feihua.get("focus_palace")
    if fp:
        out.append(f'<tr><th>飞化焦点</th><td>{esc(fp)}</td>'
                   f'<td class="muted">多宫飞化所汇（{feihua.get("focus_count",0)} 向），为一盘枢机</td></tr>')
    out.append("</table>")
    out.append('<p class="muted">流派差异（子时换日、流年换日等）请见第七章「算法口径」；'
               '不同口径下结论可能不同，本包并列呈现，不做单方面裁决。</p>')
    out.append("</div>")
    return "".join(out)


CSS_EXTRA = """
.conf,.schools{background:var(--card);border-radius:10px;padding:12px 14px;margin:12px 0;
 border:1px solid rgba(128,128,128,.18)}
.badge.bad{background:#c62828;color:#fff}
ul.sig{list-style:none;padding:0;margin:6px 0 0}
ul.sig li{padding:3px 0;font-size:13px;border-bottom:1px dashed rgba(128,128,128,.15)}
.sig-mark{display:inline-block;width:18px;height:18px;line-height:18px;text-align:center;
 border-radius:50%;font-weight:700;font-size:12px;margin-right:6px}
.sig-mark.pos{background:#2e7d32;color:#fff}
.sig-mark.neg{background:#c62828;color:#fff}
td.muted{color:var(--sub);font-size:12px}
"""


DISCLAIMER = (
    "本报告基于传统紫微斗数体系生成，属传统文化研究与自我认知参考，"
    "不构成医疗、法律、投资或婚姻等专业建议。命盘反映的是倾向与可能性，而非既定结局。"
    "重大决策请基于理性判断并咨询相应领域专业人士。"
)


def build_html(chart: Dict[str, Any], analysis: Dict[str, Any], theme: str = "classic",
               question: str = "", confidence: Dict[str, Any] | None = None) -> str:
    t = THEMES.get(theme, THEMES["classic"])
    bi = chart.get("birth_info", {})
    notices = []

    ts = bi.get("true_solar_time", {}) or {}
    if ts.get("crosses_hour_boundary"):
        notices.append("您的出生时间经真太阳时校正后跨过了时辰边界，本报告已按校正后时间定子。")
    lon = bi.get("longitude", {}) or {}
    if lon.get("fallback_applied"):
        notices.append("出生地未在内置经度表中，已降级为东经 120°E 估算，真太阳时校正结果仅供参考。")
    tp = (chart.get("calibration") or {}).get("time_policy", {}) or {}
    if tp.get("rule") == "early_zi" and bi.get("time", "").startswith(("23", "00")):
        notices.append("您的出生时间处于子时边界，本盘按早子时口径排定；切换晚子时口径命宫与身宫可能不同。")

    notice_html = ('<div class="notice">' + '</div><div class="notice">'.join(esc(n) for n in notices)
                   + "</div>") if notices else ""

    gender = bi.get("gender", "")
    title = "紫微斗数命盘报告"

    return f"""<!DOCTYPE html>
<html lang="zh-CN"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(title)}</title>
<style>{CSS}{CSS_EXTRA}</style>
</head>
<body style="--bg:{t['bg']};--card:{t['card']};--text:{t['text']};--sub:{t['sub']};--accent:{t['accent']}">
<div class="wrap">
<header>
<h1>{esc(title)}</h1>
<p class="muted">{esc(bi.get('solar_date',''))} {esc(bi.get('time',''))} · {esc(gender)} · {esc(bi.get('birth_place') or '出生地未提供')}</p>
<p class="muted">{esc(bi.get('lunar_date',''))} {esc(chart.get('five_elements_class',''))}</p>
</header>
{notice_html}
<h2>一、命盘图</h2>
<div class="card">{render_chart_svg(chart)}{render_palace_cards(chart)}</div>
<h2>二、命宫与身宫</h2>
<div class="card">
<p><b>命宫</b>：{esc(chart.get('soul_palace',{}).get('earthly_branch',''))}　主星 {stars_html([s for p in chart.get('palaces',[]) if p.get('name')=='命宫' for s in p.get('major_stars',[])])}</p>
<p><b>身宫</b>：{esc(chart.get('body_palace',{}).get('earthly_branch',''))}　主星 {esc(chart.get('body_palace',{}).get('body','') or '—')}</p>
<p><b>五行局</b>：{esc(chart.get('five_elements_class',''))}</p>
</div>
<h2>三、十二宫详参</h2>
<div class="card"><table>
<tr><th>宫位</th><th>干支</th><th>主星</th><th>辅星杂曜</th><th>大限</th></tr>
{''.join(f"<tr><td>{esc(p.get('name',''))}</td><td>{esc(p.get('heavenly_stem',''))}{esc(p.get('earthly_branch',''))}</td>"
         f"<td>{stars_html(p.get('major_stars',[]))}</td>"
         f"<td>{stars_html((p.get('minor_stars',[])+p.get('adjective_stars',[]))[:5])}</td>"
         f"<td>{esc((p.get('decadal') or {}).get('range') and str(p['decadal']['range']) or '—')}</td></tr>"
         for p in chart.get('palaces',[]))}
</table></div>
<h2>四、大限时间轴</h2>
<div class="card">{render_decadal_timeline(chart)}</div>
<h2>五、飞化与四化结构</h2>
<div class="card">
<p><b>生年四化</b>：{'　'.join(f"{esc(s.get('name',''))}化{esc(s.get('mutagen',''))}（{esc(next((p['name'] for p in chart.get('palaces',[]) if s in p.get('major_stars',[])+p.get('minor_stars',[])), '—'))}）" for p in chart.get('palaces',[]) for s in p.get('major_stars',[]) if s.get('mutagen')) or '—'}</p>
<p class="muted">飞化链路分析见结构化分析层输出，本报告仅呈现事实层可核对部分。</p>
</div>
<h2>六、质量校验</h2>
{render_audit_block(analysis) if analysis else '<p class="muted">未提供分析层结果。</p>'}
{render_confidence_block(confidence)}
{render_school_block(analysis) if analysis else ""}
<h2>七、算法口径与声明</h2>
{render_calibration_block(chart)}
<footer>{esc(DISCLAIMER)}<br>生成引擎：{esc((chart.get('meta') or {}).get('engine',''))} {(chart.get('meta') or {}).get('engine_version','')}　·　全部计算离线完成，出生信息未上传。</footer>
</div></body></html>"""


def main() -> int:
    raw = sys.stdin.read().strip()
    if not raw:
        print("empty stdin; 需要提供 {chart, analysis} JSON", file=sys.stderr)
        return 1
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as e:
        print(f"invalid JSON: {e}", file=sys.stderr)
        return 1

    chart = payload.get("chart")
    if not chart:
        print("missing required field: chart", file=sys.stderr)
        return 1
    # 兼容 {success,data} 包裹
    if isinstance(chart, dict) and "data" in chart and "canonical_chart_version" not in chart:
        chart = chart["data"]
    if chart.get("canonical_chart_version") != "2.0":
        print(f"unsupported chart version: {chart.get('canonical_chart_version')}", file=sys.stderr)
        return 1

    out = build_html(
        chart,
        payload.get("analysis", {}) or {},
        theme=payload.get("theme", "classic"),
        question=payload.get("question", ""),
        confidence=payload.get("confidence", {}) or {},
    )
    sys.stdout.write(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())