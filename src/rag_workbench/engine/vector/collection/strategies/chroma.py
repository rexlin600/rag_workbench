"""
Chroma 集合管理策略
"""
import logging
from typing import Any, Dict, Optional, Tuple

from rag_workbench.engine.vector.collection.base import BaseCollectionStrategy
from rag_workbench.schemas.configuration.req.collection_req import CollectionCreate
from rag_workbench.schemas.configuration.resp.collection_resp import (
    CollectionInfo,
    CollectionListResponse,
)
from rag_workbench.schemas.pipeline.resp.pagination_resp import PaginationInfo

logger = logging.getLogger(__name__)


class ChromaCollectionStrategy(BaseCollectionStrategy):
    """Chroma 向量数据库集合管理策略"""

    def __init__(self, provider_config: Dict[str, Any]):
        super().__init__(provider_config)
        self._client = None
        self._connection_error = None
        self.chromadb = None
        # 不在初始化时检查库，而是在实际使用时检查

    @property
    def client(self):
        """懒加载客户端"""
        if self._client is None:
            self._client = self._init_client()
        return self._client

    def _init_client(self):
        """初始化 Chroma 客户端（支持 local 持久化模式和 http 远程模式）"""
        # 检查库是否安装
        if self.chromadb is None:
            try:
                import chromadb
                self.chromadb = chromadb
            except ImportError:
                raise RuntimeError("未安装 chromadb 库，请安装: pip install chromadb") from None

        import os
        # 向后兼容：旧配置只有 host/port 而无 mode 字段时，有 host 则沿用 HTTP 模式
        # 统一 lowercase，兼容 CHROMA_MODE=LOCAL/HTTP 等大写 env var 写法
        if "mode" in self.config:
            mode = str(self.config["mode"]).strip().lower()
        elif self.config.get("host"):
            mode = "http"
        else:
            mode = "local"

        if mode not in ("local", "http"):
            error_msg = f"无效的 Chroma 模式 '{mode}'，仅支持 'local' 或 'http'"
            logger.error(error_msg)
            self._connection_error = error_msg
            raise ValueError(error_msg)

        try:
            if mode == "local":
                data_path = self.config.get("data_path") or ""
                if not data_path:
                    from rag_workbench.utils.runtime_paths_util import RUNTIME_DATA_ROOT
                    data_path = str(RUNTIME_DATA_ROOT / "chroma")
                os.makedirs(data_path, exist_ok=True)
                client = self.chromadb.PersistentClient(path=data_path)
                self._connection_error = None
                return client
            else:
                host = self.config.get("host", "localhost")
                port = self.config.get("port", 8000)
                client = self.chromadb.HttpClient(host=host, port=int(port))
                client.heartbeat()
                self._connection_error = None
                return client
        except Exception as e:
            if mode == "local":
                data_path = self.config.get("data_path") or ""
                error_msg = f"无法创建 Chroma 本地客户端 (path={data_path or 'default'}): {str(e)}"
            else:
                host = self.config.get("host", "localhost")
                port = self.config.get("port", 8000)
                error_msg = f"无法连接到 Chroma ({host}:{port}): {str(e)}"
            logger.error(error_msg)
            self._connection_error = error_msg
            raise RuntimeError(error_msg) from None

    def check_connection(self) -> Tuple[bool, str]:
        """
        检查 Chroma 连接状态

        Returns:
            Tuple[bool, str]: (是否连接成功, 错误信息或成功信息)
        """
        if self._connection_error:
            return False, self._connection_error

        # 首先检查库是否安装
        if self.chromadb is None:
            try:
                import chromadb
                self.chromadb = chromadb
            except ImportError:
                error_msg = "未安装 chromadb 库，请安装: pip install chromadb"
                self._connection_error = error_msg
                return False, error_msg

        if "mode" in self.config:
            mode = str(self.config["mode"]).strip().lower()
        elif self.config.get("host"):
            mode = "http"
        else:
            mode = "local"
        try:
            client = self.client
            if mode == "http":
                client.heartbeat()
                host = self.config.get("host", "localhost")
                port = self.config.get("port", 8000)
                return True, f"成功连接到 Chroma HTTP ({host}:{port})"
            else:
                client.list_collections()
                data_path = self.config.get("data_path") or ""
                if not data_path:
                    from rag_workbench.utils.runtime_paths_util import RUNTIME_DATA_ROOT
                    data_path = str(RUNTIME_DATA_ROOT / "chroma")
                return True, f"Chroma 本地模式就绪 (path={data_path})"
        except Exception as e:
            error_msg = f"连接 Chroma 失败: {str(e)}"
            self._connection_error = error_msg
            return False, error_msg

    def list_collections(
        self, page: int = 1, page_size: int = 20, include_stats: bool = False
    ) -> CollectionListResponse:
        """分页查询集合列表"""
        try:
            # 获取所有集合
            collections = self.client.list_collections()

            total = len(collections)

            # 分页
            start = (page - 1) * page_size
            end = start + page_size
            paged_collections = collections[start:end]

            items = []
            for collection in paged_collections:
                info = self.get_collection(collection.name)
                if info:
                    items.append(info)

            total_pages = (total + page_size - 1) // page_size if total > 0 else 0

            return CollectionListResponse(
                items=items,
                pagination=PaginationInfo(
                    page=page,
                    page_size=page_size,
                    total=total,
                    total_pages=total_pages
                )
            )
        except Exception as e:
            logger.error("列出 Chroma 集合失败 错误=%s", e)
            raise RuntimeError(f"列出集合失败: {str(e)}") from None

    def create_collection(self, data: CollectionCreate, index_type: str = None) -> CollectionInfo:
        """新增集合"""
        try:
            # Chroma 的度量类型映射（兼容显示名和 schema 原始值，大小写不敏感）
            metric_map = {
                "cosine": "cosine",
                "dotproduct": "ip",
                "ip": "ip",
                "euclidean": "l2",
                "l2": "l2",
            }
            chroma_metric = metric_map.get((data.metric_type or "cosine").lower(), "cosine")

            # 写入 hnsw:space，确保搜索时距离公式与创建时一致
            metadata: Dict[str, Any] = {"hnsw:space": chroma_metric}
            if data.description:
                metadata["description"] = data.description

            # 提取 HNSW 索引参数（若有传入）
            hnsw_keys = [
                "hnsw:construction_ef",
                "hnsw:M",
                "hnsw:search_ef",
                "hnsw:batch_size",
                "hnsw:sync_threshold",
            ]
            for k in hnsw_keys:
                val = data.parameters.get(k)
                if val is None:
                    val = data.parameters.get(k.replace("hnsw:", ""))
                if val is not None and str(val).strip() != "":
                    try:
                        metadata[k] = int(val)
                    except (ValueError, TypeError):
                        pass

            if data.dimension and data.dimension > 0:
                metadata["dimension"] = data.dimension

            # 添加自定义字段到元数据
            if data.schema_fields:
                metadata["schema_fields"] = data.schema_fields

            self.client.create_collection(
                name=data.name,
                metadata=metadata,
            )

            return self.get_collection(data.name)
        except Exception as e:
            logger.error("创建 Chroma 集合失败 错误=%s", e)
            raise RuntimeError(f"创建集合失败: {str(e)}") from None

    def delete_collection(self, name: str) -> bool:
        """删除集合"""
        try:
            self.client.delete_collection(name=name)
            return True
        except Exception as e:
            logger.error("删除 Chroma 集合失败 错误=%s", e)
            return False

    def get_collection(self, name: str) -> Optional[CollectionInfo]:
        """获取集合详情"""
        try:
            collection = self.client.get_collection(name=name)

            # 获取集合元数据
            metadata = collection.metadata or {}
            description = metadata.get("description", "")

            # 获取集合统计信息
            count = collection.count()

            # Chroma 不直接暴露维度，需要从数据中推断
            # 这里我们先设置为 0，实际使用时会根据插入的数据确定
            dimension = 0

            # 尝试从元数据中获取维度（如果之前存储过）
            if "dimension" in metadata:
                dimension = metadata.get("dimension", 0)

            # 从 hnsw:space 读取度量类型（create_collection 写入此 key）
            # 缺失时默认 l2（Chroma 内置默认），而非 cosine
            hnsw_space = metadata.get("hnsw:space", "l2")
            metric_reverse_map = {
                "cosine": "Cosine",
                "ip": "DotProduct",
                "l2": "Euclidean"
            }
            metric_type = metric_reverse_map.get(hnsw_space, "Cosine")

            # Chroma 使用 HNSW 索引
            index_type = "HNSW"

            # 获取字段 schema
            fields_schema = {}
            if "schema_fields" in metadata:
                schema_fields = metadata.get("schema_fields", [])
                for field in schema_fields:
                    field_name = field.get("name")
                    field_type = field.get("type", "STRING")
                    if field_name:
                        fields_schema[field_name] = field_type

            return CollectionInfo(
                name=name,
                description=description,
                dimension=dimension,
                vector_type="FLOAT",  # Chroma 使用浮点向量
                metric_type=metric_type,
                index_type=index_type,
                status="ready",  # Chroma 集合创建后即可用
                count=count,
                fields_schema=fields_schema
            )
        except Exception as e:
            logger.warning("获取 Chroma 集合 '%s' 失败 错误=%s", name, e)
            return None
