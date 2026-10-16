"""文档加工领域：load → chunk → embed → 写入向量库，与集合 / 产物登记。（本包聚合全部 ORM 模型，供建表注册）

数据模型精简报告（7 表压缩）：直配六表收敛为 knowledge_base_configs，
领域任务四表收敛为 knowledge_operations，collections/stage_runs/artifacts/
storage_objects/index_states 转为宿主表 JSONB。
"""

from foundation.domains.pipeline.models.chunking_strategy import (
    ChunkingStrategy,
    ChunkingStrategyBase,
)
from foundation.domains.pipeline.models.collection_metadata import (
    CollectionMetadata,
    CollectionMetadataBase,
)
from foundation.domains.pipeline.models.document_loader import (
    DocumentLoader,
    DocumentLoaderBase,
)
from foundation.domains.pipeline.models.document_processing import (
    DocumentProcessingAttempt,
)
from foundation.domains.pipeline.models.kb_config import KnowledgeBaseConfig
from foundation.domains.pipeline.models.kb_index import KnowledgeIndexRevision
from foundation.domains.pipeline.models.kb_tasks import KnowledgeOperation
from foundation.domains.pipeline.models.knowledge_base import (
    KnowledgeBase,
    KnowledgeBaseBase,
)
from foundation.domains.pipeline.models.knowledge_document import (
    DocumentVersion,
    KnowledgeDocument,
)
from foundation.domains.pipeline.models.pipeline_artifact import (
    PipelineArtifact,
    PipelineArtifactBase,
)
from foundation.domains.pipeline.models.pipeline_job import PipelineJob

__all__ = [
    'ChunkingStrategy',
    'ChunkingStrategyBase',
    'CollectionMetadata',
    'CollectionMetadataBase',
    'DocumentLoader',
    'DocumentLoaderBase',
    'DocumentProcessingAttempt',
    'DocumentVersion',
    'KnowledgeBase',
    'KnowledgeBaseBase',
    'KnowledgeBaseConfig',
    'KnowledgeDocument',
    'KnowledgeIndexRevision',
    'KnowledgeOperation',
    'PipelineArtifact',
    'PipelineArtifactBase',
    'PipelineJob',
]
