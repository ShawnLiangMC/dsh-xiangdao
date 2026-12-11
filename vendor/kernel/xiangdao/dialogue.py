"""引导式对话引擎：槽位解析、缺口追问、意图识别。

规则实现，不依赖模型。模型接入后可在此之上做自由文本理解，槽位与追问顺序保持不变。
设计原则：一次只问一个最关键的缺口；能推断的给默认值并说明；用户跳过时明确降级。
"""
from __future__ import annotations

import json
import re
from datetime import date, datetime, timedelta
from pathlib import Path

from .core import skill

SHICHEN_HOUR = {"子": 23, "丑": 1, "寅": 3, "卯": 5, "辰": 7, "巳": 9, "午": 11, "未": 13, "申": 15, "酉": 17, "戌": 19, "亥": 21}
SCENE_KEYWORDS = {
    "静坐": ["静坐", "打坐", "冥想", "禅坐"],
    "阅读": ["阅读", "看书", "读书", "书房"],
    "待客": ["待客", "会客", "客厅", "来客"],
    "礼赠": ["礼赠", "送礼", "礼物", "伴手礼"],
    "节令": ["节令", "节气", "节日", "过年", "中秋", "端午"],
    "卧房": ["卧房", "卧室", "睡觉", "睡前"],
    "办公": ["办公", "办公室", "上班", "工位"],
    "研学": ["研学", "上课", "教学", "课程", "沙龙"],
    "民俗香事": ["民俗", "祭祀", "拜神", "香事", "供香"],
}
TOOL_NAMES = ["香炉", "香灰", "炭", "隔火片", "香盒", "香匙", "香筒"]
AUDIENCE_KEYWORDS = {
    "pregnant": ["孕妇", "怀孕", "孕期", "准妈妈"],
    "infant": ["婴幼儿", "宝宝", "婴儿", "小孩", "儿童"],
    "respiratory": ["呼吸道", "哮喘", "过敏", "鼻炎", "气道"],
}
QUESTION_WORDS = ("？", "?", "吗", "呢", "顺不顺", "好不好", "能不能", "行不行", "成不成", "会不会", "怎么办", "怎么", "什么时候", "何时", "多久", "为什么", "哪")
INTENT_KEYWORDS = {
    "divination": ["起卦", "占一卦", "算一卦", "问卦", "占卜", "摇卦"],
    "date_select": ["择吉", "选日子", "哪天好", "哪天适合", "挑日子"],
    "synastry": ["合盘", "配对", "合不合", "两个人", "我和他", "我和她"],
    "fortune": ["运势", "今天怎么样", "运气", "流年"],
    "incense": ["用香", "点什么香", "香方案", "怎么用香", "推荐香", "香"],
}
CONSENT_WORDS = ["同意", "已阅读", "确认", "知悉", "我同意", "没问题"]
SKIP_WORDS = ["跳过", "不知道", "不清楚", "不填", "没有", "算了"]

CITY_LAT = {
    "澳门": 22.20, "澳门特别行政区": 22.20, "香港": 22.32, "北京": 39.90, "上海": 31.23,
    "广州": 23.13, "深圳": 22.54, "珠海": 22.27, "杭州": 30.27, "成都": 30.57,
    "南京": 32.06, "武汉": 30.59, "西安": 34.34, "重庆": 29.56, "台北": 25.03,
    "高雄": 22.62, "厦门": 24.48, "福州": 26.08, "长沙": 28.23, "青岛": 36.07,
    "天津": 39.12, "沈阳": 41.80, "哈尔滨": 45.80, "昆明": 25.04, "海口": 20.04,
    "宁波": 29.87, "苏州": 31.30, "郑州": 34.75, "济南": 36.65, "合肥": 31.82,
}

_longitudes = None


def longitude_table():
    global _longitudes
    if _longitudes is None:
        path = skill("ziwei") / "data" / "longitudes.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        _longitudes = data.get("entries") or {}
    return _longitudes


def resolve_place(name: str):
    table = longitude_table()
    if name in table:
        return {"city": name, "longitude": float(table[name]), "latitude": CITY_LAT.get(name), "source": "离线经度表"}
    for key, value in table.items():
        if name in key or key in name:
            return {"city": key, "longitude": float(value), "latitude": CITY_LAT.get(key), "source": "离线经度表"}
    return None


