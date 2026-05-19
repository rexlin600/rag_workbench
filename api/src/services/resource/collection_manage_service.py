from typing import Optional
from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession
from src.models.vector_database import VectorDatabase
from src.schemas.resource.req.collection_req import CollectionCreate
from src.schemas.resource.resp.collection_resp import CollectionInfo, CollectionListResponse
from src.services.resource.collection_metadata_service import CollectionMetadataService
from src.services.workflow.collection.factory.factory import CollectionStrategyFactory
from src.core.logging import setup_logger

logger = setup_logger(__name__)

class CollectionManageService:
    """集合资源管理服务层 - 提供查询、详情、更新、删除功能"""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def _get_strategy(self, provider: str, vector_db_name: str):
        """获取对应的策略实例"""
        stmt = select(VectorDatabase).where(
            and_(
                VectorDatabase.provider == provider,
                VectorDatabase.vector_db_name == vector_db_name
            )
        )
        result = await self.session.execute(stmt)
        vector_db = result.scalar_one_or_none()
        
        if not vector_db:
            raise ValueError(f"未找到向量数据库配置: {provider}/{vector_db_name}")
        
        if not vector_db.enable:
            raise ValueError(f"向量数据库 {provider}/{vector_db_name} 未启用")
            
        # 注意：VectorDatabase.parameters 是一个列表，存储的是 UI 渲染元数据。
        # 真正的配置值（如 endpoint, api_key）可能存在于其他地方，
        # 或者在实际的项目中，parameters 字段在运行时会被填充为实际的值。
        # 根据 existing code pattern，这里假设 parameters 包含了连接所需的实际值
        # 或者我们应该从环境变量或另一个表读取。
        # 考虑到 VectorDatabaseService.update_vector_database 更新的是 parameters，
        # 我们可以推断实际的配置值存储在 parameters 中（作为键值对）。
        
        # 转换 parameters 列表为字典
        config = {}
        if isinstance(vector_db.parameters, list):
            for param in vector_db.parameters:
                name = param.get("name")
                # 优先使用 value，如果为空则使用 default
                value = param.get("value")
                if value is None or value == "":
                    value = param.get("default")
                
                if name:
                    config[name] = value
        else:
            config = vector_db.parameters

        return CollectionStrategyFactory.get_strategy(vector_db_name, config)

    async def create_collection(self, provider: str, vector_db_name: str, data: CollectionCreate) -> CollectionInfo:
        """创建集合"""
        strategy = await self._get_strategy(provider, vector_db_name)
        # 从 parameters 中获取 index_type
        index_type = data.parameters.get('index_type') if data.parameters else None
        return strategy.create_collection(data, index_type=index_type)

    async def list_collections(self, provider: str, vector_db_name: str, page: int = 1, page_size: int = 20) -> CollectionListResponse:
        """分页查询集合"""
        strategy = await self._get_strategy(provider, vector_db_name)
        result = strategy.list_collections(page, page_size)

        metadata_service = CollectionMetadataService(self.session)
        await metadata_service.attach_metadata_to_collections(result.items, provider, vector_db_name)

        return result

    async def get_collection(self, provider: str, vector_db_name: str, name: str) -> Optional[CollectionInfo]:
        """获取集合详情"""
        strategy = await self._get_strategy(provider, vector_db_name)
        collection = strategy.get_collection(name)

        if collection:
            metadata_service = CollectionMetadataService(self.session)
            collection = await metadata_service.attach_metadata_to_collection(
                collection, provider, vector_db_name
            )

        return collection

    async def delete_collection(self, provider: str, vector_db_name: str, name: str) -> bool:
        """删除集合"""
        strategy = await self._get_strategy(provider, vector_db_name)

        # 删除向量数据库中的 Collection
        deleted = strategy.delete_collection(name)

        if deleted:
            metadata_service = CollectionMetadataService(self.session)
            try:
                await metadata_service.delete_collection_metadata(provider, vector_db_name, name)
            except Exception as e:
                logger.warning(f"删除 Collection '{provider}/{vector_db_name}/{name}' metadata 失败: {e}")

        return deleted
