"""
文档切块模块
"""

from src.services.function.chunks.factory import BaseChunkStrategy, ChunkStrategyFactory
from src.services.function.chunks.strategies import (
    SimpleChunk,
    LayeredChunk,
    NoChunk,
)

__all__ = [
    "BaseChunkStrategy",
    "ChunkStrategyFactory",
    "SimpleChunk",
    "LayeredChunk",
    "NoChunk",
]
