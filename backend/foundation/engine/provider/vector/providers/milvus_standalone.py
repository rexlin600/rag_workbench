"""
Milvus Standalone 向量存储策略 (Docker 部署)
"""
import logging
import time
from typing import Any

from foundation.engine.retrieval.sparse import get_dashvector_sparse_encoder
from foundation.engine.provider.vector.base import (
    PARENT_CHILD_OFFSET_FIELD_NAMES,
    RESERVED_FIELD_NAMES,
    BaseVectorStoreStrategy,
    CollectionInfo,
    VectorDataListResponse,
    VectorDataQueryResult,
    VectorDBCapability,
    VectorSearchResponse,
    VectorSearchResult,
    build_base_metadata_from_fields,
    custom_field_names_from_schema,
)
from foundation.engine.provider.vector.entity_count import count_visible_entities
from foundation.engine.provider.vector.milvus_client_adapter import (
    MilvusClientCollection,
    register_milvus_client,
)

logger = logging.getLogger(__name__)

# Existing result transformation code imports ``Collection`` locally.  Route
# those imports to the MilvusClient facade until each strategy is fully split.
import pymilvus

pymilvus.Collection = MilvusClientCollection


def convert_numpy_to_python(obj: Any) -> Any:
    """
    将 numpy 类型转换为 Python 原生类型
    用于 FastAPI JSON 序列化
    """
    import numpy as np

    # 处理 numpy 标量类型
    if isinstance(obj, np.integer):
        return int(obj)
    elif isinstance(obj, np.floating):
        return float(obj)
    elif isinstance(obj, np.bool_):
        return bool(obj)
    elif isinstance(obj, np.ndarray):
        return obj.tolist()
    # 处理字典
    elif isinstance(obj, dict):
        return {k: convert_numpy_to_python(v) for k, v in obj.items()}
    # 处理列表
    elif isinstance(obj, list):
        return [convert_numpy_to_python(item) for item in obj]
    # 处理元组
    elif isinstance(obj, tuple):
        return tuple(convert_numpy_to_python(item) for item in obj)
    # 其他类型直接返回
    else:
        return obj


def get_field_type_name(field) -> str:
    """
    获取 Milvus 字段的数据类型名称
    """
    try:
        from pymilvus import DataType
        # 检查字段类型
        if hasattr(field, 'dtype'):
            dtype = field.dtype
            # DataType 枚举值映射
            type_map = {
                DataType.INT64: 'INT64',
                DataType.VARCHAR: 'VARCHAR',
                DataType.INT32: 'INT32',
                DataType.INT16: 'INT16',
                DataType.INT8: 'INT8',
                DataType.FLOAT: 'FLOAT',
                DataType.DOUBLE: 'DOUBLE',
            }
            return type_map.get(dtype, str(dtype))
    except Exception as e:
        logger.warning("[向量适配] 无法获取字段类型 错误=%s", e)
    return 'UNKNOWN'


def normalize_milvus_filter_expression(expr: str | None) -> str | None:
    """将通用过滤表达式的等号改为 Milvus 要求的 ``==``。

    检索服务使用 SQL 风格的 ``field = 'value'`` 注入父子切块过滤条件，
    但 Milvus 表达式仅接受 ``field == 'value'``。只转换引号外、且不属于
    ``>=``、``<=``、``!=`` 或已有 ``==`` 的单等号，以保留字符串字面量内容。
    """
    if not expr:
        return expr

    normalized: list[str] = []
    quote: str | None = None
    escaped = False
    for index, char in enumerate(expr):
        if quote:
            normalized.append(char)
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == quote:
                quote = None
            continue

        if char in ("'", '"'):
            quote = char
            normalized.append(char)
            continue

        previous = expr[index - 1] if index else ""
        following = expr[index + 1] if index + 1 < len(expr) else ""
        if char == "=" and previous not in "<>=!" and following != "=":
            normalized.append("==")
        else:
            normalized.append(char)

    return "".join(normalized)


