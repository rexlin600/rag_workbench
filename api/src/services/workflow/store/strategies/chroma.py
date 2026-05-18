"""
Chroma 向量存储策略（支持本地持久化模式和 HTTP 远程模式）
"""
import uuid
from typing import Any, Dict, List, Optional

from src.core.logging import setup_logger
from src.services.workflow.store.strategies.base import (
    BaseVectorStoreStrategy,
    VectorDataListResponse,
    VectorDataQueryResult,
    VectorSearchResponse,
    VectorSearchResult,
    build_base_metadata_from_fields,
    flatten_metadata,
)

logger = setup_logger(__name__)

_BASE_META_KEYS = {"embedding_id", "word_count", "dimension"}


def _to_chroma_metadata(flat: Dict[str, Any]) -> Dict[str, Any]:
    """将扁平化 metadata 转换为 Chroma 兼容格式（值只允许 str/int/float/bool）。"""
    result = {}
    for k, v in flat.items():
        if v is None:
            continue
        if isinstance(v, (str, int, float, bool)):
            result[k] = v
        else:
            result[k] = str(v)
    return result


def _build_result(
    doc_id: str,
    document: str,
    embedding: List[float],
    meta: Dict[str, Any],
) -> VectorDataQueryResult:
    meta = meta or {}
    base_meta = build_base_metadata_from_fields(meta, embedding)
    custom_fields = {k: v for k, v in meta.items() if k not in _BASE_META_KEYS}
    return VectorDataQueryResult(
        id=doc_id,
        content=document or "",
        vector=list(embedding) if embedding else [],
        metadata=base_meta,
        custom_fields=custom_fields,
    )


