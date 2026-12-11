"""会话编排：渐进式阶段推进。一次只跑一节，齐备后合成完整报告。

对话只负责收集与引导；计算全部交给六条线索与规则。
每一节都带通俗解释、术语卡与下一步需要什么，用户可以跳过可选项。
"""
from __future__ import annotations

import time
import uuid

from . import capabilities, stages
from .core import Content
from .dialogue import apply_updates, new_slots, parse_message, summarize_slots, to_request
from .pipeline import finalize, prepare
from .readings import build_readings
from .report import assemble
from .visuals import plain_text

SESSIONS: dict = {}
REPORTS: dict = {}
TTL_SECONDS = 3600

GREETING = [
    "我是司香。我不会一次把所有东西都算完，而是一步一步来：每走一步，我告诉你看到了什么、这意味着什么，然后问你要不要补一点信息。",
    "先从今天的历法开始。",
]
COVERED_BY_REPORT = {
    "almanac.daily", "bazi.quick_chart", "ziwei.chart", "ziwei.luck", "ziwei.feihua",
    "yijing.divine", "yijing.liuyao", "yijing.meihua", "yijing.xiaoliuren", "zodiac.natal",
}
CAPABILITY_LIST_WORDS = ("你能做什么", "有什么能力", "能力清单", "会什么", "能干什么")


def _expire():
    now = time.time()
    for key in [k for k, v in SESSIONS.items() if v["expires"] < now]:
        SESSIONS.pop(key, None)
    for key in [k for k, v in REPORTS.items() if v["expires"] < now]:
        REPORTS.pop(key, None)


def get_session(session_id: str | None = None):
    _expire()
    if session_id and session_id in SESSIONS:
        session = SESSIONS[session_id]
        session["expires"] = time.time() + TTL_SECONDS
        return session
    new_id = session_id or uuid.uuid4().hex[:12]
    session = {
        "session_id": new_id,
        "slots": new_slots(),
        "messages": [{"role": "agent", "kind": "guide", "body": "\n".join(GREETING)}],
        "stages_done": [],
        "report_id": None,
        "expires": time.time() + TTL_SECONDS,
    }
    SESSIONS[new_id] = session
    return session


def reset(session_id: str):
    SESSIONS.pop(session_id, None)
    return {"reset": session_id}


def _capability_replies(text: str, slots: dict, producing_report: bool):
    if any(word in text for word in CAPABILITY_LIST_WORDS):
        cov = capabilities.coverage()
        lines = [f"六个技能共登记 {cov['total']} 项能力，已接入 {cov['ready']} 项。"]
        for skill_name in sorted({c["skill"] for c in capabilities.REGISTRY}):
            items = [c for c in capabilities.REGISTRY if c["skill"] == skill_name]
            lines.append(f"{skill_name}：" + "、".join(c["name"] for c in items))
        return [{"kind": "capability", "key": "registry", "title": "能力清单", "body": "\n".join(lines)}]
    replies = capabilities.route(text, slots)
    if producing_report:
        replies = [r for r in replies if r.get("key") not in COVERED_BY_REPORT]
    return replies


ASK_VARIANTS = {
    "consent": ["我们先说好数据怎么用。", "开始之前，先确认一件事。"],
    "today": ["先看今天。", "我们从今天说起。"],
    "you": ["接下来聊聊你。", "再往前一步，说说你自己。"],
    "hour": ["日期有了，还差时间。", "再补一点，出生时间。"],
    "chart": ["八字排好了。", "命盘这块还缺两样。"],
    "question": ["命盘看完了。", "现在说说你在意的那件事。"],
    "incense": ["最后一步。", "快好了，说说怎么用。"],
}


def _ask_reply(stage: dict, asked_before: bool = False):
    ask = stages.ask_for(stage)
    variants = ASK_VARIANTS.get(stage["id"], ["还需要一点信息。"])
    lead = variants[1] if asked_before and len(variants) > 1 else variants[0]
    return {
        "kind": "ask",
        "title": lead,
        "body": ask["prompt"],
        "examples": ask["examples"],
        "stage": stage["id"],
        "optional": stage["optional"],
    }


def _clean(reply: dict) -> dict:
    out = dict(reply)
    for key in ("body", "headline", "plain", "reason", "title"):
        if isinstance(out.get(key), str):
            out[key] = plain_text(out[key])
    if isinstance(out.get("items"), list):
        out["items"] = [{**i, "value": plain_text(i.get("value"))} for i in out["items"]]
    if isinstance(out.get("terms"), list):
        out["terms"] = [{**t, "plain": plain_text(t.get("plain"))} for t in out["terms"]]
    if isinstance(out.get("digest"), list):
        out["digest"] = [
            {
                **b,
                "lead": plain_text(b.get("lead", "")),
                "text": plain_text(b.get("text", "")),
                "lines": [plain_text(line) for line in b.get("lines", [])],
            }
            for b in out["digest"]
        ]
    return out


def _section_reply(section: dict):
    return {
        "kind": "stage",
        "key": section.get("key"),
        "stage": section.get("stage"),
        "title": section.get("title"),
        "available": section.get("available", True),
        "reason": section.get("reason"),
        "headline": section.get("headline"),
        "plain": section.get("plain"),
        "items": section.get("items", []),
        "digest": section.get("digest", []),
        "warnings": section.get("warnings", []),
        "terms": section.get("terms", []),
        "image": section.get("image"),
        "chart": section.get("chart"),
    }


