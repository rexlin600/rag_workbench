"""统一向量后端：入库 / 检索 / 集合管理走同一 provider 入口。"""

from __future__ import annotations

from typing import Any

from foundation.engine.provider.vector.collection.factory import CollectionStrategyFactory
from foundation.engine.provider.vector.factory import (
    VectorSearchStrategyFactory,
    VectorStoreStrategyFactory,
)


class VectorBackend:
    """单个向量库 provider 的读写 + 集合管理门面。"""

    def __init__(self, vector_db_name: str, provider_config: dict[str, Any]):
        self.vector_db_name = vector_db_name
        self.provider_config = provider_config
        self.store = VectorStoreStrategyFactory.get_strategy(vector_db_name, provider_config)
        self.search = VectorSearchStrategyFactory.get_strategy(vector_db_name, provider_config)
        self.collection = CollectionStrategyFactory.get_strategy(vector_db_name, provider_config)


def get_vector_backend(vector_db_name: str, provider_config: dict[str, Any]) -> VectorBackend:
    return VectorBackend(vector_db_name, provider_config)
