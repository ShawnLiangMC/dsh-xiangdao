#!/usr/bin/env python3
"""反馈台账：把反馈绑定到字段、规则与版本（P2-05）。作者：小浣熊肖恩。

要解决的问题
------------
「用户说这个结论不对」是一句没有落点的话。若不知道它指向哪个 claim_id、
由哪条 rule_id 算出、在哪个引擎版本下产生，那么这条反馈既无法复现，也无法
在修复后确认「真的修好了」。因此本模块把反馈强制约束成可追溯记录：

    缺陷（claim_id + rule_id + 版本三元组）
        → 修复（改规则或引擎）
            → 回归（由 to_regression_case 生成用例骨架）
                → 复验（list_by 按规则捞出历史反馈，确认同类问题已闭环）

设计取舍
--------
1. **拒收不可追溯的反馈。** 缺 claim_id、rule_id 或任一版本号时抛 ValueError，
   并列出全部缺失项，而不是只报第一个。理由：一条无法定位的反馈写进台账，
   等于制造噪声，还会让人误以为「已经记录了」。
2. **类型只允许四类。** calculation（计算）/ expression（表达）/ knowledge（知识）
   / privacy（隐私）。四类对应四种完全不同的修复动作，不分类就无法分派。
3. **台账落在系统临时目录。** 与 cache_store 同口径：包内文件会被上传前审核
   判为冗余，导致包卫生检查失败。可用环境变量 BAZI_FEEDBACK_LEDGER 覆盖。
4. **台账损坏不污染主链路。** 读取时逐行容错，坏行计数后跳过，绝不抛异常——
   反馈台账是辅助设施，不能让它成为线上故障源。

隐私
----
台账只落 version 三元组、claim_id、rule_id 与自由文本 note。
chart_meta 仅取 versions 与 chart_id，**不落姓名、精确出生时间、地址、联系方式**。
"""
import argparse
import json
import os
import pathlib
import tempfile
import uuid
from datetime import datetime, timezone

__all__ = [
    "FEEDBACK_TYPES", "REQUIRED_FIELDS", "TRACE_FIELDS", "VERSION_FIELDS",
    "FeedbackLedger", "default_ledger", "default_ledger_path", "list_by",
    "record", "set_default_path", "to_regression_case",
]

DEFAULT_DIRNAME = "mysticism-bazi-advisor-feedback"
LEDGER_FILENAME = "feedback-ledger.jsonl"
ENV_LEDGER_PATH = "BAZI_FEEDBACK_LEDGER"

#: 反馈四类。取值固定，避免同义标签分裂成两套口径。
FEEDBACK_TYPES = ("calculation", "expression", "knowledge", "privacy")

#: 定位一条反馈所需的全部字段。前四项缺一即失去可追溯性。
TRACE_FIELDS = ("claim_id", "rule_id")

#: 版本三元组：缺任一项都无法判断「在哪个版本下出的问题」。
VERSION_FIELDS = ("engine_version", "report_version", "schema_version")

#: 写入台账的完整字段集合（由 record() 填充，不由调用方直接控制）。
REQUIRED_FIELDS = ("feedback_id", "type", "claim_id", "rule_id",
                   "engine_version", "report_version", "schema_version",
                   "note", "created_at")

#: chart_meta 中允许落盘的白名单字段。其余一律丢弃。
CHART_META_ALLOWED = VERSION_FIELDS + ("chart_id",)

_TYPE_LABELS = {
    "calculation": "计算",
    "expression": "表达",
    "knowledge": "知识",
    "privacy": "隐私",
}


def default_ledger_path():
    """台账默认路径：环境变量优先，否则系统临时目录。绝不落在技能包内。"""
    override = os.environ.get(ENV_LEDGER_PATH)
    if override:
        return pathlib.Path(override).expanduser()
    return pathlib.Path(tempfile.gettempdir()) / DEFAULT_DIRNAME / LEDGER_FILENAME


def _utc_now_iso():
    """当前 UTC 时间，秒级 ISO8601。反馈排序与复现需要稳定时间戳。"""
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _is_blank(value):
    """空值判定：None、空串、纯空白都算缺。省去调用方判断字符串的麻烦。"""
    if value is None:
        return True
    return isinstance(value, str) and not value.strip()


