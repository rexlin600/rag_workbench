"""
嵌入策略工厂模块
"""
from .base import BaseEmbeddingStrategy
from .factory import EmbeddingStrategyFactory

__all__ = ["BaseEmbeddingStrategy", "EmbeddingStrategyFactory"]
