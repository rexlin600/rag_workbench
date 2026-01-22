"""
嵌入策略模块

使用延迟导入策略，避免模块加载时的性能开销。
"""

# 导出工厂类
from .factory.factory import EmbeddingStrategyFactory

__all__ = [
    "EmbeddingStrategyFactory",
]
