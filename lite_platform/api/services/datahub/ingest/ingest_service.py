"""摄入管道 FSM 编排服务"""
import logging
from typing import List, Optional

logger = logging.getLogger(__name__)


class IngestService:
    """文档摄入管道：load -> chunk -> embed -> store"""

    def __init__(self, session):
        self.session = session

    async def run_pipeline(
        self,
        collection_id: int,
        file_paths: List[str],
        loader_id: str,
        chunk_strategy_code: str,
        chunk_params: Optional[dict] = None,
        embed_fn=None,
    ) -> dict:
        """运行完整摄入管道，返回统计信息"""
        from services.datahub.load.load_document_service import LoadDocumentService
        from services.datahub.chunk.chunk_document_service import ChunkDocumentService
        from services.datahub.embed.embedding_document_service import EmbeddingDocumentService
        from services.datahub.vector.vector_store_service import VectorStoreService

        stats = {"loaded": 0, "chunked": 0, "embedded": 0, "stored": 0}
        return stats
