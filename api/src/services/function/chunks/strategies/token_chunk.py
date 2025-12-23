"""
Token切块策略实现
"""

from typing import List
from src.schemas.document import Document
from src.services.function.chunks.factory.base import BaseChunkStrategy


class TokenChunk(BaseChunkStrategy):
    """Token切块策略 - 根据Token数量进行切块"""

    def _chunk_impl(self, documents: List[Document], **kwargs) -> List[Document]:
        """
        Token切块的具体实现

        Args:
            documents: 文档列表
            **kwargs: 切块参数

        Returns:
            List[Document]: 切块后的文档列表
        """
        # TODO: 实现Token切块逻辑
        return documents
