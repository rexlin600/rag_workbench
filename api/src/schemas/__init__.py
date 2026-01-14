"""
数据交互模型模块 (Pydantic Schemas / DTOs)
用于 API 请求和响应的数据模型
"""

from src.schemas.document.chunking_strategy import (
    ChunkingStrategyBase,
    ChunkingStrategyCreate,
    ChunkingStrategyRead,
    ChunkingStrategyUpdate,
)
from src.schemas.document.collection import (
    CollectionCreate,
    CollectionInfo,
    CollectionListResponse,
    CollectionPagination,
)
from src.schemas.common.document import Document
from src.schemas.document.document_loader import (
    DocumentLoaderBase,
    DocumentLoaderCreate,
    DocumentLoaderRead,
    DocumentLoaderUpdate,
)
from src.schemas.common.document_schema import (
    DocumentSchemaCreate,
    DocumentSchemaRead,
    DocumentSchemaUpdate,
    FieldDefinition,
    SchemaSimplified,
)
from src.schemas.document.embedding_model import (
    EmbeddingModelBase,
    EmbeddingModelCreate,
    EmbeddingModelRead,
    EmbeddingModelUpdate,
)
from src.schemas.document.loaded_document import (
    Chunk,
    ChunkMetadata,
    LoadedDocumentDetail,
    LoadedDocumentListItem,
    LoadedDocumentListResponse,
    LoadedDocumentMetadata,
    PaginationInfo,
)
from src.schemas.document.loader_config import LoaderConfig
from src.schemas.document.vector_database import (
    VectorDatabaseBase,
    VectorDatabaseCreate,
    VectorDatabaseRead,
    VectorDatabaseUpdate,
)

__all__ = [
    # DocumentLoader Schemas
    "DocumentLoaderBase",
    "DocumentLoaderCreate",
    "DocumentLoaderUpdate",
    "DocumentLoaderRead",
    # DocumentSchema Schemas
    "DocumentSchemaCreate",
    "DocumentSchemaUpdate",
    "DocumentSchemaRead",
    "FieldDefinition",
    "SchemaSimplified",
    # ChunkingStrategy Schemas
    "ChunkingStrategyBase",
    "ChunkingStrategyCreate",
    "ChunkingStrategyUpdate",
    "ChunkingStrategyRead",
    # EmbeddingModel Schemas
    "EmbeddingModelBase",
    "EmbeddingModelCreate",
    "EmbeddingModelUpdate",
    "EmbeddingModelRead",
    # VectorDatabase Schemas
    "VectorDatabaseBase",
    "VectorDatabaseCreate",
    "VectorDatabaseUpdate",
    "VectorDatabaseRead",
    # Document Schema
    "Document",
    # LoaderConfig Schema
    "LoaderConfig",
    # LoadedDocument Schemas
    "ChunkMetadata",
    "Chunk",
    "LoadedDocumentMetadata",
    "LoadedDocumentDetail",
    "LoadedDocumentListItem",
    "PaginationInfo",
    "LoadedDocumentListResponse",
    # Collection Schemas
    "CollectionCreate",
    "CollectionInfo",
    "CollectionPagination",
    "CollectionListResponse",
]

