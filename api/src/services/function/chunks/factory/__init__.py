"""
切块策略工厂模块
"""

from src.services.function.chunks.factory.base import BaseChunkStrategy
from src.services.function.chunks.factory.factory import ChunkStrategyFactory

__all__ = [
    "BaseChunkStrategy",
    "ChunkStrategyFactory",
]
