#!/usr/bin/env python3
"""上传前只读审核；不删除文件。作者：小浣熊肖恩。

1.2.0 增强：审核五类内容（冗余文件、敏感信息、品牌词、未引用资源、
与功能无关杂物），并检查命名规范与版本控制残留。只读，不执行删除。
"""
from __future__ import annotations
import json, re
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
FORBIDDEN = {".DS_Store", ".git", "__pycache__", ".pytest_cache", ".env", "id_rsa",
             ".gitignore", "credentials.json", ".npmrc", "Thumbs.db"}
JUNK_SUFFIXES = {".log", ".tmp", ".bak", ".swp", ".pyc", ".orig", ".rej"}
TEXT = {".md", ".json", ".yaml", ".yml", ".py", ".txt", ".html", ".csv", ".ics", ".mjs", ".css", ".sh"}
SELF = {"pre_upload_audit.py", "validate_package.py"}
PATTERNS = {
    "absolute_path": re.compile(r"/Users/[^/\s]+|[A-Za-z]:\\Users\\[^\\\s]+"),
    "credential": re.compile(r"(?i)(?:api[_-]?key|access[_-]?token|password|private[_-]?key|secret)\s*[:=]\s*['\"][^'\"]+"),
    "hostname_or_user": re.compile(r"(?i)\b(?:localhost\.(?!com)|/home/[a-z0-9_-]+/|[A-Za-z]:\\Users\\[a-z0-9_-]+\\)"),
    "brand_word": re.compile(r"work[\s_-]?buddy|code[\s_-]?buddy", re.I),
}
# 命名规范：文件名只允许小写字母、数字、连字符、下划线、点。
NAME_PATTERN = re.compile(r"^[A-Za-z0-9._-]+$")
# 判定为与功能无关的杂物：常见个人文件后缀。
IRRELEVANT_SUFFIXES = {".mp3", ".mp4", ".mov", ".avi", ".zip", ".tar", ".gz", ".dmg", ".exe", ".dll", ".so", ".dylib"}
ALLOWED_TOP_DIRS = {"adapters", "assets", "examples", "governance", "knowledge", "playbooks",
                    "qa", "references", "schemas", "scripts", "templates", "tests", "vendor"}
ALLOWED_TOP_FILES = {"SKILL.md", "README.md", "CHANGELOG.md", "LICENSE", "AGENTS.md",
                     "THIRD_PARTY_NOTICES.md", "_meta.json", "package.json", "SKILL_MANIFEST.json"}

def audit():
    findings=[]
    # 建立全包可读文本集合，用于未引用资源判定。
    readable_text: dict[str, str] = {}
    for p in ROOT.rglob("*"):
        if p.is_file() and p.suffix.lower() in TEXT:
            try:
                readable_text[p.relative_to(ROOT).as_posix()] = p.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
    for p in sorted(ROOT.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(ROOT).as_posix()
        parts = rel.split("/")
        # 第一类：冗余与污染文件
        if p.name in FORBIDDEN or p.suffix.lower() in JUNK_SUFFIXES:
            findings.append({"path": rel, "category": "redundant_or_pollution", "reason": "缓存、日志、临时、版本控制或敏感文件，上传包禁止"})
        # 第四类：无关杂物
        if p.suffix.lower() in IRRELEVANT_SUFFIXES:
            findings.append({"path": rel, "category": "irrelevant_asset", "reason": "与技能功能无关的二进制或归档文件"})
        # 目录结构与命名规范
        top = parts[0]
        if len(parts) == 1 and top not in ALLOWED_TOP_FILES and not NAME_PATTERN.match(top):
            findings.append({"path": rel, "category": "naming_convention", "reason": "顶层文件名不符合命名规范"})
        if len(parts) > 1 and top not in ALLOWED_TOP_DIRS:
            findings.append({"path": rel, "category": "directory_structure", "reason": f"顶层目录 {top} 不在约定目录清单内"})
        if not NAME_PATTERN.match(p.name):
            findings.append({"path": rel, "category": "naming_convention", "reason": "文件名含空格或特殊字符"})
        # 第二、三类：文本内容检查
        if p.suffix.lower() in TEXT and p.name not in SELF:
            text = readable_text.get(rel, "")
            for name, pat in PATTERNS.items():
                if pat.search(text):
                    reason = {
                        "absolute_path": "含本机绝对路径，需改为相对路径或占位符",
                        "credential": "疑似凭据或密钥",
                        "hostname_or_user": "含主机名或用户名，需脱敏",
                        "brand_word": "含宿主产品品牌词，需替换为中性占位",
                    }[name]
                    findings.append({"path": rel, "category": name, "reason": reason})
    # 第五类：未引用资源（排除 vendor 第三方与自身文件）
    for rel, text in sorted(readable_text.items()):
        if rel.startswith("vendor/"):
            continue
        if Path(rel).name in {"SKILL.md", "README.md", "CHANGELOG.md", "LICENSE", "AGENTS.md",
                              "THIRD_PARTY_NOTICES.md", "_meta.json", "package.json",
                              "knowledge-entry.schema.json", "request.schema.json", "result.schema.json"}:
            continue
        if Path(rel).name in SELF:
            continue
        stem = Path(rel).stem
        if stem in {"README", "CHANGELOG", "LICENSE"}:
            continue
        referenced = any(stem in body for body in readable_text.values() if body is not text)
        referenced = referenced or rel in readable_text.get("SKILL.md", "")
        if not referenced:
            findings.append({"path": rel, "category": "unreferenced_asset", "reason": "全包内未见其他文件引用，需确认是否应随包分发"})
    return sorted(findings, key=lambda x: (x["category"], x["path"]))

def main():
    findings = audit()
    result = {
        "skill": "mysticism-lunar-almanac-professional",
        "version": (ROOT / "_meta.json").exists() and json.loads((ROOT / "_meta.json").read_text(encoding="utf-8")).get("version"),
        "author": "小浣熊肖恩",
        "check_categories": ["冗余文件", "敏感信息", "品牌词与命名规范", "未引用资源", "无关杂物", "目录结构"],
        "findings": findings,
        "cleanup_executed": False,
        "note": "本脚本只审核，不执行删除。",
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 1 if findings else 0

if __name__ == "__main__":
    raise SystemExit(main())
