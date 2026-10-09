"""Repository 层：实体持久化聚合根的通用 CRUD 抽象。

Service 层只依赖本层做实体持久化，不再直接拼 SQL、不再直接持有
AsyncSession 写查询；检索/图查询等读模型不属于本层，仍由 server 的
retrieval 服务承担。
"""
from .base import BaseRepository
from .embedding_config import EmbeddingConfigRepository
from .llm_config import LLMConfigRepository
from .vector_database import VectorDatabaseRepository
from .web_search_config import WebSearchConfigRepository

__all__ = [
    "BaseRepository",
    "EmbeddingConfigRepository",
    "LLMConfigRepository",
    "VectorDatabaseRepository",
    "WebSearchConfigRepository",
]
