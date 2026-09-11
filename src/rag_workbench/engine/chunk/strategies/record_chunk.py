"""
按记录切分：一条结构化记录一块，不按字数再切。
"""

from typing import List

from rag_workbench.engine.chunk.base import BaseChunkStrategy
from rag_workbench.engine.structured.record_util import (
    RECORD_UNSUPPORTED_MESSAGE,
    extract_record_from_metadata,
    sanitize_record,
)
from rag_workbench.schemas.pipeline.dto.load_structure_dto import Document


class RecordChunk(BaseChunkStrategy):
    """按记录切分 — 加载阶段已按行拆好则原样透传，并强制保留 record。"""

    def _chunk_impl(self, documents: List[Document], **kwargs) -> List[Document]:
        results: List[Document] = []
        for index, doc in enumerate(documents, start=1):
            record = extract_record_from_metadata(getattr(doc, "metadata", None))
            if not record:
                raise ValueError(f"第 {index} 条文档没有结构化 record。{RECORD_UNSUPPORTED_MESSAGE}")
            results.append(
                Document(
                    content=doc.content if hasattr(doc, "content") else str(doc),
                    metadata={"record": sanitize_record(record)},
                )
            )
        return results
