#!/usr/bin/env python3
"""最小本地节日插件，不推断法定放假。作者：小浣熊肖恩。"""
from __future__ import annotations
from base import Adapter

class LocalFestivalAdapter(Adapter):
    adapter_id = "local-festival"
    FESTIVALS = {"01-01": {"zh-CN": "元旦", "en": "New Year's Day"}, "05-01": {"zh-CN": "劳动节", "en": "Labour Day"}, "10-01": {"zh-CN": "国庆节", "en": "National Day"}}
    def capabilities(self):
        data = super().capabilities(); data["features"] = ["fixed_gregorian_festival_labels"]; data["limitations"] = ["不包含农历节日", "不推断法定放假安排"]; return data
    def query(self, request):
        date = str(request.get("date", "")); label = self.FESTIVALS.get(date[5:]) if len(date) == 10 else None
        return {"status": "ok", "festival": label, "date": date, "holiday_claim": False}
