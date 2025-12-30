from typing import Any, Dict, Optional
from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession
from src.models.vector_database import VectorDatabase
from src.schemas.collection import CollectionCreate, CollectionUpdate, CollectionInfo, CollectionListResponse
from src.services.function.vector_store.collection.factory.factory import CollectionStrategyFactory
from src.core.logger import setup_logger

logger = setup_logger(__name__)

class CollectionManageService:
    """集合管理服务层"""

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
                value = param.get("value") # 假设实际值在 value 键中
                if name:
                    config[name] = value
        else:
            config = vector_db.parameters

        return CollectionStrategyFactory.get_strategy(vector_db_name, config)

    async def list_collections(self, provider: str, vector_db_name: str, page: int = 1, page_size: int = 20) -> CollectionListResponse:
        """分页查询集合"""
        strategy = await self._get_strategy(provider, vector_db_name)
        return strategy.list_collections(page, page_size)

    async def create_collection(self, provider: str, vector_db_name: str, data: CollectionCreate) -> CollectionInfo:
        """新增集合"""
        strategy = await self._get_strategy(provider, vector_db_name)
        return strategy.create_collection(data)

    async def update_collection(self, provider: str, vector_db_name: str, name: str, data: CollectionUpdate) -> CollectionInfo:
        """更新集合"""
        strategy = await self._get_strategy(provider, vector_db_name)
        return strategy.update_collection(name, data)

    async def delete_collection(self, provider: str, vector_db_name: str, name: str) -> bool:
        """删除集合"""
        strategy = await self._get_strategy(provider, vector_db_name)
        return strategy.delete_collection(name)

    async def get_collection(self, provider: str, vector_db_name: str, name: str) -> Optional[CollectionInfo]:
        """获取集合详情"""
        strategy = await self._get_strategy(provider, vector_db_name)
        return strategy.get_collection(name)