def new_slots():
    return {
        "consent": False,
        "birth_datetime": None,
        "time_precision": "minute",
        "timezone": "Asia/Shanghai",
        "longitude": None,
        "latitude": None,
        "birth_place": None,
        "gender": None,
        "calendar": "solar",
        "day_boundary": "early_zi",
        "use_date": None,
        "use_hour": None,
        "scene": None,
        "duration_min": None,
        "tools": [],
        "avoid_materials": [],
        "audience": {},
        "is_minor": False,
        "question": None,
        "intent": None,
        "skipped": [],
    }


def _parse_datetime(text):
    m = re.search(r"(\d{4})\s*[-/年]\s*(\d{1,2})\s*[-/月]\s*(\d{1,2})\s*日?\s*(上午|下午|晚上|凌晨|中午)?\s*(\d{1,2})\s*[:：点时]\s*(\d{1,2})?", text)
    if m:
        year, month, day = int(m.group(1)), int(m.group(2)), int(m.group(3))
        period = m.group(4)
        hour = int(m.group(5))
        minute = int(m.group(6) or 0)
        if minute == 0 and "半" in text[m.end(5):m.end(5) + 3]:
            minute = 30
        if period in ("下午", "晚上") and hour < 12:
            hour += 12
        if period == "凌晨" and hour == 12:
            hour = 0
        return f"{year:04d}-{month:02d}-{day:02d}T{hour:02d}:{minute:02d}:00", "minute"
    m = re.search(r"(\d{4})\s*[-/年]\s*(\d{1,2})\s*[-/月]\s*(\d{1,2})\s*日?", text)
    if m:
        year, month, day = int(m.group(1)), int(m.group(2)), int(m.group(3))
        for name, hour in SHICHEN_HOUR.items():
            if f"{name}时" in text:
                return f"{year:04d}-{month:02d}-{day:02d}T{hour:02d}:00:00", "shichen"
        return f"{year:04d}-{month:02d}-{day:02d}T12:00:00", "unknown"
    for name, hour in SHICHEN_HOUR.items():
        if f"{name}时" in text and re.search(r"(\d{4})", text):
            m2 = re.search(r"(\d{4})\s*[-/年]\s*(\d{1,2})\s*[-/月]\s*(\d{1,2})", text)
            if m2:
                return f"{int(m2.group(1)):04d}-{int(m2.group(2)):02d}-{int(m2.group(3)):02d}T{hour:02d}:00:00", "shichen"
    return None, None


def _parse_use_date(text):
    today = date.today()
    for word, delta in (("今天", 0), ("明天", 1), ("后天", 2), ("大后天", 3)):
        if word in text:
            return (today + timedelta(days=delta)).isoformat()
    m = re.search(r"(\d{4})\s*[-/年]\s*(\d{1,2})\s*[-/月]\s*(\d{1,2})\s*日?", text)
    if m:
        return f"{int(m.group(1)):04d}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"
    m = re.search(r"(\d{1,2})\s*月\s*(\d{1,2})\s*[日号]", text)
    if m:
        return f"{today.year:04d}-{int(m.group(1)):02d}-{int(m.group(2)):02d}"
    return None


def _parse_time_token(text):
    """解析单独出现的时间。返回 (时, 分, 精度) 或 (None, None, 'invalid'/'None')。"""
    m = re.search(r"(上午|下午|晚上|中午|凌晨)?\s*(\d{1,2})\s*[:：]\s*(\d{1,2})", text)
    if m:
        period, hour, minute = m.group(1), int(m.group(2)), int(m.group(3))
        if period in ("下午", "晚上") and hour < 12:
            hour += 12
        if period == "凌晨" and hour == 12:
            hour = 0
        if 0 <= hour <= 23 and 0 <= minute <= 59:
            return hour, minute, "minute"
        return None, None, "invalid"
    m = re.search(r"(上午|下午|晚上|中午|凌晨)?\s*(\d{1,2})\s*点\s*(半|(\d{1,2})\s*分?)?", text)
    if m:
        period, hour = m.group(1), int(m.group(2))
        minute = 30 if m.group(3) == "半" else int(m.group(4) or 0)
        if period in ("下午", "晚上") and hour < 12:
            hour += 12
        if period == "凌晨" and hour == 12:
            hour = 0
        if 0 <= hour <= 23 and 0 <= minute <= 59:
            return hour, minute, "minute"
        return None, None, "invalid"
    for name, hour in SHICHEN_HOUR.items():
        if f"{name}时" in text:
            return hour, 0, "shichen"
    if re.search(r"\d{1,2}\s*[:：点]\s*\d{0,2}", text):
        return None, None, "invalid"
    return None, None, None


