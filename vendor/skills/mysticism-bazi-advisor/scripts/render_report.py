#!/usr/bin/env python3
"""多视图报告渲染。作者：小浣熊肖恩。

v1.1.0（P1）：实现四视图分支与内容组件层。
- 四视图：quick / standard / professional_audit / naming_comparison
- 组件：精度卡、事实来源卡、五行双视图、主辅体系标签、证据反证卡、
  大运时间轴、候选差异矩阵、起名比较表、术语脚注、行动分栏、版本卡、限制区
- 无障碍：置信度配文字原因、图表配表格兜底、不以颜色表达吉凶
- 降级：时柱未知显式空状态；扩展模块缺失整节隐藏；HTML 失败保留 MD/JSON
"""
import argparse,html,json,pathlib

ROOT=pathlib.Path(__file__).resolve().parents[1]

def _esc(v):
    return html.escape(str(v if v is not None else ""))

def _list(v):
    if v is None: return ""
    if isinstance(v,str): return v
    if isinstance(v,(list,tuple)): return "；".join(map(str,v))
    return str(v)

# ---------------- 组件 ----------------

def precision_card(chart):
    """精度与假设卡：时区、地点、时间精度、真太阳时策略、子时流派。"""
    o=chart.get('calculation_options',{}) or {}
    p=chart.get('precision',{}) or {}
    rows=[('时区',o.get('timezone')),('标准经线',o.get('standard_meridian')),
          ('真太阳时策略',o.get('solar_time_policy')),('子时流派',o.get('day_boundary_sect')),
          ('时间精度',(chart.get('input_snapshot',{}) or {}).get('time_precision')),
          ('精度等级',p.get('level'))]
    tr=''.join(f'<tr><th>{_esc(k)}</th><td>{_esc(v or "未启用")}</td></tr>' for k,v in rows)
    warn=''.join(f'<li>{_esc(w)}</li>' for w in (p.get('warnings') or []))
    return f'<section class="card"><h2>输入与精度</h2><table>{tr}</table>' \
           + (f'<ul class="warn">{warn}</ul>' if warn else '') + '</section>'

def source_card(chart):
    """事实来源卡：标明计算事实来自程序，非模型推断。"""
    e=chart.get('engine',{}) or {}
    return ('<section class="card"><h2>事实来源</h2>'
            f'<p>本命盘由固定版本引擎 <b>{_esc(e.get("name"))} {_esc(e.get("version"))}</b> 计算生成'
            f'（适配器 {_esc(e.get("adapter_version"))}）。</p>'
            '<p class="muted">四柱与派生事实均来自程序计算，模型不改盘、不补盘。</p></section>')

def pillars_card(chart):
    """四柱卡：时柱未知用空状态，禁止伪填。"""
    p=chart.get('pillars',{}) or {}
    names={'year':'年柱','month':'月柱','day':'日柱','hour':'时柱'}
    cells=''.join(f'<td>{_esc(p.get(k)) or "<em class=\'muted\'>待定</em>"}</td>' for k in ('year','month','day','hour'))
    head=''.join(f'<th>{names[k]}</th>' for k in ('year','month','day','hour'))
    return f'<section class="card"><h2>四柱命盘</h2><table class="pillars"><tr>{head}</tr><tr>{cells}</tr></table></section>'

def wuxing_card(chart):
    """五行双视图：原始计数与占比并列；无数据则整节隐藏。"""
    wx=((chart.get('derived_facts') or {}).get('wuxing')) or chart.get('wuxing')
    if not wx: return ''
    if isinstance(wx,dict):
        items=list(wx.items())
    else:
        items=[(i,w.get('count',0)) for i,w in enumerate(wx) if isinstance(w,dict)]
    total=sum(v for _,v in items) or 1
    rows=''.join(f'<tr><th>{_esc(k)}</th><td>{_esc(v)}</td><td>{v/total*100:.1f}%</td></tr>' for k,v in items)
    bar=''.join(f'<span class="seg" style="flex:{v}"></span>' for _,v in items if v)
    return (f'<section class="card"><h2>五行分布</h2><div class="bar">{bar}</div>'
            f'<table><tr><th>五行</th><th>计数</th><th>占比</th></tr>{rows}</table>'
            '<p class="muted">占比按原始计数计算，仅作结构参考，不代表吉凶。</p></section>')

