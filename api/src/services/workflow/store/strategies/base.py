"""
向量存储策略基类
"""
from abc import ABC, abstractmethod
from typing import Any, Dict, List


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
                        "embedding": [0.1, 0.2, ...],  # 向量数组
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
