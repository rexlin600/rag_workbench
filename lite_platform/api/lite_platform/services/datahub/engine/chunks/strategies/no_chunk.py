"""
不切块策略实现
"""

from typing import List

from lite_platform.schemas.datahub.pipeline.dto.document_structure_dto import Document
from lite_platform.services.datahub.engine.chunks.base import BaseChunkStrategy


class NoChunk(BaseChunkStrategy):
    """不切块策略 - 保持文档原样，不进行切块"""

    def _chunk_impl(self, documents: List[Document], **kwargs) -> List[Document]:
        """
        不切块的具体实现

        Args:
            documents: 文档列表
            **kwargs: 切块参数

        Returns:
            List[Document]: 原样返回的文档列表
        """
        # 实现不切块逻辑（直接返回原文档）
        return documents