class MilvusStandaloneVectorStoreStrategy(BaseVectorStoreStrategy):
    """Milvus Standalone 向量存储策略 (Docker 部署)"""

    # 类级别集合，记录已打印过字段信息的 Collection
    _logged_collections = set()
    # 复用连接别名，避免频繁创建新连接导致 fd 泄漏
    _alias_cache: dict[str, str] = {}

    def __init__(self, provider_config: dict[str, Any]):
        super().__init__(provider_config)
        # 稀疏向量字段名缓存：实例级，避免集合重建后类级缓存读到陈旧值
        self._sparse_field_cache: dict[str, str | None] = {}
        host = self.config.get("host", "localhost")
        port = self.config.get("port", 19530)
        user = self.config.get("user", "")
        db_name = self.config.get("db_name", "default") or "default"
        cache_key = f"{host}:{port}:{user}:{db_name}"
        alias = self._alias_cache.get(cache_key)
        if not alias:
            safe_key = cache_key.replace(":", "_").replace("@", "_")
            alias = f"milvus_store_{safe_key}"
            self._alias_cache[cache_key] = alias
        self._connection_alias = alias
        # 懒加载：不在初始化时连接，而是等到第一次使用时才连接
        self._is_connected = False
        self._connection_error = None

    @property
    def connection_alias(self) -> str:
        """
        懒加载连接属性
        第一次访问时才建立连接
        """
        if not self._is_connected:
            self._ensure_connected()
        return self._connection_alias

    def _ensure_connected(self):
        """确保已连接到 Milvus Standalone 服务器（懒加载）"""
        if self._is_connected:
            return

        try:
            from pymilvus import MilvusClient
        except ImportError:
            logger.error("[向量适配] 未安装 pymilvus 库，无法使用 Milvus 策略")
            self._connection_error = "未安装 pymilvus 库"
            raise RuntimeError("请安装 pymilvus 库: pip install pymilvus") from None

        # 获取连接参数
        host = self.config.get("host", "localhost")
        port = self.config.get("port", 19530)
        db_name = self.config.get("db_name", "default") or "default"
        timeout = self.config.get("timeout", 30)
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

        # secure/use_tls 与类型目录、连接探针同口径：勾选 TLS 走 https
        # （Zilliz Cloud 等托管实例强制 TLS；此前硬编码 http 会导致测试通过、运行失败）
        secure = str(
            self.config.get("secure") or self.config.get("use_tls") or ""
        ).strip().lower() in ("1", "true", "yes", "on")
        uri = f"{'https' if secure else 'http'}://{host}:{port}"

        try:
            self._client = MilvusClient(
                uri=uri, user=user or "", password=password or "",
                db_name=db_name, timeout=float(timeout),
            )
            register_milvus_client(self._connection_alias, self._client)
            self._is_connected = True
            self._connection_error = None
        except Exception as e:
            self._is_connected = False
            self._connection_error = str(e)
            logger.error("[向量适配] 连接 Milvus Standalone 失败 错误=%s", e)
            raise RuntimeError(f"无法连接到 Milvus Standalone ({host}:{port}): {e!s}") from None

    def batch_insert_vectors(
        self,
        collection_name: str,
        vectors: list[dict[str, Any]],
        dimension: int,
        enable_hybrid_search: bool = False,
    ) -> int:
        """
        批量插入向量到 Milvus Standalone Collection

        使用扁平化架构：将 metadata 中的所有字段（包括基础字段和自定义字段）
        都展开为 Collection 的独立列，不再保留嵌套的 metadata 结构。

        Args:
            collection_name: Collection 名称
            vectors: 向量数据列表
            dimension: 向量维度

        Returns:
            成功插入的向量数量

        Raises:
            RuntimeError: Collection schema 不兼容时抛出，提示用户删除并重新创建 Collection
        """
        try:
            from pymilvus import Collection, DataType
        except ImportError:
            raise RuntimeError("请安装 pymilvus 库: pip install pymilvus") from None

        if not vectors:
            return 0

        try:
            # 获取 Collection（使用懒加载连接）
            collection = Collection(collection_name, using=self.connection_alias)

            # 检查 Collection schema 是否兼容扁平化架构
            schema_fields = collection.schema.fields
            field_types = {f.name: f.dtype for f in schema_fields}
            sparse_field = next(
                (field for field in schema_fields if field.dtype == DataType.SPARSE_FLOAT_VECTOR),
                None,
            )
            # Milvus 2.5+ 可由 BM25 Function 自动填充 sparse 字段；2.4 会静默
            # 忽略 Function/nullable schema 配置，必须在客户端编码并显式写入该列。
            client_side_sparse = bool(
                enable_hybrid_search
                and sparse_field is not None
                and not getattr(sparse_field, "is_function_output", False)
            )
            sparse_encoder = get_dashvector_sparse_encoder() if client_side_sparse else None
            if client_side_sparse:
                logger.info(
                    "[Milvus 入库] collection=%s 使用客户端稀疏编码（服务端未注册 BM25 Function）",
                    collection_name,
                )

            # 检查是否有 INT8 类型的字段（可能导致溢出）
            int8_fields = []
            for field_name, field_type in field_types.items():
                try:
                    from pymilvus import DataType
                    if field_type == DataType.INT8:
                        int8_fields.append(field_name)
                except Exception:
                    pass

            if int8_fields:
                logger.warning(
                    f"Collection '{collection_name}' 包含 INT8 类型的字段: {int8_fields}。"
                    f"这可能导致插入数据时溢出。建议删除并重新创建 Collection。"
                )

            # 提取基础字段数据
            contents = []
            embeddings = []

            # 扁平化的字段数据（包含基础字段和自定义字段）
            flattened_fields_data: dict[str, list[Any]] = {}

            # 子块偏移量等增强字段是可选的：老 Collection 未声明这些列且未开
            # dynamic field 时，写入会直接报错，因此按 schema 能力静默丢弃，
            # 不影响 chunk_level/parent_id 等既有父子切块字段的正常入库
            schema_field_names = {f.name for f in schema_fields}
            enable_dynamic_field = bool(getattr(collection.schema, "enable_dynamic_field", False))
            unsupported_optional_fields = {
                name for name in PARENT_CHILD_OFFSET_FIELD_NAMES
                if name not in schema_field_names and not enable_dynamic_field
            }
            if unsupported_optional_fields:
                logger.debug(
                    "[向量适配] Collection '%s' 未声明可选字段 %s 且未开启 dynamic field，入库时将忽略这些字段",
                    collection_name, unsupported_optional_fields,
                )

            # 部分 schema 声明字段可能在行数据中缺失（如建集合向导定义的 outlet
            # 等元数据字段，文档元数据里未必都有）。Milvus 2.4 不支持
            # nullable/default_value，缺失会直接报 DataNotMatchException，
            # 因此按字段类型计算默认值，行数据缺失时补齐。
            vector_dtypes = {
                DataType.FLOAT_VECTOR, DataType.BINARY_VECTOR,
                DataType.FLOAT16_VECTOR, DataType.BFLOAT16_VECTOR,
                DataType.SPARSE_FLOAT_VECTOR,
            }
            dtype_default_values = {
                DataType.VARCHAR: "",
                DataType.STRING: "",
                DataType.INT8: 0,
                DataType.INT16: 0,
                DataType.INT32: 0,
                DataType.INT64: 0,
                DataType.FLOAT: 0.0,
                DataType.DOUBLE: 0.0,
                DataType.BOOL: False,
                DataType.JSON: {},
                DataType.ARRAY: [],
            }
            schema_field_defaults: dict[str, Any] = {}
            for field in schema_fields:
                if getattr(field, "is_primary", False) or field.dtype in vector_dtypes:
                    continue
                # nullable 或已设 default_value 的字段由服务端兜底，无需补
                if getattr(field, "nullable", False):
                    continue
                if getattr(field, "default_value", None) is not None:
                    continue
                default_value = dtype_default_values.get(field.dtype)
                if default_value is not None:
                    schema_field_defaults[field.name] = default_value

            for item in vectors:
                # 确保 content 是字符串
                content = item.get("content", "")

                # 处理 None 值
                if content is None:
                    content = ""

                # 处理 list 类型
                elif isinstance(content, list):
                    content_parts = []
                    for c in content:
                        if isinstance(c, str):
                            content_parts.append(c)
                        else:
                            content_parts.append(str(c))
                    content = "\n".join(content_parts)

                # 处理其他非字符串类型
                elif not isinstance(content, str):
                    content = str(content)

                contents.append(content)
                embeddings.append(item.get("vector", []))

                # flat 格式：所有非核心字段直接作为扁平化字段
                flattened = {
                    k: v for k, v in item.items()
                    if k not in ("content", "vector", "type")
                    and k not in unsupported_optional_fields
                }
                # 用 id 填充 embedding_id（Milvus schema 仍以 embedding_id 为业务主键列）
                if "id" in flattened and "embedding_id" not in flattened:
                    flattened["embedding_id"] = flattened.pop("id")
                elif "id" in flattened:
                    flattened.pop("id")

                # 收集所有扁平化字段
                for field_name, field_value in flattened.items():
                    if field_name not in flattened_fields_data:
                        # 该字段在前面若干行缺失，补 None 保持各字段列表按行对齐
                        flattened_fields_data[field_name] = [None] * (len(contents) - 1)
                    flattened_fields_data[field_name].append(field_value)

            # 获取 Collection 的 schema 字段信息
            schema_fields = collection.schema.fields

            # 组装插入数据 - 使用行式格式（每行一个字典）
            # 扁平化架构：不再包含 metadata 字段，所有字段都是顶层字段
            insert_data = []
            for i in range(len(contents)):
                row = {
                    "content": contents[i],
                    "vector": embeddings[i],
                }
                if sparse_encoder is not None and sparse_field is not None:
                    # SPARSE_FLOAT_VECTOR 是必填列时，即使空文本也必须提供一个稀疏向量。
                    row[sparse_field.name] = sparse_encoder.encode_document(contents[i])

                # 添加所有扁平化字段
                for field_name, field_values in flattened_fields_data.items():
                    if i < len(field_values):
                        value = field_values[i]
                        # 只有值不为 None 时才添加到行数据中
                        # Milvus 支持动态字段，允许某些行缺少某些字段
                        if value is not None:
                            row[field_name] = value

                # 补齐 schema 声明但本行缺失的非空字段（避免 DataNotMatchException）
                for field_name, default_value in schema_field_defaults.items():
                    if field_name not in row:
                        row[field_name] = default_value

                insert_data.append(row)

            # 打印字段分类（调试用，每个 Collection 只打印一次）
            if collection_name not in self._logged_collections:
                schema_field_names = {f.name for f in schema_fields}
                if insert_data:
                    set(insert_data[0].keys()) - schema_field_names

                if schema_field_defaults:
                    logger.info(
                        "[向量适配] Collection '%s' 的声明字段 %s 在部分行数据中缺失，缺失行将填充默认值",
                        collection_name, sorted(schema_field_defaults),
                    )

                self._logged_collections.add(collection_name)

            # 执行插入
            result = collection.insert(insert_data)

            # ⚠️ 性能优化：不立即调用 flush()
            # flush() 会强制将数据刷到磁盘，非常耗时（每次可能耗时数秒）
            # Milvus 会自动定期刷盘，或者在查询时自动刷盘
            # 如果需要立即可见性，可以在所有批次插入完成后调用一次 flush()

            insert_count = result.insert_count

            return insert_count

        except Exception as e:
            error_msg = str(e)
            logger.error("[向量适配] Milvus Standalone 批量插入失败 错误=%s", error_msg, exc_info=True)

            # 检查是否是 INT8 溢出错误
            if "out of range: [-128, 127]" in error_msg or "INT8" in error_msg:
                raise RuntimeError(
                    f"Collection '{collection_name}' 的 schema 不兼容扁平化架构："
                    f"存在 INT8 类型的字段，导致数值溢出。\n"
                    f"解决方案：\n"
                    f"1. 删除旧 Collection: DELETE /api/v1/collections/{collection_name}\n"
                    f"2. 重新创建 Collection（会自动使用新的扁平化架构，字段类型为 INT64）\n"
                    f"3. 重新插入数据\n"
                    f"原始错误: {error_msg}"
                ) from None
            else:
                raise RuntimeError(f"Milvus Standalone 批量插入失败: {error_msg}") from None

    def supports_parent_child_fields(self, collection_name: str) -> bool:
        """
        Milvus 父子字段预检：schema 已显式声明 chunk_level/parent_id，或开启 dynamic field
        """
        try:
            from pymilvus import Collection

            collection = Collection(collection_name, using=self.connection_alias)
            schema = collection.schema
            field_names = {f.name for f in schema.fields}
            if {"chunk_level", "parent_id"}.issubset(field_names):
                return True
            return bool(getattr(schema, "enable_dynamic_field", False))
        except Exception as e:
            # 预检失败不阻断入库，由实际插入时报错兜底
            logger.warning(
                "[向量适配] 父子字段预检失败（按支持处理，插入时再校验） collection=%s 错误=%s",
                collection_name, str(e),
            )
            return True

    def flush(self, collection_name: str) -> None:
        """
        刷新 Collection 数据到持久化存储

        将内存中的数据强制刷写到磁盘，确保数据持久化。
        通常在所有批次插入完成后调用一次即可。

        Args:
            collection_name: Collection 名称
        """
        try:
            from pymilvus import Collection

            collection = Collection(collection_name, using=self.connection_alias)
            collection.flush()
        except Exception as e:
            logger.error("[向量适配] 刷新 Collection '%s' 失败 错误=%s", collection_name, e)
            # flush 失败不抛出异常，因为数据已经插入，只是可能还未持久化
            # Milvus 会在后台自动刷盘

    def query_vectors(
        self,
        collection_name: str,
        page: int = 1,
        page_size: int = 20,
        expr: str | None = None,
        output_fields: list[str] | None = None
    ) -> VectorDataListResponse:
        """
        查询向量数据

        使用扁平化架构：从 Collection 的扁平化字段读取数据，
        并使用 rebuild_metadata_from_fields 重建 metadata 结构。

        Args:
            collection_name: Collection 名称
            page: 页码，从 1 开始
            page_size: 每页数量
            expr: 过滤表达式（可选）
            output_fields: 输出字段列表（可选）

        Returns:
            VectorDataListResponse: 查询结果
        """
        try:
            from pymilvus import Collection
        except ImportError:
            raise RuntimeError("请安装 pymilvus 库: pip install pymilvus") from None

        try:
            collection = Collection(collection_name, using=self.connection_alias)

            # 加载 Collection 到内存（Milvus 要求查询前必须加载）
            collection.load()

            # 获取 schema 信息和主键字段（需要在查询前确定，以便确保主键字段被包含在输出中）
            schema_fields = collection.schema.fields

            # 查找主键字段并获取其类型
            primary_field = None
            primary_field_type = None
            for field in schema_fields:
                is_primary = hasattr(field, 'is_primary') and field.is_primary
                field_type = get_field_type_name(field)
                if is_primary:
                    primary_field = field.name
                    primary_field_type = field_type
                    break

            # 如果没找到主键字段，尝试使用 "id"
            if primary_field is None:
                primary_field = "id"
                primary_field_type = "UNKNOWN"
                logger.warning("[向量适配] 未找到主键字段，使用默认字段名 'id'")

            # 构建查询表达式 - 根据主键类型使用不同的表达式
            if expr is None:
                if primary_field_type in ['VARCHAR', 'UNKNOWN']:
                    # VARCHAR 类型不能使用数值比较，使用空字符串比较来查询所有数据
                    expr = f'{primary_field} != ""'
                else:
                    # INT64 等数值类型可以使用数值比较
                    expr = f"{primary_field} >= 0"

            # 统计实时可见行数：num_entities 基于 segment 统计，不扣除逻辑删除的
            # 数据（要等 compaction），在 Attu 等外部工具删除后仍显示旧值；
            # count(*) 实时准确，查询失败时回退 num_entities
            visible_count = count_visible_entities(collection)
            if visible_count is None:
                total = collection.num_entities
            else:
                total = visible_count

            # 如果没有数据，返回空结果
            if total == 0:
                return VectorDataListResponse(
                    items=[],
                    total=0,
                    page=page,
                    page_size=page_size,
                    total_pages=0
                )

            # 计算偏移量
            offset = (page - 1) * page_size

            # 设置输出字段（扁平化架构：不包含 metadata，包含所有扁平化字段）
            if output_fields is None:
                # 明确包含主键字段和基础字段
                output_fields = [primary_field, "content", "vector"]
            else:
                # 确保 output_fields 包含主键字段
                if isinstance(output_fields, list) and primary_field not in output_fields and "*" not in output_fields:
                    output_fields = output_fields + [primary_field]

            # 执行查询
            results = collection.query(
                expr=expr,
                output_fields=output_fields,
                limit=page_size,
                offset=offset
            )

            # 检查查询结果
            if results:
                # 检查是否有重复的主键
                all_primary_keys = [result.get(primary_field, 'MISSING') for result in results]
                unique_keys = set(all_primary_keys)
                if len(unique_keys) < len(all_primary_keys):
                    logger.warning("[向量适配] 检测到重复的主键！总共有 %s 条结果，但只有 %s 个唯一主键", len(all_primary_keys), len(unique_keys))
                    logger.warning("[向量适配] 重复的主键值 %s", [k for k in unique_keys if all_primary_keys.count(k) > 1])

            custom_field_names = custom_field_names_from_schema(schema_fields)

            # 转换结果
            items = []
            for idx, result in enumerate(results):
                # 从字典中获取 ID，优先使用主键字段
                item_id = None

                # 尝试从主键字段获取 ID（字段必须存在且值不为 None）
                if primary_field in result and result[primary_field] is not None:
                    raw_id = result[primary_field]
                    # 先转换 numpy 类型
                    raw_id = convert_numpy_to_python(raw_id)

                    # 根据主键类型转换 ID
                    if primary_field_type == 'VARCHAR':
                        # VARCHAR 类型：尝试将字符串转换为整数
                        try:
                            item_id = int(str(raw_id))
                        except (ValueError, TypeError):
                            item_id = None
                    else:
                        # INT64 等数值类型：直接使用
                        item_id = raw_id

                # 如果没有有效的主键值，使用索引作为 fallback
                if item_id is None:
                    item_id = offset + idx + 1  # 使用索引作为唯一 ID

                # 确保 ID 是整数类型（最后的防护）
                try:
                    item_id = int(item_id) if item_id is not None else 0
                except (ValueError, TypeError):
                    item_id = 0

                # 提取基础字段
                content = str(result.get("content", ""))
                vector = convert_numpy_to_python(result.get("vector", []))

                # 扁平化架构：从扁平化字段构建基础 metadata
                # 收集所有扁平化字段（包括保留字段）
                flattened_fields = {}

                # 首先提取保留字段（embedding_id, word_count, dimension）
                for field_name in RESERVED_FIELD_NAMES:
                    if field_name in ["id", "content", "vector"]:
                        continue  # 这些已经单独处理了
                    if field_name in result:
                        flattened_fields[field_name] = convert_numpy_to_python(result[field_name])

                # 然后提取自定义字段（非保留字段）
                for field_name in custom_field_names:
                    if field_name in result:
                        flattened_fields[field_name] = convert_numpy_to_python(result[field_name])

                # 使用工具方法构建基础 metadata（只包含基础字段）
                metadata = build_base_metadata_from_fields(flattened_fields, vector)

                # 创建查询结果对象，转换所有可能包含 numpy 类型的字段
                item = VectorDataQueryResult(
                    id=str(item_id),  # 转换为字符串，避免 JavaScript 精度丢失
                    content=content,  # 确保是 Python str
                    vector=vector,  # 转换 numpy 数组
                    metadata=metadata,  # 基础 metadata（不包含 schema）
                    custom_fields=flattened_fields  # 扁平化的自定义字段
                )
                items.append(item)

            # 计算总页数
            total_pages = (total + page_size - 1) // page_size if total > 0 else 0

            return VectorDataListResponse(
                items=items,
                total=total,
                page=page,
                page_size=page_size,
                total_pages=total_pages
            )

        except Exception as e:
            logger.error("[向量适配] 查询向量数据失败 错误=%s", e, exc_info=True)
            raise RuntimeError(f"查询向量数据失败: {e!s}") from None

    def get_vector_by_id(
        self,
        collection_name: str,
        vector_id: str  # 改为字符串类型
    ) -> VectorDataQueryResult | None:
        """
        根据 ID 获取向量数据

        使用扁平化架构：从 Collection 的扁平化字段读取数据，
        并使用 rebuild_metadata_from_fields 重建 metadata 结构。

        Args:
            collection_name: Collection 名称
            vector_id: 向量数据 ID

        Returns:
            VectorDataQueryResult: 向量数据详情，不存在时返回 None
        """
        try:
            from pymilvus import Collection
        except ImportError:
            raise RuntimeError("请安装 pymilvus 库: pip install pymilvus") from None

        try:
            collection = Collection(collection_name, using=self.connection_alias)

            # 加载 Collection 到内存（Milvus 要求查询前必须加载）
            collection.load()

            # 获取 schema 信息和主键字段
            schema_fields = collection.schema.fields

            # 查找主键字段并获取其类型
            primary_field = None
            primary_field_type = None
            for field in schema_fields:
                is_primary = hasattr(field, 'is_primary') and field.is_primary
                field_type = get_field_type_name(field)
                if is_primary:
                    primary_field = field.name
                    primary_field_type = field_type
                    break

            if primary_field is None:
                primary_field = "id"
                primary_field_type = "UNKNOWN"

            # 根据主键类型构建查询表达式
            if primary_field_type == 'VARCHAR':
                # VARCHAR 类型需要用引号包裹
                expr = f'{primary_field} == "{vector_id}"'
            else:
                # INT64 等数值类型直接比较
                expr = f"{primary_field} == {vector_id}"

            # 根据 ID 查询（扁平化架构：查询所有字段）
            results = collection.query(
                expr=expr,
                output_fields=["*"]
            )

            if not results:
                return None

            # 取第一条结果
            result = results[0]

            custom_field_names = custom_field_names_from_schema(schema_fields)

            # 从字典中获取 ID，优先使用主键字段
            item_id = None
            if primary_field in result and result[primary_field] is not None:
                raw_id = convert_numpy_to_python(result[primary_field])
                # 根据主键类型转换 ID
                if primary_field_type == 'VARCHAR':
                    try:
                        item_id = int(str(raw_id))
                    except (ValueError, TypeError):
                        item_id = None
                else:
                    item_id = raw_id

            # 如果还是找不到 ID，从所有键中查找可能的 ID 字段
            if item_id is None and result:
                for k, v in result.items():
                    v_converted = convert_numpy_to_python(v)
                    if isinstance(v_converted, (int, )) and k not in ["vector", "content"]:
                        item_id = v_converted
                        break

            # 确保 ID 是整数类型
            if item_id is None:
                item_id = 0

            # 提取基础字段
            content = str(result.get("content", ""))
            vector = convert_numpy_to_python(result.get("vector", []))

            # 扁平化架构：从扁平化字段构建基础 metadata
            # 收集所有扁平化字段（包括保留字段）
            flattened_fields = {}

            # 首先提取保留字段（embedding_id, word_count, dimension）
            for field_name in RESERVED_FIELD_NAMES:
                if field_name in ["id", "content", "vector"]:
                    continue  # 这些已经单独处理了
                if field_name in result:
                    flattened_fields[field_name] = convert_numpy_to_python(result[field_name])

            # 然后提取自定义字段（非保留字段）
            for field_name in custom_field_names:
                if field_name in result:
                    flattened_fields[field_name] = convert_numpy_to_python(result[field_name])

            # 使用工具方法构建基础 metadata（只包含基础字段）
            metadata = build_base_metadata_from_fields(flattened_fields, vector)

            return VectorDataQueryResult(
                id=str(convert_numpy_to_python(item_id)),  # 转换为字符串，避免 JavaScript 精度丢失
                content=content,  # 确保是 Python str
                vector=vector,  # 转换 numpy 数组
                metadata=metadata,  # 基础 metadata（不包含 schema）
                custom_fields=flattened_fields  # 扁平化的自定义字段
            )

        except Exception as e:
            logger.error("[向量适配] 获取向量数据详情失败 错误=%s", e, exc_info=True)
            raise RuntimeError(f"获取向量数据详情失败: {e!s}") from None

    def delete_vectors(
        self,
        collection_name: str,
        ids: list[str]  # 改为字符串列表类型
    ) -> int:
        """
        删除向量数据

        Args:
            collection_name: Collection 名称
            ids: 要删除的向量 ID 列表

        Returns:
            成功删除的数量
        """
        try:
            from pymilvus import Collection
        except ImportError:
            raise RuntimeError("请安装 pymilvus 库: pip install pymilvus") from None

        if not ids:
            return 0

        try:
            collection = Collection(collection_name, using=self.connection_alias)

            # 获取 schema 信息和主键字段
            schema_fields = collection.schema.fields

            # 查找主键字段并获取其类型
            primary_field = None
            primary_field_type = None
            for field in schema_fields:
                is_primary = hasattr(field, 'is_primary') and field.is_primary
                field_type = get_field_type_name(field)
                if is_primary:
                    primary_field = field.name
                    primary_field_type = field_type
                    break

            if primary_field is None:
                primary_field = "id"
                primary_field_type = "UNKNOWN"

            # 根据主键类型构建删除表达式（ids 已经是字符串列表）
            if primary_field_type == 'VARCHAR':
                # VARCHAR 类型需要用引号包裹每个 ID
                id_list_str = ", ".join(f'"{id}"' for id in ids)
            else:
                # INT64 等数值类型直接使用（ids 是字符串，Milvus 会自动转换）
                id_list_str = ", ".join(ids)

            expr = f"{primary_field} in [{id_list_str}]"

            # 执行删除
            collection.delete(expr)

            return len(ids)

        except Exception as e:
            logger.error("[向量适配] 删除向量数据失败 错误=%s", e, exc_info=True)
            raise RuntimeError(f"删除向量数据失败: {e!s}") from None

    def similarity_search(
        self,
        collection_name: str,
        query_vector: list[float],
        top_k: int = 10,
        expr: str | None = None,
        output_fields: list[str] | None = None,
        partition_names: list[str] | None = None,
        consistency_level: str | None = None,
        timeout: float | None = None,
        offset: int | None = None,
        **search_params: Any
    ) -> VectorSearchResponse:
        """
        向量相似度检索

        使用扁平化架构：从 Collection 的扁平化字段读取数据，
        并使用 rebuild_metadata_from_fields 重建 metadata 结构。

        Args:
            collection_name: Collection 名称
            query_vector: 查询向量
            top_k: 返回最相似的结果数量（默认10）
            expr: 过滤表达式（可选），如 "year > 2020"
            output_fields: 输出字段列表（可选），默认返回所有字段
            partition_names: 分区名称列表（可选），只在指定分区中搜索
            consistency_level: 一致性级别（可选），如 "Strong", "Bounded", "Session", "Eventually"
            timeout: 超时时间（可选，单位秒），None 表示无限等待
            offset: 分页偏移量（可选），跳过前 N 条结果
            **search_params: 搜索参数
                - metric_type: 相似度度量类型 ("L2", "IP", "COSINE")
                - params: 搜索参数字典，如 {"nprobe": 10}

        Returns:
            VectorSearchResponse: 检索结果
        """
        try:
            from pymilvus import Collection, MilvusException
        except ImportError:
            raise RuntimeError("请安装 pymilvus 库: pip install pymilvus") from None

        try:
            collection = Collection(collection_name, using=self.connection_alias)
            expr = normalize_milvus_filter_expression(expr)

            # 加载 Collection 到内存（Milvus 要求搜索前必须加载）
            collection.load()

            # 获取 schema 信息
            schema_fields = collection.schema.fields

            # 查找主键字段和向量字段
            primary_field = None
            primary_field_type = None
            vector_dimension = None
            for field in schema_fields:
                is_primary = hasattr(field, 'is_primary') and field.is_primary
                field_type = get_field_type_name(field)
                if is_primary:
                    primary_field = field.name
                    primary_field_type = field_type
                # 获取向量字段维度
                if field.name == "vector":
                    vector_dimension = getattr(field, 'dim', None)

            if primary_field is None:
                primary_field = "id"
                primary_field_type = "UNKNOWN"

            # 验证查询向量维度是否匹配
            if vector_dimension is not None:
                actual_dimension = len(query_vector)
                if actual_dimension != vector_dimension:
                    raise ValueError(
                        f"向量维度不匹配：Collection '{collection_name}' 的向量字段维度为 {vector_dimension}，"
                        f"但查询向量维度为 {actual_dimension}。"
                        f"请确保使用与 Collection 创建时相同的 embedding 模型，"
                        f"或者删除 Collection 后使用正确的维度重新创建。"
                    )

            # 设置输出字段（确保始终包含基础字段：primary_field, content, vector）
            if output_fields is None:
                output_fields = ["*"]
            elif isinstance(output_fields, list):
                # 确保 output_fields 包含必要的基础字段
                if "*" not in output_fields:
                    required_fields = [primary_field, "content", "vector"]
                    for field in required_fields:
                        if field not in output_fields:
                            output_fields = output_fields + [field]

            # 获取搜索参数
            metric_type = search_params.get("metric_type", "COSINE")
            index_params = search_params.get("params", {"nprobe": 10})

            # 构建 Milvus search 的 param 参数
            # 注意：offset 和 metric_type 在 param 顶层，索引参数在 params 嵌套字典中
            param_dict: dict[str, Any] = {
                "metric_type": metric_type,
                "params": index_params
            }

            # offset 必须在 param 的顶层，不能在 params 中
            if offset is not None:
                param_dict["offset"] = offset

            # 构建 Milvus search 的 kwargs 参数
            search_kwargs = {}
            if output_fields:
                search_kwargs["output_fields"] = output_fields
            if partition_names:
                search_kwargs["partition_names"] = partition_names
            if consistency_level:
                search_kwargs["consistency_level"] = consistency_level
            if timeout is not None:
                search_kwargs["timeout"] = timeout

            # 执行向量搜索
            results = collection.search(
                data=[query_vector],  # 搜索数据，必须是列表
                anns_field="vector",  # 向量字段名
                param=param_dict,
                limit=top_k,
                expr=expr,
                **search_kwargs
            )

            # 处理搜索结果
            # results 是一个列表，第一个元素是第一次搜索的结果
            if results and len(results) > 0:
                search_result = results[0]  # 获取第一次搜索的结果

                # 提取自定义字段名（扁平化架构：排除保留字段）
                custom_field_names = custom_field_names_from_schema(schema_fields)

                # 转换结果
                vector_results = []
                for rank, hit in enumerate(search_result, start=1):
                    # hit.distance 是距离或相似度分数
                    # 对于 L2 和 IP，距离越小越相似
                    # 对于 COSINE，距离越大越相似（通常是 -1 到 1 之间）
                    score = hit.distance

                    # 获取实体数据
                    entity = hit.entity

                    # 从主键字段获取 ID
                    # entity 对象使用 getattr 而不是 in 操作符
                    item_id = None
                    try:
                        raw_id = getattr(entity, primary_field, None)
                        if raw_id is not None:
                            raw_id = convert_numpy_to_python(raw_id)
                            if primary_field_type == 'VARCHAR':
                                try:
                                    item_id = int(str(raw_id))
                                except (ValueError, TypeError):
                                    item_id = None
                            else:
                                item_id = raw_id
                    except Exception:
                        pass

                    if item_id is None:
                        item_id = rank

                    # 提取基础字段 (content, vector)
                    content = ""
                    vector = []
                    try:
                        if hasattr(entity, 'content'):
                            raw_content = convert_numpy_to_python(entity.content)
                            content = str(raw_content) if raw_content else ""
                            # 记录调试信息：检查 content 是否为空
                            if not content:
                                logger.warning("[向量检索] 实体 %s 的 content 字段为空！原始值 %s", item_id, repr(raw_content))
                        if hasattr(entity, 'vector'):
                            vector = convert_numpy_to_python(entity.vector)
                    except Exception as e:
                        logger.error("[向量检索] 提取 content/vector 时出错 错误=%s", e)

                    # 扁平化架构：从扁平化字段构建基础 metadata
                    # 收集所有扁平化字段（包括保留字段）
                    flattened_fields = {}

                    # 首先提取保留字段（embedding_id, word_count, dimension）
                    for field_name in RESERVED_FIELD_NAMES:
                        if field_name in ["id", "content", "vector"]:
                            continue  # 这些已经单独处理了
                        try:
                            # 使用 getattr 从 entity 对象获取字段值
                            field_value = getattr(entity, field_name, None)
                            if field_value is not None:
                                flattened_fields[field_name] = convert_numpy_to_python(field_value)
                        except Exception:
                            pass

                    # 然后提取自定义字段（非保留字段）
                    for field_name in custom_field_names:
                        try:
                            # 使用 getattr 从 entity 对象获取字段值
                            field_value = getattr(entity, field_name, None)
                            if field_value is not None:
                                flattened_fields[field_name] = convert_numpy_to_python(field_value)
                        except Exception:
                            pass

                    # 使用工具方法构建基础 metadata（只包含基础字段）
                    metadata = build_base_metadata_from_fields(flattened_fields, vector)

                    # 创建搜索结果对象
                    vector_results.append(VectorSearchResult(
                        id=str(convert_numpy_to_python(item_id)),
                        content=content,
                        vector=vector,
                        metadata=metadata,  # 基础 metadata（不包含 schema）
                        custom_fields=flattened_fields,  # 扁平化的自定义字段
                        score=float(convert_numpy_to_python(score)),
                        rank=rank
                    ))

                return VectorSearchResponse(
                    results=vector_results,
                    total=len(vector_results),
                    query_vector=query_vector
                )
            else:
                # 没有搜索结果
                logger.warning("[向量适配] 在 Collection '%s' 中未找到匹配结果", collection_name)
                return VectorSearchResponse(
                    results=[],
                    total=0,
                    query_vector=query_vector
                )

        except MilvusException as e:
            logger.error("[向量适配] Milvus 向量检索失败 错误=%s", e, exc_info=True)
            raise RuntimeError(f"Milvus 向量检索失败: {e!s}") from None
        except Exception as e:
            logger.error("[向量适配] 向量检索失败 错误=%s", e, exc_info=True)
            raise RuntimeError(f"向量检索失败: {e!s}") from None


