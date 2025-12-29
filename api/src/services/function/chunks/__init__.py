"""
文档切块模块
"""

from src.services.function.chunks.factory import BaseChunkStrategy, ChunkStrategyFactory
from src.services.function.chunks.strategies import (
    LayeredChunk,
    NoChunk,
    SimpleChunk,
)

__all__ = [
    "BaseChunkStrategy",
    "ChunkStrategyFactory",
    "SimpleChunk",
    "LayeredChunk",
    "NoChunk",
]
