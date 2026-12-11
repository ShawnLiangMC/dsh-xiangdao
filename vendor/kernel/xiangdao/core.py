"""核心数据形状与基础设施：技能包路径、子进程封装、时间校准、线索信封、内容加载。

数据形状先于逻辑：所有线索统一进 LineEnvelope，所有内容来自 content/ 下的三份 JSON。
"""
from __future__ import annotations

import json
import math
import os
import re
import subprocess
import sys
import time
from dataclasses import dataclass, field, asdict
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

SKILL_DIRS = {
    "bazi": "mysticism-bazi-advisor",
    "ziwei": "ziwei-doushu",
    "almanac": "mysticism-lunar-almanac-professional",
    "zodiac": "mysticism-zodiac-fortune",
    "yijing": "mysticism-yijing-divination",
    "scent": "scent-of-china",
}

NOMINAL_MERIDIAN = {
    "Asia/Shanghai": 120.0,
    "Asia/Hong_Kong": 120.0,
    "Asia/Macau": 120.0,
    "Asia/Taipei": 120.0,
    "Asia/Tokyo": 135.0,
    "Asia/Seoul": 135.0,
    "Asia/Singapore": 105.0,
    "UTC": 0.0,
    "Europe/London": 0.0,
    "America/New_York": -75.0,
    "America/Los_Angeles": -120.0,
}

MERIDIANS = ("肝", "心", "脾", "胃", "肺", "肾", "大肠", "小肠", "膀胱", "胆", "三焦", "心包")
TASTES = ("辛", "苦", "甘", "酸", "咸")
NATURE_TOKENS = ("微寒", "微温", "寒", "凉", "温", "热", "平")


VENDOR_SKILLS = Path(__file__).resolve().parent.parent / "vendor" / "skills"


def skills_root() -> Path:
    root = os.environ.get("XIANGDAO_SKILLS_ROOT")
    if root:
        return Path(root)
    if VENDOR_SKILLS.is_dir():
        return VENDOR_SKILLS
    raise RuntimeError("未找到技能包：请设置 XIANGDAO_SKILLS_ROOT，或使用包内 vendor/skills")


def skill(name: str) -> Path:
    return skills_root() / SKILL_DIRS[name]


def content_dir() -> Path:
    return Path(__file__).resolve().parent.parent / "content"


def run_json(args, cwd, stdin_text=None, timeout=8.0, executable=None):
    """跑一个只读子进程并解析 JSON stdout。返回 (ok, data_or_error, elapsed_ms)。"""
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    t0 = time.time()
    try:
        proc = subprocess.run(
            [executable or sys.executable, *[str(a) for a in args]],
            cwd=str(cwd),
            env=env,
            input=stdin_text,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        return False, {"code": "E_TIMEOUT", "message": f"超过 {timeout} 秒未返回"}, int((time.time() - t0) * 1000)
    elapsed = int((time.time() - t0) * 1000)
    if proc.returncode != 0:
        return False, {"code": "E_EXIT", "message": (proc.stderr or proc.stdout)[-400:], "rc": proc.returncode}, elapsed
    try:
        return True, json.loads(proc.stdout), elapsed
    except json.JSONDecodeError:
        return False, {"code": "E_JSON", "message": proc.stdout[-400:]}, elapsed


def run_python_snippet(snippet, cwd, timeout=8.0):
    return run_json(["-c", snippet], cwd=cwd, timeout=timeout)


def run_node_json(args, cwd, timeout=12.0):
    return run_json(args, cwd=cwd, timeout=timeout, executable=os.environ.get("BOX_AGENT_NODE", "node"))


@dataclass
class Calibration:
    clock: str
    timezone: str
    longitude: float | None
    standard_meridian: float
    longitude_correction_minutes: float
    equation_of_time_minutes: float
    total_correction_minutes: float
    true_solar: str
    day_boundary: str
    applied: bool
    notes: list = field(default_factory=list)

    def to_dict(self):
        return asdict(self)


def nominal_meridian(tz: str, moment: datetime) -> float:
    if tz in NOMINAL_MERIDIAN:
        return NOMINAL_MERIDIAN[tz]
    jan = moment.replace(month=1, day=1)
    offset = jan.astimezone(ZoneInfo(tz)).utcoffset() or timedelta(0)
    return 15.0 * round(offset.total_seconds() / 3600)


def equation_of_time_minutes(moment: datetime) -> float:
    day = moment.timetuple().tm_yday
    b = 2 * math.pi * (day - 1) / 365.0
    return 229.18 * (
        0.000075
        + 0.001868 * math.cos(b)
        - 0.032077 * math.sin(b)
        - 0.014615 * math.cos(2 * b)
        - 0.040849 * math.sin(2 * b)
    )


def calibrate(clock_iso: str, timezone: str, longitude: float | None, day_boundary: str = "early_zi") -> Calibration:
    moment = datetime.fromisoformat(clock_iso)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=ZoneInfo(timezone))
    else:
        moment = moment.astimezone(ZoneInfo(timezone))
    std = nominal_meridian(timezone, moment)
    eot = equation_of_time_minutes(moment)
    notes = []
    if longitude is None:
        notes.append("未提供经度，按标准经线计算，不做经度校正")
        lon_corr = 0.0
        applied = False
    else:
        lon_corr = 4.0 * (longitude - std)
        applied = True
    total = lon_corr + eot
    true_solar = moment + timedelta(minutes=total)
    if moment.hour == 23:
        notes.append("出生时间落在 23 时，日界口径敏感，请确认早子或晚子")
    if day_boundary not in ("early_zi", "late_zi"):
        notes.append(f"日界口径 {day_boundary} 非标准取值，按早子处理")
        day_boundary = "early_zi"
    return Calibration(
        clock=moment.isoformat(),
        timezone=timezone,
        longitude=longitude,
        standard_meridian=std,
        longitude_correction_minutes=round(lon_corr, 3),
        equation_of_time_minutes=round(eot, 3),
        total_correction_minutes=round(total, 3),
        true_solar=true_solar.isoformat(),
        day_boundary=day_boundary,
        applied=applied,
        notes=notes,
    )


