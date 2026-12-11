#!/usr/bin/env python3
"""外部 API 默认关闭占位插件，不执行网络请求。作者：小浣熊肖恩。"""
from base import Adapter
class ExternalAPIAdapter(Adapter):
    adapter_id = "external-api"
    network_required = True
    def capabilities(self):
        data = super().capabilities(); data["enabled_by_default"] = False; data["features"] = ["optional_cross_validation"]; return data
    def health(self): return {"status": "disabled", "adapter_id": self.adapter_id, "network_request_made": False}
    def query(self, request): return self.fallback("外部 API 插件默认关闭，且本实现不执行网络请求")
