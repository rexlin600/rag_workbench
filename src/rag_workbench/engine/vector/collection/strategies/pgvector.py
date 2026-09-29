"""
PostgreSQL (pgvector) 集合管理策略

集合即 rag_vectors schema 下的表，度量/描述写入表注释。
"""
import logging
from typing import Any, Dict, Optional, Tuple

from rag_workbench.engine.vector.collection.base import BaseCollectionStrategy
from rag_workbench.engine.vector.pgvector_common import (
    SCHEMA_NAME,
    connect,
    fetch_collection_meta,
    metric_display,
    normalize_metric,
    qualified_table,
)
from rag_workbench.schemas.configuration.req.collection_req import CollectionCreate
from rag_workbench.schemas.configuration.resp.collection_resp import (
    CollectionInfo,
    CollectionListResponse,
)
from rag_workbench.schemas.pipeline.resp.pagination_resp import PaginationInfo

logger = logging.getLogger(__name__)


class PgVectorCollectionStrategy(BaseCollectionStrategy):
    """PostgreSQL (pgvector) 集合管理策略"""

    def __init__(self, provider_config: Dict[str, Any]):
        super().__init__(provider_config)
        self._conn = None

    @property
    def conn(self):
        if self._conn is None or self._conn.closed:
            self._conn = connect(self.config)
        return self._conn

    def check_connection(self) -> Tuple[bool, str]:
        try:
            with self.conn.cursor() as cur:
                cur.execute("SELECT 1")
                cur.fetchone()
            return True, "PostgreSQL (pgvector) 连接成功"
        except Exception as e:  # noqa: BLE001
            self._conn = None
            return False, f"PostgreSQL 连接失败: {e}"

    def list_collections(
        self, page: int = 1, page_size: int = 20, include_stats: bool = False
    ) -> CollectionListResponse:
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
                info = self.get_collection(name)
                if info:
                    items.append(info)
            total_pages = (total + page_size - 1) // page_size if total > 0 else 0
            return CollectionListResponse(
                items=items,
                pagination=PaginationInfo(page=page, page_size=page_size, total=total, total_pages=total_pages),
            )
        except Exception as e:  # noqa: BLE001
            logger.error("列出 pgvector 集合失败 错误=%s", e)
            raise RuntimeError(f"列出集合失败: {e}") from e

    def create_collection(self, data: CollectionCreate, index_type: str = None) -> CollectionInfo:
        dimension = int(data.dimension or 0)
        if dimension <= 0:
            raise ValueError("pgvector 建集合必须指定向量维度 dimension")
        metric = normalize_metric(data.metric_type)
        table = qualified_table(data.name)
        try:
            with self.conn.cursor() as cur:
                cur.execute(
                    f"""
                    CREATE TABLE IF NOT EXISTS {table} (
                        id text PRIMARY KEY,
                        content text NOT NULL DEFAULT '',
                        embedding vector({dimension}) NOT NULL,
                        metadata jsonb NOT NULL DEFAULT '{{}}'::jsonb,
                        created_at timestamptz NOT NULL DEFAULT now()
                    )
                    """
                )
                comment = f"metric={metric}"
                if data.description:
                    comment += f";description={data.description}"
                # 表注释承载度量与描述；已有注释中的 description 在集合重建时保留原值
                if data.description:
                    cur.execute(f"COMMENT ON TABLE {table} IS %s", (comment,))
                else:
                    cur.execute(
                        f"COMMENT ON TABLE {table} IS %s",
                        (comment,),
                    )
                index_name = quote_idx(data.name)
                cur.execute(
                    f"CREATE INDEX IF NOT EXISTS {index_name} ON {table} "
                    f"USING hnsw (embedding {opclass_for(metric)})"
                )
            return self.get_collection(data.name)
        except Exception as e:  # noqa: BLE001
            logger.error("创建 pgvector 集合失败 错误=%s", e)
            raise RuntimeError(f"创建集合失败: {e}") from e

    def delete_collection(self, name: str) -> bool:
        try:
            with self.conn.cursor() as cur:
                cur.execute(f"DROP TABLE IF EXISTS {qualified_table(name)}")
            return True
        except Exception as e:  # noqa: BLE001
            logger.error("删除 pgvector 集合失败 错误=%s", e)
            return False

    def get_collection(self, name: str) -> Optional[CollectionInfo]:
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


def opclass_for(metric: str) -> str:
    from rag_workbench.engine.vector.pgvector_common import METRIC_OPCLASS

    return METRIC_OPCLASS[metric]


def quote_idx(collection_name: str) -> str:
    from rag_workbench.engine.vector.pgvector_common import quote_ident

    return quote_ident(f"idx_{collection_name}_hnsw")
