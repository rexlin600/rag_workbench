"""
切块策略工厂模块
"""

from app.core.function.chunks.factory.base import BaseChunkStrategy
from app.core.function.chunks.factory.factory import ChunkStrategyFactory

__all__ = [
    "BaseChunkStrategy",
    "ChunkStrategyFactory",
]
