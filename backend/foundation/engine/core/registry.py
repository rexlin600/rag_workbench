"""能力注册表（capability registry）：engine 顶层的能力分发入口。

把「能力面」（chat / embedding / rerank）映射到 provider 层各适配器工厂：
业务层（含 gateway.local）按能力名取适配器，不感知具体厂商、协议与传输。
能力矩阵的静态描述见同目录 ``capabilities.json``（经 :func:`describe` 读取）。

provider 身份/协议/运行时预算的细粒度查询仍走
``foundation.engine.provider.registry.ModelProviderRegistry``（provider 层注册表）；
本表只做能力级分发，是两者的分层边界。
"""
from __future__ import annotations

import json
import threading
from enum import Enum
from pathlib import Path
from typing import Any, Callable

_CAPABILITIES_JSON = Path(__file__).resolve().parent / "capabilities.json"


class Capability(str, Enum):
    """engine 对外暴露的能力面。"""

    CHAT = "chat"
    EMBEDDING = "embedding"
    RERANK = "rerank"


class UnknownCapabilityError(KeyError):
    """请求了未注册的能力面。"""


def _create_chat(config: Any) -> Any:
    from foundation.engine.provider.adapters.llm.factory import LLMFactory

    return LLMFactory.create(config)


def _create_embedding(provider: str, model_name: str, model_config: dict) -> Any:
    from foundation.engine.provider.adapters.embed.factory import EmbeddingStrategyFactory

    return EmbeddingStrategyFactory.create(provider, model_name, model_config)


def _create_rerank(provider: str, model_name: str, model_config: dict) -> Any:
    from foundation.engine.provider.adapters.rerank.factory import RerankStrategyFactory

    return RerankStrategyFactory.create(provider, model_name, model_config)


# 能力面 → 适配器工厂（延迟触发 provider 层按需 import，避免启动即载重依赖）
CAPABILITY_FACTORIES: dict[Capability, Callable[..., Any]] = {
    Capability.CHAT: _create_chat,
    Capability.EMBEDDING: _create_embedding,
    Capability.RERANK: _create_rerank,
}


def _to_capability(capability: Capability | str) -> Capability:
    try:
        return Capability(capability)
    except ValueError:
        raise UnknownCapabilityError(
            f"未注册的能力面: {capability!r}，合法值: {[c.value for c in Capability]}"
        ) from None


class CapabilityRegistry:
    """能力 → 适配器工厂的注册表（进程内单例，见 get_capability_registry）。"""

    def __init__(self) -> None:
        self._factories: dict[Capability, Callable[..., Any]] = dict(CAPABILITY_FACTORIES)
        self._lock = threading.Lock()

    # ------------------------------------------------------------- 注册/解析
    def register(self, capability: Capability | str, factory: Callable[..., Any]) -> None:
        """登记/覆盖一个能力面的适配器工厂（测试与后续能力扩展用）。"""
        key = _to_capability(capability)
        with self._lock:
            self._factories[key] = factory

    def create(self, capability: Capability | str, /, *args: Any, **kwargs: Any) -> Any:
        """按能力面分发到对应适配器工厂。"""
        key = _to_capability(capability)
        factory = self._factories.get(key)
        if factory is None:
            raise UnknownCapabilityError(
                f"未注册的能力面: {capability}，已注册: {[c.value for c in self._factories]}"
            )
        return factory(*args, **kwargs)

    def is_registered(self, capability: Capability | str) -> bool:
        try:
            return _to_capability(capability) in self._factories
        except UnknownCapabilityError:
            return False

    def registered_capabilities(self) -> list[Capability]:
        return sorted(self._factories, key=lambda c: c.value)

    # ------------------------------------------------------------- 静态描述
    @staticmethod
    def describe() -> dict[str, Any]:
        """返回能力矩阵（capabilities.json 内容；只读数据，每次重读）。"""
        with open(_CAPABILITIES_JSON, encoding="utf-8") as f:
            return json.load(f)


_REGISTRY: CapabilityRegistry | None = None
_REGISTRY_LOCK = threading.Lock()


def get_capability_registry() -> CapabilityRegistry:
    """返回进程级单例。"""
    global _REGISTRY
    if _REGISTRY is None:
        with _REGISTRY_LOCK:
            if _REGISTRY is None:
                _REGISTRY = CapabilityRegistry()
    return _REGISTRY
