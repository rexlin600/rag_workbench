"""摄入管道 FSM 编排服务"""
import logging

logger = logging.getLogger(__name__)


class IngestService:
    """文档摄入管道：load -> chunk -> embed -> store"""

    def __init__(self, session):
        self.session = session

    async def run_pipeline(
        self,
        collection_id: int,
        file_paths: list[str],
        loader_id: str,
        chunk_strategy_code: str,
        chunk_params: dict | None = None,
        embed_fn=None,
    ) -> dict:
        """运行完整摄入管道，返回统计信息"""

        stats = {"loaded": 0, "chunked": 0, "embedded": 0, "stored": 0}
        return stats