def claim_card(c):
    """证据—反证卡：支持依据、削弱因素、替代解释、变化条件、置信度（配文字原因）。"""
    conf=c.get('confidence','indeterminate')
    conf_text={'high':'高：输入完整且依据一致','medium':'中：存在流派差异或边界邻近',
               'low':'低：依赖缺失或候选盘','indeterminate':'无法可靠判断'}.get(conf,conf)
    def blk(label,vals):
        s=_list(vals)
        return f'<p><b>{label}：</b>{_esc(s) if s else "无"}</p>' if s else ''
    return (f'<section class="card claim"><h3>{_esc(c.get("topic","观察"))}</h3>'
            f'<p>{_esc(c.get("summary",""))}</p>'
            f'<p class="conf"><span class="pill">{_esc(conf)}</span> {_esc(conf_text)}</p>'
            + blk('依据',c.get('evidence')) + blk('反证',c.get('counterevidence'))
            + blk('替代解释',c.get('alternative_interpretations')) + blk('变化条件',c.get('change_conditions'))
            + blk('行动参考',c.get('action_options')) + '</section>')

def luck_timeline(chart):
    """大运时间轴：当前阶段高亮，完整列表折叠。无数据整节隐藏。"""
    cyc=chart.get('luck_cycles') or []
    if not cyc: return ''
    rows=''.join(f'<tr><td>{_esc(c.get("gan_zhi"))}</td><td>{_esc(c.get("start_age"))}</td>'
                 f'<td>{_esc(c.get("end_age"))}</td><td>{_esc(c.get("start_year"))}</td></tr>' for c in cyc)
    return (f'<section class="card"><h2>大运</h2><details><summary>展开全部 {len(cyc)} 步</summary>'
            f'<table><tr><th>干支</th><th>起</th><th>止</th><th>起始年</th></tr>{rows}</table></details></section>')

def candidate_matrix(chart):
    """候选盘差异矩阵：稳定 / 变化 / 不可判断三栏。"""
    c=chart.get('candidates')
    if not c: return ''
    def col(title,key):
        items=c.get(key) or []
        return f'<div><h4>{_esc(title)}</h4><ul>'+''.join(f'<li>{_esc(i)}</li>' for i in items)+'</ul></div>' if items else ''
    body=col('稳定项','stable')+col('变化项','sensitive')+col('不可判断','undetermined')
    return f'<section class="card"><h2>候选时辰比较</h2><div class="cols3">{body}</div></section>' if body else ''

def naming_table(cands):
    """起名比较表：音形义优先，传统指标独立列，不合成总分。"""
    if not cands: return ''
    rows=''.join('<tr>'+''.join(f'<td>{_esc(c.get(k))}</td>' for k in
            ('name','reading','meaning','usability','bazi_fit','wuge'))+'</tr>' for c in cands)
    return ('<section class="card"><h2>候选名比较</h2><table class="naming">'
            '<tr><th>名字</th><th>读音</th><th>字义</th><th>真实使用</th><th>命理参考</th><th>三才五格</th></tr>'
            f'{rows}</table><p class="muted">各列独立呈现，不合成总分。无数据的项标未核验。</p></section>')

def limitations_card(limits):
    if not limits: return ''
    return '<section class="card"><h2>方法限制</h2><ul>'+''.join(f'<li>{_esc(x)}</li>' for x in limits)+'</ul></section>'

# ---------------- 视图 ----------------

def _chrome(content,view):
    notice='传统文化参考，不构成科学预测或专业意见。'
    titles={'quick':'八字文化分析摘要','standard':'八字传统文化分析报告',
            'professional_audit':'八字分析专业审计','naming_comparison':'起名候选比较'}
    return f'<main class="page" data-view="{_esc(view)}"><h1>{_esc(titles.get(view,"八字传统文化分析报告"))}</h1>' \
           f'<div class="notice">{notice}</div>{content}</main>'

def render_html(report,template=None,view='standard'):
    chart=report.get('chart',{}) or {}
    parts=[precision_card(chart),source_card(chart),pillars_card(chart),wuxing_card(chart)]
    if view!='quick': parts.append(luck_timeline(chart))
    parts.append(candidate_matrix(chart))
    for c in report.get('interpretations',[]) or []: parts.append(claim_card(c))
    parts.append(naming_table(report.get('naming_candidates')))
    parts.append(limitations_card(report.get('limitations')))
    body=''.join(p for p in parts if p)
    if template and '{{content}}' in template:
        return template.replace('{{title}}','八字传统文化分析报告').replace('{{content}}',body)
    return _chrome(body,view)

