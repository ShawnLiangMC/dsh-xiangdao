#!/usr/bin/env python3
"""插件 Adapter 基础契约。作者：小浣熊肖恩。"""
from __future__ import annotations
from typing import Any, Dict

class Adapter:
    adapter_id = "base"
    version = "1.0.0"
    network_required = False
    def capabilities(self) -> Dict[str, Any]:
        return {"adapter_id": self.adapter_id, "version": self.version, "features": [], "network_required": self.network_required}
    def health(self) -> Dict[str, Any]:
        return {"status": "available", "adapter_id": self.adapter_id}
    def query(self, request: Dict[str, Any]) -> Dict[str, Any]:
        raise NotImplementedError
    def provenance(self) -> Dict[str, Any]:
        return {"adapter_id": self.adapter_id, "version": self.version, "author": "小浣熊肖恩"}
    def fallback(self, reason: str) -> Dict[str, Any]:
        return {"status": "degraded", "adapter_id": self.adapter_id, "reason": reason, "core_affected": False}