def _missing_reason(field, feedback, chart_meta):
    """构造单个字段的缺失原因，指出应从哪里补。"""
    hint = ""
    if field in CHART_META_ALLOWED:
        hint = "（可由 chart_meta 提供）"
    return "缺少 %s%s：无法定位反馈来源，该反馈被拒收" % (field, hint)


class FeedbackLedger:
    """JSONL 追加式反馈台账。

    特性：
      - 一行一条 JSON，追加写，天然并发友好且不需整文件重写；
      - 写入前做可追溯性校验，不合格反馈拒收；
      - 读取逐行容错，坏行跳过并计数；
      - 惰性建目录，并带 `ensure_outside_package()` 自检。
    """

    def __init__(self, path=None):
        self.path = pathlib.Path(path) if path else default_ledger_path()
        #: 最近一次读取中被判定为损坏的行数，供巡检观测。
        self.corrupt_lines = 0

    # -------------------------------------------------- 路径与自检
    def ensure_outside_package(self):
        """断言台账不在技能包内，防止包卫生检查失败。"""
        pkg = pathlib.Path(__file__).resolve().parents[1]
        try:
            self.path.resolve().relative_to(pkg.resolve())
        except ValueError:
            return True
        raise AssertionError("反馈台账不得位于技能包内：%s" % self.path)

    def ensure_parent(self):
        """确保父目录存在。目录创建失败时向上抛出，由调用方决定是否降级。"""
        self.ensure_outside_package()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        return self.path.parent

    # -------------------------------------------------- 校验
    @staticmethod
    def _sanitize_chart_meta(chart_meta):
        """按白名单抽取 chart_meta，剔除姓名、出生时间、地址等 PII。"""
        if not isinstance(chart_meta, dict):
            return {}
        return {k: chart_meta[k] for k in CHART_META_ALLOWED if k in chart_meta}

    @classmethod
    def _resolve_versions(cls, feedback, chart_meta):
        """解析版本三元组：先取 feedback，再回落到 chart_meta。"""
        resolved, missing = {}, []
        for field in VERSION_FIELDS:
            value = feedback.get(field)
            if _is_blank(value) and isinstance(chart_meta, dict):
                value = chart_meta.get(field)
            if _is_blank(value):
                missing.append(field)
            else:
                resolved[field] = value
        if missing:
            raise ValueError(
                "缺少版本字段 %s：无法判断问题产生于哪个版本，"
                "该反馈被拒收（可由 feedback 或 chart_meta 提供）"
                % ", ".join(missing))
        return resolved

    @classmethod
    def validate(cls, feedback, chart_meta=None):
        """校验反馈是否可追溯，返回补全后的规范记录。

        Args:
            feedback: 待校验反馈。至少含 type、note 与全部可追溯字段。
            chart_meta: 图表上下文，仅用于补齐 versions 与 chart_id。

        Returns:
            dict: 补全 feedback_id / created_at 后的完整记录。

        Raises:
            ValueError: 缺可追溯字段、type 非法或缺 note 时抛出，错误信息
                列出全部问题，不做部分写入。
        """
        if not isinstance(feedback, dict):
            raise ValueError("feedback 必须是对象，收到 %s" % type(feedback).__name__)

        problems = []

        fb_type = feedback.get("type")
        if _is_blank(fb_type):
            problems.append("缺少 type：反馈必须归入四类之一 %s"
                            % ", ".join(FEEDBACK_TYPES))
        elif fb_type not in FEEDBACK_TYPES:
            problems.append("type 非法：%r 不在 %s 内"
                            % (fb_type, ", ".join(FEEDBACK_TYPES)))

        for field in TRACE_FIELDS:
            if _is_blank(feedback.get(field)):
                problems.append(_missing_reason(field, feedback, chart_meta))

        note = feedback.get("note")
        if _is_blank(note):
            problems.append("缺少 note：没有描述的问题无法定位，也无法验证修复效果")

        if problems:
            raise ValueError("；".join(problems))

        record = {k: feedback[k] for k in REQUIRED_FIELDS if k in feedback}
        record["type"] = fb_type
        record["note"] = note
        for field in TRACE_FIELDS:
            record[field] = feedback[field].strip()
        record.update(cls._resolve_versions(feedback, chart_meta))
        record["feedback_id"] = feedback.get("feedback_id") or uuid.uuid4().hex[:12]
        record["created_at"] = feedback.get("created_at") or _utc_now_iso()

        chart_id = cls._sanitize_chart_meta(chart_meta).get("chart_id")
        if _is_blank(chart_id):
            chart_id = feedback.get("chart_id")
        if not _is_blank(chart_id):
            record["chart_id"] = chart_id

        # 调用方附带的额外字段原样保留（如 severity、fix_ref），便于闭环追踪。
        for key, value in feedback.items():
            if key not in record and key not in ("chart_id",):
                record[key] = value
        return record

    # -------------------------------------------------- 读写
    def record(self, feedback, chart_meta=None):
        """写入一条反馈。校验不通过则拒收，不落盘。

        Args:
            feedback: 反馈内容，须含 type、claim_id、rule_id、note。
            chart_meta: 上下文，用于补齐版本三元组与 chart_id。

        Returns:
            dict: 实际落盘的完整记录（含自动生成的 feedback_id）。

        Raises:
            ValueError: 反馈不可追溯。
        """
        payload = self.validate(feedback, chart_meta)
        self.ensure_parent()
        line = json.dumps(payload, ensure_ascii=False, sort_keys=True)
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(line + "\n")
        return payload

    def list_by(self, rule_id=None, type=None):
        """查询台账，可按规则与类型筛选。

        Args:
            rule_id: 规则号精确匹配；None 表示不限。
            type: 反馈类型精确匹配；None 表示不限。

        Returns:
            list[dict]: 命中记录，按写入顺序排列。坏行已跳过。
        """
        self.corrupt_lines = 0
        if not self.path.exists():
            return []
        try:
            raw = self.path.read_text(encoding="utf-8")
        except OSError:
            return []
        rows = []
        for line in raw.splitlines():
            if not line.strip():
                continue
            try:
                item = json.loads(line)
            except ValueError:
                self.corrupt_lines += 1
                continue
            if not isinstance(item, dict):
                self.corrupt_lines += 1
                continue
            if rule_id is not None and item.get("rule_id") != rule_id:
                continue
            if type is not None and item.get("type") != type:
                continue
            rows.append(item)
        return rows

    def to_regression_case(self, fb):
        """把一条反馈转成回归用例骨架。

        刻意**不含断言**：断言必须由人根据「什么算修好了」来填，
        自动生成的断言只会固化当前实现的错误行为。
        这里产出的是一份待填模板，字段齐备但 expect 为空。

        Args:
            fb: 台账中的一条反馈记录。

        Returns:
            dict: 回归用例骨架，`assertions` 为空列表。

        Raises:
            ValueError: fb 缺 feedback_id 或 note，无法成用例。
        """
        if not isinstance(fb, dict):
            raise ValueError("fb 必须是对象，收到 %s" % type(fb).__name__)
        feedback_id = fb.get("feedback_id")
        if _is_blank(feedback_id):
            raise ValueError("缺少 feedback_id：回归用例无法回指来源反馈")
        note = fb.get("note")
        if _is_blank(note):
            raise ValueError("缺少 note：无法据此编写用例描述")

        fb_type = fb.get("type", "unknown")
        label = _TYPE_LABELS.get(fb_type, fb_type)
        chart_id = fb.get("chart_id")
        case_id = "REG-%s-%s" % (feedback_id, fb.get("rule_id", "NA"))

        return {
            "case_id": case_id,
            "title": "[%s] %s" % (label, str(note).strip()),
            "feedback_id": feedback_id,
            "type": fb_type,
            "chart_id": chart_id,
            "target": {
                "claim_id": fb.get("claim_id"),
                "rule_id": fb.get("rule_id"),
            },
            "reproduce": {
                "engine_version": fb.get("engine_version"),
                "report_version": fb.get("report_version"),
                "schema_version": fb.get("schema_version"),
                "chart_id": chart_id,
            },
            "expected": {},
            "assertions": [],
            "todo": [
                "补齐 expected：修复后此处应产出什么结果",
                "补齐 assertions：至少覆盖 rule_id 对应规则的输出",
                "确认 claim_id 在修复后仍然存在或已按设计更名",
            ],
            "note": str(note).strip(),
            "template": True,
            "author": "小浣熊肖恩",
        }

    # -------------------------------------------------- 维护
    def clear(self):
        """清空台账文件，返回删除的记录行数。仅清理自身 path。"""
        if not self.path.exists():
            return 0
        try:
            count = len([x for x in self.path.read_text(encoding="utf-8").splitlines()
                         if x.strip()])
        except OSError:
            count = 0
        try:
            self.path.unlink()
        except OSError:
            return 0
        return count