class MilvusStandaloneSearchStrategy(MilvusStandaloneVectorStoreStrategy):
    """Milvus 检索侧策略：写入与读回实现继承自存储策略，仅补充检索专属能力。

    与存储策略同源（同一 provider_config 走同一连接别名），补充集合列举、
    能力声明、按业务键反查与混合/稀疏检索。
    """

    def list_collections(self, page: int = 1, page_size: int = 20) -> list[CollectionInfo]:
        """获取 Milvus 集合列表"""
        try:
            from pymilvus import Collection
            self._ensure_connected()
            all_names = self._client.list_collections()

            # 分页处理
            start = (page - 1) * page_size
            end = start + page_size
            page_names = all_names[start:end]

            results = []
            for name in page_names:
                try:
                    coll = Collection(name, using=self.connection_alias)
                    # 获取维度
                    dimension = None
                    metric_type = None

                    # 遍历字段查找向量字段
                    for field in coll.schema.fields:
                        # 检查是否是向量字段 (100: FLOAT_VECTOR, 101: BINARY_VECTOR, 102: FLOAT16_VECTOR, 103: BFLOAT16_VECTOR)
                        if field.dtype in [100, 101, 102, 103] or field.name == "vector":
                            dimension = getattr(field, 'dim', getattr(field, 'params', {}).get('dim'))
                            break

                    # 查找索引获取度量类型
                    for index in coll.indexes:
                        if index.field_name == "vector" or index.params.get("metric_type"):
                            metric_type = index.params.get("metric_type")
                            break

                    visible_count = count_visible_entities(coll)
                    results.append(CollectionInfo(
                        name=name,
                        dimension=dimension,
                        metric_type=metric_type,
                        count=visible_count if visible_count is not None else coll.num_entities
                    ))
                except Exception as e:
                    logger.warning("[向量适配] 获取 Milvus 集合 %s 详情失败 错误=%s", name, e)
                    results.append(CollectionInfo(name=name))

            return results
        except Exception as e:
            logger.error("[向量适配] 获取 Milvus 集合列表失败 错误=%s", e)
            raise RuntimeError(f"获取 Milvus 集合列表失败: {e}")

    def get_capabilities(self) -> VectorDBCapability:
        capability = super().get_capabilities()
        capability.fetch_by_doc_id = True
        capability.metadata_filter = "native"
        return capability

    def get_vectors_by_doc_ids(
        self,
        collection_name: str,
        doc_ids: list[str],
    ) -> dict[str, VectorDataQueryResult]:
        """
        按 embedding_id（业务主键）批量反查记录

        Milvus 的物理主键是自增 INT64，业务侧（父子切块 parent_id 等）统一使用
        embedding_id 字段定位记录，故用 `embedding_id in [...]` 过滤查询。
        """
        if not doc_ids:
            return {}
        try:
            from pymilvus import Collection
        except ImportError:
            raise RuntimeError("请安装 pymilvus 库: pip install pymilvus")

        try:
            collection = Collection(collection_name, using=self.connection_alias)
            collection.load()

            schema_fields = collection.schema.fields
            custom_field_names = custom_field_names_from_schema(schema_fields)

            id_list = ", ".join(f'"{doc_id}"' for doc_id in doc_ids)
            results = collection.query(
                expr=f"embedding_id in [{id_list}]",
                output_fields=["*"],
            )

            mapping: dict[str, VectorDataQueryResult] = {}
            for result in results:
                embedding_id = str(result.get("embedding_id", ""))
                if not embedding_id:
                    continue

                content = str(result.get("content", ""))
                vector = convert_numpy_to_python(result.get("vector", []))

                flattened_fields = {}
                for field_name in RESERVED_FIELD_NAMES:
                    if field_name in ["id", "content", "vector"]:
                        continue
                    if field_name in result:
                        flattened_fields[field_name] = convert_numpy_to_python(result[field_name])
                for field_name in custom_field_names:
                    if field_name in result and result[field_name] is not None:
                        flattened_fields[field_name] = convert_numpy_to_python(result[field_name])

                metadata = build_base_metadata_from_fields(flattened_fields, vector)
                mapping[embedding_id] = VectorDataQueryResult(
                    id=embedding_id,
                    content=content,
                    vector=vector,
                    metadata=metadata,
                    custom_fields=flattened_fields,
                )
            return mapping
        except Exception as e:
            logger.error("[向量适配] 按 embedding_id 批量反查失败 错误=%s", e, exc_info=True)
            raise RuntimeError(f"按 embedding_id 批量反查失败: {e!s}")

    def get_vectors_by_ref_chunk_ids(
        self,
        collection_name: str,
        ref_chunk_ids: list[str],
    ) -> dict[str, VectorDataQueryResult]:
        """
        按来源切块 ID（ref_chunk_id）批量反查记录

        图检索的溯源键是切块产物行 ID，与嵌入产物行 ID（embedding_id）不同源
        （同一文档两次产物 md5 前缀不同）；嵌入入库时把原始切块 ID 保留在
        ref_chunk_id 字段，跨产物连接走本接口。集合未声明该字段时返回空映射
        （调用方按 fail-open 跳过富化）。
        """
        if not ref_chunk_ids:
            return {}
        try:
            from pymilvus import Collection
        except ImportError:
            raise RuntimeError("请安装 pymilvus 库: pip install pymilvus")

        try:
            collection = Collection(collection_name, using=self.connection_alias)
            if not any(f.name == "ref_chunk_id" for f in collection.schema.fields):
                return {}
            collection.load()

            id_list = ", ".join(f'"{cid}"' for cid in ref_chunk_ids)
            results = collection.query(
                expr=f"ref_chunk_id in [{id_list}]",
                output_fields=["ref_chunk_id", "content", "embedding_id"],
            )
            mapping: dict[str, VectorDataQueryResult] = {}
            for result in results:
                ref = str(result.get("ref_chunk_id", ""))
                content = str(result.get("content", ""))
                if not ref or not content:
                    continue
                mapping[ref] = VectorDataQueryResult(
                    id=ref,
                    content=content,
                    vector=[],
                    metadata={},
                    custom_fields={"embedding_id": str(result.get("embedding_id", ""))},
                )
            return mapping
        except Exception as e:
            logger.error("[向量适配] 按 ref_chunk_id 批量反查失败 错误=%s", e, exc_info=True)
            raise RuntimeError(f"按 ref_chunk_id 批量反查失败: {e!s}")

    def hybrid_search(
        self,
        collection_name: str,
        query_vector: list[float],
        query_text: str,
        top_k: int = 10,
        sparse_top_k: int = 100,
        expr: str | None = None,
        metric_type: str = "COSINE",
        dense_search_params: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> VectorSearchResponse:
        """
        Milvus 原生混合检索：密集向量 ANN + BM25 稀疏向量，RRFRanker 融合（单次 RPC）。

        前置条件：集合须包含 SPARSE_FLOAT_VECTOR 字段（由入库流程创建）。
        若集合无稀疏字段，抛出 RuntimeError；调用层根据 hybrid_fallback_strategy 决定是否降级。
        """
        try:
            from pymilvus import (
                AnnSearchRequest,
                Collection,
                MilvusException,
                RRFRanker,
            )
        except ImportError:
            raise RuntimeError("请安装 pymilvus 库: pip install pymilvus")

        try:
            collection = Collection(collection_name, using=self.connection_alias)
            expr = normalize_milvus_filter_expression(expr)
            collection.load()

            sparse_field = self._detect_sparse_field(collection)
            if not sparse_field:
                raise RuntimeError(
                    f"集合 '{collection_name}' 不含 SPARSE_FLOAT_VECTOR 字段，"
                    f"无法执行混合检索。请确认入库时已启用稀疏向量。"
                )

            sparse_schema = next(field for field in collection.schema.fields if field.name == sparse_field)
            client_side_sparse = not getattr(sparse_schema, "is_function_output", False)
            sparse_query: Any = query_text
            sparse_metric = "BM25"
            if client_side_sparse:
                sparse_query = get_dashvector_sparse_encoder().encode_query(query_text)
                sparse_metric = "IP"

            logger.info(
                "[Milvus 混合检索] 开始 collection=%s sparse_field=%s top_k=%d sparse_top_k=%d",
                collection_name, sparse_field, top_k, sparse_top_k,
            )

            dense_req = AnnSearchRequest(
                data=[query_vector],
                anns_field="vector",
                param={
                    "metric_type": metric_type,
                    "params": dense_search_params or {"nprobe": 10},
                },
                limit=sparse_top_k,
                expr=expr,
            )
            sparse_req = AnnSearchRequest(
                data=[sparse_query],
                anns_field=sparse_field,
                param={"metric_type": sparse_metric},
                limit=sparse_top_k,
                expr=expr,
            )

            start = time.time()
            results = collection.hybrid_search(
                reqs=[dense_req, sparse_req],
                ranker=RRFRanker(),
                limit=top_k,
                output_fields=["*"],
            )
            latency_ms = (time.time() - start) * 1000

            if not results or len(results) == 0:
                logger.warning("[Milvus 混合检索] 无结果 collection=%s", collection_name)
                return VectorSearchResponse(results=[], total=0, query_vector=query_vector)

            hit_list = results[0]
            logger.info(
                "[Milvus 混合检索] 完成 collection=%s 耗时=%.1fms 结果数=%d",
                collection_name, latency_ms, len(hit_list),
            )

            vector_results = self._convert_hybrid_hits(
                hit_list, collection.schema.fields, query_vector
            )
            return VectorSearchResponse(
                results=vector_results,
                total=len(vector_results),
                query_vector=query_vector,
            )

        except MilvusException as e:
            logger.error("[Milvus 混合检索] MilvusException: %s", e, exc_info=True)
            raise RuntimeError(f"Milvus 混合检索失败: {e}")
        except RuntimeError:
            raise
        except Exception as e:
            logger.error("[Milvus 混合检索] 异常: %s", e, exc_info=True)
            raise RuntimeError(f"Milvus 混合检索失败: {e}")

    def sparse_search(
        self,
        collection_name: str,
        query_text: str,
        top_k: int = 10,
        expr: str | None = None,
        **kwargs: Any,
    ) -> VectorSearchResponse:
        """Milvus 全库 BM25 稀疏召回（不走稠密 ANN）。"""
        try:
            from pymilvus import Collection, MilvusException
        except ImportError:
            raise RuntimeError("请安装 pymilvus 库: pip install pymilvus")

        try:
            collection = Collection(collection_name, using=self.connection_alias)
            expr = normalize_milvus_filter_expression(expr)
            collection.load()
            sparse_field = self._detect_sparse_field(collection)
            if not sparse_field:
                raise RuntimeError(
                    f"集合 '{collection_name}' 不含 SPARSE_FLOAT_VECTOR 字段，无法执行稀疏检索。"
                )

            sparse_schema = next(field for field in collection.schema.fields if field.name == sparse_field)
            client_side_sparse = not getattr(sparse_schema, "is_function_output", False)
            sparse_query: Any = query_text
            sparse_metric = "BM25"
            if client_side_sparse:
                sparse_query = get_dashvector_sparse_encoder().encode_query(query_text)
                sparse_metric = "IP"

            logger.debug(
                "[Milvus 稀疏检索] collection=%s field=%s top_k=%d 查询=%r",
                collection_name, sparse_field, top_k, (query_text or "")[:60],
            )
            results = collection.search(
                data=[sparse_query],
                anns_field=sparse_field,
                param={"metric_type": sparse_metric},
                limit=top_k,
                expr=expr,
                output_fields=["*"],
            )
            hit_list = results[0] if results else []
            vector_results = self._convert_hybrid_hits(
                hit_list, collection.schema.fields, [],
            )
            logger.info(
                "[Milvus 稀疏检索] 完成 collection=%s 结果数=%d",
                collection_name, len(vector_results),
            )
            return VectorSearchResponse(
                results=vector_results,
                total=len(vector_results),
                query_vector=[],
            )
        except MilvusException as e:
            logger.error("[Milvus 稀疏检索] MilvusException: %s", e, exc_info=True)
            raise RuntimeError(f"Milvus 稀疏检索失败: {e}")
        except RuntimeError:
            raise
        except Exception as e:
            logger.error("[Milvus 稀疏检索] 异常: %s", e, exc_info=True)
            raise RuntimeError(f"Milvus 稀疏检索失败: {e}")

    def _detect_sparse_field(self, collection) -> str | None:
        """检测集合是否有 SPARSE_FLOAT_VECTOR 字段，返回字段名；结果缓存避免重复遍历 schema。"""
        collection_name = collection.name
        if collection_name in self._sparse_field_cache:
            return self._sparse_field_cache[collection_name]

        sparse_field: str | None = None
        try:
            from pymilvus import DataType
            for f in collection.schema.fields:
                if hasattr(f, "dtype") and f.dtype == DataType.SPARSE_FLOAT_VECTOR:
                    sparse_field = f.name
                    break
        except Exception as e:
            logger.warning("[Milvus] 稀疏向量字段探测失败 collection=%s: %s", collection_name, e)

        self._sparse_field_cache[collection_name] = sparse_field
        if sparse_field:
            logger.info("[Milvus] 探测到稀疏向量字段 collection=%s field=%s", collection_name, sparse_field)
        else:
            logger.debug("[Milvus] 集合无稀疏向量字段 collection=%s", collection_name)
        return sparse_field

    def _convert_hybrid_hits(
        self,
        search_result,
        schema_fields,
        query_vector: list[float],
    ) -> list[VectorSearchResult]:
        """将 hybrid_search 返回的 hit 列表转换为 VectorSearchResult 列表。"""
        primary_field = None
        primary_field_type = "UNKNOWN"
        for f in schema_fields:
            if hasattr(f, "is_primary") and f.is_primary:
                primary_field = f.name
                primary_field_type = get_field_type_name(f)
                break
        if not primary_field:
            primary_field = "id"

        custom_field_names = custom_field_names_from_schema(schema_fields)

        results = []
        for rank, hit in enumerate(search_result, start=1):
            score = hit.distance
            entity = hit.entity

            item_id = None
            try:
                raw_id = getattr(entity, primary_field, None)
                if raw_id is not None:
                    raw_id = convert_numpy_to_python(raw_id)
                    if primary_field_type == "VARCHAR":
                        try:
                            item_id = int(str(raw_id))
                        except (ValueError, TypeError):
                            item_id = None
                    else:
                        item_id = raw_id
            except Exception:
                pass
            if item_id is None:
                item_id = rank

            content = ""
            vector: list[float] = []
            try:
                if hasattr(entity, "content"):
                    raw_content = convert_numpy_to_python(entity.content)
                    content = str(raw_content) if raw_content else ""
                if hasattr(entity, "vector"):
                    vector = convert_numpy_to_python(entity.vector)
            except Exception as e:
                logger.error("[Milvus 混合检索] 提取 content/vector 出错: %s", e)

            flattened_fields: dict[str, Any] = {}
            for field_name in RESERVED_FIELD_NAMES:
                if field_name in ("id", "content", "vector"):
                    continue
                try:
                    val = getattr(entity, field_name, None)
                    if val is not None:
                        flattened_fields[field_name] = convert_numpy_to_python(val)
                except Exception:
                    pass
            for field_name in custom_field_names:
                try:
                    val = getattr(entity, field_name, None)
                    if val is not None:
                        flattened_fields[field_name] = convert_numpy_to_python(val)
                except Exception:
                    pass

            metadata = build_base_metadata_from_fields(flattened_fields, vector)
            results.append(VectorSearchResult(
                id=str(convert_numpy_to_python(item_id)),
                content=content,
                vector=vector,
                metadata=metadata,
                custom_fields=flattened_fields,
                score=float(convert_numpy_to_python(score)),
                rank=rank,
            ))
        return results