def _build_report(session, slots):
    req = to_request(slots)
    prepared = prepare(req)
    if prepared.get("status") != "ready":
        reason = prepared.get("reason") or prepared.get("status")
        detail = prepared.get("messages") or prepared.get("errors") or []
        return None, {"kind": "error", "title": "无法出报告", "body": f"{reason}" + ("　" + "；".join(detail) if detail else "")}
    plan = finalize(prepared, req)
    readings = build_readings(prepared["lines"], int(req["use_date"][:4]))
    report = assemble(req, prepared["calibration"], prepared["lines"], readings, plan)
    REPORTS[report["report_id"]] = {"report": report, "expires": time.time() + TTL_SECONDS}
    session["report_id"] = report["report_id"]
    return report, None


def handle(session_id: str | None, text: str) -> dict:
    session = get_session(session_id)
    slots = session["slots"]
    updates = parse_message(text, slots)
    apply_updates(slots, updates)
    session["messages"].append({"role": "user", "body": text})

    replies = []
    done = list(session.get("stages_done") or [])
    pending = [s for s in stages.STAGES if s["id"] not in done]

    if updates.get("_skip") and pending and pending[0]["optional"]:
        skipped = pending[0]
        done.append(skipped["id"])
        slots.setdefault("skipped_stages", []).append(skipped["id"])
        session["stages_done"] = done
        pending = pending[1:]
        replies.append({"kind": "note", "title": "已跳过", "body": f"跳过「{skipped['title']}」，这一节会标为不可用，其余照常。"})

    want_report = ("出报告" in text or "完整报告" in text) and slots.get("consent")
    report = None

    if not pending or want_report:
        if not slots.get("consent") or not slots.get("birth_datetime"):
            replies.append({"kind": "ask", "title": "还差一点", "body": "出报告需要先同意数据处理，并给我出生日期。", "examples": ["同意", "1993-05-03"], "stage": "consent"})
        elif session.get("report_id") and "重新生成" not in text and not any(key in updates for key in ("birth_datetime", "scene", "use_date", "gender", "birth_place")):
            report = REPORTS.get(session["report_id"], {}).get("report")
            replies.append({"kind": "report", "title": "报告未变", "body": f"出生信息与场景没变，沿用报告 {session['report_id']}。要重算就说「重新生成」。"})
        else:
            report, error = _build_report(session, slots)
            if error:
                replies.append(error)
            else:
                replies.append({"kind": "report", "title": "完整报告", "body": f"六节已合成一份报告，编号 {report['report_id']}，可导出网页版或文档版。"})
    else:
        while pending and pending[0]["id"] == "consent" and stages.stage_ready(pending[0], slots):
            done.append("consent")
            session["stages_done"] = done
            pending = [s for s in stages.STAGES if s["id"] not in done]
        if "question" in updates:
            asked = next((s for s in pending if s["id"] == "question"), None)
            if asked and stages.stage_ready(asked, slots):
                pending = [asked] + [s for s in pending if s["id"] != "question"]
        advance = any(word in text for word in ("继续", "接着", "都讲", "一起讲")) or bool([k for k in updates if k != "_skip"])
        ran = 0
        while pending and ran < 2 and stages.stage_ready(pending[0], slots):
            stage = pending[0]
            section = stages.run_stage(stage["id"], slots, Content())
            done.append(stage["id"])
            session["stages_done"] = done
            if section:
                replies.append(_section_reply(section))
            ran += 1
            pending = [s for s in stages.STAGES if s["id"] not in done]
            if ran == 1 and not advance:
                break
        if ran >= 2:
            replies.insert(0, {"kind": "note", "title": "连着讲两节", "body": "我按这些信息连着讲两节，不对就告诉我。"})
        if not pending:
            report, error = _build_report(session, slots)
            if error:
                replies.append(error)
            else:
                replies.append({"kind": "report", "title": "完整报告", "body": f"六节都看完了，报告编号 {report['report_id']}，可导出网页版或文档版。"})
        else:
            nxt = pending[0]
            ready_left = [s for s in pending if stages.stage_ready(s, slots)]
            if stages.stage_ready(nxt, slots) and ready_left:
                replies.append({"kind": "note", "title": "还能接着讲", "body": f"你给的信息还够看 {len(ready_left)} 节，说「继续」我接着讲。"})
            else:
                replies.append(_ask_reply(nxt, nxt["id"] in set(session.get("asked") or [])))
                session.setdefault("asked", []).append(nxt["id"])

    if updates.get("_invalid_time"):
        replies.insert(0, {"kind": "note", "title": "时间没读懂", "body": "这个时间我读不出来。请写成 11:55 这样的格式，或说一个时辰（比如巳时），也可以回「跳过」。"})
    replies.extend(_capability_replies(text, slots, report is not None))
    substantive = {"birth_datetime", "gender", "birth_place", "longitude", "scene", "question", "intent", "tools", "use_date", "audience", "is_minor"}
    if len([k for k in updates if k in substantive]) >= 2:
        replies.insert(0, {"kind": "note", "title": "一次收到几项", "body": "你这条里给了好几样信息，我都记下了，我们继续往下走。"})
    replies = [_clean(r) for r in replies]
    session["messages"].extend({"role": "agent", **r} for r in replies)
    return {
        "session_id": session["session_id"],
        "ready": report is not None,
        "stages": [
            {
                "id": s["id"],
                "title": s["title"],
                "done": s["id"] in session.get("stages_done", []),
                "skipped": s["id"] in set(slots.get("skipped_stages") or []),
                "optional": s["optional"],
            }
            for s in stages.STAGES
        ],
        "stages_done": session["stages_done"],
        "slots_summary": summarize_slots(slots),
        "replies": replies,
        "report_id": session.get("report_id"),
        "report": report,
    }
