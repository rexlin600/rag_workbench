"""向量数据库**类型**目录：WeKnora 兼容的类型清单 + 真实连接探针。

与相邻包的边界：
- ``foundation.engine.vector`` = 向量库的读写实现（按后端归一在 providers/）
- ``foundation.models.VectorDatabase`` = ``cfg_vector_database`` 配置行的 ORM
- 本包 = 「有哪些类型的向量库、各自有哪些连接/索引字段、能否连通」的静态目录
  （供 AI 配置页的向量库类型选择与连通性测试使用），不做任何向量读写。
"""

from foundation.vector_store_registry.catalog import (
    VectorStoreCatalogService,
    get_vector_store_catalog_service,
)
from foundation.vector_store_registry.probes import test_vector_store_connection

__all__ = [
    "VectorStoreCatalogService",
    "get_vector_store_catalog_service",
    "test_vector_store_connection",
]