def _parse_hour(text):
    for name, hour in SHICHEN_HOUR.items():
        if f"{name}时" in text:
            return hour
    m = re.search(r"(上午|下午|晚上|中午)?\s*(\d{1,2})\s*点", text)
    if m:
        hour = int(m.group(2))
        if m.group(1) in ("下午", "晚上") and hour < 12:
            hour += 12
        return hour
    return None


def parse_message(text: str, slots: dict) -> dict:
    updates = {}
    if any(word in text for word in CONSENT_WORDS):
        updates["consent"] = True
    if any(word in text for word in SKIP_WORDS):
        updates["_skip"] = True

    dt_value, precision = _parse_datetime(text)
    if dt_value and not slots.get("birth_datetime"):
        updates["birth_datetime"] = dt_value
        updates["time_precision"] = precision
    elif slots.get("birth_datetime") and slots.get("time_precision") == "unknown":
        hour, minute, precision = _parse_time_token(text)
        if precision == "invalid":
            updates["_invalid_time"] = True
        elif hour is not None:
            base = slots["birth_datetime"][:11]
            updates["birth_datetime"] = f"{base}{hour:02d}:{minute:02d}:00"
            updates["time_precision"] = precision

    if re.search(r"(我是|性别|属)?\s*女(生|性|孩|士)?", text) and "女" in text:
        updates["gender"] = "女"
    elif "男" in text:
        updates["gender"] = "男"

    place = None
    m = re.search(r"(?:出生地|生于|出生在|在)\s*([\u4e00-\u9fa5]{2,8}?)(?:出生|市|人|$)", text)
    if m:
        place = m.group(1)
    else:
        for name in list(CITY_LAT) + list(longitude_table())[:0]:
            if name in text:
                place = name
                break
    if place:
        resolved = resolve_place(place)
        if resolved:
            updates["birth_place"] = resolved["city"]
            updates["longitude"] = resolved["longitude"]
            if resolved["latitude"]:
                updates["latitude"] = resolved["latitude"]
    m = re.search(r"东?经\s*(\d{2,3}(?:\.\d+)?)", text)
    if m:
        updates["longitude"] = float(m.group(1))
    m = re.search(r"北?纬\s*(\d{1,2}(?:\.\d+)?)", text)
    if m:
        updates["latitude"] = float(m.group(1))

    use_date = _parse_use_date(text)
    if use_date and (slots.get("birth_datetime") or "用香" in text or "点香" in text):
        updates["use_date"] = use_date
    hour = _parse_hour(text)
    if hour is not None and ("用香" in text or "点香" in text or slots.get("use_date")):
        updates["use_hour"] = hour

    for scene, words in SCENE_KEYWORDS.items():
        if any(word in text for word in words):
            updates["scene"] = scene
            break

    mentioned = [name for name in TOOL_NAMES if name in text]
    if mentioned:
        if any(word in text for word in ("只有", "仅有", "就", "只有这些")):
            updates["tools"] = mentioned
        else:
            updates["tools"] = sorted(set(slots.get("tools", [])) | set(mentioned))

    audience = dict(slots.get("audience") or {})
    for key, words in AUDIENCE_KEYWORDS.items():
        if any(word in text for word in words):
            audience[key] = True
    if audience:
        updates["audience"] = audience
    if "未成年" in text:
        updates["is_minor"] = True

    for intent, words in INTENT_KEYWORDS.items():
        if any(word in text for word in words):
            updates["intent"] = intent
            break
    slot_keys = ("birth_datetime", "time_precision", "gender", "birth_place", "scene", "use_date")
    looks_question = any(word in text for word in QUESTION_WORDS)
    if looks_question and len(text.strip()) > 4 and "birth_datetime" not in updates:
        updates["question"] = text.strip()
    elif len(text.strip()) > 6 and not updates.get("intent") and not any(key in updates for key in slot_keys):
        updates["question"] = text.strip()
    elif updates.get("intent") in ("divination", "fortune", "date_select", "synastry"):
        updates["question"] = text.strip()

    return updates


