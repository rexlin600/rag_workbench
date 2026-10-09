"""
PostgreSQL (pgvector) 向量存储策略

向量以 pgvector 的 vector 类型存储，metadata 走 jsonb（保留数组/对象结构）。
"""
import json
import logging
import uuid
from typing import Any, Dict, List, Optional

from foundation.engine.vector.base import (
    BASE_METADATA_FIELDS,
    BaseVectorStoreStrategy,
    VectorDataListResponse,
    VectorDataQueryResult,
    VectorDBCapability,
    VectorSearchResponse,
    VectorSearchResult,
    build_base_metadata_from_fields,
)
from foundation.engine.vector.pgvector_common import (
    METRIC_OPERATOR,
    SCHEMA_NAME,
    fetch_collection_meta,
    metric_display,
    qualified_table,
    to_vector_literal,
)
from foundation.domains.pipeline.schemas.resp.collection_resp import CollectionInfo

logger = logging.getLogger(__name__)

class PgVectorVectorStoreStrategy(BaseVectorStoreStrategy):
    """PostgreSQL (pgvector) 向量存储策略"""

    def __init__(self, provider_config: Dict[str, Any]):
        super().__init__(provider_config)
        self._conn = None

    @property
    def conn(self):
        if self._conn is None or self._conn.closed:
            from foundation.engine.vector.pgvector_common import connect

            self._conn = connect(self.config)
        return self._conn

    def _get_table(self, collection_name: str) -> str:
        """集合必须预先由 collection 策略创建；不存在时快速失败。"""
        from foundation.engine.vector.pgvector_common import SCHEMA_NAME

        table = qualified_table(collection_name)
        with self.conn.cursor() as cur:
            cur.execute(
                """
                SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
                WHERE n.nspname = %s AND c.relname = %s AND c.relkind = 'r'
                """,
                (SCHEMA_NAME, collection_name),
            )
            if cur.fetchone() is None:
                raise RuntimeError(f"pgvector 集合 '{collection_name}' 不存在，请先通过集合管理界面创建")
        return table

    def batch_insert_vectors(
        self,
        collection_name: str,
        vectors: List[Dict[str, Any]],
        dimension: int,
        enable_hybrid_search: bool = False,
    ) -> int:
        if not vectors:
            return 0
        table = self._get_table(collection_name)
        rows = []
        for item in vectors:
            content = item.get("content") or ""
            vector = item.get("vector") or []
            doc_id = str(item.get("id") or uuid.uuid4())
            flat = {k: v for k, v in item.items() if k not in ("id", "content", "vector", "type")}
            rows.append((doc_id, content, to_vector_literal(vector), json.dumps(flat, ensure_ascii=False, default=str)))

        from psycopg2.extras import execute_values

        try:
            with self.conn.cursor() as cur:
                execute_values(
                    cur,
                    f"""
                    INSERT INTO {table} (id, content, embedding, metadata)
                    VALUES %s
                    ON CONFLICT (id) DO UPDATE
                    SET content = EXCLUDED.content,
                        embedding = EXCLUDED.embedding,
                        metadata = EXCLUDED.metadata
                    """,
                    [(r[0], r[1], r[2], r[3]) for r in rows],
                    template="(%s, %s, %s::vector, %s::jsonb)",
                )
            logger.debug("pgvector upsert %s 条向量到集合 '%s'", len(rows), collection_name)
            return len(rows)
        except Exception as e:  # noqa: BLE001
            raise RuntimeError(f"pgvector 写入集合 '{collection_name}' 失败: {e}") from e

    def query_vectors(
        self,
        collection_name: str,
        page: int = 1,
        page_size: int = 20,
        expr: Optional[str] = None,
        output_fields: Optional[List[str]] = None,
    ) -> VectorDataListResponse:
        table = self._get_table(collection_name)
        if expr:
            logger.warning("pgvector 暂不支持 expr 过滤语法，该参数已被忽略")
        try:
            with self.conn.cursor() as cur:
                cur.execute(f"SELECT count(*) FROM {table}")
                total = cur.fetchone()[0]
                offset = (page - 1) * page_size
                cur.execute(
                    f"SELECT id, content, embedding::text, metadata FROM {table} "
                    f"ORDER BY created_at, id LIMIT %s OFFSET %s",
                    (page_size, offset),
                )
                items = [_row_to_result(*row) for row in cur.fetchall()]
            total_pages = (total + page_size - 1) // page_size
            return VectorDataListResponse(items=items, total=total, page=page, page_size=page_size, total_pages=total_pages)
        except RuntimeError:
            raise
        except Exception as e:  # noqa: BLE001
            raise RuntimeError(f"pgvector 查询集合 '{collection_name}' 失败: {e}") from e

    def get_vector_by_id(
        self,
        collection_name: str,
        vector_id: str,
    ) -> Optional[VectorDataQueryResult]:
        table = self._get_table(collection_name)
        try:
            with self.conn.cursor() as cur:
                cur.execute(
                    f"SELECT id, content, embedding::text, metadata FROM {table} WHERE id = %s",
                    (str(vector_id),),
                )
                row = cur.fetchone()
            if row is None:
                return None
            return _row_to_result(*row)
        except RuntimeError:
            raise
        except Exception as e:  # noqa: BLE001
            raise RuntimeError(f"pgvector 查询向量 '{vector_id}' 失败: {e}") from e

    def delete_vectors(
        self,
        collection_name: str,
        ids: List[str],
    ) -> int:
        if not ids:
            return 0
        table = self._get_table(collection_name)
        try:
            with self.conn.cursor() as cur:
                cur.execute(f"DELETE FROM {table} WHERE id = ANY(%s)", ([str(i) for i in ids],))
                deleted = cur.rowcount
            return deleted
        except Exception as e:  # noqa: BLE001
            raise RuntimeError(f"pgvector 删除向量失败: {e}") from e

    def similarity_search(
        self,
        collection_name: str,
        query_vector: List[float],
        top_k: int = 10,
        expr: Optional[str] = None,
        output_fields: Optional[List[str]] = None,
        **search_params: Any,
    ) -> VectorSearchResponse:
        table = self._get_table(collection_name)
        if expr:
            logger.warning("pgvector 暂不支持 expr 过滤语法，该参数已被忽略")
        try:
            dimension, metric, _desc, _count = _collection_meta(self.conn, collection_name)
            operator = METRIC_OPERATOR.get(metric, "<=>")
            with self.conn.cursor() as cur:
                cur.execute(
                    f"""
                    SELECT id, content, embedding::text, metadata,
                           embedding {operator} %s::vector AS distance
                    FROM {table}
                    ORDER BY embedding {operator} %s::vector
                    LIMIT %s
                    """,
                    (to_vector_literal(query_vector), to_vector_literal(query_vector), top_k),
                )
                rows = cur.fetchall()
            results = []
            for rank, row in enumerate(rows, start=1):
                item = _row_to_result(*row[:4])
                distance = float(row[4])
                results.append(VectorSearchResult(
                    id=item.id,
                    content=item.content,
                    vector=item.vector,
                    metadata=item.metadata,
                    custom_fields=item.custom_fields,
                    score=distance,
                    rank=rank,
                    raw_score=distance,
                ))
            return VectorSearchResponse(
                results=results,
                total=len(results),
                query_vector=query_vector,
                metric_type=metric_display(metric),
                vector_db_name="PostgreSQL",
            )
        except RuntimeError:
            raise
        except Exception as e:  # noqa: BLE001
            raise RuntimeError(f"pgvector 相似度检索失败: {e}") from e


