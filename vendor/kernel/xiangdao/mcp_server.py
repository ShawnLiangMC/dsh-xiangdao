"""MCP Server：把香道历法用香方案智能体暴露给宿主 AI Agent。

传输是 stdio，按行分隔的 JSON-RPC 2.0（MCP 标准），只用标准库，不引入第三方依赖。
工具：对话、一次性方案、报告导出、择吉、能力清单。
出生信息只在本次调用内使用，不落盘；会话在进程内存里，有有效期。
"""
from __future__ import annotations

import json
import sys
import traceback

from . import chat
from .capabilities import REGISTRY, coverage
from .date_select import select_dates
from .pipeline import generate
from .report import to_html as report_to_html, to_markdown

SERVER_NAME = "xiangdao"
SERVER_VERSION = "1.0.0"
SUPPORTED_PROTOCOLS = ("2025-06-18", "2025-03-26", "2024-11-05")
DEFAULT_PROTOCOL = "2024-11-05"

INSTRUCTIONS = (
    "司香：把八字、紫微、黄历、易经、星座星宿与用香方案合成一次对话。"
    "先用 xiangdao_chat 逐轮对话：每轮把用户原话原样传进来，session_id 原样回传。"
    "返回里 kind 为 stage 的卡片含 digest（通俗解读）与 items（依据），照原文讲给用户，不要改数字。"
    "七节讲完后会返回 report_id，用 xiangdao_report 导出。"
    "所有内容是传统文化与用香参考，不构成医疗、法律、投资建议。"
)

TOOLS = [
    {
        "name": "xiangdao_chat",
        "description": "对话式渐进解读：一次传一句用户原话，返回本轮该讲的卡片、追问与阶段进度。session_id 首次留空，之后原样回传。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "session_id": {"type": "string", "description": "会话编号；首次调用留空，之后原样回传"},
                "message": {"type": "string", "description": "用户这句话的原话，不要改写"},
            },
            "required": ["message"],
        },
    },
    {
        "name": "xiangdao_plan",
        "description": "一次性生成用香方案：需要出生日期时间、用香日期与场景，返回香品、构成、器具、流程与安全边界。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "birth_datetime": {"type": "string", "description": "公历出生日期时间，ISO 8601，如 1993-05-03T11:55:00"},
                "timezone": {"type": "string", "description": "出生地时区，默认 Asia/Shanghai"},
                "gender": {"type": "string", "description": "男 或 女，可空"},
                "scene": {"type": "string", "description": "用香场景，如 静坐、阅读、待客"},
                "use_date": {"type": "string", "description": "用香日期 YYYY-MM-DD"},
                "use_hour": {"type": "integer", "minimum": 0, "maximum": 23, "description": "用香时辰，0 至 23，可空"},
                "duration_min": {"type": "integer", "minimum": 5, "maximum": 480, "description": "可用时长（分钟），可空"},
                "question": {"type": "string", "description": "用户想问的事，可空"},
                "tools": {"type": "array", "items": {"type": "string"}, "description": "手边可用的器具，如 香炉、香灰"},
                "consent": {"type": "boolean", "description": "用户是否已确认个人信息处理告知"},
            },
            "required": ["birth_datetime", "use_date", "scene", "consent"],
        },
    },
    {
        "name": "xiangdao_report",
        "description": "导出完整报告：把 xiangdao_chat 返回的 report_id 换成 Markdown 或 HTML 全文。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "report_id": {"type": "string", "description": "xiangdao_chat 返回的报告编号"},
                "format": {"type": "string", "enum": ["md", "html"], "default": "md"},
            },
            "required": ["report_id"],
        },
    },
    {
        "name": "xiangdao_date_select",
        "description": "择吉：在日期范围内挑适合用香的日子，返回候选与理由。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "start": {"type": "string", "description": "起始日期 YYYY-MM-DD"},
                "end": {"type": "string", "description": "结束日期 YYYY-MM-DD"},
                "timezone": {"type": "string", "default": "Asia/Shanghai"},
                "user_animal": {"type": "string", "description": "用户生肖，可空"},
                "exclude_weekdays": {"type": "array", "items": {"type": "integer"}, "description": "要排除的星期，0 为周一"},
            },
            "required": ["start", "end"],
        },
    },
    {
        "name": "xiangdao_capabilities",
        "description": "能力清单：返回本智能体已接入的全部能力、触发词与所需信息。",
        "inputSchema": {"type": "object", "properties": {}},
    },
]


