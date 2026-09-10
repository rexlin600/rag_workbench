"""WebSearch 配置 CRUD 服务"""
import logging
from typing import Any, Dict, List, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from rag_workbench.rag.models.web_search_config import WebSearchConfig
from rag_workbench.services.base_service import BaseService

logger = logging.getLogger(__name__)


class WebSearchConfigCRUDService(BaseService):
    def __init__(self, session: AsyncSession):
        super().__init__(session)

    async def list_all(self, provider: Optional[str] = None) -> List[WebSearchConfig]:
        stmt = select(WebSearchConfig).where(WebSearchConfig.deleted_flag.is_(False))
        if provider:
            stmt = stmt.where(WebSearchConfig.provider == provider)
        stmt = stmt.order_by(WebSearchConfig.id)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_by_id(self, config_id: int) -> Optional[WebSearchConfig]:
        stmt = select(WebSearchConfig).where(
            WebSearchConfig.id == config_id,
            WebSearchConfig.deleted_flag.is_(False),
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def create(self, data: Dict[str, Any]) -> WebSearchConfig:
        config = WebSearchConfig(**data)
        self.session.add(config)
        await self.session.commit()
        await self.session.refresh(config)
        return config

    async def update(self, config_id: int, data: Dict[str, Any]) -> Optional[WebSearchConfig]:
        config = await self.get_by_id(config_id)
        if not config:
            return None
        for key, value in data.items():
            if hasattr(config, key) and value is not None:
                setattr(config, key, value)
        await self.session.commit()
        await self.session.refresh(config)
        return config

    async def toggle_enable(self, config_id: int, enable: bool) -> Optional[WebSearchConfig]:
        config = await self.get_by_id(config_id)
        if not config:
            return None
        config.is_enabled = enable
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
