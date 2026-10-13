"""core 层：engine 顶层编排——能力注册表（registry）、目录读取（catalog）、
生命周期（lifecycle）与能力矩阵（capabilities.json）。

- ``registry``：能力面（chat/embedding/rerank）→ provider 层适配器工厂的分发
- ``catalog``：sync_model_catalog 表优先 + 内置 JSON 目录降级（10min TTL）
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
