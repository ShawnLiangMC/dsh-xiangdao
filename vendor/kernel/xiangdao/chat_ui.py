"""对话界面：香席式渐进对话。

设计方向：把一次对话当成一场香席，席上逐件摆器，每摆一件讲清楚它是什么。
配色取青瓷灰、墨、朱砂与金；标题用宋体，正文用苹方，干支与数值用等宽。
签名元素是左侧的香篆进度：七个节点连成一线，走过的部分用朱砂描出，当前节点有微光。
布局是固定视口的应用外壳：进度区常驻，对话区内部滚动，输入栏始终钉在底部。
"""
from __future__ import annotations

CHAT_HTML = """<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>司香 · 香席</title>
<style>
:root{
  --paper:#dfe3de; --card:#f6f7f4; --ink:#1f2a26; --ink-soft:#5b6661;
  --cinnabar:#b23a2e; --gold:#a8873f; --line:#c9cfc9;
  --display:"Songti SC","STSong","SimSun",serif;
  --body:"PingFang SC","Hiragino Sans GB","Microsoft YaHei",sans-serif;
  --mono:"SF Mono",ui-monospace,Menlo,monospace;
}
*{box-sizing:border-box}
html,body{height:100%}
body{margin:0;background:var(--paper);color:var(--ink);font-family:var(--body);font-size:15px;line-height:1.7;-webkit-text-size-adjust:100%;text-size-adjust:100%}
.shell{display:grid;grid-template-columns:248px minmax(0,1fr);grid-template-rows:minmax(0,1fr);height:100vh;height:100dvh;overflow:hidden}
.rail{padding:28px 22px;border-right:1px solid var(--line);background:rgba(255,255,255,.35);height:100%;overflow:auto}
.brand{font-family:var(--display);font-size:26px;letter-spacing:.12em;margin:0 0 4px}
.brand small{display:block;font-family:var(--body);font-size:12px;letter-spacing:.04em;color:var(--ink-soft);margin-top:6px}
.nowline{font-size:12px;color:var(--cinnabar);margin:0 0 10px;min-height:18px}
.seal{position:relative;padding-left:18px;margin:0 0 18px}
.seal:before{content:"";position:absolute;left:5px;top:6px;bottom:6px;width:2px;background:var(--line)}
.seal .lit{position:absolute;left:5px;top:6px;width:2px;background:var(--cinnabar);transition:height .6s ease}
.node{position:relative;padding:7px 0 7px 4px;font-size:13px;color:var(--ink-soft);display:flex;align-items:center;gap:8px}
.node i{width:9px;height:9px;border-radius:50%;border:1.5px solid var(--line);background:var(--card);margin-left:-12px;flex:none}
.node.done{color:var(--ink)}
.node.done i{background:var(--cinnabar);border-color:var(--cinnabar)}
.node.now{color:var(--cinnabar);font-weight:600}
.node.now i{box-shadow:0 0 0 4px rgba(178,58,46,.18)}
.node.skip i{background:var(--line)}
.known{margin-top:18px;font-size:12px;color:var(--ink-soft);border-top:1px solid var(--line);padding-top:14px}
.known summary{cursor:pointer;color:var(--ink);font-weight:600;font-size:12px;list-style:none}
.known summary:before{content:"＋ ";color:var(--gold)}
.known[open] summary:before{content:"－ "}
.known div{margin-top:8px}
.known span{display:inline-block;background:var(--card);border:1px solid var(--line);border-radius:3px;padding:2px 7px;margin:0 4px 4px 0;font-family:var(--mono);font-size:11px}
main{display:flex;flex-direction:column;min-width:0;min-height:0}
#log{flex:1;min-height:0;overflow-y:auto;-webkit-overflow-scrolling:touch;overscroll-behavior:contain;padding:34px 40px 12px;max-width:820px;width:100%;margin:0 auto}
.msg{margin:0 0 22px;animation:rise .35s ease both}
@keyframes rise{from{opacity:0;transform:translateY(6px)}to{opacity:1;transform:none}}
.msg.user{display:flex;justify-content:flex-end}
.bubble{max-width:86%;padding:12px 16px;border-radius:2px;background:var(--card);border:1px solid var(--line);white-space:pre-wrap;overflow-wrap:anywhere}
.user .bubble{background:var(--ink);color:#f3f5f1;border-color:var(--ink);max-width:70%}
.eyebrow{font-size:11px;letter-spacing:.18em;color:var(--gold);margin:0 0 6px}
.headline{font-family:var(--display);font-size:21px;line-height:1.5;margin:0 0 12px}
.plain{background:rgba(168,135,63,.09);border-left:3px solid var(--gold);padding:10px 14px;margin:0 0 14px;font-size:14px}
.plain b{font-size:11px;letter-spacing:.14em;color:var(--gold);display:block;margin-bottom:4px;font-weight:600}
.digest{border:1px solid var(--line);background:var(--card);padding:10px 14px;margin:0 0 14px;font-size:14px}
.digest>b{font-size:11px;letter-spacing:.14em;color:var(--gold);display:block;margin-bottom:6px;font-weight:600}
.dg{display:flex;gap:12px;padding:7px 0;border-top:1px solid var(--line)}
.dg:first-of-type{border-top:none}
.dg-label{flex:0 0 104px;color:var(--ink-soft);font-size:13px}
.dg-body{flex:1;min-width:0}
.dg-lead{color:var(--ink-soft);margin-bottom:3px}
.dg-line{position:relative;padding-left:11px;margin-top:2px}
.dg-line:before{content:"·";position:absolute;left:0;color:var(--gold)}
.dg-more{color:var(--ink-soft);font-size:12px;margin-top:3px}
details.evi{margin:0 0 12px;border-top:1px solid var(--line)}
summary{cursor:pointer;padding:8px 0;font-size:13px;color:var(--ink-soft);list-style:none}
summary:before{content:"＋ ";color:var(--gold)}
details[open] summary:before{content:"－ "}
table{width:100%;border-collapse:collapse;font-size:13px}
td{border-bottom:1px solid var(--line);padding:6px 8px;vertical-align:top}
td:first-child{width:104px;color:var(--ink-soft)}
td:last-child{width:44px;text-align:right;font-family:var(--mono);font-size:11px;color:var(--gold)}
.terms{display:flex;flex-wrap:wrap;gap:6px;margin:0 0 12px}
.term{border:1px solid var(--line);background:var(--card);border-radius:2px;padding:6px 11px;font-size:12px;cursor:pointer;color:var(--ink);min-height:34px;display:inline-flex;align-items:center}
.term.open{background:var(--ink);color:#f3f5f1;border-color:var(--ink)}
.termbody{font-size:13px;color:var(--ink-soft);border-left:2px solid var(--line);padding:6px 0 6px 12px;margin:0 0 12px}
.ask{border:1px solid var(--cinnabar);background:rgba(178,58,46,.05);padding:14px 16px}
.ask .lead{font-family:var(--display);font-size:17px;line-height:1.5;margin:0 0 6px}
.cardimg{width:100%;max-height:210px;object-fit:cover;border-radius:2px;margin:0 0 12px;display:block;background:var(--paper)}
.chart{margin:0 0 12px;overflow-x:auto}
.chart svg{max-width:100%;height:auto;display:block}
.ask .eyebrow{color:var(--cinnabar)}
.chips{display:flex;flex-wrap:wrap;gap:8px;margin-top:10px}
.chip{border:1px solid var(--line);background:var(--card);padding:6px 13px;font-size:13px;cursor:pointer;min-height:36px;display:inline-flex;align-items:center}
.chip:hover{border-color:var(--cinnabar);color:var(--cinnabar)}
.note{font-size:13px;color:var(--ink-soft);border-left:2px solid var(--line);padding-left:12px}
.err{border-left:3px solid var(--cinnabar);padding-left:12px;color:var(--cinnabar)}
footer{flex:none;padding:12px 40px 20px;max-width:820px;width:100%;margin:0 auto}
.bar{display:flex;gap:10px;align-items:flex-end;border-top:1px solid var(--line);padding-top:12px}
#input{flex:1;min-width:0;border:0;border-bottom:1px solid var(--ink);background:transparent;padding:10px 4px;font:inherit;font-size:16px;outline:none;min-height:44px}
#input:focus{border-bottom-color:var(--cinnabar)}
button{background:var(--ink);color:#f3f5f1;border:0;padding:10px 20px;font:inherit;cursor:pointer;min-height:44px;white-space:nowrap}
button:hover{background:var(--cinnabar)}
a{color:var(--cinnabar)}
@media (max-width:820px){
  .shell{grid-template-columns:minmax(0,1fr);grid-template-rows:auto minmax(0,1fr)}
  .dg{flex-direction:column;gap:2px}
  .dg-label{flex:none}
  .rail{height:auto;overflow:visible;border-right:0;border-bottom:1px solid var(--line);padding:12px 16px 10px}
  .brand{font-size:20px;margin:0}
  .brand small{display:none}
  .nowline{margin:2px 0 8px}
  .seal{margin:0;padding:0;display:flex;gap:10px;align-items:center}
  .seal:before,.seal .lit{display:none}
  .node{padding:0;gap:0}
  .node span{display:none}
  .node i{margin-left:0;width:10px;height:10px}
  .known{margin:8px 0 0;border-top:0;padding-top:0}
  #log{padding:18px 16px 8px}
  footer{padding:8px 16px calc(12px + env(safe-area-inset-bottom))}
  .headline{font-size:18px}
  .bubble{max-width:92%;padding:11px 13px}
  .user .bubble{max-width:82%}
  .chip{min-height:44px;padding:8px 15px}
  .term{min-height:40px}
  tr{display:block;border-bottom:1px solid var(--line);padding:6px 0}
  td{display:block;border-bottom:0;padding:1px 0}
  td:first-child{width:auto;color:var(--gold);font-size:12px}
  td:last-child{width:auto;text-align:left;display:inline-block;margin-top:2px}
}
body.kb .shell{height:auto;min-height:100dvh;overflow:visible}
body.kb #log{overflow:visible}
@media (prefers-reduced-motion:reduce){.msg{animation:none}.seal .lit{transition:none}}
</style></head><body>
<div class="shell">
<aside class="rail">
  <h1 class="brand">司香<small>香席 · 一步一步看懂今天用什么香</small></h1>
  <div class="nowline" id="nowline"></div>
  <div class="seal" id="seal"><div class="lit" id="lit"></div></div>
  <details class="known" id="knownBox" open><summary>已记下</summary><div id="known">还没有</div></details>
</aside>
<main>
  <div id="log"></div>
  <footer>
    <div class="bar">
      <input id="input" placeholder="直接说，例如：我是 1993-05-03 出生在宁波" autocomplete="off">
      <button id="send">说完了</button>
    </div>
  </footer>
</main>
</div>
<script>
const log=document.getElementById('log'),input=document.getElementById('input'),seal=document.getElementById('seal'),lit=document.getElementById('lit'),known=document.getElementById('known'),nowline=document.getElementById('nowline'),knownBox=document.getElementById('knownBox');
let sid=null;
function el(tag,cls,text){const e=document.createElement(tag);if(cls)e.className=cls;if(text!==undefined)e.textContent=text;return e}
function add(role,node){const row=el('div','msg '+role);row.appendChild(node);log.appendChild(row);log.scrollTop=log.scrollHeight}
function bubble(title,body,cls){const b=el('div','bubble '+(cls||''));if(title)b.appendChild(el('div','eyebrow',title));if(body)b.appendChild(el('div',null,body));return b}
function syncKnown(){knownBox.open=window.innerWidth>820}
function renderSeal(stages){
  seal.querySelectorAll('.node').forEach(n=>n.remove());
  let doneCount=0;
  stages.forEach(s=>{
    const n=el('div','node'+(s.done?' done':'')+(s.skipped?' skip':''));
    n.appendChild(el('i'));
    n.appendChild(el('span',null,s.title+(s.skipped?'（跳过）':'')));
    if(s.done)doneCount++;
    seal.appendChild(n);
  });
  const pending=stages.findIndex(s=>!s.done);
  const nodes=seal.querySelectorAll('.node');
  if(pending>=0){nodes[pending].classList.add('now');nowline.textContent='第 '+(pending+1)+' 步 · '+stages[pending].title}
  else{nowline.textContent='七步都走完了'}
  const pct=stages.length>1?(doneCount/(stages.length-1))*100:0;
  lit.style.height=Math.max(0,Math.min(100,pct))+'%';
}
function renderKnown(text){
  known.innerHTML='';
  if(!text||text==='还没有可用信息'){known.textContent='还没有';return}
  text.split('；').forEach(part=>known.appendChild(el('span',null,part)));
}
function termBody(tm){const d=el('div','termbody',tm.plain);d.dataset.term=tm.term;return d}
function stageCard(m){
  const b=el('div','bubble');
  b.appendChild(el('div','eyebrow',m.title));
  if(m.image){const img=el('img','cardimg');img.src=m.image;img.alt=m.title+'示意图';img.loading='lazy';b.appendChild(img)}
  if(m.chart){const c=el('div','chart');c.innerHTML=m.chart;b.appendChild(c)}
  if(!m.available){b.appendChild(el('div','note','这一节暂时看不了：'+(m.reason||'信息不足')));return b}
  b.appendChild(el('div','headline',m.headline||''));
  const p=el('div','plain');p.appendChild(el('b',null,'说人话'));p.appendChild(el('div',null,m.plain||''));b.appendChild(p);
  if(m.digest&&m.digest.length){
    const dg=el('div','digest');dg.appendChild(el('b',null,'今日解读'));
    m.digest.forEach(bl=>{
      const row=el('div','dg');row.appendChild(el('span','dg-label',bl.label||''));
      const body=el('div','dg-body');
      if(bl.lead)body.appendChild(el('div','dg-lead',bl.lead));
      if(bl.text)body.appendChild(el('div',null,bl.text));
      (bl.lines||[]).forEach(t=>body.appendChild(el('div','dg-line',t)));
      if(bl.more)body.appendChild(el('div','dg-more','另有 '+bl.more+' 类条目，见下方依据'));
      row.appendChild(body);dg.appendChild(row);
    });
    b.appendChild(dg);
  }
  if(m.items&&m.items.length){
    const d=el('details','evi');d.appendChild(el('summary',null,'看依据（'+m.items.length+' 条）'));
    const t=el('table');
    m.items.forEach(it=>{const tr=el('tr');tr.appendChild(el('td',null,it.label));tr.appendChild(el('td',null,it.value));tr.appendChild(el('td',null,it.level||''));t.appendChild(tr)});
    d.appendChild(t);b.appendChild(d);
  }
  if(m.terms&&m.terms.length){
    const wrap=el('div','terms');
    m.terms.forEach(tm=>{
      const chip=el('span','term',tm.term);
      chip.setAttribute('role','button');
      chip.setAttribute('tabindex','0');
      chip.setAttribute('aria-pressed','false');
      const toggle=()=>{
        const wasOpen=chip.classList.contains('open');
        wrap.querySelectorAll('.term').forEach(c=>{c.classList.remove('open');c.setAttribute('aria-pressed','false')});
        const body=wrap.nextElementSibling;
        if(body){body.remove()}
        if(!wasOpen){chip.classList.add('open');chip.setAttribute('aria-pressed','true');wrap.after(termBody(tm))}
      };
      chip.onclick=toggle;
      chip.addEventListener('keydown',e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();toggle()}});
      wrap.appendChild(chip);
    });
    b.appendChild(wrap);
  }
  return b;
}
function askCard(m){
  const b=el('div','bubble ask');
  b.appendChild(el('div','lead',m.title));
  b.appendChild(el('div',null,m.body));
  if(m.examples&&m.examples.length){
    const c=el('div','chips');
    m.examples.forEach(x=>{const chip=el('span','chip',x);chip.onclick=()=>{input.value=x;input.focus()};c.appendChild(chip)});
    b.appendChild(c);
  }
  return b;
}
async function send(){
  const text=input.value.trim();if(!text)return;
  add('user',bubble(null,text));input.value='';
  const r=await fetch('/v1/chat',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify({session_id:sid,message:text})});
  const p=await r.json();sid=p.session_id;
  renderSeal(p.stages||[]);renderKnown(p.slots_summary);
  for(const m of p.replies||[]){
    if(m.kind==='stage')add('agent',stageCard(m));
    else if(m.kind==='ask')add('agent',askCard(m));
    else if(m.kind==='error')add('agent',bubble(m.title,m.body,'err'));
    else if(m.kind==='report'){
      const b=bubble(m.title,m.body);
      const a1=el('a',null,'下载网页版报告');a1.href='/v1/report/'+p.report_id+'?format=html';a1.setAttribute('download','司香完整报告-'+p.report_id+'.html');
      const a2=el('a',null,'下载 Markdown 版');a2.href='/v1/report/'+p.report_id+'?format=md';a2.setAttribute('download','司香完整报告-'+p.report_id+'.md');a2.style.marginLeft='14px';
      b.appendChild(a1);b.appendChild(a2);add('agent',b);
    }
    else add('agent',bubble(m.title,m.body,m.kind==='capability'?'':'note'));
  }
}
document.getElementById('send').onclick=send;
input.addEventListener('keydown',e=>{if(e.key==='Enter')send()});
input.addEventListener('focus',()=>{document.body.classList.add('kb');setTimeout(()=>input.scrollIntoView({block:'center'}),260)});
input.addEventListener('blur',()=>{document.body.classList.remove('kb')});
window.addEventListener('resize',syncKnown);
syncKnown();
fetch('/v1/chat',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify({message:''})})
 .then(r=>r.json()).then(p=>{sid=p.session_id;renderSeal(p.stages||[]);renderKnown(p.slots_summary);
   for(const m of p.replies||[]){add('agent',m.kind==='ask'?askCard(m):bubble(m.title,m.body))}});
</script></body></html>
"""
