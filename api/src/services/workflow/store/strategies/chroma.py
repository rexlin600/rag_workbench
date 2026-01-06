"""
Chroma 向量存储策略
"""
from typing import Any, Dict, List, Optional

from src.services.workflow.store.strategies.base import (
    BaseVectorStoreStrategy,
    VectorDataQueryResult,
    VectorDataListResponse
)
from src.core.logger import setup_logger

logger = setup_logger(__name__)


class ChromaVectorStoreStrategy(BaseVectorStoreStrategy):
    """Chroma 向量存储策略"""

    def __init__(self, provider_config: Dict[str, Any]):
        super().__init__(provider_config)
        try:
            import chromadb
            self.chromadb = chromadb
        except ImportError:
            logger.error("未安装 chromadb 库，无法使用 Chroma 策略")
            raise RuntimeError("请安装 chromadb 库: pip install chromadb")
        self.client = self._init_client()

    def _init_client(self):
        """初始化 Chroma 客户端"""
        # 获取连接参数
        host = self.config.get("host", "localhost")
        port = self.config.get("port", 8000)

        try:
            # 创建 HTTP 客户端
            client = self.chromadb.HttpClient(
                host=host,
                port=int(port)
            )

            # 测试连接
            client.heartbeat()

            logger.info(f"成功连接到 Chroma ({host}:{port})")
            return client
        except Exception as e:
            error_msg = f"无法连接到 Chroma ({host}:{port}): {str(e)}"
            logger.error(error_msg)
            raise RuntimeError(error_msg)

    def batch_insert_vectors(
        self,
        collection_name: str,
        vectors: List[Dict[str, Any]],
        dimension: int
    ) -> int:
        """
        批量插入向量到 Chroma Collection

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
            # 获取或创建 Collection
            try:
                collection = self.client.get_collection(name=collection_name)
            except Exception:
                # 集合不存在，创建新集合
                collection = self.client.create_collection(
                    name=collection_name,
                    metadata={"dimension": dimension}
                )

            logger.info(f"准备向 Collection '{collection_name}' 插入 {len(vectors)} 个向量")

            # 准备数据
            ids = []
            embeddings = []
            documents = []
            metadatas = []

            for item in vectors:
                # 提取基础数据
                content = item.get("content", "")
                embedding = item.get("vector", [])
                metadata = item.get("metadata", {})

                # 提取 ID
                doc_id = metadata.get("embedding_id", "")
                if not doc_id:
                    continue

                # 组装元数据（Chroma 的元数据必须是字符串、数字或布尔值）
                chroma_metadata = {
                    "word_count": metadata.get("word_count", 0),
                    "dimension": metadata.get("dimension", dimension),
                }

                # 添加自定义字段（从 schema.fields 中提取）
                schema = metadata.get("schema", {})
                fields = schema.get("fields", [])
                for field in fields:
                    if isinstance(field, dict) and "name" in field and "value" in field:
                        field_name = field["name"]
                        field_value = field["value"]
                        # Chroma 只支持基本类型，复杂类型需要序列化
                        if isinstance(field_value, (str, int, float, bool)):
                            chroma_metadata[field_name] = field_value
                        else:
                            # 复杂类型转为字符串
                            import json
                            try:
                                chroma_metadata[field_name] = json.dumps(field_value)
                            except Exception:
                                pass

                ids.append(doc_id)
                embeddings.append(embedding)
                documents.append(content)
                metadatas.append(chroma_metadata)

            if not ids:
                return 0

            # 批量插入（使用 upsert 以支持更新）
            collection.upsert(
                ids=ids,
                embeddings=embeddings,
                documents=documents,
                metadatas=metadatas
            )

            insert_count = len(ids)
            logger.info(f"成功向 Collection '{collection_name}' 插入 {insert_count} 个向量")

            return insert_count

        except Exception as e:
            logger.error(f"Chroma 批量插入失败: {str(e)}", exc_info=True)
            raise RuntimeError(f"Chroma 批量插入失败: {str(e)}")

    def query_vectors(
        self,
        collection_name: str,
        page: int = 1,
        page_size: int = 20,
        expr: Optional[str] = None,
        output_fields: Optional[List[str]] = None
    ) -> VectorDataListResponse:
        """查询向量数据 - Chroma 暂不支持复杂查询"""
        raise NotImplementedError("Chroma 暂不支持查询向量数据功能")

    def get_vector_by_id(
        self,
        collection_name: str,
        vector_id: str
    ) -> Optional[VectorDataQueryResult]:
        """根据 ID 获取向量数据 - Chroma 暂不支持"""
        raise NotImplementedError("Chroma 暂不支持根据 ID 查询向量数据功能")

    def delete_vectors(
        self,
        collection_name: str,
        ids: List[str]
    ) -> int:
        """删除向量数据 - Chroma 暂不支持批量删除"""
        raise NotImplementedError("Chroma 暂不支持批量删除向量数据功能")
