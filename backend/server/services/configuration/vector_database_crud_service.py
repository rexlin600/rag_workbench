"""VectorDatabase CRUD 服务。

实体持久化委托给 ``VectorDatabaseRepository``。
"""

import logging
from typing import Any, Dict, Optional

from sqlalchemy.ext.asyncio import AsyncSession

from foundation.domains.ai_config.models.vector_database import VectorDatabase
from foundation.domains.ai_config.repository.vector_database import VectorDatabaseRepository

logger = logging.getLogger(__name__)


class VectorDatabaseCRUDService:
    def __init__(self, session: AsyncSession):
        self.repo = VectorDatabaseRepository(session)

    async def list_all(
        self, provider: Optional[str] = None, page: int = 1, page_size: int = 20
    ) -> Dict[str, Any]:
        return await self.repo.list_page(provider, page, page_size)

    async def get_by_id(self, db_id: int) -> Optional[VectorDatabase]:
        return await self.repo.get_by_id(db_id)

    async def get_by_provider_and_name(
        self, provider: str, vector_db_name: str
    ) -> Optional[VectorDatabase]:
        return await self.repo.get_by_provider_and_name(provider, vector_db_name)

    async def get_any_by_provider_and_name(
        self, provider: str, vector_db_name: str
    ) -> Optional[VectorDatabase]:
        return await self.repo.get_any_by_provider_and_name(provider, vector_db_name)

    async def resurrect(self, db_id: int, data: Dict[str, Any]) -> VectorDatabase:
        db = await self.repo.get_by_id(db_id, include_deleted=True)
        if db is None:
            raise ValueError(f"向量数据库配置不存在: id={db_id}")
        return await self.repo.resurrect(db, data)

    async def create(self, data: Dict[str, Any]) -> VectorDatabase:
        return await self.repo.add(VectorDatabase(**data))

    async def update(self, db_id: int, data: Dict[str, Any]) -> Optional[VectorDatabase]:
        db = await self.repo.get_by_id(db_id)
        if not db:
            return None
        return await self.repo.update_fields(db, data)

    async def toggle_enable(self, db_id: int, enable: bool) -> Optional[VectorDatabase]:
        db = await self.repo.get_by_id(db_id)
        if not db:
            return None
        db.enable = enable
        return await self.repo.save(db)

    async def soft_delete(self, db_id: int) -> bool:
        db = await self.repo.get_by_id(db_id)
        if not db:
            return False
        return await self.repo.soft_delete(db)
