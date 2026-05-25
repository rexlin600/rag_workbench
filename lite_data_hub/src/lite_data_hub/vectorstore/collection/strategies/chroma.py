"""
Chroma 集合管理策略
"""
from typing import Any, Dict, Optional, Tuple

import logging

from lite_data_hub.vectorstore.collection.schemas import CollectionCreate
from lite_data_hub.vectorstore.collection.schemas import CollectionInfo, CollectionListResponse, PaginationInfo
from lite_data_hub.vectorstore.collection.base import BaseCollectionStrategy

logger = logging.getLogger(__name__)


class ChromaCollectionStrategy(BaseCollectionStrategy):
    """Chroma 向量数据库集合管理策略"""

    def __init__(self, provider_config: Dict[str, Any]):
        super().__init__(provider_config)
        self._client = None
        self._connection_error = None
        try:
            import chromadb
            self.chromadb = chromadb
        except ImportError:
            logger.error("未安装 chromadb 库，无法使用 Chroma 策略")
            self._connection_error = "未安装 chromadb 库，请安装: pip install chromadb"
            raise RuntimeError(self._connection_error)

    @property
    def client(self):
        """懒加载客户端"""
        if self._client is None:
            self._client = self._init_client()
        return self._client

    def _init_client(self):
        """初始化 Chroma 客户端（支持 local 持久化模式和 http 远程模式）"""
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
                    from pathlib import Path
                    data_path = str(Path.home() / ".local" / "share" / "ragwb" / "chroma")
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
            raise RuntimeError(error_msg)

    def check_connection(self) -> Tuple[bool, str]:
        """
        检查 Chroma 连接状态

        Returns:
            Tuple[bool, str]: (是否连接成功, 错误信息或成功信息)
        """
        if self._connection_error:
            return False, self._connection_error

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
                    from pathlib import Path
                    data_path = str(Path.home() / ".local" / "share" / "ragwb" / "chroma")
                return True, f"Chroma 本地模式就绪 (path={data_path})"
        except Exception as e:
            error_msg = f"连接 Chroma 失败: {str(e)}"
            self._connection_error = error_msg
            return False, error_msg

    def list_collections(self, page: int = 1, page_size: int = 20) -> CollectionListResponse:
        """分页查询集合列表"""
        try:
            offset = (page - 1) * page_size

            # Use server-side pagination when the API supports limit/offset (Chroma >= 0.4.x).
            # Older versions raise TypeError on unknown kwargs; fall back to in-memory slice.
            try:
                paged = self.client.list_collections(limit=page_size, offset=offset)
            except TypeError:
                all_cols = self.client.list_collections()
                total = len(all_cols)
                paged = all_cols[offset : offset + page_size]
            else:
                try:
                    total = self.client.count_collections()
                except Exception:
                    # count_collections() unavailable: iterate in batches to avoid any hard cap
                    _batch_size = 1000
                    _offset = 0
                    total = 0
                    while True:
                        try:
                            _batch = self.client.list_collections(limit=_batch_size, offset=_offset)
                        except TypeError:
                            _batch = self.client.list_collections()
                            total = len(_batch)
                            break
                        total += len(_batch)
                        if len(_batch) < _batch_size:
                            break
                        _offset += _batch_size

            items = []
            for col in paged:
                # Newer Chroma versions return bare string names; older return objects with .name
                name = col if isinstance(col, str) else col.name
                info = self.get_collection(name)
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
            logger.error(f"列出 Chroma 集合失败: {e}")
            raise RuntimeError(f"列出集合失败: {str(e)}")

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
            metadata: Dict[str, Any] = {"hnsw:space": chroma_metric, "dimension": data.dimension}
            if data.description:
                metadata["description"] = data.description

            # 添加自定义字段到元数据
            if data.schema_fields:
                metadata["schema_fields"] = data.schema_fields

            self.client.create_collection(
                name=data.name,
                metadata=metadata,
            )

            return self.get_collection(data.name)
        except Exception as e:
            logger.error(f"创建 Chroma 集合失败: {str(e)}")
            raise RuntimeError(f"创建集合失败: {str(e)}")

    def delete_collection(self, name: str) -> bool:
        """删除集合"""
        try:
            self.client.delete_collection(name=name)
            return True
        except Exception as e:
            logger.error(f"删除 Chroma 集合失败: {str(e)}")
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
            logger.warning(f"获取 Chroma 集合 '{name}' 失败: {str(e)}")
            return None
