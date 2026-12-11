#!/usr/bin/env python3
"""P1 技能包静态校验器。作者：小浣熊肖恩。"""
from __future__ import annotations

import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
REQUIRED = [
    "SKILL.md", "README.md", "_meta.json", "CHANGELOG.md", "LICENSE",
    "references/source-map.md", "references/methodology.md", "references/safety-boundaries.md",
    "references/output-contract.md", "playbooks/daily-query.md", "playbooks/date-selection.md",
    "schemas/request.schema.json", "schemas/result.schema.json", "scripts/almanac_core.py",
    "scripts/validate_package.py", "tests/test_p0.py", "qa/p0-acceptance.md",
    "qa/p0-changes.md", "qa/p0-impact.md", "qa/p0-rollback.md",
    "knowledge/activities.yaml", "knowledge/glossary.yaml", "scripts/decision_engine.py",
    "scripts/renderers.py", "playbooks/explain-decision.md", "references/compatibility.md",
    "templates/quick-answer.md", "templates/date-ranking.md", "tests/test_p1.py",
    "qa/p1-acceptance.md", "qa/p1-changes.md", "qa/p1-impact.md", "qa/p1-rollback.md",
    "knowledge/i18n.yaml", "knowledge/extension-pack-spec.md",
    "adapters/base.py", "adapters/local_festival.py", "adapters/multi_calendar.py", "adapters/external_api.py",
    "scripts/exporters.py", "scripts/plugin_registry.py", "scripts/pre_upload_audit.py",
    "references/plugin-contract.md", "governance/knowledge-governance.md",
    "tests/test_p2.py", "tests/triggers.md", "qa/prd-implementation-audit.md", "qa/release-gate.md",
    "qa/p2-acceptance.md", "qa/p2-changes.md", "qa/p2-impact.md", "qa/p2-rollback.md",
    "THIRD_PARTY_NOTICES.md", "scripts/calendar_engines.py", "tests/test_professional_calendar.py",
    "knowledge/authoritative-baseline.json", "qa/usability-test-protocol.md",
    "qa/independent-review-template.md", "qa/formal-readiness-status.md",
    "governance/anonymous-quality-metrics.md", "vendor/calendar-engine.mjs",
    # 1.2.0 新增资产：富字段层、时辰层、子类型、术语库、双列对照、分享卡
    "scripts/hour_engine.py", "templates/candidate-comparison.md",
    "templates/term-glossary-card.md", "templates/share-card.html",
    "tests/test_rich_fields.py", "tests/test_hour_engine.py",
    "references/field-catalog.md", "playbooks/term-glossary.md",
    "qa/second-engine-evaluation.md", "qa/usability-test-results.json",
]
# 可选第二内核：仅存在于开发工作区，不进入分发包；存在时校验，未存在时不阻断。
OPTIONAL = [
    "vendor/optional-lao-huangli/huangli_calc.py",
]
TEXT_SUFFIXES = {".md", ".json", ".py", ".txt", ".yaml", ".yml"}
ABSOLUTE_PATTERNS = [
    re.compile(r"/Users/[^/\s]+"), re.compile(r"[A-Za-z]:\\\\Users\\\\[^\\\s]+"),
    re.compile(r"(?:api[_-]?key|access[_-]?token|secret|password)\s*[:=]\s*['\"][^'\"]+", re.I),
]
FORBIDDEN_NAMES = {".env", "id_rsa", "credentials.json", ".DS_Store"}
# 品牌中立：全包禁止出现宿主产品名及其大小写、空格、连字符变体。
BRAND_PATTERNS = [
    re.compile(r"work[\s_-]?buddy", re.I),
    re.compile(r"code[\s_-]?buddy", re.I),
    re.compile(r"\.codebuddy-plugin", re.I),
]


def validate() -> list[str]:
    errors: list[str] = []
    for rel in REQUIRED:
        path = ROOT / rel
        if not path.is_file() or path.stat().st_size == 0:
            errors.append(f"缺失或为空：{rel}")
    for rel in ("_meta.json", "schemas/request.schema.json", "schemas/result.schema.json"):
        try:
            json.loads((ROOT / rel).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            errors.append(f"JSON 无效：{rel}: {exc}")
    skill = (ROOT / "SKILL.md").read_text(encoding="utf-8") if (ROOT / "SKILL.md").exists() else ""
    if not skill.startswith("---\n") or "name: mysticism-lunar-almanac-professional" not in skill:
        errors.append("SKILL.md front matter 缺失或 slug 不正确")
    if "小浣熊肖恩" not in skill:
        errors.append("SKILL.md 缺少署名")
    activities = (ROOT / "knowledge/activities.yaml").read_text(encoding="utf-8") if (ROOT / "knowledge/activities.yaml").exists() else ""
    if activities.count("  - id:") < 9:
        errors.append("事项本体不足九类")
    for token in ("required_inputs:", "hard_constraints:", "soft_preferences:", "aliases:"):
        if activities.count(token) < 9:
            errors.append(f"事项本体缺少结构字段：{token}")
    meta = json.loads((ROOT / "_meta.json").read_text(encoding="utf-8")) if (ROOT / "_meta.json").exists() else {}
    if meta.get("version") != "1.2.0" or meta.get("author") != "小浣熊肖恩":
        errors.append("专业版版本或作者元数据不正确")
    for marker in ("version: 1.2.0", "author: 小浣熊肖恩", "adapters/", "governance/knowledge-governance.md"):
        if marker not in skill:
            errors.append(f"SKILL.md 缺少发布级标记：{marker}")
    baseline = json.loads((ROOT / "knowledge/authoritative-baseline.json").read_text(encoding="utf-8")) if (ROOT / "knowledge/authoritative-baseline.json").exists() else {}
    if len(baseline.get("rich_field_cases", [])) < 10:
        errors.append("富字段工程基准不足十条")
    glossary = (ROOT / "knowledge/glossary.yaml").read_text(encoding="utf-8") if (ROOT / "knowledge/glossary.yaml").exists() else ""
    if glossary.count("  - id:") < 30:
        errors.append("术语白话库不足三十条")
    activities = (ROOT / "knowledge/activities.yaml").read_text(encoding="utf-8") if (ROOT / "knowledge/activities.yaml").exists() else ""
    if activities.count("    - id:") < 9 and "subtypes:" not in activities:
        errors.append("事项本体缺少子类型结构（subtypes）")
    for path in ROOT.rglob("*"):
        rel = path.relative_to(ROOT).as_posix()
        if path.name in FORBIDDEN_NAMES:
            errors.append(f"发现敏感/污染文件：{rel}")
        if path.is_file() and path.suffix in TEXT_SUFFIXES:
            if path.name in {"validate_package.py", "pre_upload_audit.py"}:
                continue
            try:
                text = path.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                errors.append(f"非 UTF-8 文本：{rel}")
                continue
            for pattern in ABSOLUTE_PATTERNS:
                if pattern.search(text):
                    errors.append(f"疑似绝对路径或敏感信息：{rel}")
            for pattern in BRAND_PATTERNS:
                if pattern.search(text):
                    errors.append(f"发现品牌词残留：{rel}")
                    break
    for rel in OPTIONAL:
        path = ROOT / rel
        if path.is_file() and path.stat().st_size == 0:
            errors.append(f"可选资产存在但为空：{rel}")
    return errors


def main() -> int:
    errors = validate()
    if errors:
        print("Professional package validation: FAIL")
        for item in errors:
            print(f"- {item}")
        return 1
    print(f"Professional package validation: PASS ({len(REQUIRED)} required files)")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
