"""
数据交互模型模块 (Pydantic Schemas / DTOs)
用于 API 请求和响应的数据模型
"""

from src.schemas.file_type import (
    FileTypeBase,
    FileTypeCreate,
    FileTypeUpdate,
    FileTypeRead,
)
from src.schemas.document_loader import (
    DocumentLoaderBase,
    DocumentLoaderCreate,
    DocumentLoaderUpdate,
    DocumentLoaderRead,
)
from src.schemas.chunking_strategy import (
    ChunkingStrategyBase,
    ChunkingStrategyCreate,
    ChunkingStrategyUpdate,
    ChunkingStrategyRead,
)
from src.schemas.embedding_model import (
    EmbeddingModelBase,
    EmbeddingModelCreate,
    EmbeddingModelUpdate,
    EmbeddingModelRead,
)
from src.schemas.vector_database import (
    VectorDatabaseBase,
    VectorDatabaseCreate,
    VectorDatabaseUpdate,
    VectorDatabaseRead,
)
from src.schemas.document import Document
from src.schemas.loader_config import LoaderConfig
from src.schemas.loaded_document import (
    ChunkMetadata,
    Chunk,
    LoadedDocumentMetadata,
    LoadedDocumentDetail,
    LoadedDocumentListItem,
    PaginationInfo,
    LoadedDocumentListResponse,
)

__all__ = [
    # FileType Schemas
    "FileTypeBase",
    "FileTypeCreate",
    "FileTypeUpdate",
    "FileTypeRead",
    # DocumentLoader Schemas
    "DocumentLoaderBase",
    "DocumentLoaderCreate",
    "DocumentLoaderUpdate",
    "DocumentLoaderRead",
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
]

