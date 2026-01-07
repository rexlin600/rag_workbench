"""
向量存储策略基类
"""
from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional
from dataclasses import dataclass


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
    score: float  # 相似度分数/距离
    rank: int  # 排名（从1开始）


@dataclass
class VectorSearchResponse:
    """向量相似度检索响应"""
    results: List[VectorSearchResult]  # 检索结果列表
    total: int  # 结果总数
    query_vector: Optional[List[float]]  # 查询向量（可选返回）


class BaseVectorStoreStrategy(ABC):
    """向量存储策略基类"""

    def __init__(self, provider_config: Dict[str, Any]):
        """
        初始化策略

        Args:
            provider_config: 供应商配置参数 (来自 vector_database.parameters)
        """
        self.config = provider_config

    @abstractmethod
    def batch_insert_vectors(
        self,
        collection_name: str,
        vectors: List[Dict[str, Any]],
        dimension: int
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

    def flush(self, collection_name: str) -> None:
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