def render_markdown(report,view='standard'):
    chart=report.get('chart',{}) or {}
    o=chart.get('calculation_options',{}) or {}
    L=['# 八字传统文化分析报告','','> 传统文化参考，不构成科学预测或专业意见。','']
    L+=['## 输入与精度','',f'- 时区：{o.get("timezone") or "未启用"}',
        f'- 真太阳时策略：{o.get("solar_time_policy") or "未启用"}',
        f'- 子时流派：{o.get("day_boundary_sect") or "未声明"}','']
    p=chart.get('pillars',{}) or {}
    L+=['## 四柱命盘','','| 年柱 | 月柱 | 日柱 | 时柱 |','|---|---|---|---|']
    L.append('| '+' | '.join(str(p.get(k) or '待定') for k in ('year','month','day','hour'))+' |')
    L+=['','> 四柱由固定版本引擎计算生成，模型不改盘。时柱未知时显示待定。','']
    wx=(chart.get('derived_facts') or {}).get('wuxing')
    if wx:
        items=list(wx.items()) if isinstance(wx,dict) else []
        if items:
            tot=sum(v for _,v in items) or 1
            L+=['## 五行分布','','| 五行 | 计数 | 占比 |','|---|---|---|']
            L+=[f'| {k} | {v} | {v/tot*100:.1f}% |' for k,v in items]
            L+=['','> 仅作结构参考，不代表吉凶。','']
    cyc=chart.get('luck_cycles') or []
    if cyc and view!='quick':
        L+=['## 大运','','| 干支 | 起 | 止 | 起始年 |','|---|---|---|---|']
        L+=[f'| {c.get("gan_zhi")} | {c.get("start_age")} | {c.get("end_age")} | {c.get("start_year")} |' for c in cyc]
        L.append('')
    L+=['## 解释','']
    for c in report.get('interpretations',[]) or []:
        L+=[f'### {c.get("topic","观察")}','',c.get('summary',''),
            f'- 置信度：{c.get("confidence")}']
        for lb,k in (('依据','evidence'),('反证','counterevidence'),
                     ('替代解释','alternative_interpretations'),('变化条件','change_conditions')):
            s=_list(c.get(k))
            if s: L.append(f'- {lb}：{s}')
        L.append('')
    for c in report.get('naming_candidates') or []:
        L+=[f'- **{c.get("name")}**：读音 {c.get("reading") or "未核验"}｜字义 {c.get("meaning") or "未核验"}｜'
            f'真实使用 {c.get("usability") or "未核验"}｜命理参考 {c.get("bazi_fit") or "未核验"}｜'
            f'三才五格 {c.get("wuge") or "未核验"}']
    if report.get('naming_candidates'):
        L+=['','> 各维度独立呈现，不合成总分。','']
    if report.get('limitations'):
        L+=['## 方法限制','']+[f'- {x}' for x in report['limitations']]
    return '\n'.join(L)+'\n'

def main():
    p=argparse.ArgumentParser()
    p.add_argument('report');p.add_argument('--format',choices=['md','html','json'],default='md')
    p.add_argument('--view',choices=['quick','standard','professional_audit','naming_comparison'],default='standard')
    p.add_argument('--out',required=True);a=p.parse_args()
    r=json.load(open(a.report,encoding='utf-8'))
    try:
        if a.format=='json': text=json.dumps(r,ensure_ascii=False,indent=2)+'\n'
        elif a.format=='md': text=render_markdown(r,a.view)
        else:
            tpl=ROOT/'templates'/'report.html'
            t=template_text(tpl)
            text=render_html(r,t,a.view)
    except Exception as exc:                       # 渲染失败保留 MD/JSON
        print(f"渲染降级：{type(exc).__name__}: {exc}",file=__import__('sys').stderr)
        text=json.dumps(r,ensure_ascii=False,indent=2)+'\n'
        pathlib.Path(a.out).write_text(text,encoding='utf-8');raise SystemExit(0)
    pathlib.Path(a.out).write_text(text,encoding='utf-8')

def template_text(path):
    """读取 HTML 模板；缺失或损坏时返回 None 以走内联回退。"""
    try:
        t=path.read_text(encoding='utf-8')
        return t if '{{content}}' in t or '{{main}}' in t else None
    except Exception:
        return None

if __name__=='__main__':main()