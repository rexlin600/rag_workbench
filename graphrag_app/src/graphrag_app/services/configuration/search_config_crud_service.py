"""Search 配置 CRUD 服务"""

import logging
from typing import Any, Dict, List, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from graphrag_app.models.search_config import SearchConfig
from graphrag_app.services.base_service import BaseService

logger = logging.getLogger(__name__)


class SearchConfigCRUDService(BaseService):
    def __init__(self, session: AsyncSession):
        super().__init__(session)

    async def list_all(self) -> List[SearchConfig]:
        stmt = select(SearchConfig).where(
            SearchConfig.deleted_flag == False
        ).order_by(SearchConfig.id)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_by_id(self, config_id: int) -> Optional[SearchConfig]:
        stmt = select(SearchConfig).where(
            SearchConfig.id == config_id,
            SearchConfig.deleted_flag == False,
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_active(self) -> Optional[SearchConfig]:
        stmt = select(SearchConfig).where(
            SearchConfig.is_active == True,
            SearchConfig.deleted_flag == False,
        ).limit(1)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def create(self, data: Dict[str, Any]) -> SearchConfig:
        config = SearchConfig(**data)
        self.session.add(config)
        await self.session.commit()
        await self.session.refresh(config)
        return config

    async def update(self, config_id: int, data: Dict[str, Any]) -> Optional[SearchConfig]:
        config = await self.get_by_id(config_id)
        if not config:
            return None
        for key, value in data.items():
            if hasattr(config, key) and value is not None:
                setattr(config, key, value)
        await self.session.commit()
        await self.session.refresh(config)
        return config

    async def set_active(self, config_id: int) -> Optional[SearchConfig]:
        # Deactivate all
        all_configs = await self.list_all()
        for c in all_configs:
            c.is_active = False
        # Activate target
        config = await self.get_by_id(config_id)
        if not config:
            return None
        config.is_active = True
        await self.session.commit()
        await self.session.refresh(config)
        return config

    async def soft_delete(self, config_id: int) -> bool:
        config = await self.get_by_id(config_id)
        if not config:
            return False
        config.deleted_flag = True
        await self.session.commit()
        return True
