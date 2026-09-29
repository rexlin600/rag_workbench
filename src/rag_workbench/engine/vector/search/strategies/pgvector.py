"""
PostgreSQL (pgvector) 向量检索策略

与存储策略同源（rag_vectors schema 下的表），补充集合列表与能力声明。
"""
import logging
from typing import Any, Dict, List, Optional

from rag_workbench.engine.vector.pgvector_common import (
    SCHEMA_NAME,
    connect,
    fetch_collection_meta,
    metric_display,
)
from rag_workbench.engine.vector.store.strategies.pgvector import PgVectorVectorStoreStrategy
from rag_workbench.schemas.configuration.resp.collection_resp import CollectionInfo
from rag_workbench.schemas.pipeline.resp.pagination_resp import PaginationInfo

logger = logging.getLogger(__name__)


class PgVectorSearchStrategy(PgVectorVectorStoreStrategy):
    """PostgreSQL (pgvector) 检索策略（复用存储实现 + 集合列表）"""

    def list_collections(self, page: int = 1, page_size: int = 20) -> List[CollectionInfo]:
        try:
            with self.conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT c.relname
                    FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
                    WHERE n.nspname = %s AND c.relkind = 'r'
                    ORDER BY c.relname
                    """,
                    (SCHEMA_NAME,),
                )
                names = [r[0] for r in cur.fetchall()]
            total = len(names)
            start = (page - 1) * page_size
            items = []
            for name in names[start : start + page_size]:
                info = self.get_collection_info(name)
                if info:
                    items.append(info)
            return items
        except Exception as e:  # noqa: BLE001
            logger.error("列出 pgvector 集合失败 错误=%s", e)
            raise RuntimeError(f"列出集合失败: {e}") from e

    def get_collection_info(self, name: str) -> Optional[CollectionInfo]:
        try:
            with self.conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
                    WHERE n.nspname = %s AND c.relname = %s AND c.relkind = 'r'
                    """,
                    (SCHEMA_NAME, name),
                )
                if cur.fetchone() is None:
                    return None
                dimension, metric, description, count = fetch_collection_meta(cur, name)
            return CollectionInfo(
                name=name,
                description=description,
                dimension=dimension,
                vector_type="FLOAT",
                metric_type=metric_display(metric),
                index_type="HNSW",
                status="ready",
                count=count,
                fields_schema={},
            )
        except Exception as e:  # noqa: BLE001
            logger.warning("获取 pgvector 集合 '%s' 失败 错误=%s", name, e)
            return None

    def get_capabilities(self):
        from rag_workbench.engine.vector.search.base import VectorDBCapability

        # 表主键即 embedding_id（业务主键），支持父子切块父块回捞；
        # expr 语法未适配，metadata 过滤保持客户端后过滤
        return VectorDBCapability(
            hybrid_search=self.config.get("hybrid_support", "none"),
            fetch_by_doc_id=True,
            metadata_filter="none",
        )