def _collection_meta(conn, collection_name: str):
    with conn.cursor() as cur:
        return fetch_collection_meta(cur, collection_name)


def _row_to_result(doc_id: str, content: str, embedding_text: str, metadata_json: Any) -> VectorDataQueryResult:
    embedding = _parse_embedding(embedding_text)
    meta = metadata_json if isinstance(metadata_json, dict) else {}
    if isinstance(metadata_json, str):
        try:
            meta = json.loads(metadata_json)
        except (ValueError, TypeError):
            meta = {}
    base_meta = build_base_metadata_from_fields(meta, embedding)
    custom_fields = {k: v for k, v in meta.items() if k not in BASE_METADATA_FIELDS}
    return VectorDataQueryResult(
        id=str(doc_id),
        content=content or "",
        vector=embedding,
        metadata=base_meta,
        custom_fields=custom_fields,
    )


def _parse_embedding(embedding_text: Any) -> List[float]:
    """pgvector 文本输出形如 [0.1,0.2,...]。"""
    if not embedding_text:
        return []
    text = str(embedding_text).strip().strip("[]")
    if not text:
        return []
    return [float(v) for v in text.split(",") if v.strip()]


class PgVectorSearchStrategy(PgVectorVectorStoreStrategy):
    """PostgreSQL (pgvector) 检索侧策略：写入与读回实现继承自存储策略，

    仅补充集合列举、集合信息读取与检索能力声明。
    """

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
        # 表主键即 embedding_id（业务主键），支持父子切块父块回捞；
        # expr 语法未适配，metadata 过滤保持客户端后过滤
        return VectorDBCapability(
            hybrid_search=self.config.get("hybrid_support", "none"),
            fetch_by_doc_id=True,
            metadata_filter="none",
        )
