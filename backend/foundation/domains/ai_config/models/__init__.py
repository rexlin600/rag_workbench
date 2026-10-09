"""AI 配置领域：LLM / 嵌入 / 重排 / 向量库 / 联网检索 / 提示词模板。（本包聚合全部 ORM 模型，供建表注册）"""

from foundation.domains.ai_config.models.embedding_config import EmbeddingConfig
from foundation.domains.ai_config.models.llm_config import LLMConfig
from foundation.domains.ai_config.models.prompt_template import PromptTemplate, PromptTemplateBase
from foundation.domains.ai_config.models.rerank_config import RerankConfig, RerankConfigBase
from foundation.domains.ai_config.models.vector_database import VectorDatabase
from foundation.domains.ai_config.models.web_search_config import WebSearchConfig

__all__ = [
    'EmbeddingConfig',
    'LLMConfig',
    'PromptTemplate', 'PromptTemplateBase',
    'RerankConfig', 'RerankConfigBase',
    'VectorDatabase',
    'WebSearchConfig',
]
