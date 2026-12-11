"""多语种视图：把方案里的结构化名称与固定文案换成目标语言。

只翻译结构化名称与固定文案，不翻译模型或规则生成的自由叙述，避免初稿术语表被误用为已审译文。
译文一律附中文原词，术语表状态为 draft_pending_review。
"""
from __future__ import annotations

import json

from .core import content_dir

SUPPORTED = ("zh", "pt", "es")


def load_glossary():
    return json.loads((content_dir() / "i18n.json").read_text(encoding="utf-8"))


def _name(table: dict, key: str, lang: str):
    if lang == "zh" or key not in table.get(lang, {}):
        return key
    return f"{table[lang][key]}（{key}）"


def translate_plan(plan: dict, lang: str) -> dict:
    if lang not in SUPPORTED:
        raise ValueError(f"不支持的语言 {lang}，可选 {SUPPORTED}")
    if lang == "zh":
        return plan
    glossary = load_glossary()
    labels = glossary["labels"][lang]
    view = json.loads(json.dumps(plan, ensure_ascii=False))
    view["lang"] = lang
    view["translation_status"] = "draft_pending_review"
    view["input_summary"]["canonical_scene"] = _name(glossary["scenes"], plan["input_summary"]["canonical_scene"], lang)
    view["form"]["name"] = _name(glossary["forms"], plan["form"]["name"], lang)
    for m in view["materials"]:
        m["role"] = _name(glossary["roles"], m["role"], lang)
        m["name"] = _name(glossary["materials"], m["name"], lang)
    for s in view["flow"]["steps"]:
        s["name"] = _name(glossary["steps"], s["name"], lang)
    view["labels"] = labels
    view["disclaimers"] = [glossary["disclaimers"][lang]["general"], glossary["disclaimers"][lang]["traditional"]]
    view["safety_note"] = glossary["disclaimers"][lang]["safety"]
    banned = glossary["banned_words"].get(lang, [])
    hits = [w for w in banned if w in json.dumps(view, ensure_ascii=False).lower()]
    view["translation_gate"] = {"passed": not hits, "hits": hits}
    return view
