"""
DashVector 向量存储策略
"""
import logging
import os
from typing import Any, Dict, List, Optional

from rag_workbench.engine.sparse_encoder import get_dashvector_sparse_encoder
from rag_workbench.engine.vector.store.base import (
    BaseVectorStoreStrategy,
    VectorDataListResponse,
    VectorDataQueryResult,
    VectorSearchResponse,
    VectorSearchResult,
    build_base_metadata_from_fields,
)

logger = logging.getLogger(__name__)


class DashVectorVectorStoreStrategy(BaseVectorStoreStrategy):
    """DashVector 向量存储策略"""

    def __init__(self, provider_config: Dict[str, Any]):
        super().__init__(provider_config)
        try:
            import dashvector
            self.dashvector = dashvector
        except ImportError:
            logger.error("未安装 dashvector 库，无法使用 DashVector 策略")
            raise RuntimeError("请安装 dashvector 库: pip install dashvector") from None
        self.client = self._init_client()

    def _init_client(self):
        """初始化 DashVector 客户端 - 复用 collection 策略的初始化模式"""
        # 1. 尝试从配置或环境变量获取 Api-Key
        # 优先级：配置 api_key > 配置 DASHVECTOR_API_KEY > 配置 DASHSCOPE_API_KEY
        #        > 环境变量 DASHVECTOR_API_KEY > 环境变量 DASHSCOPE_API_KEY
        api_key = (
            self.config.get("api_key") or
            self.config.get("DASHVECTOR_API_KEY") or
            self.config.get("DASHSCOPE_API_KEY") or
            os.getenv("DASHVECTOR_API_KEY") or
            os.getenv("DASHSCOPE_API_KEY")
        )

        # 2. 尝试从配置或环境变量获取 Endpoint
        # 优先级：配置 DASHVECTOR_ENDPOINT > 配置 endpoint > 环境变量 DASHVECTOR_ENDPOINT
        endpoint = (
            self.config.get("DASHVECTOR_ENDPOINT") or
            self.config.get("endpoint") or
            os.getenv("DASHVECTOR_ENDPOINT")
        )

        if not api_key or not endpoint:
            logger.error(
                f"DashVector 初始化失败：缺失 Api-Key 或 Endpoint. "
                f"Status: api_key={'OK' if api_key else 'MISSING'}, "
                f"endpoint={'OK' if endpoint else 'MISSING'}"
            )
            raise ValueError(
                "DashVector 需要配置 Api-Key (DASHVECTOR_API_KEY) 和 Endpoint (DASHVECTOR_ENDPOINT)"
            )

        return self.dashvector.Client(api_key=api_key, endpoint=endpoint)

    def batch_insert_vectors(
        self,
        collection_name: str,
        vectors: List[Dict[str, Any]],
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
                doc_kwargs: Dict[str, Any] = {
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
            logger.error("DashVector 批量插入失败 错误=%s", e, exc_info=True)
            raise RuntimeError(f"DashVector 批量插入失败: {str(e)}") from None

    def query_vectors(
        self,
        collection_name: str,
        page: int = 1,
        page_size: int = 20,
        expr: Optional[str] = None,
        output_fields: Optional[List[str]] = None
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
    ) -> Optional[VectorDataQueryResult]:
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
                logger.warning("DashVector Collection '%s' 中未找到 ID 为 %s 的文档", collection_name, vector_id)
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
            logger.error("DashVector 根据 ID 查询向量失败 错误=%s", e, exc_info=True)
            # 如果文档不存在，返回 None 而不是抛出异常
            if "not found" in str(e).lower() or "不存在" in str(e):
                return None
            raise RuntimeError(f"DashVector 根据 ID 查询向量失败: {str(e)}") from None

    def delete_vectors(
        self,
        collection_name: str,
        ids: List[str]
    ) -> int:
        """删除向量数据 - DashVector 暂不支持批量删除"""
        raise NotImplementedError("DashVector 暂不支持批量删除向量数据功能")

    def similarity_search(
        self,
        collection_name: str,
        query_vector: List[float],
        top_k: int = 10,
        expr: Optional[str] = None,
        output_fields: Optional[List[str]] = None,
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
                logger.warning("DashVector Collection '%s' 未找到匹配结果", collection_name)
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
            logger.error("DashVector 向量检索失败 错误=%s", e, exc_info=True)
            raise RuntimeError(f"DashVector 向量检索失败: {str(e)}") from None
