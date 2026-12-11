"""对外服务：JSON API 加单页前端。

出生数据只在请求处理期间使用；服务端只保存脱敏副本，并提供删除接口。
"""
from __future__ import annotations

import json
from urllib.parse import quote
import time
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import chat
from .chat_ui import CHAT_HTML
from .core import Content
from .report import to_html as report_to_html, to_markdown
from .date_select import select_dates
from .export import to_html, to_png
from .pipeline import generate, redact_for_store
from .publish import plan_to_text, publish_text

STORE: dict = {}
ASSETS_DIR = Path(__file__).resolve().parent.parent / "assets"
TTL_SECONDS = 1800

INDEX_HTML = """<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>司香 · 香道历法用香方案</title>
<style>
body{font-family:system-ui,-apple-system,"PingFang SC",sans-serif;max-width:880px;margin:0 auto;padding:24px;line-height:1.6;color:#222}
h1{font-size:22px}label{display:block;margin:10px 0 4px;font-weight:600}
input,select{width:100%;padding:8px;box-sizing:border-box;border:1px solid #ccc;border-radius:6px}
fieldset{border:1px solid #ddd;border-radius:6px;margin:14px 0;padding:12px}
button{background:#2f5d50;color:#fff;border:0;border-radius:6px;padding:10px 18px;font-size:15px;cursor:pointer}
.card{border:1px solid #e0e0e0;border-radius:8px;padding:14px;margin:14px 0}
.trad{background:#f7f4ee;border-left:4px solid #b08d57}
.fact{background:#f4f8f6;border-left:4px solid #2f5d50}
.warn{background:#fdf3f3;border-left:4px solid #b4443c}
small{color:#666}
</style></head><body>
<h1>司香 · 香道历法用香方案</h1>
<p><small>中国传统文化与用香参考，不构成医疗、法律、投资或人生决策建议。</small></p>
<form id="f">
<label>场景</label><select id="scene">
<option>静坐</option><option>阅读</option><option>待客</option><option>礼赠</option>
<option>节令</option><option>卧房</option><option>办公</option><option>研学</option><option>民俗香事</option></select>
<label>用香日期</label><input id="use_date" type="date" required>
<label>用香时辰（0 至 23，可空）</label><input id="use_hour" type="number" min="0" max="23">
<label>可用时长（分钟，可空）</label><input id="duration_min" type="number" min="5" max="480">
<fieldset><legend>出生信息</legend>
<label>出生日期时间</label><input id="datetime" type="datetime-local" required>
<label>时区</label><input id="timezone" value="Asia/Shanghai">
<label>经度（可空）</label><input id="longitude" type="number" step="0.01">
<label>性别</label><select id="gender"><option value="">不填</option><option>女</option><option>男</option></select>
</fieldset>
<fieldset><legend>可用器具</legend>
<label><input type="checkbox" class="tool" value="香炉"> 香炉</label>
<label><input type="checkbox" class="tool" value="香灰"> 香灰</label>
<label><input type="checkbox" class="tool" value="炭"> 炭</label>
<label><input type="checkbox" class="tool" value="隔火片"> 隔火片</label>
<label><input type="checkbox" class="tool" value="香盒"> 香盒</label>
<label><input type="checkbox" class="tool" value="香匙"> 香匙</label>
<label><input type="checkbox" class="tool" value="香筒"> 香筒</label>
</fieldset>
<fieldset><legend>人群与同意</legend>
<label><input type="checkbox" id="pregnant"> 孕期</label>
<label><input type="checkbox" id="infant"> 婴幼儿照护环境</label>
<label><input type="checkbox" id="respiratory"> 呼吸道敏感</label>
<label><input type="checkbox" id="minor"> 主体为未成年人</label>
<label><input type="checkbox" id="consent" required> 我已阅读个人信息处理告知，同意本次会话内处理出生信息</label>
</fieldset>
<button type="submit">生成方案</button>
</form>
<div id="out"></div>
<script>
const out=document.getElementById('out');
function card(cls,title,body){return `<div class="card ${cls}"><h3>${title}</h3>${body}</div>`}
document.getElementById('f').addEventListener('submit',async e=>{
  e.preventDefault();out.innerHTML='<p>生成中…</p>';
  const tools=[...document.querySelectorAll('.tool:checked')].map(x=>x.value);
  const dt=document.getElementById('datetime').value;
  const body={scene:document.getElementById('scene').value,use_date:document.getElementById('use_date').value,
    use_hour:document.getElementById('use_hour').value===''?null:Number(document.getElementById('use_hour').value),
    duration_min:document.getElementById('duration_min').value===''?null:Number(document.getElementById('duration_min').value),
    available_tools:tools,channel:'public',consent:document.getElementById('consent').checked,
    is_minor:document.getElementById('minor').checked,
    audience:{pregnant:document.getElementById('pregnant').checked,infant:document.getElementById('infant').checked,respiratory:document.getElementById('respiratory').checked},
    birth:{datetime:dt.length===16?dt+':00':dt,timezone:document.getElementById('timezone').value,
      longitude:document.getElementById('longitude').value===''?null:Number(document.getElementById('longitude').value),
      gender:document.getElementById('gender').value||null,time_precision:'minute',day_boundary:'early_zi'}};
  const r=await fetch('/v1/plan',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify(body)});
  const p=await r.json();
  if(p.status!=='delivered'){out.innerHTML=card('warn','未出稿',`<p>${p.status}</p><pre>${JSON.stringify(p.messages||p.errors||p.gate||p.reason,null,2)}</pre>`);return}
  let h=card('fact','今日香意',`<p>${p.summary.text}</p><small>${p.summary.level}｜${p.summary.source}</small>`);
  h+=card('fact','品种',p.materials.map(m=>`<p>${m.role}位 ${m.name}，占比 ${Math.round(m.ratio[0]*100)}% 至 ${Math.round(m.ratio[1]*100)}%${m.ratio_note?'（'+m.ratio_note+'）':''}</p>`).join(''));
  h+=card('fact','方式',`<p>${p.form.name}${p.form.spec?'｜'+p.form.spec.形态+' '+p.form.spec.燃烧时长:''}</p>${p.form.note?'<small>'+p.form.note+'</small>':''}`);
  h+=card('fact','器具',p.tools.map(t=>`<p>${t.name}（${t.necessity==='required'?'必备':'可选'}${t.need_to_supply?'，需补':''}）</p>`).join(''));
  h+=card('fact','流程',p.flow.steps.map(s=>`<p>${s.seq}. ${s.name}（${s.duration_min} 分钟）${s.action}</p>`).join(''));
  if(p.traditional.length){h+=card('trad','传统文化解读',p.traditional.map(t=>`<p>${t.label}：${t.text}</p>`).join('')+'<small>传统文化解读，不构成预测、功效或结果承诺。</small>')}
  h+=card('warn','安全边界',p.safety.map(s=>`<p>${s.message}</p>`).join(''));
  h+=`<p><small>${p.disclaimers.join(' ')}</small></p><p><small>方案编号 ${p.plan_id}｜置信度 ${p.arbitration.confidence}</small></p>`;
  out.innerHTML=h;
});
</script></body></html>
"""


