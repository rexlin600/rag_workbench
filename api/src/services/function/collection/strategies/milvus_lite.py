import time
import os
from typing import Any, Dict, List, Optional
from src.schemas.collection import CollectionCreate, CollectionInfo, CollectionListResponse, CollectionPagination
from src.services.function.collection.strategies.base import BaseCollectionStrategy
from src.core.logger import setup_logger

logger = setup_logger(__name__)

class MilvusLiteCollectionStrategy(BaseCollectionStrategy):
    """Milvus Lite (本地文件) 集合管理策略"""

    def __init__(self, provider_config: Dict[str, Any]):
        super().__init__(provider_config)
        self._connection_alias = f"milvus_lite_{int(time.time())}"
        self._connect()

    def _connect(self):
        """建立连接 - 仅支持本地文件模式"""
        try:
            from pymilvus import connections
        except ImportError:
            logger.error("未安装 pymilvus 库，无法使用 Milvus 策略")
            raise RuntimeError("请安装 pymilvus 库: pip install pymilvus")

        # 检查是否已存在同名连接
        if self._connection_alias in connections.list_connections():
            return

        # 获取 endpoint，如果未配置，则使用默认的本地文件路径
        endpoint = self.config.get("endpoint")
        if not endpoint:
            # 默认路径：./db/milvus_lite.db（相对于 api 目录）
            endpoint = "./db/milvus_lite.db"
            logger.info(f"未配置 endpoint，使用 Milvus Lite 默认路径: {endpoint}")

        # 确保是文件路径格式
        if not (endpoint.endswith(".db") or endpoint.startswith("./") or endpoint.startswith("/")):
             # 如果用户配置了 localhost:19530 这种，可能是误配，但在 Lite 策略里我们强制视为文件
             # 或者为了容错，如果看起来像 URL，我们抛出警告
             if ":" in endpoint and not endpoint.startswith("/"):
                 logger.warning(f"配置的 endpoint '{endpoint}' 看起来像服务器地址，但当前是 Milvus Lite 策略。将尝试作为文件路径处理。")

        # 确保目录存在
        try:
            from pathlib import Path
            db_path = Path(endpoint)
            if not db_path.is_absolute():
                # 如果是相对路径，确保基于项目根目录
                db_path = Path(os.getcwd()) / endpoint
            
            db_path.parent.mkdir(parents=True, exist_ok=True)
            # 使用绝对路径以避免歧义
            endpoint = str(db_path)
        except Exception as e:
            logger.warning(f"创建 Milvus Lite 数据目录失败: {e}")

        conn_params = {
            "alias": self._connection_alias,
            "uri": endpoint
        }

        logger.info(f"正在连接 Milvus Lite, 数据文件: {endpoint}")

        try:
            connections.connect(**conn_params)
            logger.info(f"成功连接到 Milvus Lite (alias={self._connection_alias})")
        except Exception as e:
            logger.error(f"连接 Milvus Lite 失败: {str(e)}")
            raise RuntimeError(f"无法初始化 Milvus Lite 本地数据库 ({endpoint}): {str(e)}")

    def list_collections(self, page: int = 1, page_size: int = 20) -> CollectionListResponse:
        """分页查询集合列表"""
        from pymilvus import utility
        
        try:
            all_names = utility.list_collections(using=self._connection_alias)
        except Exception as e:
            logger.error(f"列出集合失败: {e}")
            # 如果连接有问题，可能这里会报错，返回空列表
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
                # Milvus Lite 对 Array 支持可能有限，但在较新版本中应已支持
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

        # 获取索引类型，优先级：index_type 参数 > 请求参数 > 数据库配置 > 默认 FLAT
        final_index_type = (
            index_type or
            data.parameters.get("index_type") or 
            self.config.get("index_type") or 
            "FLAT"
        )

        # Milvus Lite 强制检查：只支持 FLAT, IVF_FLAT
        milvus_lite_supported = ["FLAT", "IVF_FLAT"]
        if final_index_type not in milvus_lite_supported:
            logger.warning(
                f"Milvus Lite 不支持索引类型 {final_index_type}，自动切换为 FLAT"
            )
            final_index_type = "FLAT"

        index_params = {
            "metric_type": milvus_metric,
            "index_type": final_index_type,
            "params": {} # FLAT 和 IVF_FLAT (默认参数) 通常不需要额外复杂参数
        }
        
        if final_index_type == "IVF_FLAT":
             index_params["params"] = {"nlist": 128}

        collection.create_index(field_name="vector", index_params=index_params)
        
        return self.get_collection(data.name)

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
        
        # 获取度量类型和索引类型
        metric_type = "L2"
        index_type = "FLAT"
        try:
            if col.has_index():
                # Milvus 每个 field 可以有 index，通常关注 vector field
                for idx in col.indexes:
                    # idx.field_name 在某些版本可能不直接暴露，需检查
                    # 但 Milvus Lite 通常只有一个向量索引
                    # index_params 是 dict (e.g. {'metric_type': 'L2', 'index_type': 'IVF_FLAT', 'params': {'nlist': 128}})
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
