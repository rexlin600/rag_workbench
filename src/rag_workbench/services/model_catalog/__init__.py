"""模型目录服务：内置厂商/模型元数据，供新增模型配置时级联选择与自动带出。"""

from rag_workbench.services.model_catalog.catalog_service import (
    ModelCatalogService,
    get_model_catalog_service,
)

__all__ = ["ModelCatalogService", "get_model_catalog_service"]
