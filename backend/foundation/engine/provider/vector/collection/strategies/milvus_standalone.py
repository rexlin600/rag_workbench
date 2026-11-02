"""
Milvus Standalone 集合管理策略 (Docker 部署)
使用 MilvusClient API (v2.4.x+)
"""
import logging
from typing import Any

from foundation.domains.pipeline.schemas.req.collection_req import CollectionCreate
from foundation.domains.pipeline.schemas.resp.collection_resp import (
    CollectionInfo,
    CollectionListResponse,
)
from foundation.domains.pipeline.schemas.resp.pagination_resp import PaginationInfo
from foundation.engine.provider.vector.collection.base import BaseCollectionStrategy
from foundation.engine.provider.vector.entity_count import count_visible_entities
from foundation.engine.provider.vector.milvus_client_adapter import (
    MilvusClientCollection,
    register_milvus_client,
)

logger = logging.getLogger(__name__)

import pymilvus

pymilvus.Collection = MilvusClientCollection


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
FIELD_TYPE_MAP: dict[str, Any] = {}  # 延迟初始化，需要导入 DataType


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
        logger.error("[向量适配] 未安装 pymilvus 库")
        FIELD_TYPE_MAP = {}

    return FIELD_TYPE_MAP


class MilvusStandaloneCollectionStrategy(BaseCollectionStrategy):
    """Milvus Standalone (Docker 部署) 集合管理策略 - 使用 MilvusClient API"""

    _client_cache: dict[str, Any] = {}

    def __init__(self, provider_config: dict[str, Any]):
        super().__init__(provider_config)
        self._client = None
        self._connection_error = None
        self._is_connected = False
        # CollectionSchema/Collection 仍需 ORM 连接；不能复用全局 default，
        # 否则切换数据库后可能对旧连接执行创建，出现“已删除但仍存在”的假象。
        host = str(self.config.get("host", "localhost"))
        port = str(self.config.get("port", 19530))
        db_name = str(self.config.get("db_name", "default") or "default")
        user = str(self.config.get("user", "") or "anonymous")
        safe_key = f"{host}_{port}_{db_name}_{user}".replace(".", "_").replace("-", "_").replace(":", "_")
        self._connection_alias = f"milvus_collection_{safe_key}"

    def _ensure_connection(self) -> str:
        """注册此策略的 MilvusClient 并返回兼容别名。"""
        alias = getattr(self, "_connection_alias", "default")
        # 兼容外部自定义 mock 的 _using（若非 cm- 开头）
        if hasattr(self, "_client") and self._client and hasattr(self._client, "_using"):
            client_using = self._client._using
            if client_using and isinstance(client_using, str) and not client_using.startswith("cm-"):
                alias = client_using

        register_milvus_client(alias, self.client)
        return alias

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
            logger.error("[向量适配] 未安装 pymilvus 库，无法使用 Milvus 策略")
            raise RuntimeError("请安装 pymilvus 库: pip install pymilvus") from None

        # 获取连接参数
        host = self.config.get("host", "localhost")
        port = self.config.get("port", 19530)
        db_name = self.config.get("db_name", "default") or "default"
        timeout = float(self.config.get("timeout", 30))
        # 账号/密码：凭据库唯一合法源（credential_id 显式绑定）；
        # username 为目录字段名，pymilvus 入参为 user
        from foundation.engine.provider.credentials import resolve_runtime_credential

        cred = resolve_runtime_credential(self.config) or {}
        user = (
            cred.get("username")
            or self.config.get("username")
            or self.config.get("user")
            or ""
        )
        password = cred.get("password") or self.config.get("password") or ""

        # 构建连接 URI（缓存键含 credential_id：不同凭据不共用客户端）；
        # secure/use_tls 与类型目录、连接探针同口径：勾选 TLS 走 https
        secure = str(
            self.config.get("secure") or self.config.get("use_tls") or ""
        ).strip().lower() in ("1", "true", "yes", "on")
        uri = f"{'https' if secure else 'http'}://{host}:{port}"
        cred_key = self.config.get("credential_id") or "-"
        cache_key = f"{uri}:{user}:{db_name}:{timeout}:{cred_key}"

        try:
            cached = self._client_cache.get(cache_key)
            if cached:
                self._is_connected = True
                self._connection_error = None
                register_milvus_client(getattr(self, "_connection_alias", "default"), cached)
                return cached
            client = MilvusClient(
                uri=uri,
                user=user or "",
                password=password or "",
                db_name=db_name,
                timeout=timeout,
            )
            self._client_cache[cache_key] = client
            self._is_connected = True
            self._connection_error = None
            register_milvus_client(getattr(self, "_connection_alias", "default"), client)
            return client
        except Exception as e:
            logger.error("[向量适配] 创建 MilvusClient 失败 错误=%s", e)
            self._is_connected = False
            self._connection_error = str(e)
            raise RuntimeError(f"无法创建 MilvusClient ({uri}): {e!s}") from None

    def check_connection(self) -> tuple[bool, str]:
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
            error_msg = f"连接失败: {e!s}"
            self._connection_error = error_msg
            self._is_connected = False
            return False, error_msg

    def list_collections(
        self, page: int = 1, page_size: int = 20, include_stats: bool = False
    ) -> CollectionListResponse:
        """分页查询集合列表"""
        try:
            # 使用 MilvusClient.list_collections() 获取集合名称列表
            all_names = self.client.list_collections()
        except Exception as e:
            logger.error("[向量适配] 列出集合失败 错误=%s", e)
            return CollectionListResponse(
                items=[],
                pagination=PaginationInfo(page=page, page_size=page_size, total=0, total_pages=0)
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
            pagination=PaginationInfo(
                page=page,
                page_size=page_size,
                total=total,
                total_pages=total_pages
            )
        )

    def get_collection(self, name: str) -> CollectionInfo | None:
        """获取集合详情"""
        try:
            # 1. 使用 MilvusClient.describe_collection() 获取集合详情
            desc = self.client.describe_collection(collection_name=name)
        except Exception as e:
            # 判断是否是不存在
            error_msg = str(e).lower()
            exception_name = type(e).__name__.lower()
            if any(keyword in exception_name or keyword in error_msg for keyword in [
                "collectionnotfound", "notfound", "not exist", "not found", "does not exist"
            ]):
                logger.warning("[向量适配] Collection %s not found", name)
                return None

            logger.error("[向量适配] Error getting collection info for '%s' 错误=%s", name, e)
            raise e

        # 2. 使用 MilvusClient.get_collection_stats() 获取统计信息
        count = 0
        try:
            stats = self.client.get_collection_stats(collection_name=name)
            count = stats.get("row_count", 0)
        except Exception as e:
            logger.warning("[向量适配] Failed to get stats for collection '%s' 错误=%s", name, e)

        # row_count 基于 segment 统计：Milvus 删除是逻辑删除，要等 compaction 才扣减，
        # 在 Attu 等外部工具删除数据后这里仍显示旧值。改用 count(*) 取实时可见行数，
        # 查询失败时保留 row_count。
        try:
            from pymilvus import Collection

            alias = self._ensure_connection()
            visible_count = count_visible_entities(Collection(name, using=alias))
            if visible_count is not None:
                count = visible_count
        except Exception as e:
            logger.warning("[向量适配] Failed to count visible entities for collection '%s' 错误=%s", name, e)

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

            # 记录字段类型（排除基础字段，仅展示用户自定义字段）
            if field_name not in ["id", "vector", "content", "embedding_id", "word_count", "token_count", "dimension", "ref_chunk_id"]:
                fields_schema[field_name] = type_str

        # 4. 解析索引信息（优先使用 MilvusClient，回退至 Collection）
        index_type = "AUTOINDEX"
        metric_type = "COSINE"

        found_index = False
        if hasattr(self.client, "list_indexes") and hasattr(self.client, "describe_index"):
            try:
                indexes = self.client.list_indexes(collection_name=name)
                if isinstance(indexes, list) and len(indexes) > 0:
                    for idx_name in indexes:
                        idx_info = self.client.describe_index(collection_name=name, index_name=idx_name)
                        if isinstance(idx_info, dict):
                            if idx_info.get("field_name") == "vector" or not found_index:
                                index_type = str(idx_info.get("index_type", index_type)).upper()
                                metric_type = str(idx_info.get("metric_type", metric_type)).upper()
                                found_index = True
                                if idx_info.get("field_name") == "vector":
                                    break
            except Exception:
                pass

        if not found_index:
            # 尝试获取实际索引信息（回退至 Collection ORM）
            try:
                from pymilvus import Collection
                alias = self._ensure_connection()
                collection = Collection(name, using=alias)

                # 加载 Collection（可能需要 load 才能获取索引信息）
                try:
                    collection.load()
                except Exception:
                    pass
                # 列出向量字段的索引
                indexes = collection.indexes

                if indexes and len(indexes) > 0:
                    index_info = indexes[0]  # 获取第一个索引（通常是 vector 字段的索引）

                    # 获取索引类型
                    if hasattr(index_info, 'index_type'):
                        index_type_val = index_info.index_type
                        if hasattr(index_type_val, 'name'):
                            index_type = index_type_val.name.upper()
                        else:
                            index_type = str(index_type_val).upper()
                    else:
                        index_type = "AUTOINDEX"

                    # 获取 metric_type（从 index_params 中）
                    if hasattr(index_info, 'params') and index_info.params:
                        if 'metric_type' in index_info.params:
                            metric_type = str(index_info.params['metric_type']).upper()
                        elif 'params' in index_info.params and 'metric_type' in index_info.params['params']:
                            metric_type = str(index_info.params['params']['metric_type']).upper()

                    # 如果还没找到，尝试直接从索引对象获取
                    if hasattr(index_info, 'metric_type'):
                        metric_type_val = index_info.metric_type
                        if hasattr(metric_type_val, 'name'):
                            metric_type = metric_type_val.name.upper()
                        else:
                            metric_type = str(metric_type_val).upper()

            except Exception as e:
                logger.warning("[向量适配] 获取 Collection '%s' 索引信息失败 错误=%s，使用默认值", name, e)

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

    @staticmethod
    def _build_base_fields(data: CollectionCreate, DataType, FieldSchema) -> list:
        """构建所有集合共用的基础字段列表（flat embed 格式中始终存在的字段）"""
        auto_id = bool(data.parameters.get("auto_id", True))
        id_type_str = str(data.parameters.get("id_type", "INT64")).upper()
        if id_type_str == "VARCHAR":
            id_field = FieldSchema("id", DataType.VARCHAR, is_primary=True, auto_id=auto_id, max_length=128)
        else:
            id_field = FieldSchema("id", DataType.INT64, is_primary=True, auto_id=auto_id)

        vector_type_str = str(data.vector_type or data.parameters.get("vector_type", "FLOAT_VECTOR")).upper()
        if vector_type_str in ("FLOAT16", "FLOAT16_VECTOR"):
            vec_type = DataType.FLOAT16_VECTOR
        elif vector_type_str in ("BFLOAT16", "BFLOAT16_VECTOR"):
            vec_type = DataType.BFLOAT16_VECTOR
        else:
            vec_type = DataType.FLOAT_VECTOR

        content_kwargs: dict[str, Any] = {"max_length": 65535}
        if data.enable_hybrid_search:
            content_kwargs["enable_analyzer"] = True
            # RAG Workbench 的默认语料与问答为中文；Milvus 的 standard
            # analyzer 不会将连续中文切成可供 BM25 匹配的词元。允许调用方
            # 通过 parameters 覆盖以支持英文或自定义分词器。
            content_kwargs["analyzer_params"] = data.parameters.get(
                "analyzer_params", {"type": "chinese"}
            )
        fields = [
            id_field,
            FieldSchema("vector", vec_type, dim=data.dimension),
            FieldSchema("content", DataType.VARCHAR, **content_kwargs),
            FieldSchema("embedding_id", DataType.VARCHAR, max_length=65535),
            FieldSchema("word_count", DataType.INT64),
            FieldSchema("token_count", DataType.INT64),
            FieldSchema("dimension", DataType.INT64),
            FieldSchema("ref_chunk_id", DataType.VARCHAR, max_length=65535),
            # 所有 RAG Collection 都支持父子切块；普通切块可省略这些可空字段。
            FieldSchema("chunk_level", DataType.VARCHAR, max_length=32, nullable=True),
            FieldSchema("parent_id", DataType.VARCHAR, max_length=65535, nullable=True),
            FieldSchema("child_start", DataType.INT64, nullable=True),
            FieldSchema("child_end", DataType.INT64, nullable=True),
        ]
        if data.enable_hybrid_search:
            # 由 BM25 Function 从 content 自动生成，不能作为普通必填入库列。
            fields.append(FieldSchema(
                "sparse_vector",
                DataType.SPARSE_FLOAT_VECTOR,
                is_function_output=True,
            ))
        return fields

    def _create_collection_simple(self, data: CollectionCreate, index_type: str = None) -> CollectionInfo:
        """使用扁平化架构创建集合（预定义基础字段）"""
        try:
            from pymilvus import Collection, CollectionSchema, DataType, FieldSchema
        except ImportError:
            logger.error("[向量适配] 未安装 pymilvus 库，无法使用 Milvus 策略")
            raise RuntimeError("请安装 pymilvus 库: pip install pymilvus") from None

        # 1. 构建基础字段
        fields = self._build_base_fields(data, DataType, FieldSchema)

        if data.enable_hybrid_search:
            pass  # sparse_vector 已在 _build_base_fields 中添加

        # 2. 添加用户自定义的预定义字段（如果有）
        if data.schema_fields:
            field_type_map = _get_field_type_map()
            for field_def in data.schema_fields:
                field_name = field_def.get("name")
                field_type_str = field_def.get("type", "").lower()

                if not field_name:
                    logger.warning("[向量适配] 跳过没有名称的字段定义")
                    continue

                # 跳过已定义的基础字段
                if field_name in ["id", "vector", "content", "embedding_id", "word_count", "token_count", "dimension", "ref_chunk_id", "chunk_level", "parent_id", "child_start", "child_end"]:
                    logger.warning("[向量适配] 字段 '%s' 已作为基础字段定义，跳过", field_name)
                    continue

                milvus_type = field_type_map.get(field_type_str)
                if not milvus_type:
                    logger.warning("[向量适配] 未知的字段类型 '%s'，跳过字段 '%s'", field_type_str, field_name)
                    continue

                try:
                    if milvus_type == DataType.VARCHAR:
                        fields.append(FieldSchema(
                            field_name, milvus_type, max_length=65535,
                            nullable=bool(field_def.get("nullable", False)),
                        ))
                    else:
                        fields.append(FieldSchema(
                            field_name, milvus_type,
                            nullable=bool(field_def.get("nullable", False)),
                        ))
                except Exception as e:
                    logger.error("[向量适配] 添加字段 '%s' 失败 错误=%s", field_name, e)
                    raise

        # 3. 创建 Schema
        enable_dynamic = data.parameters.get("enable_dynamic_field", True)
        schema = CollectionSchema(
            fields=fields,
            description=data.description or f"RAG Workbench Collection (dimension={data.dimension})",
            enable_dynamic_field=enable_dynamic
        )
        # 启用混合检索时注册 BM25 Function：content（分词）→ sparse_vector
        if data.enable_hybrid_search:
            self._attach_bm25_function(schema)

        # 4. 使用低级 API 创建 Collection
        try:
            alias = self._ensure_connection()

            extra_kwargs: dict[str, Any] = {}
            if data.parameters.get("num_shards"):
                try:
                    extra_kwargs["num_shards"] = int(data.parameters["num_shards"])
                except (ValueError, TypeError):
                    pass
            if data.parameters.get("consistency_level"):
                extra_kwargs["consistency_level"] = str(data.parameters["consistency_level"])

            collection = Collection(
                name=data.name,
                schema=schema,
                using=alias,
                **extra_kwargs
            )
        except Exception as e:
            logger.error("[向量适配] 创建集合失败 错误=%s", e)
            raise RuntimeError(f"创建集合失败: {e!s}") from None

        # 5. 创建索引
        try:
            final_index_type = (
                index_type or
                data.parameters.get("index_type") or
                self.config.get("index_type") or
                "AUTOINDEX"
            )

            # 获取度量类型（支持大写和首字母大写格式）
            metric_type_map = {
                "COSINE": "COSINE",
                "Cosine": "COSINE",
                "IP": "IP",
                "DotProduct": "IP",
                "L2": "L2",
                "Euclidean": "L2",
            }
            metric_type = metric_type_map.get(data.metric_type, "COSINE")

            # 根据索引类型构建配置
            # 注意：create_index() 只接受 field_name 和 index_params 两个参数
            if final_index_type == "AUTOINDEX":
                # AUTOINDEX 只需要 metric_type
                index_params = {
                    "index_type": "AUTOINDEX",
                    "metric_type": metric_type
                }
                collection.create_index(
                    field_name="vector",
                    index_params=index_params
                )
            elif final_index_type == "HNSW":
                # HNSW 需要 metric_type + 索引参数
                index_params = {
                    "index_type": "HNSW",
                    "metric_type": metric_type,
                    "params": {
                        "M": 16,
                        "efConstruction": 64
                    }
                }
                collection.create_index(
                    field_name="vector",
                    index_params=index_params
                )
            elif final_index_type == "IVF_FLAT":
                # IVF_FLAT 需要 metric_type + 索引参数
                index_params = {
                    "index_type": "IVF_FLAT",
                    "metric_type": metric_type,
                    "params": {
                        "nlist": 128
                    }
                }
                collection.create_index(
                    field_name="vector",
                    index_params=index_params
                )
            elif final_index_type == "FLAT":
                # FLAT 只需要 metric_type
                index_params = {
                    "index_type": "FLAT",
                    "metric_type": metric_type
                }
                collection.create_index(
                    field_name="vector",
                    index_params=index_params
                )
            else:
                # 默认使用 AUTOINDEX
                index_params = {
                    "index_type": "AUTOINDEX",
                    "metric_type": metric_type
                }
                collection.create_index(
                    field_name="vector",
                    index_params=index_params
                )

            if data.enable_hybrid_search:
                self._create_sparse_index(collection)

            collection.flush()
        except Exception as e:
            logger.error("[向量适配] 创建索引失败 错误=%s", e)
            raise RuntimeError(f"创建索引失败: {e!s}") from None

        # 获取集合信息并添加嵌入模型信息
        collection_info = self.get_collection(data.name)
        # 添加嵌入模型信息（这些信息不存储在 Milvus 中，但在创建时记录）
        collection_info.embedding_provider = data.embedding_provider
        collection_info.embedding_model = data.embedding_model
        return collection_info

    @staticmethod
    def _attach_bm25_function(schema) -> None:
        """在 CollectionSchema 上挂载 BM25 Function：content（分词） → sparse_vector。"""
        try:
            from pymilvus import Function, FunctionType
        except ImportError as e:
            raise RuntimeError(
                "当前 pymilvus 版本不支持 Function/BM25，混合检索需 pymilvus>=2.5 且 Milvus 服务端>=2.5"
            ) from e
        schema.add_function(
            Function(
                name="bm25_fn",
                input_field_names=["content"],
                output_field_names=["sparse_vector"],
                function_type=FunctionType.BM25,
            )
        )

    @staticmethod
    def _create_sparse_index(collection) -> None:
        """为 sparse_vector 字段创建倒排索引。

        Milvus 3.x 要求 BM25 Function 的输出字段使用 BM25 度量。
        """
        collection.create_index(
            field_name="sparse_vector",
            index_params={
                "index_type": "SPARSE_INVERTED_INDEX",
                "metric_type": "BM25",
            },
        )

    def _create_collection_with_schema(self, data: CollectionCreate, index_type: str = None) -> CollectionInfo:
        """使用自定义 Schema 创建集合（支持预定义字段 + 扁平化基础字段）"""
        try:
            from pymilvus import Collection, CollectionSchema, DataType, FieldSchema
        except ImportError:
            logger.error("[向量适配] 未安装 pymilvus 库，无法使用 Milvus 策略")
            raise RuntimeError("请安装 pymilvus 库: pip install pymilvus") from None

        # 1. 获取字段类型映射
        field_type_map = _get_field_type_map()
        if not field_type_map:
            raise RuntimeError("无法获取 Milvus DataType 映射表")

        # 2. 构建基础字段（复用统一方法）
        fields = self._build_base_fields(data, DataType, FieldSchema)

        # 3. 添加用户自定义的预定义字段
        for field_def in data.schema_fields:
            field_name = field_def.get("name")
            field_type_str = field_def.get("type", "").lower()

            if not field_name:
                logger.warning("[向量适配] 跳过没有名称的字段定义")
                continue

            # 跳过已定义的基础字段
            if field_name in ["id", "vector", "content", "embedding_id", "word_count", "token_count", "dimension", "ref_chunk_id", "chunk_level", "parent_id", "child_start", "child_end"]:
                logger.warning("[向量适配] 字段 '%s' 已作为基础字段定义，跳过", field_name)
                continue

            # 查找对应的 Milvus DataType
            milvus_type = field_type_map.get(field_type_str)

            if not milvus_type:
                logger.warning("[向量适配] 未知的字段类型 '%s'，跳过字段 '%s'", field_type_str, field_name)
                continue

            # 创建字段定义
            try:
                # VarChar 类型需要指定最大长度
                if milvus_type == DataType.VARCHAR:
                    fields.append(FieldSchema(
                        field_name, milvus_type, max_length=65535,
                        nullable=bool(field_def.get("nullable", False)),
                    ))
                else:
                    fields.append(FieldSchema(
                        field_name, milvus_type,
                        nullable=bool(field_def.get("nullable", False)),
                    ))
            except Exception as e:
                logger.error("[向量适配] 添加字段 '%s' 失败 错误=%s", field_name, e)
                raise

        # 4. 创建 Schema
        enable_dynamic = data.parameters.get("enable_dynamic_field", True)
        schema = CollectionSchema(
            fields=fields,
            description=data.description or f"RAG Workbench Collection (dimension={data.dimension})",
            enable_dynamic_field=enable_dynamic
        )
        if data.enable_hybrid_search:
            self._attach_bm25_function(schema)

        # 5. 使用低级 API 创建 Collection
        try:
            # 使用 connections 的别名
            alias = self._ensure_connection()

            extra_kwargs: dict[str, Any] = {}
            if data.parameters.get("num_shards"):
                try:
                    extra_kwargs["num_shards"] = int(data.parameters["num_shards"])
                except (ValueError, TypeError):
                    pass
            if data.parameters.get("consistency_level"):
                extra_kwargs["consistency_level"] = str(data.parameters["consistency_level"])

            collection = Collection(
                name=data.name,
                schema=schema,
                using=alias,
                **extra_kwargs
            )
        except Exception as e:
            logger.error("[向量适配] 创建集合失败 错误=%s", e)
            raise RuntimeError(f"创建集合失败: {e!s}") from None

        # 6. 创建索引（向量字段需要索引才能进行搜索和 load）
        try:
            # 获取索引类型
            final_index_type = (
                index_type or
                data.parameters.get("index_type") or
                self.config.get("index_type") or
                "AUTOINDEX"
            )

            # 获取度量类型（支持大写和首字母大写格式）
            metric_type_map = {
                "COSINE": "COSINE",
                "Cosine": "COSINE",
                "IP": "IP",
                "DotProduct": "IP",
                "L2": "L2",
                "Euclidean": "L2",
            }
            metric_type = metric_type_map.get(data.metric_type, "COSINE")

            # 根据索引类型构建配置
            # 注意：create_index() 只接受 field_name 和 index_params 两个参数
            if final_index_type == "AUTOINDEX":
                # AUTOINDEX 只需要 metric_type
                index_params = {
                    "index_type": "AUTOINDEX",
                    "metric_type": metric_type
                }
                collection.create_index(
                    field_name="vector",
                    index_params=index_params
                )
            elif final_index_type == "HNSW":
                # HNSW 需要 metric_type + 索引参数
                index_params = {
                    "index_type": "HNSW",
                    "metric_type": metric_type,
                    "params": {
                        "M": 16,
                        "efConstruction": 64
                    }
                }
                collection.create_index(
                    field_name="vector",
                    index_params=index_params
                )
            elif final_index_type == "IVF_FLAT":
                # IVF_FLAT 需要 metric_type + 索引参数
                index_params = {
                    "index_type": "IVF_FLAT",
                    "metric_type": metric_type,
                    "params": {
                        "nlist": 128
                    }
                }
                collection.create_index(
                    field_name="vector",
                    index_params=index_params
                )
            elif final_index_type == "FLAT":
                # FLAT 只需要 metric_type
                index_params = {
                    "index_type": "FLAT",
                    "metric_type": metric_type
                }
                collection.create_index(
                    field_name="vector",
                    index_params=index_params
                )
            else:
                # 默认使用 AUTOINDEX
                index_params = {
                    "index_type": "AUTOINDEX",
                    "metric_type": metric_type
                }
                collection.create_index(
                    field_name="vector",
                    index_params=index_params
                )

            if data.enable_hybrid_search:
                self._create_sparse_index(collection)

            # 刷新以确保索引持久化
            collection.flush()
        except Exception as e:
            logger.error("[向量适配] 创建索引失败 错误=%s", e)
            raise RuntimeError(f"创建索引失败: {e!s}") from None

        # 获取集合信息并添加嵌入模型信息
        collection_info = self.get_collection(data.name)
        # 添加嵌入模型信息（这些信息不存储在 Milvus 中，但在创建时记录）
        collection_info.embedding_provider = data.embedding_provider
        collection_info.embedding_model = data.embedding_model
        return collection_info

    def delete_collection(self, name: str) -> bool:
        """删除集合"""
        try:
            # 使用 MilvusClient.drop_collection() 删除集合
            self.client.drop_collection(collection_name=name)
            return True
        except Exception as e:
            logger.error("[向量适配] 删除集合失败 错误=%s", e)
            return False
