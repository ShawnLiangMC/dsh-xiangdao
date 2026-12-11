"""用香事项择吉：在日期区间内按本产品规则给候选日排序。

黄历包九类事项中无用香类，且事项本体在包内硬编码，因此不改包，改为逐日取日查字段后按本产品规则评分。
评分为传统偏好匹配度，不代表传统吉凶或现实结果。
"""
from __future__ import annotations

from datetime import date, timedelta

from .adapters import almanac_line

YI_WEIGHTS = {"祭祀": 15, "祈福": 15, "安香": 20, "沐浴": 8, "扫舍": 5, "解除": 5, "会友": 5}
ZHIXING_BONUS = {"开": 8, "成": 8, "定": 8, "执": 8, "破": -12, "危": -12, "闭": -12}
MAX_DAYS = 60
_cache = {}


def _fields_for(day: str, timezone: str):
    key = (day, timezone)
    if key in _cache:
        return _cache[key]
    env = almanac_line(day, timezone)
    fields = ((env.payload.get("evidence") or {}).get("rich_fields") or {}).get("fields") or {}
    evidence = env.payload.get("evidence") or {}
    _cache[key] = (env.status, fields, evidence)
    return _cache[key]


def _value(field):
    if isinstance(field, dict):
        return field.get("value") or field.get("name")
    return field


def score_day(fields: dict, user_animal: str | None):
    score = 50
    reasons = []
    yi = [str(x) for x in ((fields.get("yi") or {}).get("items") or [])]
    ji = [str(x) for x in ((fields.get("ji") or {}).get("items") or [])]
    for term, weight in YI_WEIGHTS.items():
        if term in yi:
            score += weight
            reasons.append(f"宜{term}（+{weight}）")
    if "诸事不宜" in ji:
        score -= 30
        reasons.append("忌诸事不宜（-30）")
    tian = _value(fields.get("tianShenType"))
    if isinstance(tian, str) and "黄道" in tian:
        score += 10
        reasons.append("值神黄道（+10）")
    elif isinstance(tian, str) and "黑道" in tian:
        score -= 10
        reasons.append("值神黑道（-10）")
    zhi = _value(fields.get("zhiXing"))
    if zhi in ZHIXING_BONUS:
        score += ZHIXING_BONUS[zhi]
        reasons.append(f"建除{zhi}（{ZHIXING_BONUS[zhi]:+d}）")
    ji_shen = len((fields.get("jiShen") or {}).get("items") or [])
    xiong_sha = len((fields.get("xiongSha") or {}).get("items") or [])
    delta = max(-10, min(10, ji_shen - xiong_sha))
    if delta:
        score += delta
        reasons.append(f"吉神{ji_shen}、凶煞{xiong_sha}（{delta:+d}）")
    chong = fields.get("chongSha") or {}
    if user_animal and isinstance(chong, dict) and chong.get("shengXiao") == user_animal:
        score -= 10
        reasons.append(f"冲煞与生肖{user_animal}相冲（-10）")
    return max(0, min(100, score)), reasons


def recommendation(score: int) -> str:
    if score >= 80:
        return "highly_recommended"
    if score >= 60:
        return "recommended"
    if score >= 40:
        return "acceptable"
    return "not_recommended"


def select_dates(start: str, end: str, timezone: str = "Asia/Shanghai", user_animal: str | None = None, exclude_weekdays=()):
    d0 = date.fromisoformat(start)
    d1 = date.fromisoformat(end)
    if d1 < d0:
        return {"status": "invalid", "errors": ["结束日期早于开始日期"]}
    days = (d1 - d0).days + 1
    if days > MAX_DAYS:
        return {"status": "invalid", "errors": [f"区间超过 {MAX_DAYS} 天，请缩短范围"]}
    candidates = []
    rejected = []
    for offset in range(days):
        day = (d0 + timedelta(days=offset)).isoformat()
        if date.fromisoformat(day).weekday() in set(exclude_weekdays):
            rejected.append({"date": day, "reasons": ["用户排除的星期"]})
            continue
        status, fields, evidence = _fields_for(day, timezone)
        if status not in ("ok", "degraded"):
            rejected.append({"date": day, "reasons": ["历法线索不可用"]})
            continue
        score, reasons = score_day(fields, user_animal)
        candidates.append({
            "date": day,
            "score": score,
            "recommendation": recommendation(score),
            "reasons": reasons,
            "yi": (fields.get("yi") or {}).get("items") or [],
            "ji": (fields.get("ji") or {}).get("items") or [],
            "zhiXing": _value(fields.get("zhiXing")),
            "tianShenType": _value(fields.get("tianShenType")),
            "ganzhi": (evidence.get("ganzhi") or {}).get("day"),
        })
    candidates.sort(key=lambda c: (-c["score"], c["date"]))
    for index, item in enumerate(candidates, start=1):
        item["rank"] = index
    return {
        "status": "ok" if candidates else "no_candidate",
        "range": {"start": start, "end": end, "days": days},
        "candidates": candidates,
        "rejected": rejected,
        "top_recommendation": candidates[0]["recommendation"] if candidates else "not_recommended",
        "level": "L3",
        "source": "本产品自建评分规则；黄历字段来自内嵌历法内核",
        "note": "分数只表示当前输入下的传统偏好匹配度，不代表传统吉凶或现实结果；现实条件优先",
    }
