"""AI 配置领域：LLM / 嵌入 / 重排 / 向量库 / 联网检索 / 提示词模板 / 目录 / 凭据。（本包聚合全部 ORM 模型，供建表注册）"""

from foundation.domains.ai_config.models.catalog_sync import (
    CatalogAlert,
    ModelCatalogSyncLog,
)
from foundation.domains.ai_config.models.credential import Credential, CredentialBase
from foundation.domains.ai_config.models.embedding_config import EmbeddingConfig
from foundation.domains.ai_config.models.graph_store import GraphStore
from foundation.domains.ai_config.models.llm_config import LLMConfig
from foundation.domains.ai_config.models.model_catalog import (
    ModelCatalog,
    ModelCatalogBase,
)
from foundation.domains.ai_config.models.prompt_template import (
    PromptTemplate,
    PromptTemplateBase,
)
from foundation.domains.ai_config.models.provider_profile import ProviderProfile
from foundation.domains.ai_config.models.rerank_config import (
    RerankConfig,
    RerankConfigBase,
)
from foundation.domains.ai_config.models.usage_ledger import GwUsageLedger
from foundation.domains.ai_config.models.vector_database import VectorDatabase
from foundation.domains.ai_config.models.web_search_config import WebSearchConfig

__all__ = [
    'CatalogAlert',
    'Credential',
    'CredentialBase',
    'EmbeddingConfig',
    'GraphStore',
    'GwUsageLedger',
    'LLMConfig',
    'ModelCatalog',
    'ModelCatalogBase',
    'ModelCatalogSyncLog',
    'PromptTemplate',
    'PromptTemplateBase',
    'ProviderProfile',
    'RerankConfig',
    'RerankConfigBase',
    'VectorDatabase',
    'WebSearchConfig',
]
