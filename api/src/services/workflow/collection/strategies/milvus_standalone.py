"""
Milvus Standalone 集合管理策略 (Docker 部署)
使用 MilvusClient API (v2.4.x+)
"""
from typing import Any, Dict, Optional, Tuple
from src.schemas.collection import CollectionCreate, CollectionInfo, CollectionListResponse, CollectionPagination
from src.services.workflow.collection.strategies.base import BaseCollectionStrategy
from src.core.logger import setup_logger

logger = setup_logger(__name__)


# Milvus DataType 映射 (type -> type_name)
DATATYPE_MAP = {
    1: "BOOL",
    2: "INT8",
    3: "INT16",
    4: "INT32",
    5: "INT64",
    10: "FLOAT",
    11: "DOUBLE",
    20: "STRING",
    21: "VARCHAR",
    23: "ARRAY",
    100: "FLOAT_VECTOR",
    101: "FLOAT16_VECTOR",
    102: "BFLOAT16_VECTOR",
    111: "SPARSE_FLOAT_VECTOR",
}

# Milvus ConsistencyLevel 映射
CONSISTENCY_LEVEL_MAP = {
    0: "Strong",
    1: "Session",
    2: "Bounded",
    3: "Eventually",
    4: "Customized"
}


# 字符串类型到 Milvus DataType 的映射（用于创建自定义 Schema）
# 参考：https://milvus.io/api-reference/pymilvus/v2.4.x/MilvusClient/Collections/DataType.md
FIELD_TYPE_MAP: Dict[str, Any] = {}  # 延迟初始化，需要导入 DataType


def _get_field_type_map():
    """延迟导入 DataType 枚举并返回映射表"""
    global FIELD_TYPE_MAP
    if FIELD_TYPE_MAP:
        return FIELD_TYPE_MAP

    try:
        from pymilvus import DataType
        FIELD_TYPE_MAP = {
            # 布尔和整数类型
            'bool': DataType.BOOL,
            'int8': DataType.INT8,
            'int16': DataType.INT16,
            'int32': DataType.INT32,
            'int64': DataType.INT64,
            # 浮点类型
            'float': DataType.FLOAT,
            'double': DataType.DOUBLE,
            # 字符串类型
            'varchar': DataType.VARCHAR,
            'string': DataType.VARCHAR,  # 别名
            # 复杂类型
            'array': DataType.ARRAY,
            'json': DataType.JSON,
            # 向量类型（通常不用于预定义字段，但保留以支持）
            'float_vector': DataType.FLOAT_VECTOR,
            'binary_vector': DataType.BINARY_VECTOR,
            'float16_vector': DataType.FLOAT16_VECTOR,
            'bfloat16_vector': DataType.BFLOAT16_VECTOR,
            'sparse_float_vector': DataType.SPARSE_FLOAT_VECTOR,
        }
    except ImportError:
        logger.error("未安装 pymilvus 库")
        FIELD_TYPE_MAP = {}

    return FIELD_TYPE_MAP


