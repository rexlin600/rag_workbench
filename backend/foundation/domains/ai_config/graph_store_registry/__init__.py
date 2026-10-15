"""图数据库**类型**目录：内置类型清单 + 连接探针。

与 ``vector_store_registry`` 同构：本包是「有哪些类型的图数据库、各自有哪些
连接字段、能否连通」的静态目录（供「数据与扩展 → 数据存储 → 图数据库」页
的类型选择与连通性测试使用），不做任何图读写。

与相邻包的边界：
- ``foundation.engine.provider.graph`` = 图存储读写实现（GraphStorageFactory
  按 engine_type 创建适配器；neo4j 与 memgraph 已适配，其余类型待补）
- ``foundation.domains.ai_config.models.GraphStore`` = ``ai_graph_stores`` 配置行的 ORM
- ``foundation.domains.ai_config.services.graph_store_crud_service`` = 配置行的 CRUD
"""

from foundation.domains.ai_config.graph_store_registry.catalog import (
    GraphStoreCatalogService,
    get_graph_store_catalog_service,
)
from foundation.domains.ai_config.graph_store_registry.probes import (
    test_graph_store_connection,
)

__all__ = [
    "GraphStoreCatalogService",
    "get_graph_store_catalog_service",
    "test_graph_store_connection",
]
