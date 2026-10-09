"""模型接入 provider 注册表：协议（protocols）/ 厂商（vendors）/ 目录（catalog）/ 运行时（runtime）。

与相邻包的边界：
- ``foundation.domains.ai_config.models`` = ORM 表（含 ``cfg_llm_config`` 等配置行的持久化结构）
- ``foundation.engine.llm`` = LLM 调用运行时（chat model / runnable）
- 本包 = 厂商身份与接入元数据（协议、API Key 默认值、内置模型目录、适配器选择），
  覆盖全部模型类型（chat / embedding / rerank / vllm / asr），不限于 LLM。
"""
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
