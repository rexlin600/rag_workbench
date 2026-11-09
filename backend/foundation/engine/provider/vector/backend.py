"""统一向量后端：入库 / 检索 / 集合管理走同一 provider 入口。"""

from __future__ import annotations

from typing import Any

from foundation.engine.provider.vector.collection.factory import CollectionStrategyFactory
from foundation.engine.provider.vector.factory import (
    VectorSearchStrategyFactory,
    VectorStoreStrategyFactory,
)


class VectorBackend:
    """单个向量引擎（engine_type slug）的读写 + 集合管理门面。"""

    def __init__(self, engine_type: str, provider_config: dict[str, Any]):
        self.engine_type = engine_type
        self.provider_config = provider_config
        self.store = VectorStoreStrategyFactory.get_strategy(engine_type, provider_config)
        self.search = VectorSearchStrategyFactory.get_strategy(engine_type, provider_config)
        self.collection = CollectionStrategyFactory.get_strategy(engine_type, provider_config)


def get_vector_backend(engine_type: str, provider_config: dict[str, Any]) -> VectorBackend:
    return VectorBackend(engine_type, provider_config)
