"""
Chroma 向量存储策略（支持本地持久化模式和 HTTP 远程模式）
"""
import uuid
from typing import Any, Dict, List, Optional

import logging
from rag_workbench.engine.vector.search.base import (
    BaseVectorStoreStrategy,
    VectorDataListResponse,
    VectorDataQueryResult,
    VectorSearchResponse,
    VectorSearchResult,
    CollectionInfo,
    build_base_metadata_from_fields,
    flatten_metadata,
)

logger = logging.getLogger(__name__)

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
            # Chroma 不支持数组/对象类型的 metadata，只能退化为字符串
            logger.debug("Chroma metadata 字段 '%s' 类型 %s 不受支持，已转为字符串", k, type(v).__name__)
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
        if mode not in ("local", "http"):
            msg = f"无效的 Chroma 模式 '{mode}'，仅支持 'local' 或 'http'"
            logger.error(msg)
            self._connection_error = msg
            raise ValueError(msg)

        try:
            if mode == "local":
                data_path = self.config.get("data_path") or ""
                if not data_path:
                    import tempfile
                    data_path = os.path.join(tempfile.gettempdir(), "rag_workbench_chroma")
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

    def list_collections(self, page: int = 1, page_size: int = 20) -> List[CollectionInfo]:
        """获取 Chroma 集合列表"""
        try:
            collections = self.client.list_collections()
            
            # 分页
            start = (page - 1) * page_size
            end = start + page_size
            page_colls = collections[start:end]
            
            results = []
            for coll in page_colls:
                # coll 可能是名称字符串或 Collection 对象，取决于 chromadb 版本
                name = coll if isinstance(coll, str) else coll.name
                try:
                    c_obj = self.client.get_collection(name=name)
                    # 获取维度 (如果存放在 metadata 中)
                    dimension = None
                    if c_obj.metadata and "dimension" in c_obj.metadata:
                        dimension = int(c_obj.metadata["dimension"])
                    
                    results.append(CollectionInfo(
                        name=name,
                        count=c_obj.count(),
                        dimension=dimension
                    ))
                except Exception:
                    results.append(CollectionInfo(name=name))
            return results
        except Exception as e:
            logger.error("获取 Chroma 集合列表失败 错误=%s", e)
            raise RuntimeError(f"获取 Chroma 集合列表失败: {e}")

    def _get_collection(self, collection_name: str):
        # 集合必须预先由 collection 策略创建；不存在时快速失败，避免静默写入错误集合
        try:
            return self.client.get_collection(name=collection_name)
        except Exception as e:
            err_lower = str(e).lower()
            # 区分"集合不存在"与网络/认证等基础连接错误，提供准确的排查提示
            if any(kw in err_lower for kw in ("does not exist", "not found", "no collection")):
                raise RuntimeError(
                    f"Chroma 集合 '{collection_name}' 不存在，请先通过集合管理界面创建"
                ) from e
            raise RuntimeError(
                f"获取 Chroma 集合 '{collection_name}' 失败（可能是连接/认证问题）: {e}"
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
        logger.debug("Chroma upsert %s 条向量到集合 '%s'", len(ids), collection_name)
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

    def get_capabilities(self):
        capability = super().get_capabilities()
        # Chroma 记录主键即 embedding_id，原生支持按 ids 批量 get；
        # similarity_search 不支持 expr 过滤，metadata 过滤保持客户端后过滤
        capability.fetch_by_doc_id = True
        capability.metadata_filter = "none"
        return capability

    def get_vectors_by_doc_ids(
        self,
        collection_name: str,
        doc_ids: List[str],
    ) -> Dict[str, VectorDataQueryResult]:
        """按 ids 批量获取记录（Chroma 主键即 embedding_id）"""
        if not doc_ids:
            return {}
        try:
            collection = self.client.get_collection(name=collection_name)
        except Exception as e:
            raise RuntimeError(f"获取 Chroma 集合 '{collection_name}' 失败: {e}") from e

        result = collection.get(
            ids=list(doc_ids),
            include=["embeddings", "documents", "metadatas"],
        )
        mapping: Dict[str, VectorDataQueryResult] = {}
        for i, doc_id in enumerate(result.get("ids", [])):
            document = (result.get("documents") or [])[i] if result.get("documents") else ""
            embedding = (result.get("embeddings") or [])[i] if result.get("embeddings") is not None else []
            meta = (result.get("metadatas") or [])[i] if result.get("metadatas") else {}
            mapping[str(doc_id)] = _build_result(doc_id, document, embedding, meta)
        return mapping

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

        # 读取集合实际配置的度量空间用于展示，分值保持后端原始 distance，
        # 由上层统一标准化，避免重复归一化。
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

            score = distance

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
