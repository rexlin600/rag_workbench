"""模型接入 provider 四层：协议（protocols）/ 厂商（vendors）/ 目录（catalog）/ 运行时（runtime）。"""
from . import protocols, runtime, vendors
from .catalog.catalog_service import ModelCatalogService, get_model_catalog_service
from .registry import ModelProviderRegistry

__all__ = [
    "protocols",
    "vendors",
    "runtime",
    "ModelCatalogService",
    "get_model_catalog_service",
    "ModelProviderRegistry",
]
