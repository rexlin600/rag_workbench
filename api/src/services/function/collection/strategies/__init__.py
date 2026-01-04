"""
集合管理策略实现模块
"""

from .base import BaseCollectionStrategy
from .dashvector import DashVectorCollectionStrategy
from .milvus_lite import MilvusLiteCollectionStrategy

__all__ = [
    "BaseCollectionStrategy",
    "DashVectorCollectionStrategy",
    "MilvusLiteCollectionStrategy",
]
