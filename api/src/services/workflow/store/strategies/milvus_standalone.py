"""
Milvus Standalone 向量存储策略 (Docker 部署)
"""
import time
from typing import Any, Dict, List

from src.services.workflow.store.strategies.base import BaseVectorStoreStrategy
from src.core.logger import setup_logger

logger = setup_logger(__name__)


class MilvusStandaloneVectorStoreStrategy(BaseVectorStoreStrategy):
    """Milvus Standalone 向量存储策略 (Docker 部署)"""

    def __init__(self, provider_config: Dict[str, Any]):
        super().__init__(provider_config)
        self._connection_alias = f"milvus_standalone_store_{int(time.time())}"
        self._connect()

    def _connect(self):
        """建立连接到 Milvus Standalone 服务器"""
        try:
            from pymilvus import connections
        except ImportError:
            logger.error("未安装 pymilvus 库，无法使用 Milvus 策略")
            raise RuntimeError("请安装 pymilvus 库: pip install pymilvus")

        # 检查是否已存在同名连接
        if self._connection_alias in connections.list_connections():
            return

        # 获取连接参数
        host = self.config.get("host", "localhost")
        port = self.config.get("port", 19530)
        user = self.config.get("user", "")
        password = self.config.get("password", "")

        # 构建连接参数
        conn_params = {
            "alias": self._connection_alias,
            "host": host,
            "port": int(port)
        }

        # 如果提供了用户名和密码
        if user:
            conn_params["user"] = user
        if password:
            conn_params["password"] = password

        logger.info(f"正在连接 Milvus Standalone: {host}:{port}")

        try:
            connections.connect(**conn_params)
            logger.info(f"成功连接到 Milvus Standalone (alias={self._connection_alias})")
        except Exception as e:
            logger.error(f"连接 Milvus Standalone 失败: {str(e)}")
            raise RuntimeError(f"无法连接到 Milvus Standalone ({host}:{port}): {str(e)}")

    def batch_insert_vectors(
        self,
        collection_name: str,
        vectors: List[Dict[str, Any]],
        dimension: int
    ) -> int:
        """
        批量插入向量到 Milvus Standalone Collection

        Args:
            collection_name: Collection 名称
            vectors: 向量数据列表
            dimension: 向量维度

        Returns:
            成功插入的向量数量
        """
        try:
            from pymilvus import Collection
        except ImportError:
            raise RuntimeError("请安装 pymilvus 库: pip install pymilvus")

        if not vectors:
            return 0

        try:
            # 获取 Collection
            collection = Collection(collection_name, using=self._connection_alias)
            logger.info(f"准备向 Collection '{collection_name}' 插入 {len(vectors)} 个向量")

            # 提取基础字段数据
            contents = []
            embeddings = []
            metadatas = []

            for idx, item in enumerate(vectors):
                # 确保 content 是字符串
                content = item.get("content", "")

                # 处理 None 值
                if content is None:
                    content = ""

                # 处理 list 类型
                elif isinstance(content, list):
                    # 处理列表中的每个元素
                    content_parts = []
                    for c in content:
                        if isinstance(c, str):
                            content_parts.append(c)
                        else:
                            content_parts.append(str(c))
                    content = "\n".join(content_parts)

                # 处理其他非字符串类型
                elif not isinstance(content, str):
                    content = str(content)

                # 最终验证：确保 content 是字符串
                if not isinstance(content, str):
                    content = str(content)

                contents.append(content)
                embeddings.append(item.get("embedding", []))
                metadatas.append(item.get("metadata", {}))

            # 提取自定义字段
            field_data = {}
            schema_fields = collection.schema.fields

            # 找出自定义字段（排除基础字段）
            custom_field_names = []
            for field in schema_fields:
                if field.name not in ["id", "content", "vector", "metadata"]:
                    custom_field_names.append(field.name)
                    field_data[field.name] = []

            # 从 metadata.schema.fields 中提取自定义字段值
            for item in vectors:
                metadata = item.get("metadata", {})
                schema = metadata.get("schema", {})
                fields = schema.get("fields", [])

                # 将 fields 数组转换为字典，方便查找
                field_value_map = {}
                for field in fields:
                    if isinstance(field, dict) and "name" in field and "value" in field:
                        field_value_map[field["name"]] = field["value"]

                # 填充自定义字段值
                for field_name in custom_field_names:
                    value = field_value_map.get(field_name)
                    field_data[field_name].append(value)

            # 组装插入数据 - 使用行式格式（每行一个字典）
            insert_data = []
            for i in range(len(contents)):
                row = {
                    "content": contents[i],
                    "vector": embeddings[i],
                    "metadata": metadatas[i]
                }
                # 添加自定义字段
                for field_name in field_data:
                    if i < len(field_data[field_name]):
                        row[field_name] = field_data[field_name][i]
                insert_data.append(row)

            # 执行插入
            result = collection.insert(insert_data)

            # ⚠️ 性能优化：不立即调用 flush()
            # flush() 会强制将数据刷到磁盘，非常耗时（每次可能耗时数秒）
            # Milvus 会自动定期刷盘，或者在查询时自动刷盘
            # 如果需要立即可见性，可以在所有批次插入完成后调用一次 flush()

            insert_count = result.insert_count
            logger.info(f"成功向 Collection '{collection_name}' 插入 {insert_count} 个向量")

            return insert_count

        except Exception as e:
            logger.error(f"Milvus Standalone 批量插入失败: {str(e)}", exc_info=True)
            raise RuntimeError(f"Milvus Standalone 批量插入失败: {str(e)}")

    def flush(self, collection_name: str) -> None:
        """
        刷新 Collection 数据到持久化存储

        将内存中的数据强制刷写到磁盘，确保数据持久化。
        通常在所有批次插入完成后调用一次即可。

        Args:
            collection_name: Collection 名称
        """
        try:
            from pymilvus import Collection

            collection = Collection(collection_name, using=self._connection_alias)
            collection.flush()
            logger.info(f"Collection '{collection_name}' 数据已刷新到持久化存储")
        except Exception as e:
            logger.error(f"刷新 Collection '{collection_name}' 失败: {str(e)}")
            # flush 失败不抛出异常，因为数据已经插入，只是可能还未持久化
            # Milvus 会在后台自动刷盘
