"""
DashVector 向量存储策略
"""
import os
from typing import Any, Dict, List

from src.services.function.store.strategies.base import BaseVectorStoreStrategy
from src.core.logger import setup_logger

logger = setup_logger(__name__)


class DashVectorVectorStoreStrategy(BaseVectorStoreStrategy):
    """DashVector 向量存储策略"""

    def __init__(self, provider_config: Dict[str, Any]):
        super().__init__(provider_config)
        try:
            import dashvector
            self.dashvector = dashvector
        except ImportError:
            logger.error("未安装 dashvector 库，无法使用 DashVector 策略")
            raise RuntimeError("请安装 dashvector 库: pip install dashvector")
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
            logger.info(f"当前配置中的键: {list(self.config.keys())}")
            raise ValueError(
                "DashVector 需要配置 Api-Key (DASHVECTOR_API_KEY) 和 Endpoint (DASHVECTOR_ENDPOINT)"
            )

        return self.dashvector.Client(api_key=api_key, endpoint=endpoint)

    def batch_insert_vectors(
        self,
        collection_name: str,
        vectors: List[Dict[str, Any]],
        dimension: int
    ) -> int:
        """
        批量插入向量到 DashVector Collection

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

            logger.info(f"准备向 Collection '{collection_name}' 插入 {len(vectors)} 个向量")

            # 构建 DashVector Doc 列表
            docs = []
            for idx, item in enumerate(vectors):
                # 提取基础数据
                content = item.get("content", "")

                # 确保 content 是字符串
                if isinstance(content, list):
                    logger.warning(f"向量 {idx} 的 content 是 list 类型，将转换为字符串")
                    content = "\n".join(str(c) for c in content)
                elif not isinstance(content, str):
                    logger.warning(f"向量 {idx} 的 content 是 {type(content)} 类型，将转换为字符串")
                    content = str(content)

                embedding = item.get("embedding", [])
                metadata = item.get("metadata", {})

                # 组装字段（DashVector 使用扁平化的 fields）
                fields = {
                    "content": content,
                    "embedding_id": metadata.get("embedding_id"),
                    "word_count": metadata.get("word_count", 0),
                    "dimension": metadata.get("dimension", dimension),
                }

                # 添加自定义字段（从 field_values 中提取）
                field_values = metadata.get("field_values", {})
                for field_name, field_value in field_values.items():
                    fields[field_name] = field_value

                # 创建 Doc
                doc_id = metadata.get("embedding_id", "")
                doc = self.dashvector.Doc(
                    id=doc_id,
                    vector=embedding,
                    fields=fields
                )
                docs.append(doc)

            # 执行批量插入（使用 upsert）
            resp = collection.upsert(docs)

            # 检查响应
            if not resp:
                raise RuntimeError(f"DashVector upsert 失败: {resp.message if hasattr(resp, 'message') else 'Unknown error'}")

            insert_count = len(docs)
            logger.info(f"成功向 Collection '{collection_name}' 插入 {insert_count} 个向量")

            return insert_count

        except Exception as e:
            logger.error(f"DashVector 批量插入失败: {str(e)}", exc_info=True)
            raise RuntimeError(f"DashVector 批量插入失败: {str(e)}")