class MilvusStandaloneCollectionStrategy(BaseCollectionStrategy):
    """Milvus Standalone (Docker 部署) 集合管理策略 - 使用 MilvusClient API"""

    def __init__(self, provider_config: Dict[str, Any]):
        super().__init__(provider_config)
        self._client = None
        self._connection_error = None
        self._is_connected = False

    @property
    def client(self):
        """懒加载 MilvusClient 客户端"""
        if self._client is None:
            self._client = self._init_client()
        return self._client

    def _init_client(self):
        """初始化 MilvusClient"""
        try:
            from pymilvus import MilvusClient
        except ImportError:
            logger.error("未安装 pymilvus 库，无法使用 Milvus 策略")
            raise RuntimeError("请安装 pymilvus 库: pip install pymilvus")

        # 获取连接参数
        host = self.config.get("host", "localhost")
        port = self.config.get("port", 19530)

        # 构建连接 URI
        uri = f"http://{host}:{port}"

        logger.info(f"正在初始化 MilvusClient: {uri}")

        try:
            client = MilvusClient(uri=uri)
            logger.info(f"成功创建 MilvusClient: {uri}")
            self._is_connected = True
            self._connection_error = None
            return client
        except Exception as e:
            logger.error(f"创建 MilvusClient 失败: {str(e)}")
            self._is_connected = False
            self._connection_error = str(e)
            raise RuntimeError(f"无法创建 MilvusClient ({uri}): {str(e)}")

    def check_connection(self) -> Tuple[bool, str]:
        """
        检查 Milvus 连接状态

        Returns:
            Tuple[bool, str]: (是否连接成功, 错误信息或成功信息)
        """
        if self._connection_error and not self._is_connected:
            return False, self._connection_error

        try:
            # 尝试列出集合来验证连接
            self.client.list_collections()
            self._is_connected = True
            self._connection_error = None

            host = self.config.get("host", "localhost")
            port = self.config.get("port", 19530)
            return True, f"成功连接到 Milvus Standalone ({host}:{port})"
        except Exception as e:
            error_msg = f"连接失败: {str(e)}"
            self._connection_error = error_msg
            self._is_connected = False
            return False, error_msg

    def list_collections(self, page: int = 1, page_size: int = 20) -> CollectionListResponse:
        """分页查询集合列表"""
        try:
            # 使用 MilvusClient.list_collections() 获取集合名称列表
            all_names = self.client.list_collections()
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

    def get_collection(self, name: str) -> Optional[CollectionInfo]:
        """获取集合详情"""
        try:
            # 1. 使用 MilvusClient.describe_collection() 获取集合详情
            desc = self.client.describe_collection(collection_name=name)
            logger.info(f"Milvus describe_collection '{name}' response: {desc}")
        except Exception as e:
            # 判断是否是不存在
            error_msg = str(e).lower()
            exception_name = type(e).__name__.lower()
            if any(keyword in exception_name or keyword in error_msg for keyword in [
                "collectionnotfound", "notfound", "not exist", "not found", "does not exist"
            ]):
                logger.warning(f"Collection {name} not found")
                return None

            logger.error(f"Error getting collection info for '{name}': {e}")
            raise e

        # 2. 使用 MilvusClient.get_collection_stats() 获取统计信息
        count = 0
        try:
            stats = self.client.get_collection_stats(collection_name=name)
            count = stats.get("row_count", 0)
            logger.info(f"Milvus get_collection_stats '{name}' response: {stats}")
        except Exception as e:
            logger.warning(f"Failed to get stats for collection '{name}': {e}")

        # 3. 解析字段信息
        fields_schema = {}
        dimension = 0
        vector_type = "FLOAT"

        fields = desc.get("fields", [])
        for field in fields:
            field_name = field.get("name")
            field_type = field.get("type")

            # 转换类型为字符串
            type_str = DATATYPE_MAP.get(field_type, f"UNKNOWN_{field_type}")

            # 检查是否是向量字段
            if field_type in [100, 101, 102]:  # FLOAT_VECTOR, FLOAT16_VECTOR, BFLOAT16_VECTOR
                params = field.get("params", {})
                dimension = params.get("dim", 0)
                if field_type == 100:
                    vector_type = "FLOAT"
                elif field_type == 101:
                    vector_type = "FLOAT16"
                elif field_type == 102:
                    vector_type = "BFLOAT16"

            # 记录字段类型（排除基础字段）
            if field_name not in ["id", "vector", "content", "metadata"]:
                fields_schema[field_name] = type_str

        # 4. 解析索引信息（需要额外查询索引）
        index_type = "AUTOINDEX"
        metric_type = "COSINE"

        # 注意：MilvusClient 的 describe_collection 不直接返回索引信息
        # 我们使用默认值，实际索引信息可能需要通过其他方式获取

        # 5. 解析一致性级别
        consistency_level_value = desc.get("consistency_level", 2)
        consistency_level = CONSISTENCY_LEVEL_MAP.get(consistency_level_value, "Bounded")

        # 6. 解析集合属性和额外信息
        properties = desc.get("properties", {})
        enable_dynamic_field = desc.get("enable_dynamic_field", False)
        auto_id = desc.get("auto_id", True)
        num_partitions = desc.get("num_partitions", 1)
        collection_id = desc.get("collection_id", None)
        aliases = desc.get("aliases", [])

        # 构建 parameters 字典 - 包含所有 Milvus 特有参数
        parameters = {
            # 基本配置
            "consistency_level": consistency_level,
            "num_shards": desc.get("num_shards", 1),
            "enable_dynamic_field": enable_dynamic_field,
            "auto_id": auto_id,
            "num_partitions": num_partitions,

            # 集合标识
            "collection_id": collection_id,

            # 别名
            "aliases": aliases if aliases else [],

            # 字段数量
            "num_fields": len(fields),
        }

        # 添加属性（如 TTL 等）
        for key, value in properties.items():
            parameters[key] = value

        # 7. 返回 CollectionInfo
        return CollectionInfo(
            name=name,
            description=desc.get("description", ""),
            dimension=dimension,
            vector_type=vector_type,
            metric_type=metric_type,
            index_type=index_type,
            status="loaded",
            count=count,
            parameters=parameters,
            fields_schema=fields_schema if fields_schema else None
        )

    def create_collection(self, data: CollectionCreate, index_type: str = None) -> CollectionInfo:
        """
        新增集合（支持混合模式：预定义字段 + 动态字段）

        当用户提供了 schema_fields 时，使用自定义 Schema 创建
        否则使用简化的 MilvusClient API 创建
        """
        # 如果有自定义字段定义，使用自定义 Schema 方式
        if data.schema_fields and len(data.schema_fields) > 0:
            return self._create_collection_with_schema(data, index_type)
        else:
            return self._create_collection_simple(data, index_type)

    def _create_collection_simple(self, data: CollectionCreate, index_type: str = None) -> CollectionInfo:
        """使用简化 API 创建集合（无自定义字段）"""
        try:
            from pymilvus import MilvusClient, DataType
        except ImportError:
            logger.error("未安装 pymilvus 库，无法使用 Milvus 策略")
            raise RuntimeError("请安装 pymilvus 库: pip install pymilvus")

        # 1. 确定向量数据类型
        v_type = DataType.FLOAT_VECTOR
        if data.vector_type.upper() == "INT8":
            try:
                v_type = DataType.INT8_VECTOR
            except AttributeError:
                logger.warning("当前 pymilvus 版本不支持 INT8_VECTOR，回退到 FLOAT_VECTOR")
                v_type = DataType.FLOAT_VECTOR

        # 2. 准备集合参数
        collection_params = {
            "collection_name": data.name,
            "dimension": data.dimension,
            "auto_id": True,
            "enable_dynamic_field": data.parameters.get("enable_dynamic_field", True),
            "description": data.description or ""
        }

        # 3. 获取一致性级别
        consistency_level = data.parameters.get("consistency_level", "Bounded")

        # 4. 获取度量类型
        metric_map = {
            "Cosine": "COSINE",
            "DotProduct": "IP",
            "Euclidean": "L2"
        }
        metric_type = metric_map.get(data.metric_type, "COSINE")

        # 5. 使用 MilvusClient.create_collection() 创建集合
        try:
            self.client.create_collection(
                collection_name=data.name,
                dimension=data.dimension,
                auto_id=True,
                enable_dynamic_field=data.parameters.get("enable_dynamic_field", True),
                description=data.description or ""
            )
            logger.info(f"成功创建集合 {data.name}（简化模式）")
        except Exception as e:
            logger.error(f"创建集合失败: {e}")
            raise RuntimeError(f"创建集合失败: {str(e)}")

        return self.get_collection(data.name)

    def _create_collection_with_schema(self, data: CollectionCreate, index_type: str = None) -> CollectionInfo:
        """使用自定义 Schema 创建集合（支持预定义字段）"""
        try:
            from pymilvus import FieldSchema, CollectionSchema, Collection, DataType
        except ImportError:
            logger.error("未安装 pymilvus 库，无法使用 Milvus 策略")
            raise RuntimeError("请安装 pymilvus 库: pip install pymilvus")

        # 1. 获取字段类型映射
        field_type_map = _get_field_type_map()
        if not field_type_map:
            raise RuntimeError("无法获取 Milvus DataType 映射表")

        # 2. 构建基础字段（id 和 vector 是必需的）
        fields = [
            FieldSchema("id", DataType.INT64, is_primary=True, auto_id=True),
            FieldSchema("vector", DataType.FLOAT_VECTOR, dim=data.dimension)
        ]

        # 3. 添加用户自定义的预定义字段
        for field_def in data.schema_fields:
            field_name = field_def.get("name")
            field_type_str = field_def.get("type", "").lower()

            if not field_name:
                logger.warning("跳过没有名称的字段定义")
                continue

            # 查找对应的 Milvus DataType
            milvus_type = field_type_map.get(field_type_str)

            if not milvus_type:
                logger.warning(f"未知的字段类型 '{field_type_str}'，跳过字段 '{field_name}'")
                continue

            # 创建字段定义
            try:
                # VarChar 类型需要指定最大长度
                if milvus_type == DataType.VARCHAR:
                    fields.append(FieldSchema(field_name, milvus_type, max_length=65535))
                else:
                    fields.append(FieldSchema(field_name, milvus_type))
                logger.info(f"添加预定义字段: {field_name} ({field_type_str})")
            except Exception as e:
                logger.error(f"添加字段 '{field_name}' 失败: {e}")
                raise

        # 4. 创建 Schema
        enable_dynamic = data.parameters.get("enable_dynamic_field", True)
        schema = CollectionSchema(
            fields=fields,
            description=data.description or "",
            enable_dynamic_field=enable_dynamic
        )

        logger.info(f"创建自定义 Schema: {len(fields)} 个字段, 动态字段={'启用' if enable_dynamic else '禁用'}")

        # 5. 使用低级 API 创建 Collection
        try:
            # 使用 connections 的别名
            from pymilvus import connections
            alias = self.client._using if hasattr(self.client, '_using') else "default"

            collection = Collection(
                name=data.name,
                schema=schema,
                using=alias
            )
            logger.info(f"成功创建集合 {data.name}（自定义 Schema 模式）")
        except Exception as e:
            logger.error(f"创建集合失败: {e}")
            raise RuntimeError(f"创建集合失败: {str(e)}")

        # 6. 创建索引（向量字段需要索引才能进行搜索和 load）
        try:
            # 获取索引类型
            final_index_type = (
                index_type or
                data.parameters.get("index_type") or
                self.config.get("index_type") or
                "AUTOINDEX"
            )

            # 获取度量类型
            metric_map = {
                "Cosine": "COSINE",
                "DotProduct": "IP",
                "Euclidean": "L2"
            }
            metric_type = metric_map.get(data.metric_type, "COSINE")

            logger.info(f"开始创建索引: type={final_index_type}, metric={metric_type}")

            # 根据索引类型构建配置
            if final_index_type == "AUTOINDEX":
                # AUTOINDEX 只需要基本参数
                collection.create_index(
                    field_name="vector",
                    index_type="AUTOINDEX",
                    metric_type=metric_type
                )
            elif final_index_type == "HNSW":
                collection.create_index(
                    field_name="vector",
                    index_type="HNSW",
                    metric_type=metric_type,
                    params={"M": 16, "efConstruction": 64}
                )
            elif final_index_type == "IVF_FLAT":
                collection.create_index(
                    field_name="vector",
                    index_type="IVF_FLAT",
                    metric_type=metric_type,
                    params={"nlist": 128}
                )
            elif final_index_type == "FLAT":
                collection.create_index(
                    field_name="vector",
                    index_type="FLAT",
                    metric_type=metric_type
                )
            else:
                # 默认使用 AUTOINDEX
                collection.create_index(
                    field_name="vector",
                    index_type="AUTOINDEX",
                    metric_type=metric_type
                )

            # 刷新以确保索引持久化
            collection.flush()
            logger.info(f"成功为集合 {data.name} 创建索引 ({final_index_type})")
        except Exception as e:
            logger.error(f"创建索引失败: {e}")
            raise RuntimeError(f"创建索引失败: {str(e)}")

        return self.get_collection(data.name)

    def delete_collection(self, name: str) -> bool:
        """删除集合"""
        try:
            # 使用 MilvusClient.drop_collection() 删除集合
            self.client.drop_collection(collection_name=name)
            logger.info(f"成功删除集合 {name}")
            return True
        except Exception as e:
            logger.error(f"删除集合失败: {e}")
            return False
