"""
加载相关数据模型
"""

from app.models.loading.document import Document
from app.models.loading.loader_config import LoaderConfig

__all__ = [
    "Document",
    "LoaderConfig",
]
