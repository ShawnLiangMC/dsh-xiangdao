#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""路由命中日志（v3 · P2-1 新增）。

职责：把一次**路由决策**追加写入调用方指定的日志文件，供事后核对
「哪句话命中了哪条路由」。这是 P2-1 的唯一落点，`scripts/divine.py` 与
`scripts/router.py` 的 `--log` 参数都汇聚到本文件。

## 隐私红线（三条，逐条对应任务书的硬约束）

1. **默认关闭**。不传 `--log` 时本模块永远不会被调用，包内不得出现
   任何默认日志路径——日志文件由调用方给，包内不硬编码任何绝对路径。
2. **只记路由决策，不记卦象**。记录字段是白名单制（见 `RECORD_FIELDS`），
   白名单外一律不写：不记任何引擎输出、不记卦象与爻辞、不记随机种子、
   不记排盘结果、不记生辰。问题原文是路由的输入，按任务书要求记录；
   除此之外没有任何个人信息字段。
3. **失败不影响主流程**。写失败（路径不可建、不可写、磁盘满）只返回
   False 并在 stderr 给一行提示，绝不抛异常打断起卦链路。

## 为什么单独一个文件

`scripts/router.py` 受纯度门禁约束：import 集合限定为
{json, re, sys, pathlib}，**不允许 import datetime/time**（同一句话必须
永远得到同一决策，否则路由不可测）。而日志需要时间戳。故时间戳与落盘
逻辑放本文件，由 router.py 在 CLI 层经 exec 加载（该模式在
`router.py --selftest` 转发处已有先例），`route()` 纯函数本身不碰日志。

## 日志格式

JSONL：一行一条记录，追加写。字段见 `RECORD_FIELDS`：

    {"ts": "2026-10-15T21:30:00+08:00", "source": "divine",
     "schema_version": "1.0", "question": "帮我看看这次面试能不能通过",
     "mode": "auto", "domain": "single_verdict", "cast_method": "coin",
     "modules": ["gua", "liuyao"], "primary": "liuyao",
     "arbitration_required": true, "speed_layer": false,
     "receipt_visible": true}

用法（由两个入口的 `--log` 触发，一般不直接跑本文件）：

    python3 scripts/divine.py "<占问句>" --log <路径>   # 整链路 + 记一条
    python3 scripts/router.py "<用户原话>" --log <路径>  # 只选路 + 记一条

