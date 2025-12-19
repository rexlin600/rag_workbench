"""
按层级切块策略实现
"""

from typing import List
from app.models import Document
from app.core.function.chunks.factory.base import BaseChunkStrategy


class ByHierarchyChunk(BaseChunkStrategy):
    """按层级切块策略 - 根据文档的层级结构（如标题层级）进行切块"""

    def _chunk_impl(self, documents: List[Document], **kwargs) -> List[Document]:
        """
        按层级切块的具体实现

        Args:
            documents: 文档列表
            **kwargs: 切块参数

        Returns:
            List[Document]: 切块后的文档列表
        """
        # TODO: 实现按层级切块逻辑
        return documents
