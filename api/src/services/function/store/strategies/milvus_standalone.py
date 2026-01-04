"""
Milvus Standalone 向量存储策略 (Docker 部署)
"""
import time
from typing import Any, Dict, List

from src.services.function.store.strategies.base import BaseVectorStoreStrategy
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
                if isinstance(content, list):
                    logger.warning(f"向量 {idx} 的 content 是 list 类型，将转换为字符串: {type(content)}")
                    content = "\n".join(str(c) for c in content)
                elif not isinstance(content, str):
                    logger.warning(f"向量 {idx} 的 content 是 {type(content)} 类型，将转换为字符串")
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

            # 从 metadata.field_values 中提取自定义字段值
            for item in vectors:
                field_values = item.get("metadata", {}).get("field_values", {})
                for field_name in custom_field_names:
                    value = field_values.get(field_name)
                    field_data[field_name].append(value)

            # 组装插入数据
            insert_data = {
                "content": contents,
                "vector": embeddings,
                "metadata": metadatas,
                **field_data
            }

            # 验证数据类型（调试用）
            logger.debug(f"contents 列表长度: {len(contents)}, 类型: {type(contents)}")
            if contents:
                logger.debug(f"第一个 content 类型: {type(contents[0])}, 值预览: {str(contents[0])[:100]}")

            # 执行插入
            result = collection.insert(insert_data)

            # 确保数据持久化
            collection.flush()

            insert_count = result.insert_count
            logger.info(f"成功向 Collection '{collection_name}' 插入 {insert_count} 个向量")

            return insert_count

        except Exception as e:
            logger.error(f"Milvus Standalone 批量插入失败: {str(e)}", exc_info=True)
            raise RuntimeError(f"Milvus Standalone 批量插入失败: {str(e)}")
