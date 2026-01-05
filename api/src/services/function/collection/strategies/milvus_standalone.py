"""
Milvus Standalone 集合管理策略 (Docker 部署)
"""
import time
from typing import Any, Dict, List, Optional, Tuple
from src.schemas.collection import CollectionCreate, CollectionInfo, CollectionListResponse, CollectionPagination
from src.services.function.collection.strategies.base import BaseCollectionStrategy
from src.core.logger import setup_logger

logger = setup_logger(__name__)


class MilvusStandaloneCollectionStrategy(BaseCollectionStrategy):
    """Milvus Standalone (Docker 部署) 集合管理策略"""

    def __init__(self, provider_config: Dict[str, Any]):
        super().__init__(provider_config)
        self._connection_alias = f"milvus_standalone_{int(time.time())}"
        self._connection_error = None
        self._is_connected = False
        # 不在初始化时直接连接，延迟到真正使用时
        # self._connect()

    def check_connection(self) -> Tuple[bool, str]:
        """
        检查 Milvus 连接状态

        Returns:
            Tuple[bool, str]: (是否连接成功, 错误信息或成功信息)
        """
        try:
            from pymilvus import connections, utility
        except ImportError:
            return False, "未安装 pymilvus 库，请安装: pip install pymilvus"

        # 如果之前有连接错误且未重新连接，返回错误
        if self._connection_error and not self._is_connected:
            return False, self._connection_error

        # 尝试连接
        try:
            self._connect()
        except Exception as e:
            error_msg = f"连接失败: {str(e)}"
            self._connection_error = error_msg
            self._is_connected = False
            return False, error_msg

        # 测试连接是否真正可用
        try:
            # 尝试列出集合来验证连接
            utility.list_collections(using=self._connection_alias)
            self._is_connected = True
            self._connection_error = None

            host = self.config.get("host", "localhost")
            port = self.config.get("port", 19530)
            return True, f"成功连接到 Milvus Standalone ({host}:{port})"
        except Exception as e:
            error_msg = f"连接已建立但无法访问: {str(e)}"
            self._connection_error = error_msg
            self._is_connected = False
            return False, error_msg

    def _connect(self):
        """建立连接到 Milvus Standalone 服务器"""
        try:
            from pymilvus import connections
        except ImportError:
            logger.error("未安装 pymilvus 库，无法使用 Milvus 策略")
            raise RuntimeError("请安装 pymilvus 库: pip install pymilvus")

        # 检查是否已存在同名连接
        if self._connection_alias in connections.list_connections():
            self._is_connected = True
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
            self._is_connected = True
            self._connection_error = None
        except Exception as e:
            logger.error(f"连接 Milvus Standalone 失败: {str(e)}")
            self._is_connected = False
            self._connection_error = str(e)
            raise RuntimeError(f"无法连接到 Milvus Standalone ({host}:{port}): {str(e)}")

    def list_collections(self, page: int = 1, page_size: int = 20) -> CollectionListResponse:
        """分页查询集合列表"""
        from pymilvus import utility

        # 确保连接已建立
        if not self._is_connected:
            try:
                self._connect()
            except Exception as e:
                logger.error(f"列出集合前连接失败: {e}")
                raise RuntimeError(f"无法连接到 Milvus: {str(e)}")

        try:
            all_names = utility.list_collections(using=self._connection_alias)
        except Exception as e:
            logger.error(f"列出集合失败: {e}")
            return CollectionListResponse(
                items=[],
                pagination=CollectionPagination(page=page, page_size=page_size, total=0, total_pages=0)
            )

        total = len(all_names)

        # 分页
        start = (page - 1) * page_size
        end = start + page_size
        paged_names = all_names[start:end]

        items = []
        for name in paged_names:
            info = self.get_collection(name)
            if info:
                items.append(info)

        total_pages = (total + page_size - 1) // page_size if total > 0 else 0

        return CollectionListResponse(
            items=items,
            pagination=CollectionPagination(
                page=page,
                page_size=page_size,
                total=total,
                total_pages=total_pages
            )
        )

    def create_collection(self, data: CollectionCreate, index_type: str = None) -> CollectionInfo:
        """新增集合"""
        from pymilvus import Collection, FieldSchema, CollectionSchema, DataType

        # 确保连接已建立
        if not self._is_connected:
            try:
                self._connect()
            except Exception as e:
                logger.error(f"创建集合前连接失败: {e}")
                raise RuntimeError(f"无法连接到 Milvus: {str(e)}")

        # 1. 确定向量数据类型
        v_type = DataType.FLOAT_VECTOR
        if data.vector_type.upper() == "INT8":
            try:
                v_type = DataType.INT8_VECTOR
            except AttributeError:
                logger.warning("当前 pymilvus 版本不支持 INT8_VECTOR，回退到 FLOAT_VECTOR")
                v_type = DataType.FLOAT_VECTOR

        # 2. 定义基础字段
        fields = [
            FieldSchema(name="id", dtype=DataType.INT64, is_primary=True, auto_id=True),
            FieldSchema(name="content", dtype=DataType.VARCHAR, max_length=65535),
            FieldSchema(name="vector", dtype=v_type, dim=data.dimension),
            FieldSchema(name="metadata", dtype=DataType.JSON)
        ]

        # 3. 添加自定义字段
        if data.schema_fields:
            type_map = {
                "int": DataType.INT32,
                "long": DataType.INT64,
                "float": DataType.FLOAT,
                "string": DataType.VARCHAR,
                "bool": DataType.BOOL,
                "array_int": DataType.ARRAY,
                "array_long": DataType.INT64,
                "array_float": DataType.FLOAT,
                "array_string": DataType.VARCHAR
            }

            for field_def in data.schema_fields:
                f_name = field_def.get("name")
                f_type_str = field_def.get("type", "STRING").lower()

                if f_name and f_name not in ["id", "content", "vector", "metadata"]:
                    extra_params = {}

                    if f_type_str.startswith("array_"):
                        element_type_str = f_type_str.replace("array_", "")
                        element_type = DataType.INT32
                        if element_type_str == "long":
                            element_type = DataType.INT64
                        elif element_type_str == "float":
                            element_type = DataType.FLOAT
                        elif element_type_str == "string":
                            element_type = DataType.VARCHAR
                            extra_params["max_length"] = 255

                        fields.append(FieldSchema(
                            name=f_name,
                            dtype=DataType.ARRAY,
                            element_type=element_type,
                            max_capacity=100,
                            **extra_params
                        ))
                    else:
                        milvus_type = DataType.VARCHAR
                        if f_type_str == "int":
                            milvus_type = DataType.INT32
                        elif f_type_str == "long":
                            milvus_type = DataType.INT64
                        elif f_type_str == "float":
                            milvus_type = DataType.FLOAT
                        elif f_type_str == "bool":
                            milvus_type = DataType.BOOL
                        elif f_type_str == "string":
                            milvus_type = DataType.VARCHAR
                            extra_params["max_length"] = 255

                        fields.append(FieldSchema(name=f_name, dtype=milvus_type, **extra_params))

        schema = CollectionSchema(fields, description=data.description or "")

        # 4. 创建集合
        collection = Collection(name=data.name, schema=schema, using=self._connection_alias)

        # 5. 创建索引
        # 映射度量类型
        metric_map = {
            "Cosine": "COSINE",
            "DotProduct": "IP",
            "Euclidean": "L2"
        }
        milvus_metric = metric_map.get(data.metric_type, "COSINE")

        # 获取索引类型，优先级：index_type 参数 > 请求参数 > 数据库配置 > 默认 HNSW
        final_index_type = (
            index_type or
            data.parameters.get("index_type") or
            self.config.get("index_type") or
            "HNSW"
        )

        # Milvus Standalone 支持更多索引类型
        index_params = {
            "metric_type": milvus_metric,
            "index_type": final_index_type,
            "params": {}
        }

        # 根据索引类型配置参数
        if final_index_type == "HNSW":
            index_params["params"] = {"M": 16, "efConstruction": 200}
        elif final_index_type == "IVF_FLAT":
            index_params["params"] = {"nlist": 1024}
        elif final_index_type == "IVF_SQ8":
            index_params["params"] = {"nlist": 1024}
        elif final_index_type == "IVF_PQ":
            index_params["params"] = {"nlist": 1024, "m": 8}
        # FLAT 不需要额外参数

        collection.create_index(field_name="vector", index_params=index_params)

        return self.get_collection(data.name)

    def delete_collection(self, name: str) -> bool:
        """删除集合"""
        from pymilvus import utility

        # 确保连接已建立
        if not self._is_connected:
            try:
                self._connect()
            except Exception as e:
                logger.error(f"删除集合前连接失败: {e}")
                raise RuntimeError(f"无法连接到 Milvus: {str(e)}")

        if utility.has_collection(name, using=self._connection_alias):
            utility.drop_collection(name, using=self._connection_alias)
            return True
        return False

    def get_collection(self, name: str) -> Optional[CollectionInfo]:
        """获取集合详情"""
        from pymilvus import utility, Collection, DataType

        # 确保连接已建立
        if not self._is_connected:
            try:
                self._connect()
            except Exception as e:
                logger.error(f"获取集合前连接失败: {e}")
                raise RuntimeError(f"无法连接到 Milvus: {str(e)}")

        if not utility.has_collection(name, using=self._connection_alias):
            return None

        col = Collection(name, using=self._connection_alias)
        # 获取维度和向量类型
        dimension = 0
        vector_type = "FLOAT"
        for field in col.schema.fields:
            if field.dtype == DataType.FLOAT_VECTOR:
                dimension = field.params.get("dim", 0)
                vector_type = "FLOAT"
            elif field.dtype == getattr(DataType, "INT8_VECTOR", -1):
                dimension = field.params.get("dim", 0)
                vector_type = "INT8"

        # 获取度量类型和索引类型
        metric_type = "L2"
        index_type = "HNSW"
        try:
            if col.has_index():
                for idx in col.indexes:
                    params = idx.params
                    if params:
                        metric_type = params.get("metric_type", metric_type)
                        index_type = params.get("index_type", index_type)
                        break
        except Exception as e:
            logger.warning(f"获取索引信息失败: {e}")
            metric_type = "L2"

        # 获取 fields_schema
        fields_schema = {}
        for field in col.schema.fields:
            if field.name not in ["id", "vector", "content", "metadata"]:
                type_name = str(field.dtype).split(".")[-1]
                fields_schema[field.name] = type_name

        return CollectionInfo(
            name=name,
            description=col.description,
            dimension=dimension,
            vector_type=vector_type,
            metric_type=metric_type,
            index_type=index_type,
            status="loaded" if utility.load_state(name, using=self._connection_alias) == "Loaded" else "exists",
            count=col.num_entities,
            fields_schema=fields_schema
        )
