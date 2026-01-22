"""
集合管理模块
"""

from .factory import CollectionStrategyFactory
from .strategies import BaseCollectionStrategy

__all__ = [
    "CollectionStrategyFactory",
    "BaseCollectionStrategy",
]
