"""解析引擎**类型**目录：内置 loader 目录 + 远程引擎类型 + 探针 + 启动灌入。

本包是「有哪些解析引擎、各自支持哪些文档格式、能否连通」的管理平面
（供「数据与扩展 → 扩展引擎 → 解析引擎」页使用），不做任何文档解析。

与相邻包的边界：
- ``foundation.engine.processing.loader`` = 内置引擎的解析执行（loader 注册表）
- ``foundation.domains.ai_config.models.ParsingEngine`` = ``ai_parsing_engines`` 配置行的 ORM
- ``foundation.domains.ai_config.services.parsing_engine_crud_service`` = 配置行的 CRUD
- ``doc_parsing`` = 解析服务化形态（gRPC），复用同一 engine loader 注册表
"""

from foundation.domains.ai_config.parsing_engine_registry.bootstrap import (
    ensure_builtin_parsing_engines,
)
from foundation.domains.ai_config.parsing_engine_registry.catalog import (
    ParsingEngineCatalogService,
    builtin_loader_catalog,
    get_parsing_engine_catalog_service,
)
from foundation.domains.ai_config.parsing_engine_registry.probes import (
    test_parsing_engine_connection,
)

__all__ = [
    "ParsingEngineCatalogService",
    "builtin_loader_catalog",
    "ensure_builtin_parsing_engines",
    "get_parsing_engine_catalog_service",
    "test_parsing_engine_connection",
]
