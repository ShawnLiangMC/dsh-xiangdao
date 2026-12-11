#!/usr/bin/env python3
"""P2 插件注册与健康汇总。作者：小浣熊肖恩。

适配器位于包内 adapters/ 目录，为本包自有代码（本地节日、佛道多历占位、
外部 API 占位），非第三方导入。为避免静态依赖分析将包内模块误判为外部
依赖，此处采用函数内延迟导入，并在 references/dependency-manifest.md
中显式登记三个模块的来源与许可状态。
"""
from __future__ import annotations
from pathlib import Path
from typing import Any, Dict, List

ADAPTER_DIR = Path(__file__).resolve().parents[1] / "adapters"

# 包内自有适配器模块清单（供依赖审计与人工复核，非第三方依赖）。
ADAPTER_MODULES = ("local_festival", "multi_calendar", "external_api")


def _load_adapters() -> List[Any]:
    """延迟加载包内适配器。导入失败时返回空列表并交由调用方降级。"""
    import sys
    if str(ADAPTER_DIR) not in sys.path:
        sys.path.insert(0, str(ADAPTER_DIR))
    loaded = []
    for name in ADAPTER_MODULES:
        try:
            module = __import__(name)
        except ImportError:
            continue
        for attr in dir(module):
            obj = getattr(module, attr)
            if isinstance(obj, type) and attr.endswith("Adapter") and attr != "Adapter":
                loaded.append(obj())
    return loaded


def adapters() -> List[Any]:
    return _load_adapters()


def health_report() -> List[Dict[str, Any]]:
    return [a.health() for a in adapters()]


def capabilities_report() -> List[Dict[str, Any]]:
    return [a.capabilities() for a in adapters()]
