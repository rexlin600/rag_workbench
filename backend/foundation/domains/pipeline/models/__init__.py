"""文档加工领域：load → chunk → embed → 写入向量库，与集合 / 产物登记。（本包聚合全部 ORM 模型，供建表注册）

Weknora 直配模式（方案 §5-§7）：新增 knowledge_* 直配配置表、索引修订、
文档主数据与加工执行表；studio_*/runtime_profile 旧表模型在 Wave D 删除。
"""

from foundation.domains.pipeline.models.chunking_strategy import (
    ChunkingStrategy,
    ChunkingStrategyBase,
)
from foundation.domains.pipeline.models.collection_metadata import (
    CollectionMetadata,
    CollectionMetadataBase,
)
from foundation.domains.pipeline.models.knowledge_base import (
    KnowledgeBase,
    KnowledgeBaseBase,
    KnowledgeBaseCollection,
)
from foundation.domains.pipeline.models.document_loader import (
    DocumentLoader,
    DocumentLoaderBase,
)
from foundation.domains.pipeline.models.pipeline_artifact import (
    PipelineArtifact,
    PipelineArtifactBase,
)
from foundation.domains.pipeline.models.pipeline_job import PipelineJob
from foundation.domains.pipeline.models.kb_config import (
    KnowledgeProcessingPreset,
    KnowledgeBaseModelBinding,
    KnowledgeBaseParserBinding,
    KnowledgeBaseProcessingConfig,
    KnowledgeBaseMediaConfig,
    KnowledgeBaseIndexConfig,
    KnowledgeBaseGraphConfig,
)
from foundation.domains.pipeline.models.kb_index import KnowledgeIndexRevision
from foundation.domains.pipeline.models.knowledge_document import (
    KnowledgeDocument,
    DocumentVersion,
    DocumentStorageObject,
    DocumentIndexState,
)
from foundation.domains.pipeline.models.document_processing import (
    DocumentProcessingAttempt,
    DocumentProcessingStageRun,
    DocumentProcessingArtifact,
)
from foundation.domains.pipeline.models.kb_tasks import (
    KnowledgeGraphBuild,
    KnowledgeGraphBuildDocument,
    KnowledgeStorageMigration,
    KnowledgeBackgroundTask,
)

__all__ = [
    'ChunkingStrategy', 'ChunkingStrategyBase',
    'CollectionMetadata', 'CollectionMetadataBase',
    'KnowledgeBase', 'KnowledgeBaseBase', 'KnowledgeBaseCollection',
    'DocumentLoader', 'DocumentLoaderBase',
    'PipelineArtifact', 'PipelineArtifactBase',
    'PipelineJob',
    'KnowledgeProcessingPreset',
    'KnowledgeBaseModelBinding',
    'KnowledgeBaseParserBinding',
    'KnowledgeBaseProcessingConfig',
    'KnowledgeBaseMediaConfig',
    'KnowledgeBaseIndexConfig',
    'KnowledgeBaseGraphConfig',
    'KnowledgeIndexRevision',
    'KnowledgeDocument',
    'DocumentVersion',
    'DocumentStorageObject',
    'DocumentIndexState',
    'DocumentProcessingAttempt',
    'DocumentProcessingStageRun',
    'DocumentProcessingArtifact',
    'KnowledgeGraphBuild',
    'KnowledgeGraphBuildDocument',
    'KnowledgeStorageMigration',
    'KnowledgeBackgroundTask',
]
