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
