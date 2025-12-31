from typing import Any, Dict, List, Optional
from src.schemas.collection import CollectionCreate, CollectionUpdate, CollectionInfo, CollectionListResponse, CollectionPagination
from src.services.function.vector_store.collection.strategies.base import BaseCollectionStrategy
from src.core.logger import setup_logger

logger = setup_logger(__name__)

class DashVectorCollectionStrategy(BaseCollectionStrategy):
    """DashVector 集合管理策略"""

    def __init__(self, provider_config: Dict[str, Any]):
        super().__init__(provider_config)
        try:
            import dashvector
            self.dashvector = dashvector
        except ImportError:
            logger.error("未安装 dashvector 库，无法使用 DashVector 策略")
            raise RuntimeError("请安装 dashvector 库: pip install dashvector")
        self.client = self._init_client()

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

    def create_collection(self, data: CollectionCreate) -> CollectionInfo:
        """新增集合"""
        # DashVector 通过 fields 定义 schema
        fields = {}
        if data.schema_fields:
            # 映射类型
            type_map = {
                "int": int,
                "long": int,
                "float": float,
                "string": str,
                "bool": bool
            }
            for f in data.schema_fields:
                f_name = f.get("name")
                f_type_str = f.get("type", "STRING").lower()
                if f_name:
                    if f_type_str.startswith("array_"):
                        # DashVector 暂时不直接支持数组 schema，这里可以使用其动态属性特性，
                        # 或者在创建时不预定义该字段，DashVector 支持动态 schema。
                        # 这里为了兼容，暂不映射数组类型，让其在写入时动态生成。
                        continue
                    fields[f_name] = type_map.get(f_type_str, str)

        # 映射度量类型
        metric_map = {
            "Cosine": "cosine",
            "DotProduct": "dotproduct",
            "Euclidean": "euclidean"
        }
        dv_metric = metric_map.get(data.metric_type, "cosine")

        # 映射向量数据类型 (DashVector 主要是 float 或 int)
        # 根据报错，当 metric 为 cosine 时，dtype 校验非常严格
        create_params = {
            "name": data.name,
            "dimension": data.dimension,
            "metric": dv_metric,
            "fields_schema": fields if fields else None
        }
        
        # 仅在需要 INT8 时显式传递 'int'，FLOAT 则由 SDK 默认处理
        if data.vector_type.upper() == "INT8":
            create_params["dtype"] = "int"

        resp = self.client.create(**create_params)
        logger.info(f"DashVector create collection response: {resp}")
        if not resp:
            raise RuntimeError(f"创建 DashVector 集合失败: {resp.message}")
            
        return self.get_collection(data.name)

    def update_collection(self, name: str, data: CollectionUpdate) -> CollectionInfo:
        """更新集合"""
        return self.get_collection(name)

    def delete_collection(self, name: str) -> bool:
        """删除集合"""
        resp = self.client.delete(name)
        logger.info(f"DashVector delete collection '{name}' response: {resp}")
        return bool(resp)

    def get_collection(self, name: str) -> Optional[CollectionInfo]:
        """获取集合详情"""
        try:
            resp = self.client.describe(name)
            logger.info(f"DashVector describe collection '{name}' response: {resp}")
        except Exception as e:
            # 检查是否是集合不存在的错误（检查异常类型名称和消息）
            exception_name = type(e).__name__.lower()
            error_msg = str(e).lower()
            if any(keyword in exception_name or keyword in error_msg for keyword in [
                "collectionnotexists",
                "notexist",
                "notfound",
                "not exist",
                "not found",
                "does not exist"
            ]):
                logger.warning(f"Collection {name} not found (exception): {type(e).__name__}: {e}")
                return None
            logger.error(f"DashVector describe collection '{name}' exception: {type(e).__name__}: {e}")
            raise e

        # 直接尝试访问 resp.output，这是最可靠的判断方法
        # 如果集合存在，output 会有值；如果不存在，SDK 会抛出异常
        try:
            collection_meta = resp.output
            logger.info(f"Successfully accessed output for collection '{name}'")
        except Exception as e:
            # 访问 output 时可能抛出异常，再次检查是否是"集合不存在"错误
            exception_name = type(e).__name__.lower()
            error_msg = str(e).lower()
            logger.error(f"Error accessing output for collection '{name}': {type(e).__name__}: {e}")
            if any(keyword in exception_name or keyword in error_msg for keyword in [
                "collectionnotexists",
                "notexist",
                "notfound",
                "not exist",
                "not found",
                "does not exist"
            ]):
                logger.warning(f"Collection {name} not found (accessing output): {type(e).__name__}: {e}")
                return None
            raise
        
        # 调用 stats 接口获取向量数量
        count = 0
        try:
            logger.info(f"Getting collection object for '{name}'")
            collection = self.client.get(name)
            logger.info(f"Got collection object for '{name}': {collection is not None}")
            if collection:
                logger.info(f"Calling stats for collection '{name}'")
                stats_resp = collection.stats()
                logger.info(f"DashVector stats collection '{name}' response: {stats_resp}")
                if stats_resp and stats_resp.output:
                    # DashVector stats 返回的是 CollectionStats 对象，使用属性访问
                    try:
                        raw_count = stats_resp.output.total_doc_count
                        count = int(raw_count)
                    except (AttributeError, ValueError, TypeError):
                        # 如果没有该属性或转换失败，尝试字典方式（兼容性）
                        try:
                            raw_count = getattr(stats_resp.output, "total_doc_count", 0)
                            count = int(raw_count)
                        except:
                            count = 0
        except Exception as e:
            # 检查是否是"集合不存在"错误
            exception_name = type(e).__name__.lower()
            error_msg = str(e).lower()
            if any(keyword in exception_name or keyword in error_msg for keyword in [
                "collectionnotexists",
                "notexist",
                "notfound",
                "not exist",
                "not found",
                "does not exist"
            ]):
                logger.warning(f"Collection {name} not found (stats): {type(e).__name__}: {e}")
                return None
            logger.warning(f"获取 DashVector 集合统计信息失败: {type(e).__name__}: {e}")

        # 处理 fields_schema，确保值为字符串
        fields_schema = {}
        if collection_meta.fields_schema:
            for k, v in collection_meta.fields_schema.items():
                fields_schema[k] = str(v)

        return CollectionInfo(
            name=collection_meta.name,
            dimension=collection_meta.dimension,
            vector_type="FLOAT", # DashVector 主要是 FLOAT
            metric_type=collection_meta.metric,
            status=str(collection_meta.status),
            count=count,
            fields_schema=fields_schema
        )
