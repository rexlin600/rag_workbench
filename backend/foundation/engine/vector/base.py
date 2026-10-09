"""向量策略基类与共享数据类（store 与 search 两轴的唯一来源）。

历史上写入侧（原 ``vector/store/base.py``）与检索侧（原 ``vector/search/base.py``）
各持一份基类与字段常量，两侧的 ``RESERVED_FIELD_NAMES`` 已漂移出 6 个字段差集，
写侧可见的 ``ref_chunk_id`` 等在读回时被吞掉。现合并为一处：

- 字段契约与装配逻辑 → ``foundation.engine.vector.fields``
- 读写统一接口 → 本模块 ``BaseVectorStoreStrategy``

本模块同时从 ``fields`` 转出字段常量，兼容既有的 ``from ...base import
RESERVED_FIELD_NAMES`` 引用写法。
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from foundation.engine.vector.fields import (
    BASE_METADATA_FIELDS,
    IDENTITY_FIELD_NAMES,
    PARENT_CHILD_FIELD_NAMES,
    PARENT_CHILD_OFFSET_FIELD_NAMES,
    READ_NON_CUSTOM_FIELDS,
    RESERVED_FIELD_NAMES,
    build_base_metadata_from_fields,
    custom_field_names_from_schema,
    flatten_metadata,
)

__all__ = [
    "RESERVED_FIELD_NAMES",
    "PARENT_CHILD_FIELD_NAMES",
    "PARENT_CHILD_OFFSET_FIELD_NAMES",
    "BASE_METADATA_FIELDS",
    "IDENTITY_FIELD_NAMES",
    "READ_NON_CUSTOM_FIELDS",
    "flatten_metadata",
    "build_base_metadata_from_fields",
    "custom_field_names_from_schema",
    "VectorDataQueryResult",
    "VectorDataListResponse",
    "VectorSearchResult",
    "VectorSearchResponse",
    "CollectionInfo",
    "VectorDBCapability",
    "BaseVectorStoreStrategy",
]


@dataclass
class VectorDataQueryResult:
    """向量数据查询结果"""
    id: str  # 改为字符串类型，避免 JavaScript 精度丢失问题（Milvus ID 可能超过 2^53）
    content: str
    vector: List[float]
    metadata: Dict[str, Any]
    # 自定义字段
    custom_fields: Dict[str, Any]


@dataclass
class VectorDataListResponse:
    """向量数据列表响应"""
    items: List[VectorDataQueryResult]
    total: int
    page: int
    page_size: int
    total_pages: int


@dataclass
class VectorSearchResult:
    """向量相似度检索结果"""
    id: str  # 向量数据 ID
    content: str  # 文本内容
    vector: List[float]  # 向量数组
    metadata: Dict[str, Any]  # 元数据
    custom_fields: Dict[str, Any]  # 自定义字段
    score: float  # 标准化相似度分数 (0-1)
    rank: int  # 排名（从1开始）
    raw_score: Optional[float] = None  # 原始分数（向量数据库返回的原始值）


@dataclass
class VectorSearchResponse:
    """向量相似度检索响应"""
    results: List[VectorSearchResult]  # 检索结果列表
    total: int  # 结果总数
    query_vector: Optional[List[float]]  # 查询向量（可选返回）
    metric_type: Optional[str] = None  # 度量类型
    vector_db_name: Optional[str] = None  # 向量数据库名称


@dataclass
class CollectionInfo:
    """集合信息"""
    name: str
    description: Optional[str] = None
    dimension: Optional[int] = None
    metric_type: Optional[str] = None
    count: Optional[int] = None
    created_at: Optional[str] = None


@dataclass
class VectorDBCapability:
    """向量数据库检索能力声明"""
    hybrid_search: str = "none"  # "native" | "none"
    # 按业务主键（embedding_id，Chroma/DashVector 即记录主键）批量反查能力，
    # 父子切块（Small-to-Big）父块回捞依赖此能力，不支持时降级为子块直出
    fetch_by_doc_id: bool = False
    # metadata 过滤下推能力："native"（检索时可按字段过滤）| "none"（仅客户端后过滤）
    metadata_filter: str = "none"


class BaseVectorStoreStrategy(ABC):
    """向量库策略统一接口：写入 / 读回 / 检索能力声明三合一。

    一个后端（Milvus / DashVector / PostgreSQL）实现本接口一次即可同时服务
    入库侧与检索侧，不再各自复制一份实现。
    """

    def __init__(self, provider_config: Dict[str, Any]):
        """
        初始化策略

        Args:
            provider_config: 供应商配置参数 (来自 vector_database.parameters)
        """
        self.config = provider_config

    def list_collections(self, page: int = 1, page_size: int = 20) -> List[CollectionInfo]:
        """
        获取集合列表（可选能力）

        集合生命周期的权威入口是 ``engine.vector.collection`` 轴；本方法只服务
        检索侧需要自行列举集合的场景，未提供该能力的实现抛 NotImplementedError。

        Args:
            page: 页码
            page_size: 每页数量

        Returns:
            List[CollectionInfo]: 集合信息列表
        """
        raise NotImplementedError(
            f"{self.__class__.__name__} 未实现集合列举（list_collections）。"
        )

    @abstractmethod
    def batch_insert_vectors(
        self,
        collection_name: str,
        vectors: List[Dict[str, Any]],
        dimension: int,
        enable_hybrid_search: bool = False,
    ) -> int:
        """
        批量插入向量到指定 Collection

        Args:
            collection_name: Collection 名称
            vectors: 向量数据列表，格式:
                [
                    {
                        "content": "文本内容",
                        "vector": [0.1, 0.2, ...],  # 向量数组
                        "metadata": {
                            "embedding_id": "xxx",
                            "word_count": 100,
                            "dimension": 1536,
                            "schema": {
                                "fields": [
                                    {"name": "title", "type": "string", "value": "xxx"},
                                    {"name": "author", "type": "string", "value": "yyy"}
                                ]
                            }
                        }
                    },
                    ...
                ]
            dimension: 向量维度

        Returns:
            成功插入的向量数量

        Raises:
            RuntimeError: 插入失败时抛出
            ValueError: 参数验证失败时抛出
        """
        pass

    @abstractmethod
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

        Args:
            collection_name: Collection 名称
            page: 页码，从 1 开始
            page_size: 每页数量
            expr: 过滤表达式（可选），如 "age > 18"
            output_fields: 输出字段列表（可选），默认 ["*"]

        Returns:
            VectorDataListResponse: 查询结果

        Raises:
            RuntimeError: 查询失败时抛出
        """
        pass

    @abstractmethod
    def get_vector_by_id(
        self,
        collection_name: str,
        vector_id: str
    ) -> Optional[VectorDataQueryResult]:
        """
        根据 ID 获取向量数据

        Args:
            collection_name: Collection 名称
            vector_id: 向量数据 ID（字符串类型）

        Returns:
            VectorDataQueryResult: 向量数据详情，不存在时返回 None

        Raises:
            RuntimeError: 查询失败时抛出
        """
        pass

    @abstractmethod
    def delete_vectors(
        self,
        collection_name: str,
        ids: List[str]
    ) -> int:
        """
        删除向量数据

        Args:
            collection_name: Collection 名称
            ids: 要删除的向量 ID 列表（字符串类型）

        Returns:
            成功删除的数量

        Raises:
            RuntimeError: 删除失败时抛出
        """
        pass

    def supports_parent_child_fields(self, collection_name: str) -> bool:
        """
        入库预检：目标 Collection 能否接受父子切块字段（chunk_level / parent_id）

        Chroma / DashVector 的 metadata 为 schema-free，默认放行；
        Milvus 需显式字段或开启 dynamic field，由子类覆盖检查。

        Args:
            collection_name: Collection 名称

        Returns:
            bool: 是否支持
        """
        return True

    def flush(self, collection_name: str) -> None:  # noqa: B027
        """
        刷新数据到持久化存储（可选方法）

        某些向量数据库需要显式调用 flush 来确保数据持久化。
        子类可以根据需要实现此方法。

        Args:
            collection_name: Collection 名称
        """
        # 默认实现：不做任何操作
        # 子类可以根据需要覆盖此方法
        pass

    def get_capabilities(self) -> VectorDBCapability:
        """返回当前 DB 实例的检索能力（子类可覆盖以提供更精确的声明）"""
        return VectorDBCapability(
            hybrid_search=self.config.get("hybrid_support", "none")
        )

    def get_vectors_by_doc_ids(
        self,
        collection_name: str,
        doc_ids: List[str],
    ) -> Dict[str, VectorDataQueryResult]:
        """
        按业务主键（embedding_id）批量反查记录，返回 {doc_id: 记录} 映射

        默认实现逐条调用 get_vector_by_id（适用于记录主键即 embedding_id 的后端，
        如 Chroma / DashVector）；Milvus 主键为自增 INT64，需子类按 embedding_id
        字段过滤实现。单条失败不阻断整体，未命中的 id 不出现在结果中。
        """
        results: Dict[str, VectorDataQueryResult] = {}
        for doc_id in doc_ids:
            try:
                item = self.get_vector_by_id(collection_name, doc_id)
            except Exception:
                item = None
            if item is not None:
                results[doc_id] = item
        return results

    def get_vectors_by_ref_chunk_ids(
        self,
        collection_name: str,
        ref_chunk_ids: List[str],
    ) -> Dict[str, VectorDataQueryResult]:
        """
        按来源切块 ID（ref_chunk_id）批量反查记录，返回 {ref_chunk_id: 记录}

        图检索溯源键 = 切块产物行 ID（GraphRAG 抽取消费的 JSONL id），与
        嵌入产物行 ID（embedding_id）分属两个产物——跨产物连接必须走本接口。
        默认实现退回 embedding_id 反查（适用于两 ID 同源的后端/旧集合）。
        """
        return self.get_vectors_by_doc_ids(collection_name, ref_chunk_ids)

    def hybrid_search(
        self,
        collection_name: str,
        query_vector: List[float],
        query_text: str,
        top_k: int = 10,
        sparse_top_k: int = 100,
        expr: Optional[str] = None,
        **kwargs: Any,
    ) -> "VectorSearchResponse":
        """混合检索默认实现：不支持时抛出 NotImplementedError，由调用层按降级策略处理"""
        raise NotImplementedError(
            f"{self.__class__.__name__} 未实现混合检索（hybrid_search），"
            f"请检查向量库 hybrid_support 配置是否与实际能力匹配。"
        )

    def sparse_search(
        self,
        collection_name: str,
        query_text: str,
        top_k: int = 10,
        expr: Optional[str] = None,
        **kwargs: Any,
    ) -> "VectorSearchResponse":
        """全库稀疏/词法召回。不支持时抛出 NotImplementedError，由调用层按降级策略处理。"""
        raise NotImplementedError(
            f"{self.__class__.__name__} 未实现稀疏检索（sparse_search），"
            f"请检查向量库 hybrid_support 配置是否与实际能力匹配。"
        )

    @abstractmethod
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

        Args:
            collection_name: Collection 名称
            query_vector: 查询向量
            top_k: 返回最相似的结果数量（默认10）
            expr: 过滤表达式（可选），如 "year > 2020"
            output_fields: 输出字段列表（可选），默认 ["*"]
            **search_params: 搜索参数，不同数据库可能支持不同参数：
                - Milvus: metric_type ("L2", "IP", "COSINE"), params ({"nprobe": 10})
                - DashVector: top_k, filter

        Returns:
            VectorSearchResponse: 检索结果

        Raises:
            RuntimeError: 检索失败时抛出
        """
        pass
