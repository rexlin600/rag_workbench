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
        """新增集合"""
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
            logger.info(f"成功创建集合 {data.name}")
        except Exception as e:
            logger.error(f"创建集合失败: {e}")
            raise RuntimeError(f"创建集合失败: {str(e)}")

        # 6. 创建索引
        # 获取索引类型
        final_index_type = (
            index_type or
            data.parameters.get("index_type") or
            self.config.get("index_type") or
            "AUTOINDEX"
        )

        # 注意：MilvusClient 的 create_collection 会自动创建索引
        # 如果需要自定义索引，需要使用单独的接口
        # 这里我们暂时使用自动创建的索引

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