class ChromaVectorStoreStrategy(BaseVectorStoreStrategy):
    """Chroma 向量存储策略（本地 PersistentClient / HTTP HttpClient）"""

    def __init__(self, provider_config: Dict[str, Any]):
        super().__init__(provider_config)
        self._client = None
        self._connection_error = None
        try:
            import chromadb
            self.chromadb = chromadb
        except ImportError as e:
            raise RuntimeError("请安装 chromadb 库: pip install chromadb") from e

    @property
    def client(self):
        if self._client is None:
            self._client = self._init_client()
        return self._client

    def _init_client(self):
        """初始化 Chroma 客户端（与 collection 策略逻辑相同）。"""
        import os
        # 向后兼容：旧配置只有 host/port 而无 mode 字段时，有 host 则沿用 HTTP 模式
        # 统一 lowercase，兼容 CHROMA_MODE=LOCAL/HTTP 等大写 env var 写法
        if "mode" in self.config:
            mode = str(self.config["mode"]).strip().lower()
        elif self.config.get("host"):
            mode = "http"
        else:
            mode = "local"
        try:
            if mode == "local":
                data_path = self.config.get("data_path") or ""
                if not data_path:
                    from src.core.runtime_paths import RUNTIME_DATA_ROOT
                    data_path = str(RUNTIME_DATA_ROOT / "chroma")
                os.makedirs(data_path, exist_ok=True)
                return self.chromadb.PersistentClient(path=data_path)
            else:
                host = self.config.get("host", "localhost")
                port = self.config.get("port", 8000)
                client = self.chromadb.HttpClient(host=host, port=int(port))
                client.heartbeat()
                return client
        except Exception as e:
            if mode == "local":
                data_path = self.config.get("data_path") or "default"
                msg = f"无法创建 Chroma 本地客户端 (path={data_path}): {e}"
            else:
                host = self.config.get("host", "localhost")
                port = self.config.get("port", 8000)
                msg = f"无法连接到 Chroma ({host}:{port}): {e}"
            logger.error(msg)
            self._connection_error = msg
            raise RuntimeError(msg) from e

    def _get_collection(self, collection_name: str):
        # 集合必须预先由 collection 策略创建；不存在时快速失败，避免静默写入错误集合
        try:
            return self.client.get_collection(name=collection_name)
        except Exception as e:
            raise RuntimeError(
                f"Chroma 集合 '{collection_name}' 不存在，请先通过集合管理界面创建"
            ) from e

    def batch_insert_vectors(
        self,
        collection_name: str,
        vectors: List[Dict[str, Any]],
        dimension: int,
    ) -> int:
        if not vectors:
            return 0

        collection = self._get_collection(collection_name)

        ids, embeddings, documents, metadatas = [], [], [], []
        for item in vectors:
            content = item.get("content") or ""
            vector = item.get("vector") or []
            metadata = item.get("metadata") or {}

            flat = flatten_metadata(metadata, dimension)
            chroma_meta = _to_chroma_metadata(flat)

            doc_id = flat.get("embedding_id") or str(uuid.uuid4())

            ids.append(doc_id)
            embeddings.append(vector)
            documents.append(content)
            metadatas.append(chroma_meta)

        collection.upsert(ids=ids, embeddings=embeddings, documents=documents, metadatas=metadatas)
        logger.debug(f"Chroma upsert {len(ids)} 条向量到集合 '{collection_name}'")
        return len(ids)

    def query_vectors(
        self,
        collection_name: str,
        page: int = 1,
        page_size: int = 20,
        expr: Optional[str] = None,
        output_fields: Optional[List[str]] = None,
    ) -> VectorDataListResponse:
        try:
            collection = self.client.get_collection(name=collection_name)
        except Exception as e:
            raise RuntimeError(f"获取 Chroma 集合 '{collection_name}' 失败: {e}") from e

        total = collection.count()
        if total == 0:
            return VectorDataListResponse(items=[], total=0, page=page, page_size=page_size, total_pages=0)

        offset = (page - 1) * page_size
        if expr:
            logger.warning("Chroma 不支持 expr 过滤语法，该参数已被忽略")

        result = collection.get(
            limit=page_size,
            offset=offset,
            include=["embeddings", "documents", "metadatas"],
        )

        items = []
        for i, doc_id in enumerate(result.get("ids", [])):
            document = (result.get("documents") or [])[i] if result.get("documents") else ""
            embedding = (result.get("embeddings") or [])[i] if result.get("embeddings") else []
            meta = (result.get("metadatas") or [])[i] if result.get("metadatas") else {}
            items.append(_build_result(doc_id, document, embedding, meta))

        total_pages = (total + page_size - 1) // page_size
        return VectorDataListResponse(items=items, total=total, page=page, page_size=page_size, total_pages=total_pages)

    def get_vector_by_id(
        self,
        collection_name: str,
        vector_id: str,
    ) -> Optional[VectorDataQueryResult]:
        try:
            collection = self.client.get_collection(name=collection_name)
        except Exception as e:
            raise RuntimeError(f"获取 Chroma 集合 '{collection_name}' 失败: {e}") from e

        result = collection.get(
            ids=[vector_id],
            include=["embeddings", "documents", "metadatas"],
        )
        ids = result.get("ids", [])
        if not ids:
            return None

        document = (result.get("documents") or [""])[0]
        embedding = (result.get("embeddings") or [[]])[0]
        meta = (result.get("metadatas") or [{}])[0]
        return _build_result(ids[0], document, embedding, meta)

    def delete_vectors(
        self,
        collection_name: str,
        ids: List[str],
    ) -> int:
        if not ids:
            return 0
        try:
            collection = self.client.get_collection(name=collection_name)
        except Exception as e:
            raise RuntimeError(f"获取 Chroma 集合 '{collection_name}' 失败: {e}") from e

        collection.delete(ids=ids)
        return len(ids)

    def similarity_search(
        self,
        collection_name: str,
        query_vector: List[float],
        top_k: int = 10,
        expr: Optional[str] = None,
        output_fields: Optional[List[str]] = None,
        **search_params: Any,
    ) -> VectorSearchResponse:
        try:
            collection = self.client.get_collection(name=collection_name)
        except Exception as e:
            raise RuntimeError(f"获取 Chroma 集合 '{collection_name}' 失败: {e}") from e

        if expr:
            logger.warning("Chroma 不支持 expr 过滤语法，该参数已被忽略")

        result = collection.query(
            query_embeddings=[query_vector],
            n_results=top_k,
            include=["embeddings", "documents", "metadatas", "distances"],
        )

        ids = (result.get("ids") or [[]])[0]
        distances = (result.get("distances") or [[]])[0]
        documents = (result.get("documents") or [[]])[0]
        embeddings = (result.get("embeddings") or [[]])[0]
        metadatas = (result.get("metadatas") or [[]])[0]

        # 读取集合实际配置的度量空间，决定距离→相似度的换算公式。
        # Chroma 内置默认为 l2，只有 create_collection 显式写入 hnsw:space 后才可能是其他值。
        hnsw_space = "l2"
        if collection.metadata:
            hnsw_space = collection.metadata.get("hnsw:space", "l2")

        _metric_display = {"cosine": "cosine", "ip": "DotProduct", "l2": "Euclidean"}
        metric_display = _metric_display.get(hnsw_space, hnsw_space)

        vector_results = []
        for rank, (doc_id, distance, document, embedding, meta) in enumerate(
            zip(ids, distances, documents, embeddings, metadatas, strict=False), start=1
        ):
            # meta 可能为 None（Chroma 允许不带 metadata 的记录）
            meta = meta or {}

            if hnsw_space == "cosine":
                # cosine distance = 1 - cos_sim ∈ [0, 2] → score ∈ [0, 1]
                score = max(0.0, min(1.0, 1.0 - distance / 2.0))
            elif hnsw_space == "l2":
                # squared L2 distance ∈ [0, ∞) → score ∈ (0, 1]
                score = 1.0 / (1.0 + distance)
            elif hnsw_space == "ip":
                # Chroma IP distance = 1 - dot_product ∈ [0, 2] → score ∈ [0, 1]
                # perfect match: distance=0 → score=1.0
                score = max(0.0, min(1.0, 1.0 - distance / 2.0))
            else:
                score = max(0.0, min(1.0, 1.0 - distance / 2.0))

            base_meta = build_base_metadata_from_fields(meta, embedding)
            custom_fields = {k: v for k, v in meta.items() if k not in _BASE_META_KEYS}
            vector_results.append(VectorSearchResult(
                id=doc_id,
                content=document or "",
                vector=list(embedding) if embedding else [],
                metadata=base_meta,
                custom_fields=custom_fields,
                score=score,
                rank=rank,
                raw_score=distance,
            ))

        return VectorSearchResponse(
            results=vector_results,
            total=len(vector_results),
            query_vector=query_vector,
            metric_type=metric_display,
            vector_db_name="Chroma",
        )