def _expire():
    now = time.time()
    for key in [k for k, v in STORE.items() if v["expires"] < now]:
        STORE.pop(key, None)


def _attachment(name: str, fallback: str) -> dict:
    """让浏览器把响应当附件下载：filename 给旧浏览器，filename* 给 UTF-8 中文名。"""
    return {"content-disposition": f"attachment; filename=\"{fallback}\"; filename*=UTF-8''{quote(name)}"}


class Handler(BaseHTTPRequestHandler):
    server_version = "XiangdaoAgent/1.0"

    def log_message(self, fmt, *args):
        return

    def _send(self, code, payload, content_type="application/json; charset=utf-8", extra_headers=None):
        body = payload if isinstance(payload, bytes) else json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("content-type", content_type)
        self.send_header("content-length", str(len(body)))
        for key, value in (extra_headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        _expire()
        if self.path in ("/", "/index.html"):
            return self._send(200, CHAT_HTML.encode("utf-8"), "text/html; charset=utf-8")
        if self.path == "/form":
            return self._send(200, INDEX_HTML.encode("utf-8"), "text/html; charset=utf-8")
        if self.path.startswith("/assets/"):
            name = self.path.rsplit("/", 1)[-1]
            target = ASSETS_DIR / name
            if target.exists() and target.suffix in (".png", ".jpg", ".svg"):
                ctype = {".png": "image/png", ".jpg": "image/jpeg", ".svg": "image/svg+xml"}[target.suffix]
                return self._send(200, target.read_bytes(), ctype)
            return self._send(404, {"error": "not_found"})
        if self.path == "/healthz":
            return self._send(200, {"ok": True})
        if self.path.startswith("/v1/plan/"):
            plan_id = self.path.rsplit("/", 1)[-1]
            item = STORE.get(plan_id)
            if not item:
                return self._send(404, {"error": "not_found"})
            return self._send(200, item["plan"])
        if self.path.startswith("/v1/export/"):
            plan_id = self.path.rsplit("/", 1)[-1].split("?")[0]
            item = STORE.get(plan_id)
            if not item:
                return self._send(404, {"error": "not_found"})
            if "format=png" in self.path:
                path = f"/tmp/xiangdao-{plan_id}.png"
                to_png(item["plan"], path)
                return self._send(200, Path(path).read_bytes(), "image/png")
            return self._send(200, to_html(item["plan"]).encode("utf-8"), "text/html; charset=utf-8")
        if self.path.startswith("/v1/report/"):
            report_id = self.path.rsplit("/", 1)[-1].split("?")[0]
            entry = chat.REPORTS.get(report_id)
            if not entry:
                return self._send(404, {"error": "not_found"})
            if "format=md" in self.path:
                body = to_markdown(entry["report"]).encode("utf-8")
                return self._send(200, body, "text/markdown; charset=utf-8", _attachment(f"司香完整报告-{report_id}.md", f"xiangdao-report-{report_id}.md"))
            body = report_to_html(entry["report"]).encode("utf-8")
            return self._send(200, body, "text/html; charset=utf-8", _attachment(f"司香完整报告-{report_id}.html", f"xiangdao-report-{report_id}.html"))
        return self._send(404, {"error": "not_found"})

    def do_POST(self):
        if self.path not in ("/v1/plan", "/v1/publish", "/v1/date-select", "/v1/chat"):
            return self._send(404, {"error": "not_found"})
        length = int(self.headers.get("content-length") or 0)
        try:
            req = json.loads(self.rfile.read(length) or b"{}")
        except json.JSONDecodeError:
            return self._send(400, {"error": "invalid_json"})
        if self.path == "/v1/chat":
            return self._send(200, chat.handle(req.get("session_id"), req.get("message", "")))
        if self.path == "/v1/publish":
            item = STORE.get(req.get("plan_id"))
            text = req.get("text") or (plan_to_text(item["plan"]) if item else "")
            if not text:
                return self._send(400, {"error": "no_text"})
            return self._send(200, publish_text(text, req.get("channel", "generic"), Content()))
        if self.path == "/v1/date-select":
            return self._send(200, select_dates(
                req.get("start"), req.get("end"), req.get("timezone", "Asia/Shanghai"),
                req.get("user_animal"), req.get("exclude_weekdays", []),
            ))
        plan = generate(req)
        if plan.get("status") == "delivered":
            STORE[plan["plan_id"]] = {"plan": redact_for_store(plan), "expires": time.time() + TTL_SECONDS}
        return self._send(200 if plan.get("status") in ("delivered", "blocked") else 400, plan)

    def do_DELETE(self):
        if self.path.startswith("/v1/chat/"):
            return self._send(200, chat.reset(self.path.rsplit("/", 1)[-1]))
        if self.path.startswith("/v1/plan/"):
            plan_id = self.path.rsplit("/", 1)[-1]
            STORE.pop(plan_id, None)
            return self._send(200, {"deleted": plan_id})
        return self._send(404, {"error": "not_found"})


def serve(host="127.0.0.1", port=8765):
    server = ThreadingHTTPServer((host, port), Handler)
    print(f"serving on http://{host}:{port}")
    server.serve_forever()


if __name__ == "__main__":
    serve()