@dataclass
class LineEnvelope:
    line: str
    status: str
    engine: dict = field(default_factory=dict)
    caliber: dict = field(default_factory=dict)
    payload: dict = field(default_factory=dict)
    facts: list = field(default_factory=list)
    traditional: list = field(default_factory=list)
    conflicts: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    error: dict | None = None
    elapsed_ms: int = 0

    def to_dict(self):
        return asdict(self)


def fact(field_path: str, value, level: str, source: str, note: str = ""):
    return {"field": field_path, "value": value, "level": level, "source": source, "note": note}


def parse_material(row: dict) -> dict:
    name = row.get("香材", "").strip()
    sx = row.get("性味归经", "")
    head, _, tail = sx.partition("；")
    tastes = [t for t in TASTES if t in head]
    nature = next((n for n in NATURE_TOKENS if n in head), None)
    meridians = []
    if tail:
        seg = tail.replace("归经未载", "").replace("归", "")
        meridians = [m.strip() for m in re.split(r"[、,，]", seg) if m.strip() in MERIDIANS]
    roles = [r for r in ("君", "臣", "佐", "使") if r in row.get("香方角色", "")]
    ratio = None
    m = re.search(r"(\d+)%—(\d+)%", row.get("常用占比", ""))
    if m:
        ratio = [int(m.group(1)) / 100, int(m.group(2)) / 100]
    return {
        "name": name,
        "tastes": tastes,
        "nature": nature,
        "meridians": meridians,
        "roles": roles,
        "role_text": row.get("香方角色", ""),
        "ratio": ratio,
        "taboo": row.get("禁忌与边界", ""),
        "substitutes": row.get("同类替代", ""),
        "section": row.get("_section", ""),
        "source": row.get("_source", ""),
        "level": "L1",
        "parse_note": "" if nature else "性味未能解析出寒热属性",
    }


class Content:
    def __init__(self):
        base = content_dir()
        self.extracted = json.loads((base / "extracted.json").read_text(encoding="utf-8"))
        self.library = json.loads((base / "library.json").read_text(encoding="utf-8"))
        self.rules = json.loads((base / "rules.json").read_text(encoding="utf-8"))
        self.materials = [parse_material(r) for r in self.extracted.get("materials", [])]
        self.restricted = self.extracted.get("materials_restricted", [])
        self._material_by_name = {m["name"]: m for m in self.materials}

    def material(self, name):
        return self._material_by_name.get(name)

    def scene_row(self, canonical_scene):
        for row in self.extracted.get("scene_intensity", []):
            if row.get("场景") == canonical_scene:
                return row
        return None

    def season_row(self, season):
        for row in self.extracted.get("seasons", []):
            if row.get("季") == season:
                return row
        return None

    def spec_rows(self):
        return self.extracted.get("form_specs", [])

    def tools_for_form(self, form):
        return [t for t in self.library["tools"] if form in t.get("forms", []) and t.get("status") == "ok"]

    def required_tools_for_form(self, form):
        out = []
        for t in self.tools_for_form(form):
            if t.get("required_forms"):
                if form in t["required_forms"]:
                    out.append(t)
            elif t["necessity"] == "required":
                out.append(t)
        return out

    def tool_satisfied(self, tool, available):
        names = {tool["name"]} | set(tool.get("alternatives", []))
        return bool(names & set(available))

    def gap_tools(self):
        return [t for t in self.library["tools"] if t.get("status") == "gap"]

    def flow(self, form):
        return self.library["flows"].get(form)

    def canonical_scene(self, scene):
        scenes = self.library["scenes"]
        if scene in scenes["canonical"]:
            return scene, None
        mapped = scenes["aliases"].get(scene)
        if mapped:
            return mapped, f"场景别名 {scene} 映射到 {mapped}（{scenes['alias_level']}，待校准）"
        return None, f"未知场景 {scene}"
