"""
简单切块策略实现
"""

from typing import List
from app.models import Document
from app.core.function.chunks.factory.base import BaseChunkStrategy


class SimpleChunk(BaseChunkStrategy):
    """简单切块策略 - 按固定大小或分隔符进行切块"""

    def _chunk_impl(self, documents: List[Document], **kwargs) -> List[Document]:
        """
        简单切块的具体实现

        Args:
            documents: 文档列表
            **kwargs: 切块参数

        Returns:
            List[Document]: 切块后的文档列表
        """
        # TODO: 实现简单切块逻辑
        return documents
