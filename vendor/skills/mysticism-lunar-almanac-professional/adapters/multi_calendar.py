#!/usr/bin/env python3
"""佛道多历占位插件；无审校数据时明确不可用。作者：小浣熊肖恩。"""
from base import Adapter
class MultiCalendarAdapter(Adapter):
    adapter_id = "multi-calendar"
    def capabilities(self):
        data = super().capabilities(); data["features"] = []; data["limitations"] = ["未配置经审核的佛历/道历数据"]; return data
    def health(self): return {"status": "unavailable", "adapter_id": self.adapter_id, "reason": "无经审核数据"}
    def query(self, request): return self.fallback("未配置经审核的佛历/道历数据")
