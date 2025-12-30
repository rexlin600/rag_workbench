import time
from typing import Any, Dict, List, Optional
from src.schemas.collection import CollectionCreate, CollectionUpdate, CollectionInfo, CollectionListResponse, CollectionPagination
from src.services.function.vector_store.collection.strategies.base import BaseCollectionStrategy
from src.core.logger import setup_logger

logger = setup_logger(__name__)

class MilvusCollectionStrategy(BaseCollectionStrategy):
    """Milvus 集合管理策略"""

    def __init__(self, provider_config: Dict[str, Any]):
        super().__init__(provider_config)
        self._connection_alias = f"milvus_{int(time.time())}"
        self._connect()

    def _connect(self):
        """建立连接"""
        try:
            from pymilvus import connections
        except ImportError:
            logger.error("未安装 pymilvus 库，无法使用 Milvus 策略")
            raise RuntimeError("请安装 pymilvus 库: pip install pymilvus")

        # 检查是否已存在同名连接
        if self._connection_alias in connections.list_connections():
            return

        endpoint = self.config.get("endpoint", "localhost:19530")
        api_key = self.config.get("api_key", "")

        conn_params = {
            "alias": self._connection_alias,
        }

        # 判断是否为 Milvus Lite（文件路径）
        # Milvus Lite 使用本地文件路径，如 "./milvus_data/demo.db"
        is_local_file = (
            endpoint.endswith(".db") or
            endpoint.startswith("./") or
            endpoint.startswith("~/") or
            endpoint.startswith("/")
        )

        if is_local_file:
            # Milvus Lite 模式：使用 uri 参数指向本地文件
            # 确保目录存在
            from pathlib import Path
            db_path = Path(endpoint)
            db_path.parent.mkdir(parents=True, exist_ok=True)

            conn_params["uri"] = endpoint
            logger.info(f"使用 Milvus Lite 模式，数据文件: {endpoint}")
        elif api_key:
            # Zilliz Cloud 或带认证的远程 Milvus
            # 使用 uri 和 token 方式
            if endpoint.startswith("http"):
                conn_params["uri"] = endpoint
            else:
                conn_params["uri"] = f"https://{endpoint}"
            conn_params["token"] = api_key
            logger.info(f"使用远程 Milvus (带认证): {endpoint}")
        else:
            # 标准 Milvus 服务器模式
            # 解析 host:port
            host = "localhost"
            port = "19530"
            if endpoint:
                if ":" in endpoint:
                    host, port = endpoint.split(":")
                else:
                    host = endpoint

            conn_params["host"] = host
            conn_params["port"] = port
            logger.info(f"使用 Milvus 服务器模式: {host}:{port}")

        try:
            connections.connect(**conn_params)
            logger.info(f"成功连接到 Milvus (alias={self._connection_alias})")
        except Exception as e:
            logger.error(f"连接 Milvus 失败: {str(e)}")
            raise RuntimeError(f"连接向量数据库失败: {str(e)}")


    def list_collections(self, page: int = 1, page_size: int = 20) -> CollectionListResponse:
        """分页查询集合列表"""
        from pymilvus import utility
        all_names = utility.list_collections(using=self._connection_alias)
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

    def create_collection(self, data: CollectionCreate) -> CollectionInfo:
        """新增集合"""
        from pymilvus import Collection, FieldSchema, CollectionSchema, DataType
        
        # 1. 确定向量数据类型
        v_type = DataType.FLOAT_VECTOR
        if data.vector_type.upper() == "INT8":
            # Milvus 2.4+ 支持 DataType.INT8_VECTOR
            # 如果是旧版本可能不支持，这里先尝试映射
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
            # 映射前端传来的类型到 Milvus 类型
            type_map = {
                "int": DataType.INT32,
                "long": DataType.INT64,
                "float": DataType.FLOAT,
                "string": DataType.VARCHAR,
                "bool": DataType.BOOL,
                "array_int": DataType.ARRAY,
                "array_long": DataType.INT64, # 这里逻辑稍微复杂点，需要 element_type
                "array_float": DataType.FLOAT,
                "array_string": DataType.VARCHAR
            }
            
            for field_def in data.schema_fields:
                f_name = field_def.get("name")
                f_type_str = field_def.get("type", "STRING").lower()
                
                if f_name and f_name not in ["id", "content", "vector", "metadata"]:
                    extra_params = {}
                    
                    if f_type_str.startswith("array_"):
                        # 处理数组类型
                        element_type_str = f_type_str.replace("array_", "")
                        element_type = DataType.INT32
                        if element_type_str == "long":
                            element_type = DataType.INT64
                        elif element_type_str == "float":
                            element_type = DataType.FLOAT
                        elif element_type_str == "string":
                            element_type = DataType.VARCHAR
                            extra_params["max_length"] = 255 # 数组内字符串长度
                        
                        fields.append(FieldSchema(
                            name=f_name, 
                            dtype=DataType.ARRAY, 
                            element_type=element_type,
                            max_capacity=100, # 数组最大容量，默认100
                            **extra_params
                        ))
                    else:
                        # 处理基本类型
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

        index_params = {
            "metric_type": milvus_metric,
            "index_type": self.config.get("index_type", "HNSW"),
            "params": {"M": 8, "efConstruction": 64},
        }
        
        # 如果是 INT8 向量，通常使用不同的索引类型，这里先保持通用处理
        collection.create_index(field_name="vector", index_params=index_params)
        
        return self.get_collection(data.name)

    def update_collection(self, name: str, data: CollectionUpdate) -> CollectionInfo:
        """更新集合"""
        return self.get_collection(name)

    def delete_collection(self, name: str) -> bool:
        """删除集合"""
        from pymilvus import utility
        if utility.has_collection(name, using=self._connection_alias):
            utility.drop_collection(name, using=self._connection_alias)
            return True
        return False

    def get_collection(self, name: str) -> Optional[CollectionInfo]:
        """获取集合详情"""
        from pymilvus import utility, Collection, DataType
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
        
        # 获取度量类型
        metric_type = "L2"
        if col.has_index():
            for index in col.indexes:
                metric_type = index.params.get("metric_type", "L2")
        
        # 获取 fields_schema
        fields_schema = {}
        # 反向映射 Milvus 类型到字符串
        # 简单映射，仅作展示参考
        for field in col.schema.fields:
            if field.name not in ["id", "vector", "content", "metadata"]:
                # 将 dtype 转换为字符串，例如 DataType.INT64 -> "int64"
                # 这里简单处理，直接使用类型名
                type_name = str(field.dtype).split(".")[-1]
                fields_schema[field.name] = type_name

        return CollectionInfo(
            name=name,
            description=col.description,
            dimension=dimension,
            vector_type=vector_type,
            metric_type=metric_type,
            status="loaded" if utility.load_state(name, using=self._connection_alias) == "Loaded" else "exists",
            count=col.num_entities,
            fields_schema=fields_schema
        )
