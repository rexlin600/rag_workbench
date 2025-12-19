"""
文档切块模块
"""

from app.core.function.chunks.factory import BaseChunkStrategy, ChunkStrategyFactory
from app.core.function.chunks.strategies import (
    SmartChunk,
    SimpleChunk,
    ByPageChunk,
    ByHierarchyChunk,
    NoChunk,
    TokenChunk,
    SemanticChunk,
)

__all__ = [
    "BaseChunkStrategy",
    "ChunkStrategyFactory",
    "SmartChunk",
    "SimpleChunk",
    "ByPageChunk",
    "ByHierarchyChunk",
    "NoChunk",
    "TokenChunk",
    "SemanticChunk",
]
