"""
数据模型模块
"""

from app.models.file_type import (
    FileType,
    FileTypeBase,
    FileTypeCreate,
    FileTypeUpdate,
    FileTypeRead,
)
from app.models.document_loader import (
    DocumentLoader,
    DocumentLoaderBase,
    DocumentLoaderCreate,
    DocumentLoaderUpdate,
    DocumentLoaderRead,
)
from app.models.chunking_strategy import (
    ChunkingStrategy,
    ChunkingStrategyBase,
    ChunkingStrategyCreate,
    ChunkingStrategyUpdate,
    ChunkingStrategyRead,
)
from app.models.document import Document
from app.models.loader_config import LoaderConfig

__all__ = [
    # FileType 模型
    "FileType",
    "FileTypeBase",
    "FileTypeCreate",
    "FileTypeUpdate",
    "FileTypeRead",
    # DocumentLoader 模型
    "DocumentLoader",
    "DocumentLoaderBase",
    "DocumentLoaderCreate",
    "DocumentLoaderUpdate",
    "DocumentLoaderRead",
    # ChunkingStrategy 模型
    "ChunkingStrategy",
    "ChunkingStrategyBase",
    "ChunkingStrategyCreate",
    "ChunkingStrategyUpdate",
    "ChunkingStrategyRead",
    # Document 模型
    "Document",
    # LoaderConfig 模型
    "LoaderConfig",
]
