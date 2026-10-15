"""Rerank 配置 CRUD 服务"""

import logging
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from foundation.domains.ai_config.models.rerank_config import RerankConfig
from foundation.domains.ai_config.services.credential_binding import (
    validate_credential_binding,
)
from foundation.domains.qa.services.qa_config_resolver import invalidate_qa_config_cache
from foundation.services.base_service import BaseService

logger = logging.getLogger(__name__)


class RerankConfigCRUDService(BaseService):
    def __init__(self, session: AsyncSession):
        super().__init__(session)

    @staticmethod
    def _invalidate_runtime_caches() -> None:
        """使重排配置变更对下一次问答立即生效。"""
        invalidate_qa_config_cache()

    async def list_all(self, provider: str | None = None) -> list[RerankConfig]:
        stmt = select(RerankConfig).where(RerankConfig.deleted_flag.is_(False))
        if provider:
            stmt = stmt.where(RerankConfig.provider == provider)
        stmt = stmt.order_by(RerankConfig.provider, RerankConfig.id)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_by_id(self, config_id: int) -> RerankConfig | None:
        stmt = select(RerankConfig).where(
            RerankConfig.id == config_id,
            RerankConfig.deleted_flag.is_(False),
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def create(self, data: dict[str, Any]) -> RerankConfig:
        await validate_credential_binding(
            self.session, "rerank", data.get("credential_id"), data.get("provider")
        )
        config = RerankConfig(**data)
        self.session.add(config)
        await self.session.commit()
        await self.session.refresh(config)
        self._invalidate_runtime_caches()
        return config

    async def update(self, config_id: int, data: dict[str, Any]) -> RerankConfig | None:
        config = await self.get_by_id(config_id)
        if not config:
            return None
        await validate_credential_binding(
            self.session,
            "rerank",
            data.get("credential_id", config.credential_id),
            data.get("provider", config.provider),
        )
        for key, value in data.items():
            if hasattr(config, key) and value is not None:
                setattr(config, key, value)
        await self.session.commit()
        await self.session.refresh(config)
        self._invalidate_runtime_caches()
        return config

    async def toggle_enable(self, config_id: int, enable: bool) -> RerankConfig | None:
        config = await self.get_by_id(config_id)
        if not config:
            return None
        config.is_enabled = enable
        await self.session.commit()
        await self.session.refresh(config)
        self._invalidate_runtime_caches()
        return config

    async def soft_delete(self, config_id: int) -> bool:
        config = await self.get_by_id(config_id)
        if not config:
            return False
        config.deleted_flag = True
        await self.session.commit()
        self._invalidate_runtime_caches()
        return True
