"""LLM 配置 CRUD 服务"""

import logging
from typing import Any, Dict, List, Optional

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from graphrag_app.models.llm_config import LLMConfig, LLMConfigBase
from graphrag_app.services.base_service import BaseService

logger = logging.getLogger(__name__)


class LLMConfigCRUDService(BaseService):
    def __init__(self, session: AsyncSession):
        super().__init__(session)

    async def list_all(self, provider: Optional[str] = None) -> List[LLMConfig]:
        stmt = select(LLMConfig).where(LLMConfig.deleted_flag == False)
        if provider:
            stmt = stmt.where(LLMConfig.provider == provider)
        stmt = stmt.order_by(LLMConfig.sort_order, LLMConfig.id)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def reorder(self, orders: List[Dict[str, int]]) -> bool:
        """批量更新 sort_order。orders 格式: [{id: 1, sort_order: 0}, ...]"""
        for item in orders:
            config = await self.get_by_id(item["id"])
            if config:
                config.sort_order = item["sort_order"]
        await self.session.commit()
        return True

    async def get_by_id(self, config_id: int) -> Optional[LLMConfig]:
        stmt = select(LLMConfig).where(
            LLMConfig.id == config_id,
            LLMConfig.deleted_flag == False,
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def create(self, data: Dict[str, Any]) -> LLMConfig:
        config = LLMConfig(**data)
        self.session.add(config)
        await self.session.commit()
        await self.session.refresh(config)
        return config

    async def update(self, config_id: int, data: Dict[str, Any]) -> Optional[LLMConfig]:
        config = await self.get_by_id(config_id)
        if not config:
            return None
        for key, value in data.items():
            if hasattr(config, key) and value is not None:
                setattr(config, key, value)
        await self.session.commit()
        await self.session.refresh(config)
        return config

    async def toggle_enable(self, config_id: int, enable: bool) -> Optional[LLMConfig]:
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
