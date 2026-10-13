"""provider 层：厂商身份 / 协议 / 目录 / 运行时 / 传输 / 能力适配器的统一入口。

与相邻包的边界：
- ``foundation.engine.core`` = 能力注册表 / 目录读取 / 生命周期（engine 顶层编排）
- ``foundation.engine.provider.adapters`` = 各能力（llm / embed / rerank）适配器
- 本包 = 厂商身份与接入元数据（协议、API Key 默认值、内置模型目录、适配器选择），
  覆盖全部模型类型（chat / embedding / rerank / vllm / asr），不限于 LLM。
"""
from . import base, runtime, vendors
from .catalog_service import ModelCatalogService, get_model_catalog_service
from .registry import ModelProviderRegistry

__all__ = [
    "ModelCatalogService",
    "ModelProviderRegistry",
    "get_model_catalog_service",
    "base",
    "runtime",
    "vendors",
]
