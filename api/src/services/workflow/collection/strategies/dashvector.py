from typing import Any, Dict, List, Optional, Tuple
from src.schemas.document.collection import CollectionCreate, CollectionInfo, CollectionListResponse, CollectionPagination
from src.services.workflow.collection.strategies.base import BaseCollectionStrategy
from src.core.logging import setup_logger

logger = setup_logger(__name__)

class DashVectorCollectionStrategy(BaseCollectionStrategy):
    """DashVector 集合管理策略"""

    def __init__(self, provider_config: Dict[str, Any]):
        super().__init__(provider_config)
        self._client = None
        self._connection_error = None
        try:
            import dashvector
            self.dashvector = dashvector
        except ImportError:
            logger.error("未安装 dashvector 库，无法使用 DashVector 策略")
            self._connection_error = "未安装 dashvector 库，请安装: pip install dashvector"
            raise RuntimeError(self._connection_error)
        # 延迟初始化客户端
        # self.client = self._init_client()

    @property
    def client(self):
        """懒加载客户端"""
        if self._client is None:
            self._client = self._init_client()
        return self._client

    def check_connection(self) -> Tuple[bool, str]:
        """
        检查 DashVector 连接状态

        Returns:
            Tuple[bool, str]: (是否连接成功, 错误信息或成功信息)
        """
        if self._connection_error:
            return False, self._connection_error

        try:
            # 尝试初始化客户端
            client = self.client
            # 尝试列出集合来验证连接
            resp = client.list()
            if resp:
                return True, "成功连接到 DashVector"
            else:
                error_msg = f"DashVector 连接失败: {getattr(resp, 'message', 'Unknown error')}"
                self._connection_error = error_msg
                return False, error_msg
        except Exception as e:
            error_msg = f"连接 DashVector 失败: {str(e)}"
            self._connection_error = error_msg
            return False, error_msg

    def _init_client(self):
        """初始化 DashVector 客户端"""
        import os
        # 1. 尝试从配置或环境变量获取 Api-Key
        # 优先级：配置 api_key > 配置 DASHVECTOR_API_KEY > 配置 DASHSCOPE_API_KEY
        #        > 环境变量 DASHVECTOR_API_KEY > 环境变量 DASHSCOPE_API_KEY
        api_key = (
            self.config.get("api_key") or
            self.config.get("DASHVECTOR_API_KEY") or
            self.config.get("DASHSCOPE_API_KEY") or
            os.getenv("DASHVECTOR_API_KEY") or
            os.getenv("DASHSCOPE_API_KEY")
        )

        # 2. 尝试从配置或环境变量获取 Endpoint
        # 优先级：配置 DASHVECTOR_ENDPOINT > 配置 endpoint > 环境变量 DASHVECTOR_ENDPOINT
        endpoint = (
            self.config.get("DASHVECTOR_ENDPOINT") or
            self.config.get("endpoint") or
            os.getenv("DASHVECTOR_ENDPOINT")
        )

        if not api_key or not endpoint:
            logger.error(f"DashVector 初始化失败：缺失 Api-Key 或 Endpoint. "
                         f"Status: api_key={'OK' if api_key else 'MISSING'}, "
                         f"endpoint={'OK' if endpoint else 'MISSING'}")

            # 打印调试信息，显示配置字典中有哪些键
            logger.info(f"当前配置中的键: {list(self.config.keys())}")

            raise ValueError(
                "DashVector 需要配置 Api-Key (DASHVECTOR_API_KEY) 和 Endpoint (DASHVECTOR_ENDPOINT)"
            )

        return self.dashvector.Client(api_key=api_key, endpoint=endpoint)

    def list_collections(self, page: int = 1, page_size: int = 20) -> CollectionListResponse:
        """分页查询集合列表"""
        resp = self.client.list()
        logger.info(f"DashVector list collections response: {resp}")
        if not resp:
            raise RuntimeError(f"查询 DashVector 集合列表失败: {resp.message}")

        all_names = resp.output
        total = len(all_names)

        # 分页
        start = (page - 1) * page_size
        end = start + page_size
        paged_names = all_names[start:end]

        items = []
        for name in paged_names:
            try:
                info = self.get_collection(name)
                if info:
                    items.append(info)
            except Exception as e:
                # 如果获取集合详情失败，记录错误并跳过该集合
                logger.warning(f"获取集合 '{name}' 详情失败，跳过: {str(e)}")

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
        """
        新增集合（支持预定义 Schema）

        参考：https://help.aliyun.com/document_detail/2510228.html
        DashVector 支持的 Python 数据类型：str, float, int, bool, long
        """
        # DashVector 通过 fields_schema 字典预定义字段类型
        # 格式：{'name': str, 'weight': float, 'age': int, 'total': long}
        fields_schema = {}

        if data.schema_fields and len(data.schema_fields) > 0:
            # 类型映射：前端类型 -> Python 类型
            # 参考：https://help.aliyun.com/document_detail/2510228.html
            # 列表类型不支持 Schema Free，必须预定义

            # 基础类型映射
            type_map = {
                # 字符串类型
                "str": str,
                "string": str,
                # 整数类型（32位，范围 -2,147,483,648 ~ 2,147,483,647）
                "int": int,
                # 长整数类型（64位，范围 -2^63 ~ 2^63-1）
                "long": int,
                # 浮点类型
                "float": float,
                # 布尔类型
                "bool": bool,
            }

            # 列表类型映射（需要使用 typing.List）
            from typing import List as TypingList
            list_type_map = {
                "list[str]": TypingList[str],
                "list[int]": TypingList[int],
                "list[long]": TypingList[int],   # Python 的 int 就是 long
                "list[float]": TypingList[float],
                "list[bool]": TypingList[bool],
            }

            for f in data.schema_fields:
                f_name = f.get("name")
                f_type_str = f.get("type", "").lower()

                if not f_name:
                    logger.warning("跳过没有名称的字段定义")
                    continue

                # 先尝试列表类型匹配
                python_type = list_type_map.get(f_type_str)

                # 如果不是列表类型，尝试基础类型匹配
                if not python_type:
                    python_type = type_map.get(f_type_str)

                if not python_type:
                    logger.warning(f"未知的字段类型 '{f_type_str}'，跳过字段 '{f_name}'")
                    continue

                fields_schema[f_name] = python_type
                logger.info(f"添加预定义字段: {f_name} ({f_type_str} -> {python_type})")

        # 映射度量类型
        metric_map = {
            "Cosine": "cosine",
            "DotProduct": "dotproduct",
            "Euclidean": "euclidean"
        }
        dv_metric = metric_map.get(data.metric_type, "cosine")

        # 构建创建参数
        create_params = {
            "name": data.name,
            "dimension": data.dimension,
            "metric": dv_metric,
        }

        # 添加预定义字段（如果有）
        if fields_schema:
            create_params["fields_schema"] = fields_schema
            logger.info(f"创建集合 '{data.name}' 预定义字段: {list(fields_schema.keys())}")

        # 设置向量数据类型
        # DashVector 主要支持 float，int 类型需要特殊配置
        dtype = data.parameters.get("dtype") or data.vector_type
        if dtype and str(dtype).upper() == "INT":
            create_params["dtype"] = int
        elif dtype and str(dtype).upper() == "FLOAT":
            create_params["dtype"] = float

        # 处理超时设置
        if data.parameters:
            timeout = data.parameters.get("timeout")
            if timeout is not None:
                create_params["timeout"] = timeout

        # 处理量化类型
        quantize_type = data.parameters.get("quantize_type")
        if quantize_type:
            create_params["quantize_type"] = quantize_type

        # 打印创建参数（调试用）
        import json
        logger.info(f"DashVector 创建集合 '{data.name}' 入参:")
        logger.info(f"  - name: {create_params.get('name')}")
        logger.info(f"  - dimension: {create_params.get('dimension')}")
        logger.info(f"  - metric: {create_params.get('metric')}")
        if "dtype" in create_params:
            logger.info(f"  - dtype: {create_params.get('dtype')}")
        if "fields_schema" in create_params and create_params["fields_schema"]:
            logger.info(f"  - fields_schema: {list(create_params['fields_schema'].keys())}")
            for field_name, field_type in create_params["fields_schema"].items():
                type_str = str(field_type)
                if hasattr(field_type, "__origin__"):
                    type_str = f"typing.{field_type}"
                logger.info(f"      {field_name}: {type_str}")
        if "timeout" in create_params:
            logger.info(f"  - timeout: {create_params.get('timeout')}")
        if "quantize_type" in create_params:
            logger.info(f"  - quantize_type: {create_params.get('quantize_type')}")
        logger.info(f"  - 完整参数: {json.dumps({k: str(v) if not isinstance(v, type) else f'<type: {v.__name__}>' for k, v in create_params.items()}, ensure_ascii=False)}")

        # 创建集合
        resp = self.client.create(**create_params)
        logger.info(f"DashVector create collection response: {resp}")

        if not resp:
            raise RuntimeError(f"创建 DashVector 集合失败: {resp.message}")

        # 获取集合信息并添加嵌入模型信息
        collection_info = self.get_collection(data.name)
        # 添加嵌入模型信息（这些信息不存储在 DashVector 中，但在创建时记录）
        collection_info.embedding_provider = data.embedding_provider
        collection_info.embedding_model = data.embedding_model
        return collection_info

    def delete_collection(self, name: str) -> bool:
        """删除集合"""
        resp = self.client.delete(name)
        logger.info(f"DashVector delete collection '{name}' response: {resp}")
        return bool(resp)

    def get_collection(self, name: str) -> Optional[CollectionInfo]:
        """获取集合详情"""
        try:
            # 1. 获取集合元数据 (describe) - 注意：describe 是 client 的方法
            resp_desc = self.client.describe(name)
            logger.info(f"DashVector describe collection '{name}' response: {resp_desc}")

            if not resp_desc:
                 # 这种通常是 SDK 调用失败
                 logger.warning(f"DashVector describe failed for '{name}'")
                 return None

            # 检查 code (如果 SDK 有这个机制)
            if hasattr(resp_desc, 'code') and resp_desc.code != 0:
                 logger.warning(f"DashVector describe error code: {resp_desc.code}, message: {getattr(resp_desc, 'message', '')}")
                 # 有些错误码可能表示不存在，视情况处理
                 return None

            meta = resp_desc.output
            if not meta:
                logger.warning(f"DashVector describe output is empty for '{name}'")
                return None

            # 2. 获取统计信息 (stats) - 需要先 get 集合对象
            count = 0
            try:
                # 获取集合对象
                collection = self.client.get(name)
                if collection:
                    resp_stats = collection.stats()
                    logger.info(f"DashVector stats collection '{name}' response: {resp_stats}")
                    if resp_stats and resp_stats.output:
                        # 尝试多种方式获取 total_doc_count
                        count = getattr(resp_stats.output, 'total_doc_count', 0)
            except Exception as e:
                logger.warning(f"Failed to get stats for collection '{name}': {e}")
                # 统计失败不影响返回基本信息

            # 3. 整理 fields_schema
            fields_schema = {}
            raw_schema = getattr(meta, 'fields_schema', {})
            if raw_schema:
                for k, v in raw_schema.items():
                    fields_schema[k] = str(v)

            return CollectionInfo(
                name=getattr(meta, 'name', name),
                dimension=getattr(meta, 'dimension', 0),
                vector_type="FLOAT", # DashVector 主要是 FLOAT
                metric_type=getattr(meta, 'metric', 'cosine'),
                index_type="Managed", # DashVector 索引托管
                status=str(getattr(meta, 'status', 'SERVING')),
                count=int(count),
                fields_schema=fields_schema
            )

        except Exception as e:
            # 统一异常处理
            exception_name = type(e).__name__.lower()
            error_msg = str(e).lower()
            # 判断是否是不存在
            if any(keyword in exception_name or keyword in error_msg for keyword in [
                "collectionnotexists", "notexist", "notfound", "not exist", "not found", "does not exist"
            ]):
                logger.warning(f"Collection {name} not found (exception): {e}")
                return None

            logger.error(f"Error getting collection info for '{name}': {e}")
            raise e