作者：小浣熊肖恩
许可：MIT-0
"""

from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path

#: 日志记录 schema 版本。字段增删须同步 bump，旧文件按版本号区分口径。
SCHEMA_VERSION = "1.0"

#: 记录字段白名单（顺序即 JSONL 里的键顺序）。
#: 只收路由决策字段：时间、来源、问题原文、档位、分域、起卦法、
#: 参与层、主判层、是否仲裁、速断层、回执可见性。
#: **不在此列的字段一律不写**——这是隐私红线在实现层的落实。
RECORD_FIELDS = (
    "ts", "source", "schema_version", "question",
    "mode", "domain", "cast_method", "modules", "primary",
    "arbitration_required", "speed_layer", "receipt_visible",
)

#: 允许的日志来源标识（谁调用了本模块）。
KNOWN_SOURCES = ("router", "divine")


def now_text() -> str:
    """返回本地时区的当前时间文本。

    Returns:
        str: 形如 `2026-10-15T21:30:00+08:00` 的 ISO 8601 串（带时区偏移）。
    """
    return datetime.now().astimezone().strftime("%Y-%m-%dT%H:%M:%S%z")


def _decision_dict(decision) -> dict:
    """把决策对象转为字典。

    Args:
        decision: RouteDecision 实例（有 to_dict）或已是 dict。

    Returns:
        dict: 决策字段字典；无法转换时返回空 dict。
    """
    if isinstance(decision, dict):
        return decision
    to_dict = getattr(decision, "to_dict", None)
    if callable(to_dict):
        try:
            converted = to_dict()
        except Exception:  # 决策对象异常不得压垮日志，按空决策记
            return {}
        return converted if isinstance(converted, dict) else {}
    return {}


def build_record(question: str, decision, source: str = "router") -> dict:
    """构造一条路由命中记录（白名单字段，缺字段补安全默认值）。

    Args:
        question: 占问句原话（路由输入，任务书要求记录）。
        decision: RouteDecision 实例或其字典形式。
        source: 调用方标识，`KNOWN_SOURCES` 之一；未知值原样记入。

    Returns:
        dict: 只含 `RECORD_FIELDS` 白名单字段的记录。
    """
    fields = _decision_dict(decision)
    modules = fields.get("modules")
    if not isinstance(modules, list):
        modules = []
    return {
        "ts": now_text(),
        "source": source if source in KNOWN_SOURCES else str(source or "unknown"),
        "schema_version": SCHEMA_VERSION,
        "question": "" if question is None else str(question),
        "mode": str(fields.get("mode") or ""),
        "domain": str(fields.get("domain") or ""),
        "cast_method": str(fields.get("cast_method") or ""),
        "modules": [str(m) for m in modules],
        "primary": str(fields.get("primary") or ""),
        "arbitration_required": bool(fields.get("arbitration_required")),
        "speed_layer": bool(fields.get("speed_layer")),
        "receipt_visible": bool(fields.get("receipt_visible")),
    }


def append_record(path, record: dict) -> bool:
    """把一条记录追加写入日志文件（JSONL，一行一条）。

    任何失败都只返回 False 并在 stderr 给一行提示，**不抛异常**——
    日志是可选增强，主流程（起卦与报告）不得被它打断。

    Args:
        path: 日志文件路径（由调用方给出；包内不硬编码任何路径）。
        record: `build_record` 产出的记录字典。

    Returns:
        bool: 写入成功返回 True；路径为空、目录不可建、写入失败返回 False。
    """
    if not path or not str(path).strip():
        print("提示：路由命中日志未写入——未指定日志路径", file=sys.stderr)
        return False
    if not isinstance(record, dict) or not record:
        print("提示：路由命中日志未写入——记录为空", file=sys.stderr)
        return False
    try:
        target = Path(str(path))
        if target.parent and not target.parent.exists():
            target.parent.mkdir(parents=True, exist_ok=True)
        # ensure_ascii=False 保留中文原样；换行由 json 转义，JSONL 一行一条
        line = json.dumps(record, ensure_ascii=False)
        with open(target, "a", encoding="utf-8") as handle:
            handle.write(line + "\n")
        return True
    except OSError as error:
        # 路径不可建/不可写/磁盘满等：只提示，不打断主流程
        print("提示：路由命中日志写入失败（{}：{}），主流程继续".format(
            type(error).__name__, error), file=sys.stderr)
        return False
    except (TypeError, ValueError) as error:
        # 记录不可序列化：同样是日志侧问题，不波及主流程
        print("提示：路由命中日志序列化失败（{}），主流程继续".format(
            type(error).__name__), file=sys.stderr)
        return False


def append_decision(path, question: str, decision, source: str = "router") -> bool:
    """构造并写入一条路由命中记录（本模块对外的唯一入口）。

    Args:
        path: 日志文件路径（调用方指定）。
        question: 占问句原话。
        decision: RouteDecision 实例或其字典形式。
        source: 调用方标识，"router" 或 "divine"。

    Returns:
        bool: 写入成功返回 True；任何失败返回 False（绝不抛异常）。
    """
    return append_record(path, build_record(question, decision, source))


def main(argv=None) -> int:
    """直接运行本文件时的最小自检入口（正常路径由两个 --log 触发）。

    用法：python3 route_log.py <日志路径> "<占问句>"
    不 import router（避免本文件与路由层形成循环依赖），仅演示记录格式。

    Args:
        argv: 参数列表；None 时取 sys.argv[1:]。

    Returns:
        int: 0 写入成功；2 用法错误或写入失败。
    """
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) < 2:
        print("用法：python3 scripts/route_log.py <日志路径> \"<占问句>\"")
        print("本文件是路由命中日志的记录器（P2-1），由 divine.py / router.py 的 --log 触发。")
        return 2
    log_path, question = args[0], " ".join(args[1:]).strip()
    if not question:
        print("错误：占问句为空", file=sys.stderr)
        return 2
    demo = {
        "mode": "", "domain": "", "cast_method": "", "modules": [],
        "primary": "", "arbitration_required": False, "speed_layer": False,
        "receipt_visible": True,
    }
    if not append_decision(log_path, question, demo, "router"):
        return 2
    print("已写入一条演示记录：{}".format(log_path))
    return 0


if __name__ == "__main__":
    sys.exit(main())
