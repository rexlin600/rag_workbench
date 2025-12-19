"""
文档切块模块
"""

from app.core.function.chunks.factory import BaseChunkStrategy, ChunkStrategyFactory
from app.core.function.chunks.strategies import (
    SmartChunk,
    SimpleChunk,
    LayeredChunk,
    NoChunk,
    TokenChunk,
    SemanticChunk,
)

__all__ = [
    "BaseChunkStrategy",
    "ChunkStrategyFactory",
    "SmartChunk",
    "SimpleChunk",
    "LayeredChunk",
    "NoChunk",
    "TokenChunk",
    "SemanticChunk",
]
