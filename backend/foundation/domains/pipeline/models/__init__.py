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
from foundation.domains.pipeline.models.document_loader import (
    DocumentLoader,
    DocumentLoaderBase,
)
from foundation.domains.pipeline.models.document_processing import (
    DocumentProcessingArtifact,
    DocumentProcessingAttempt,
    DocumentProcessingStageRun,
)
from foundation.domains.pipeline.models.kb_config import (
    KnowledgeBaseGraphConfig,
    KnowledgeBaseIndexConfig,
    KnowledgeBaseMediaConfig,
    KnowledgeBaseModelBinding,
    KnowledgeBaseParserBinding,
    KnowledgeBaseProcessingConfig,
    KnowledgeProcessingPreset,
)
from foundation.domains.pipeline.models.kb_index import KnowledgeIndexRevision
from foundation.domains.pipeline.models.kb_tasks import (
    KnowledgeBackgroundTask,
    KnowledgeGraphBuild,
    KnowledgeGraphBuildDocument,
    KnowledgeStorageMigration,
)
from foundation.domains.pipeline.models.knowledge_base import (
    KnowledgeBase,
    KnowledgeBaseBase,
    KnowledgeBaseCollection,
)
from foundation.domains.pipeline.models.knowledge_document import (
    DocumentIndexState,
    DocumentStorageObject,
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
    'DocumentIndexState',
    'DocumentLoader',
    'DocumentLoaderBase',
    'DocumentProcessingArtifact',
    'DocumentProcessingAttempt',
    'DocumentProcessingStageRun',
    'DocumentStorageObject',
    'DocumentVersion',
    'KnowledgeBackgroundTask',
    'KnowledgeBase',
    'KnowledgeBaseBase',
    'KnowledgeBaseCollection',
    'KnowledgeBaseGraphConfig',
    'KnowledgeBaseIndexConfig',
    'KnowledgeBaseMediaConfig',
    'KnowledgeBaseModelBinding',
    'KnowledgeBaseParserBinding',
    'KnowledgeBaseProcessingConfig',
    'KnowledgeProcessingPreset',
    'KnowledgeDocument',
    'KnowledgeGraphBuild',
    'KnowledgeGraphBuildDocument',
    'KnowledgeIndexRevision',
    'KnowledgeStorageMigration',
    'PipelineArtifact',
    'PipelineArtifactBase',
    'PipelineJob',
]
