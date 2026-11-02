"""
DashVector 向量存储策略
"""
import logging
import time
from typing import Any

from foundation.engine.retrieval.sparse import get_dashvector_sparse_encoder
from foundation.engine.provider.vector.base import (
    BaseVectorStoreStrategy,
    CollectionInfo,
    VectorDataListResponse,
    VectorDataQueryResult,
    VectorSearchResponse,
    VectorSearchResult,
    build_base_metadata_from_fields,
)

logger = logging.getLogger(__name__)


class DashVectorVectorStoreStrategy(BaseVectorStoreStrategy):
    """DashVector 向量存储策略"""

    def __init__(self, provider_config: dict[str, Any]):
        super().__init__(provider_config)
        try:
            import dashvector
            self.dashvector = dashvector
        except ImportError:
            logger.error("[向量适配] 未安装 dashvector 库，无法使用 DashVector 策略")
            raise RuntimeError("请安装 dashvector 库: pip install dashvector") from None
        self.client = self._init_client()
        # collection_name -> 稠密维度缓存，避免 sparse_search 每次都发一次 describe() 请求。
        # 维度在集合生命周期内不会变化，命中缓存后与旧实现相比不增加额外 RPC。
        self._dense_dimension_cache: dict[str, int] = {}

    def _init_client(self):
        """初始化 DashVector 客户端 - 复用 collection 策略的初始化模式"""
        # 1. Api-Key 凭据库唯一合法源：credential_id 显式绑定（无厂商兜底、
        #    无配置行明文 Key）。配置行 api_key / DASH*_API_KEY 不是密钥来源。
        from foundation.engine.provider.credentials import resolve_runtime_credential

        cred = resolve_runtime_credential(
            {
                "credential_id": self.config.get("credential_id"),
                "provider": "dashvector",
            }
        ) or {}
        api_key = cred.get("api_key")

        # 2. Endpoint（部署配置，非密钥）：凭据库 endpoint > 配置行
        endpoint = (
            cred.get("endpoint")
            or self.config.get("DASHVECTOR_ENDPOINT")
            or self.config.get("endpoint")
        )

        if not api_key or not endpoint:
            logger.error(
                f"DashVector 初始化失败：缺失 Api-Key 或 Endpoint. "
                f"Status: api_key={'OK' if api_key else 'MISSING'}, "
                f"endpoint={'OK' if endpoint else 'MISSING'}"
            )
        if not api_key:
            raise ValueError(
                "DashVector 需要 Api-Key：请在向量库配置中绑定凭据"
                "（到凭据库创建厂商为 dashvector 的凭据后选择绑定）"
            )
        if not endpoint:
            raise ValueError(
                "DashVector 需要 Endpoint：请在凭据库 dashvector 凭据中填写接入点地址，"
                "或在向量库配置中填写 endpoint"
            )

        return self.dashvector.Client(api_key=api_key, endpoint=endpoint)

    def batch_insert_vectors(
        self,
        collection_name: str,
        vectors: list[dict[str, Any]],
        dimension: int,
        enable_hybrid_search: bool = False,
    ) -> int:
        """
        批量插入向量到 DashVector Collection

        使用扁平化架构：将 metadata 中的所有字段（包括基础字段和自定义字段）
        都展开为 DashVector Doc 的 fields，符合 DashVector 的扁平化字段要求。

        Args:
            collection_name: Collection 名称
            vectors: 向量数据列表
            dimension: 向量维度

        Returns:
            成功插入的向量数量
        """
        if not vectors:
            return 0

        try:
            # 获取 Collection
            collection = self.client.get(collection_name)
            if not collection:
                raise RuntimeError(f"DashVector Collection '{collection_name}' 不存在")

            # 构建 DashVector Doc 列表
            docs = []
            for item in vectors:
                # flat 格式：id/content/vector 是核心字段，其余字段是 schema 字段
                content = item.get("content", "")
                embedding = item.get("vector", [])
                doc_id = item.get("id", "")

                # 组装 fields：content + 所有非核心字段，过滤 None 值（DashVector SDK 不接受 None 字段值）
                fields = {
                    k: v for k, v in item.items()
                    if k not in ("id", "vector", "type") and v is not None
                }

                # 创建 Doc — legacy 单稀疏模式（DashVector 服务端禁止 1+1 多向量集合）
                # 不论 hybrid 与否，集合 schema 都是单稠密；hybrid 仅靠 metric=dotproduct
                # 与 Doc.sparse_vector 字段实现稠密+稀疏检索。
                doc_kwargs: dict[str, Any] = {
                    "id": doc_id,
                    "vector": embedding,
                    "fields": fields,
                }
                if enable_hybrid_search:
                    # DashText BM25：文档侧 encode_documents；与查询侧 encode_queries 分侧。
                    # 旧 TF-hash 集合与此不兼容，需重建或全量重写 sparse_vector。
                    encoder = get_dashvector_sparse_encoder()
                    sparse_vec = encoder.encode_document(content)
                    if sparse_vec:
                        doc_kwargs["sparse_vector"] = sparse_vec
                    else:
                        logger.debug(
                            "[DashVector 入库] chunk 稀疏编码为空，跳过 sparse_vector id=%s encoder=%s/%s",
                            doc_id, encoder.encoder_id, encoder.encoder_version,
                        )
                doc = self.dashvector.Doc(**doc_kwargs)
                docs.append(doc)

            # 执行批量插入（使用 upsert）
            resp = collection.upsert(docs)

            # 检查响应
            if not resp:
                raise RuntimeError(f"DashVector upsert 失败: {resp.message if hasattr(resp, 'message') else 'Unknown error'}")

            insert_count = len(docs)
            return insert_count

        except Exception as e:
            logger.error("[向量适配] DashVector 批量插入失败 错误=%s", e, exc_info=True)
            raise RuntimeError(f"DashVector 批量插入失败: {e!s}") from None

    def query_vectors(
        self,
        collection_name: str,
        page: int = 1,
        page_size: int = 20,
        expr: str | None = None,
        output_fields: list[str] | None = None
    ) -> VectorDataListResponse:
        """
        查询向量数据

        DashVector 是阿里云托管的向量检索服务，主要支持向量相似性检索，
        不支持类似 Milvus 的分页列表查询功能。

        如需查询向量数据，请登录阿里云官方控制台：
        https://dashvector.console.aliyun.com/
        """
        # 返回空列表，不抛出错误
        return VectorDataListResponse(
            items=[],
            total=0,
            page=page,
            page_size=page_size,
            total_pages=0
        )

    def get_vector_by_id(
        self,
        collection_name: str,
        vector_id: str
    ) -> VectorDataQueryResult | None:
        """
        根据 ID 获取向量数据

        使用扁平化架构：从 DashVector Doc 的扁平化字段读取数据，
        并使用 rebuild_metadata_from_fields 重建 metadata 结构。

        DashVector 支持通过 doc id 查询文档
        """
        try:
            # 获取 Collection
            collection = self.client.get(collection_name)
            if not collection:
                raise RuntimeError(f"DashVector Collection '{collection_name}' 不存在")

            # 使用 query 方法的 id 参数查询文档
            # 注意：需要设置 include_vector=True 才能获取向量数据
            resp = collection.query(id=vector_id, include_vector=True)

            # 检查响应
            if not resp or not resp.output or len(resp.output) == 0:
                logger.warning("[向量适配] DashVector Collection '%s' 中未找到 ID 为 %s 的文档", collection_name, vector_id)
                return None

            # 获取第一个（也是唯一一个）匹配的文档
            doc = resp.output[0]

            # 提取字段数据
            fields = {}
            if hasattr(doc, 'fields') and doc.fields:
                fields = doc.fields
            else:
                fields = {}

            # 从 fields 中提取 content
            content = fields.get("content", "")

            # 提取向量数据
            vector = []
            if hasattr(doc, 'vector') and doc.vector:
                # vector 可能是列表或 numpy 数组
                if isinstance(doc.vector, list):
                    vector = doc.vector
                else:
                    # 假设是 numpy 数组，转换为列表
                    import numpy as np
                    if isinstance(doc.vector, np.ndarray):
                        vector = doc.vector.tolist()
                    else:
                        vector = list(doc.vector)

            # 扁平化架构：从扁平化字段构建基础 metadata
            # 先收集所有扁平化字段（排除 content）
            flattened_fields = {}
            for key, value in fields.items():
                if key != "content":
                    flattened_fields[key] = value

            # 使用工具方法构建基础 metadata（只包含基础字段）
            metadata = build_base_metadata_from_fields(flattened_fields, vector)

            # 其他自定义字段（排除基础字段）
            custom_fields = {}
            for key, value in flattened_fields.items():
                if key not in ["embedding_id", "word_count", "dimension"]:
                    custom_fields[key] = value

            return VectorDataQueryResult(
                id=str(doc.id),
                content=str(content),
                vector=vector,
                metadata=metadata,  # 基础 metadata（不包含 schema）
                custom_fields=custom_fields
            )

        except Exception as e:
            logger.error("[向量适配] DashVector 根据 ID 查询向量失败 错误=%s", e, exc_info=True)
            # 如果文档不存在，返回 None 而不是抛出异常
            if "not found" in str(e).lower() or "不存在" in str(e):
                return None
            raise RuntimeError(f"DashVector 根据 ID 查询向量失败: {e!s}") from None

    def delete_vectors(
        self,
        collection_name: str,
        ids: list[str]
    ) -> int:
        """删除向量数据 - DashVector 暂不支持批量删除"""
        raise NotImplementedError("DashVector 暂不支持批量删除向量数据功能")

    def similarity_search(
        self,
        collection_name: str,
        query_vector: list[float],
        top_k: int = 10,
        expr: str | None = None,
        output_fields: list[str] | None = None,
        **search_params: Any
    ) -> VectorSearchResponse:
        """
        向量相似度检索

        使用扁平化架构：从 DashVector Doc 的扁平化字段读取数据，
        并使用 rebuild_metadata_from_fields 重建 metadata 结构。

        使用 DashVector 向量相似度搜索功能查找与查询向量最相似的数据。

        Args:
            collection_name: Collection 名称
            query_vector: 查询向量
            top_k: 返回最相似的结果数量（默认10）
            expr: 过滤表达式（可选），DashVector 使用 filter 参数
            output_fields: 输出字段列表（可选），默认返回所有字段
            **search_params: 搜索参数
                - filter: 过滤表达式，如 "year > 2020"
                - top_k: 返回结果数量（覆盖参数 top_k）

        Returns:
            VectorSearchResponse: 检索结果
        """
        try:
            # 获取 Collection
            collection = self.client.get(collection_name)
            if not collection:
                raise RuntimeError(f"DashVector Collection '{collection_name}' 不存在")

            # 构建过滤参数
            # expr 参数已经是从服务层传递过来的 filter_expression
            filter_expr = expr

            # 执行向量搜索
            # DashVector 的 query 方法返回一个 Response 对象
            # 注意：DashVector SDK 使用 topk（没有下划线）而不是 top_k
            resp = collection.query(
                vector=query_vector,
                topk=top_k,
                filter=filter_expr
            )

            # 检查响应
            if not resp or resp.output == []:
                logger.warning("[向量适配] DashVector Collection '%s' 未找到匹配结果", collection_name)
                return VectorSearchResponse(
                    results=[],
                    total=0,
                    query_vector=query_vector
                )

            # 转换结果
            vector_results = []
            for rank, doc in enumerate(resp.output, start=1):
                # doc 是 DashVector 的 Doc 对象
                # id: str
                # vector: List[float]
                # score: float (距离度量，不是相似度百分比)
                #   - Cosine: 范围 [0, 2]，值越小越相似
                #   - Euclidean: 范围 [0, +∞)，值越小越相似
                #   - DotProduct: 范围 (-∞, +∞)，值越大越相似
                # fields: Dict[str, Any]
                # 注意：结果已按相似度降序排序（最相似的在前）

                # 提取字段数据
                fields = {}
                if hasattr(doc, 'fields') and doc.fields:
                    fields = doc.fields

                # 从 fields 中提取 content
                content = fields.get("content", "")

                # 扁平化架构：从扁平化字段构建基础 metadata
                # 先收集所有扁平化字段（排除 content）
                flattened_fields = {}
                for key, value in fields.items():
                    if key != "content":
                        flattened_fields[key] = value

                # 使用工具方法构建基础 metadata（只包含基础字段）
                metadata = build_base_metadata_from_fields(flattened_fields, query_vector)

                # 其他自定义字段（排除基础字段）
                custom_fields = {}
                for key, value in flattened_fields.items():
                    if key not in ["embedding_id", "word_count", "dimension"]:
                        custom_fields[key] = value

                # 获取距离度量分数（不是相似度百分比）
                distance_score = 0.0
                if hasattr(doc, 'score'):
                    distance_score = float(doc.score)

                # 创建搜索结果对象
                vector_results.append(VectorSearchResult(
                    id=str(doc.id),
                    content=str(content),
                    vector=query_vector,  # DashVector 搜索结果不返回原始向量，使用查询向量
                    metadata=metadata,  # 基础 metadata（不包含 schema）
                    custom_fields=custom_fields,  # 扁平化的自定义字段
                    score=distance_score,
                    rank=rank
                ))

            return VectorSearchResponse(
                results=vector_results,
                total=len(vector_results),
                query_vector=query_vector
            )

        except Exception as e:
            logger.error("[向量适配] DashVector 向量检索失败 错误=%s", e, exc_info=True)
            raise RuntimeError(f"DashVector 向量检索失败: {e!s}") from None


