"""
文档切块模块
"""

from app.core.function.chunks.factory import BaseChunkStrategy, ChunkStrategyFactory
from app.core.function.chunks.strategies import (
    SmartChunk,
    SimpleChunk,
    NoChunk,
    TokenChunk,
    SemanticChunk,
)

__all__ = [
    "BaseChunkStrategy",
    "ChunkStrategyFactory",
    "SmartChunk",
    "SimpleChunk",
    "NoChunk",
    "TokenChunk",
    "SemanticChunk",
]
