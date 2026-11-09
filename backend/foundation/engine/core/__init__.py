"""core 层：engine 顶层编排——能力注册表（registry）与生命周期（lifecycle）。

- ``registry``：能力面（chat/embedding/rerank）→ provider 层适配器工厂的分发
- ``lifecycle``：startup / shutdown 钩子（Wave1-B AppContainer 接入点）
"""
from foundation.engine.core.registry import (
    Capability,
    CapabilityRegistry,
    UnknownCapabilityError,
    get_capability_registry,
)

__all__ = [
    "Capability",
    "CapabilityRegistry",
    "UnknownCapabilityError",
    "get_capability_registry",
]