class DashVectorSearchStrategy(DashVectorVectorStoreStrategy):
    """DashVector 检索侧策略：写入与读回实现继承自存储策略，仅补充检索专属能力。

    补充集合列举、能力声明、按业务键反查与混合/稀疏检索。
    """

    def list_collections(self, page: int = 1, page_size: int = 20) -> list[CollectionInfo]:
        """获取 DashVector 集合列表"""
        try:
            resp = self.client.list()
            if resp.code != 0:
                logger.error("[向量适配] DashVector list 失败 错误=%s", resp.message)
                return []

            # 分页
            all_names = resp.output if resp.output else []
            start = (page - 1) * page_size
            end = start + page_size
            page_names = all_names[start:end]

            results = []
            for name in page_names:
                try:
                    # 使用 describe 获取详细元数据
                    desc_resp = self.client.describe(name)
                    if desc_resp and desc_resp.code == 0 and desc_resp.output:
                        meta = desc_resp.output
                        results.append(CollectionInfo(
                            name=name,
                            dimension=getattr(meta, 'dimension', None),
                            metric_type=getattr(meta, 'metric', None),
                            created_at=str(getattr(meta, 'create_time', '')) if hasattr(meta, 'create_time') else None
                        ))
                    else:
                        results.append(CollectionInfo(name=name))
                except Exception as e:
                    logger.warning("[向量适配] 获取 DashVector 集合 %s 详情失败 错误=%s", name, e)
                    results.append(CollectionInfo(name=name))
            return results
        except Exception as e:
            logger.error("[向量适配] 获取 DashVector 集合列表失败 错误=%s", e)
            raise RuntimeError(f"获取 DashVector 集合列表失败: {e}")

    def get_capabilities(self):
        capability = super().get_capabilities()
        # DashVector Doc id 即 embedding_id，SDK 支持 fetch(ids) 批量取回；
        # filter 下推要求字段在 fields_schema 中声明，由上层按集合情况启用
        capability.fetch_by_doc_id = True
        capability.metadata_filter = "native"
        return capability

    def get_vectors_by_doc_ids(
        self,
        collection_name: str,
        doc_ids: list[str],
    ) -> dict[str, VectorDataQueryResult]:
        """批量取回文档：优先 SDK fetch(ids)（单次上限 1024），失败时降级逐条 query(id=)"""
        if not doc_ids:
            return {}
        collection = self.client.get(collection_name)
        if not collection:
            raise RuntimeError(f"DashVector Collection '{collection_name}' 不存在")

        mapping: dict[str, VectorDataQueryResult] = {}
        try:
            resp = collection.fetch(list(doc_ids))
            output = resp.output if resp else None
            if output:
                # fetch 返回 {id: Doc} 字典（部分 SDK 版本为 Doc 列表）
                docs = output.values() if isinstance(output, dict) else output
                for doc in docs:
                    mapping[str(doc.id)] = self._doc_to_query_result(doc)
                return mapping
        except Exception as e:
            logger.warning("[向量适配] DashVector fetch 批量取回失败，降级为逐条查询: %s", str(e))

        return super().get_vectors_by_doc_ids(collection_name, doc_ids)

    def hybrid_search(
        self,
        collection_name: str,
        query_vector: list[float],
        query_text: str,
        top_k: int = 10,
        sparse_top_k: int = 100,
        expr: str | None = None,
        **kwargs: Any,
    ) -> VectorSearchResponse:
        """
        DashVector 混合检索：密集向量 + DashText BM25 稀疏向量（服务端点积；主链仍用双路客户端 RRF）。

        前置条件：
          1. Collection 须以 metric=dotproduct 创建。
          2. 入库时已使用同一 DashText 模型 encode_documents 写入 sparse_vector。
        若服务端不支持 sparse_vector 参数，会抛出异常；调用层按降级策略处理。
        """
        try:
            collection = self.client.get(collection_name)
            if not collection:
                raise RuntimeError(f"DashVector Collection '{collection_name}' 不存在")

            _encode_start = time.time()
            encoder = get_dashvector_sparse_encoder()
            sparse_vec = encoder.encode_query(query_text)
            _encode_ms = (time.time() - _encode_start) * 1000
            if not sparse_vec:
                raise RuntimeError(
                    f"DashVector 混合检索：query_text 稀疏编码为空，无法生成稀疏向量。query='{query_text[:64]}'"
                )
            _tf_values = list(sparse_vec.values())
            logger.debug(
                "[DashVector 混合检索] 步骤=查询稀疏化 collection=%s 查询=%r 稀疏维度=%d TF范围=[%.3f, %.3f] 编码耗时=%.1fms",
                collection_name, (query_text or "")[:60], len(sparse_vec),
                min(_tf_values) if _tf_values else 0.0,
                max(_tf_values) if _tf_values else 0.0,
                _encode_ms,
            )

            # DashVector hybrid 检索：单向量+metric=dotproduct 集合，靠 sparse_vector= 参数触发 sparse 召回
            # （阿里云文档：1 稠密+1 稀疏的需求必须使用单向量 collection + 内积度量）
            logger.debug(
                "[DashVector 混合检索] 步骤=服务端召回 collection=%s 稠密维度=%d 稀疏维度=%d top_k=%d filter=%s",
                collection_name, len(query_vector or []), len(sparse_vec), top_k,
                bool(expr),
            )
            _search_start = time.time()
            resp = collection.query(
                vector=query_vector,
                sparse_vector=sparse_vec,
                topk=top_k,
                filter=expr,
            )
            _search_ms = (time.time() - _search_start) * 1000

            if not resp or not resp.output:
                logger.warning(
                    "[DashVector 混合检索] 无结果 collection=%s 召回耗时=%.1fms",
                    collection_name, _search_ms,
                )
                return VectorSearchResponse(results=[], total=0, query_vector=query_vector)

            _scores = [getattr(d, "score", 0.0) for d in resp.output]
            logger.info(
                "[DashVector 混合检索] 完成 collection=%s 融合后结果数=%d 分数范围=[%.4f, %.4f] 召回耗时=%.1fms",
                collection_name, len(resp.output),
                min(_scores) if _scores else 0.0,
                max(_scores) if _scores else 0.0,
                _search_ms,
            )
            return self._convert_docs_to_response(resp.output, query_vector)

        except Exception as e:
            logger.error("[DashVector 混合检索] 失败: %s", e, exc_info=True)
            raise RuntimeError(f"DashVector 混合检索失败: {e}")

    def sparse_search(
        self,
        collection_name: str,
        query_text: str,
        top_k: int = 10,
        expr: str | None = None,
        **kwargs: Any,
    ) -> VectorSearchResponse:
        """DashVector 全库稀疏召回：sparse_vector + 全 0 占位稠密向量（dotproduct 下点积恒为 0）。

        注意：不能只传 sparse_vector。DashVector 服务端只有在收到 vector 或 id 参数时
        才会按相似度排序；否则整次调用被当作「无排序的 filter-only 查询」，
        sparse_vector 会被直接忽略，返回结果与词法相关性无关。
        """
        try:
            collection = self.client.get(collection_name)
            if not collection:
                raise RuntimeError(f"DashVector Collection '{collection_name}' 不存在")

            sparse_vec = get_dashvector_sparse_encoder().encode_query(query_text)
            if not sparse_vec:
                raise RuntimeError(
                    f"DashVector 稀疏检索：query_text 稀疏编码为空，无法生成稀疏向量。query='{query_text[:64]}'"
                )
            dimension = self._get_dense_dimension(collection_name)
            placeholder_vector = [0.0] * dimension
            logger.debug(
                "[DashVector 稀疏检索] collection=%s 查询=%r 稀疏维度=%d 占位稠密维度=%d top_k=%d",
                collection_name, (query_text or "")[:60], len(sparse_vec), dimension, top_k,
            )
            resp = collection.query(
                vector=placeholder_vector,
                sparse_vector=sparse_vec,
                topk=top_k,
                filter=expr,
            )
            if not resp or not resp.output:
                logger.warning("[DashVector 稀疏检索] 无结果 collection=%s", collection_name)
                return VectorSearchResponse(results=[], total=0, query_vector=[])

            logger.info(
                "[DashVector 稀疏检索] 完成 collection=%s 结果数=%d",
                collection_name, len(resp.output),
            )
            return self._convert_docs_to_response(resp.output, [])
        except Exception as e:
            logger.error("[DashVector 稀疏检索] 失败: %s", e, exc_info=True)
            raise RuntimeError(f"DashVector 稀疏检索失败: {e}")

    def _get_dense_dimension(self, collection_name: str) -> int:
        """探测集合的稠密向量维度，供纯稀疏检索时构造占位稠密向量（带缓存）。

        DashVector `query()` 只有传入 `vector`（或 `id`）才会触发相似度排序，
        单独传 `sparse_vector` 会被服务端降级为「无排序的 filter-only 查询」
        （见官方文档 Query for documents：vector/id 均为空时不参与排序，
        sparse_vector 会被直接忽略）。因此纯稀疏检索必须同时带一个全 0 的
        占位稠密向量，靠 dotproduct 度量下占位向量点积恒为 0，只让
        sparse_vector 参与排序。维度在集合生命周期内不变，缓存后避免每次
        查询都多打一次 describe() RPC。
        """
        cached = self._dense_dimension_cache.get(collection_name)
        if cached is not None:
            return cached

        desc_resp = self.client.describe(collection_name)
        if not desc_resp or desc_resp.code != 0 or not desc_resp.output:
            raise RuntimeError(
                f"DashVector 稀疏检索：无法获取 Collection '{collection_name}' 的维度信息"
            )
        dimension = getattr(desc_resp.output, "dimension", None)
        if not dimension:
            raise RuntimeError(
                f"DashVector 稀疏检索：Collection '{collection_name}' 未返回有效维度"
            )
        dimension = int(dimension)
        self._dense_dimension_cache[collection_name] = dimension
        return dimension

    @staticmethod
    def _doc_to_query_result(doc) -> VectorDataQueryResult:
        """将 DashVector Doc 转换为 VectorDataQueryResult（与 get_vector_by_id 同构）"""
        fields = doc.fields if hasattr(doc, "fields") and doc.fields else {}
        content = fields.get("content", "")

        vector = []
        if hasattr(doc, "vector") and doc.vector is not None:
            if isinstance(doc.vector, list):
                vector = doc.vector
            else:
                import numpy as np
                vector = doc.vector.tolist() if isinstance(doc.vector, np.ndarray) else list(doc.vector)

        flattened_fields = {k: v for k, v in fields.items() if k != "content"}
        metadata = build_base_metadata_from_fields(flattened_fields, vector)
        custom_fields = {
            k: v for k, v in flattened_fields.items()
            if k not in ["embedding_id", "word_count", "dimension"]
        }
        return VectorDataQueryResult(
            id=str(doc.id),
            content=str(content),
            vector=vector,
            metadata=metadata,
            custom_fields=custom_fields,
        )

    def _convert_docs_to_response(
        self,
        docs: list,
        query_vector: list[float],
    ) -> VectorSearchResponse:
        """将 DashVector Doc 列表转换为 VectorSearchResponse（供 similarity_search 和 hybrid_search 共用）。"""
        vector_results = []
        for rank, doc in enumerate(docs, start=1):
            fields = {}
            if hasattr(doc, "fields") and doc.fields:
                fields = doc.fields

            content = fields.get("content", "")

            flattened_fields = {}
            for key, value in fields.items():
                if key != "content":
                    flattened_fields[key] = value

            metadata = build_base_metadata_from_fields(flattened_fields, query_vector)

            custom_fields = {}
            for key, value in flattened_fields.items():
                if key not in ("embedding_id", "word_count", "dimension"):
                    custom_fields[key] = value

            distance_score = float(getattr(doc, "score", 0.0))
            vector_results.append(VectorSearchResult(
                id=str(doc.id),
                content=str(content),
                vector=query_vector,
                metadata=metadata,
                custom_fields=custom_fields,
                score=distance_score,
                rank=rank,
            ))
        return VectorSearchResponse(
            results=vector_results,
            total=len(vector_results),
            query_vector=query_vector,
        )