def apply_updates(slots: dict, updates: dict) -> dict:
    for key, value in updates.items():
        if key.startswith("_"):
            continue
        slots[key] = value
    if slots.get("birth_datetime"):
        try:
            birth = datetime.fromisoformat(slots["birth_datetime"])
            age = (datetime.now() - birth).days / 365.25
            if 0 < age < 18:
                slots["is_minor"] = True
        except ValueError:
            pass
    if not slots.get("use_date"):
        slots["use_date"] = date.today().isoformat()
    return slots


OPTIONAL_KEYS = ("birth_time", "gender", "birth_place")


def missing_slots(slots: dict):
    skipped = set(slots.get("skipped") or [])
    missing = []
    if not slots.get("consent"):
        missing.append("consent")
    if not slots.get("birth_datetime"):
        missing.append("birth_datetime")
    elif slots.get("time_precision") == "unknown" and "birth_time" not in skipped:
        missing.append("birth_time")
    if not slots.get("gender") and "gender" not in skipped:
        missing.append("gender")
    if not slots.get("birth_place") and slots.get("longitude") is None and "birth_place" not in skipped:
        missing.append("birth_place")
    if not slots.get("scene"):
        missing.append("scene")
    if not slots.get("intent") and not slots.get("question"):
        missing.append("question")
    return missing


def next_question(slots: dict):
    missing = missing_slots(slots)
    if not missing:
        return None, []
    key = missing[0]
    questions = {
        "consent": ("先说清楚数据怎么处理。出生日期时间、时区、经纬度、性别只在本次会话内使用，不落盘、不入日志，你可以随时让我删除。",
                    "确认后回复「同意」，我就继续。"),
        "birth_datetime": ("我需要你的出生日期和时间。", "写成 1993-05-03 11:55 这样的格式就行，时辰记不准也可以说「只记得是巳时」。"),
        "birth_time": ("你给了日期但没有时间。", "补充几点钟，或说一个时辰（例如巳时）。确实不记得就回「跳过」，八字会按三柱处理。"),
        "gender": ("紫微斗数排盘需要性别。", "回「女」或「男」。不想提供就回「跳过」，紫微这条线会标为不可用。"),
        "birth_place": ("出生地用于真太阳时校正和本命盘。", "说城市名即可，例如「宁波」或「澳门」。不想提供就回「跳过」，按标准经线处理。"),
        "scene": ("你打算在什么场合用香。", "比如静坐、阅读、待客、礼赠、节令、卧房、办公、研学、民俗香事。"),
        "question": ("你想了解什么。", "可以直接说「今天用香怎么安排」，也可以问运势、起卦或挑日子，我会把相关体系一起跑。"),
    }
    lead, detail = questions[key]
    return key, [lead, detail]


def to_request(slots: dict) -> dict:
    return {
        "scene": slots.get("scene") or "静坐",
        "use_date": slots.get("use_date") or date.today().isoformat(),
        "use_hour": slots.get("use_hour"),
        "duration_min": slots.get("duration_min"),
        "available_tools": slots.get("tools") or [],
        "avoid_materials": slots.get("avoid_materials") or [],
        "audience": slots.get("audience") or {},
        "is_minor": bool(slots.get("is_minor")),
        "channel": "public",
        "consent": bool(slots.get("consent")),
        "question": slots.get("question"),
        "intent": slots.get("intent") or "incense",
        "birth": {
            "datetime": slots["birth_datetime"],
            "timezone": slots.get("timezone") or "Asia/Shanghai",
            "longitude": slots.get("longitude"),
            "latitude": slots.get("latitude"),
            "gender": slots.get("gender"),
            "time_precision": slots.get("time_precision") or "minute",
            "day_boundary": slots.get("day_boundary") or "early_zi",
            "calendar": slots.get("calendar") or "solar",
        },
    }


def summarize_slots(slots: dict) -> str:
    parts = []
    if slots.get("birth_datetime"):
        parts.append(f"出生 {slots['birth_datetime'][:16].replace('T', ' ')}")
    if slots.get("gender"):
        parts.append(f"性别 {slots['gender']}")
    if slots.get("birth_place"):
        parts.append(f"出生地 {slots['birth_place']}")
    if slots.get("use_date"):
        parts.append(f"用香日期 {slots['use_date']}")
    if slots.get("scene"):
        parts.append(f"场景 {slots['scene']}")
    if slots.get("tools"):
        parts.append("器具 " + "、".join(slots["tools"]))
    if slots.get("intent"):
        parts.append(f"意图 {slots['intent']}")
    return "；".join(parts) if parts else "还没有可用信息"
