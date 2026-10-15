"""文件存储**类型**目录：内置类型清单 + 真实连接探针 + 内置实例引导。

与 ``vector_store_registry`` 同构：本包是「有哪些类型的文件存储、各自有哪些
连接字段、能否连通」的静态目录（供「数据与扩展 → 数据存储 → 文件存储」页
的类型选择与连通性测试使用），不做任何文件读写。

与相邻包的边界：
- ``foundation.domains.ai_config.models.FileStorage`` = ``ai_file_storages`` 配置行的 ORM
- ``foundation.domains.ai_config.services.file_storage_crud_service`` = 配置行的 CRUD
- 实际的文件/图片读写走各消费方（上传路由、doc_parsing storage 等），本包不承载
"""

from foundation.domains.ai_config.file_storage_registry.bootstrap import (
    ensure_builtin_file_storage,
)
from foundation.domains.ai_config.file_storage_registry.catalog import (
    FileStorageCatalogService,
    get_file_storage_catalog_service,
)
from foundation.domains.ai_config.file_storage_registry.probes import (
    test_file_storage_connection,
)

__all__ = [
    "FileStorageCatalogService",
    "ensure_builtin_file_storage",
    "get_file_storage_catalog_service",
    "test_file_storage_connection",
]