# 模块级默认台账：首次使用时惰性创建，测试可通过 set_path 隔离。
_DEFAULT_LEDGER = FeedbackLedger()


def default_ledger():
    """返回模块级默认台账实例，供需要读取路径或统计的调用方使用。"""
    return _DEFAULT_LEDGER


def set_default_path(path):
    """重设模块级默认台账路径，供测试隔离使用。"""
    _DEFAULT_LEDGER.path = pathlib.Path(path) if path else default_ledger_path()
    return _DEFAULT_LEDGER


def record(feedback, chart_meta=None):
    """向默认台账写入一条反馈。语义见 `FeedbackLedger.record`。"""
    return _DEFAULT_LEDGER.record(feedback, chart_meta)


def list_by(rule_id=None, type=None):
    """查询默认台账。语义见 `FeedbackLedger.list_by`。"""
    return _DEFAULT_LEDGER.list_by(rule_id=rule_id, type=type)


def to_regression_case(fb):
    """用默认台账把反馈转为回归用例骨架。语义见同名方法。"""
    return _DEFAULT_LEDGER.to_regression_case(fb)


def main():
    parser = argparse.ArgumentParser(description="反馈台账读写")
    parser.add_argument("command", choices=["record", "list", "case", "path"])
    parser.add_argument("--rule-id")
    parser.add_argument("--type", choices=list(FEEDBACK_TYPES))
    parser.add_argument("--feedback-id")
    parser.add_argument("--note")
    parser.add_argument("--claim-id")
    parser.add_argument("--engine-version")
    parser.add_argument("--report-version")
    parser.add_argument("--schema-version")
    parser.add_argument("--chart-meta")
    args = parser.parse_args()

    ledger = FeedbackLedger()
    if args.command == "path":
        print(json.dumps({"path": str(ledger.path)}, ensure_ascii=False, indent=2))
        return

    if args.command == "record":
        chart_meta = {}
        if args.chart_meta:
            chart_meta = json.loads(pathlib.Path(args.chart_meta).read_text(encoding="utf-8"))
        payload = {
            "type": args.type,
            "claim_id": args.claim_id,
            "rule_id": args.rule_id,
            "note": args.note,
            "engine_version": args.engine_version,
            "report_version": args.report_version,
            "schema_version": args.schema_version,
        }
        try:
            saved = ledger.record(payload, chart_meta)
        except ValueError as exc:
            print(json.dumps({"ok": False, "error": str(exc)},
                             ensure_ascii=False, indent=2))
            raise SystemExit(1)
        print(json.dumps({"ok": True, "record": saved},
                         ensure_ascii=False, indent=2))
        return

    if args.command == "list":
        rows = ledger.list_by(rule_id=args.rule_id, type=args.type)
        print(json.dumps({"ok": True, "count": len(rows),
                          "corrupt_lines": ledger.corrupt_lines, "rows": rows},
                         ensure_ascii=False, indent=2))
        return

    matched = [r for r in ledger.list_by()
               if r.get("feedback_id") == args.feedback_id]
    if not matched:
        print(json.dumps({"ok": False, "error": "未找到 feedback_id=%s"
                          % args.feedback_id}, ensure_ascii=False, indent=2))
        raise SystemExit(1)
    print(json.dumps({"ok": True, "case": ledger.to_regression_case(matched[0])},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()