def _plan_request(args: dict) -> dict:
    return {
        "scene": args.get("scene"),
        "use_date": args.get("use_date"),
        "use_hour": args.get("use_hour"),
        "duration_min": args.get("duration_min"),
        "available_tools": args.get("tools") or [],
        "avoid_materials": args.get("avoid_materials") or [],
        "audience": args.get("audience") or {},
        "is_minor": bool(args.get("is_minor")),
        "channel": "public",
        "consent": bool(args.get("consent")),
        "question": args.get("question"),
        "intent": args.get("intent") or "incense",
        "birth": {
            "datetime": args.get("birth_datetime"),
            "timezone": args.get("timezone") or "Asia/Shanghai",
            "longitude": args.get("longitude"),
            "latitude": args.get("latitude"),
            "gender": args.get("gender"),
            "time_precision": args.get("time_precision") or "minute",
            "day_boundary": args.get("day_boundary") or "early_zi",
            "calendar": "solar",
        },
    }


def call_tool(name: str, args: dict):
    """执行一个工具。返回 dict 时按 JSON 文本返回，返回 str 时按原文返回。"""
    if name == "xiangdao_chat":
        result = chat.handle(args.get("session_id"), args.get("message", ""))
        return {key: value for key, value in result.items() if key != "report"}
    if name == "xiangdao_plan":
        return generate(_plan_request(args))
    if name == "xiangdao_report":
        report_id = args.get("report_id")
        entry = chat.REPORTS.get(report_id)
        if not entry:
            raise ValueError("报告不存在或已过期，请重新生成")
        fmt = args.get("format") or "md"
        return to_markdown(entry["report"]) if fmt == "md" else report_to_html(entry["report"])
    if name == "xiangdao_date_select":
        return select_dates(
            args.get("start"),
            args.get("end"),
            args.get("timezone", "Asia/Shanghai"),
            args.get("user_animal"),
            args.get("exclude_weekdays", []),
        )
    if name == "xiangdao_capabilities":
        return {"coverage": coverage(), "capabilities": REGISTRY}
    raise ValueError(f"未知工具：{name}")


def _write(payload: dict) -> None:
    sys.stdout.write(json.dumps(payload, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def _respond(msg_id, result) -> None:
    _write({"jsonrpc": "2.0", "id": msg_id, "result": result})


def _error(msg_id, code: int, message: str) -> None:
    _write({"jsonrpc": "2.0", "id": msg_id, "error": {"code": code, "message": message}})


def handle_message(message: dict) -> None:
    method = message.get("method")
    msg_id = message.get("id")
    if msg_id is None:
        return
    params = message.get("params") or {}
    if method == "initialize":
        wanted = params.get("protocolVersion")
        _respond(msg_id, {
            "protocolVersion": wanted if wanted in SUPPORTED_PROTOCOLS else DEFAULT_PROTOCOL,
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
            "instructions": INSTRUCTIONS,
        })
        return
    if method == "ping":
        _respond(msg_id, {})
        return
    if method == "tools/list":
        _respond(msg_id, {"tools": TOOLS})
        return
    if method in ("resources/list", "prompts/list"):
        _respond(msg_id, {"resources": []} if method.startswith("resources") else {"prompts": []})
        return
    if method == "tools/call":
        try:
            result = call_tool(params.get("name"), params.get("arguments") or {})
        except Exception as exc:
            sys.stderr.write(traceback.format_exc())
            _respond(msg_id, {"content": [{"type": "text", "text": f"工具执行失败：{exc}"}], "isError": True})
            return
        text = result if isinstance(result, str) else json.dumps(result, ensure_ascii=False, indent=2)
        _respond(msg_id, {"content": [{"type": "text", "text": text}]})
        return
    _error(msg_id, -32601, f"未实现的方法：{method}")


def main() -> None:
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except json.JSONDecodeError:
            _error(None, -32700, "JSON 解析失败")
            continue
        try:
            handle_message(message)
        except Exception as exc:
            sys.stderr.write(traceback.format_exc())
            if message.get("id") is not None:
                _error(message["id"], -32603, f"内部错误：{exc}")


if __name__ == "__main__":
    main()
