"""AI 配置域仓储层：cfg_* 配置表的查询封装（在 BaseRepository 上加命名查询）。"""
from foundation.domains.ai_config.repository.base import BaseRepository
from foundation.domains.ai_config.repository.embedding_config import (
    EmbeddingConfigRepository,
)
from foundation.domains.ai_config.repository.llm_config import LLMConfigRepository
from foundation.domains.ai_config.repository.vector_database import (
    VectorDatabaseRepository,
)
from foundation.domains.ai_config.repository.web_search_config import (
    WebSearchConfigRepository,
)

__all__ = [
    "BaseRepository",
    "EmbeddingConfigRepository",
    "LLMConfigRepository",
    "VectorDatabaseRepository",
    "WebSearchConfigRepository",
]
