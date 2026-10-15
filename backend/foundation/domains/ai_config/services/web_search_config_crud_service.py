"""WebSearch 配置 CRUD 服务。

实体持久化委托给 ``WebSearchConfigRepository``；运行时缓存失效留在本层。
"""

import logging
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from foundation.domains.ai_config.models.web_search_config import WebSearchConfig
from foundation.domains.ai_config.repository.web_search_config import (
    WebSearchConfigRepository,
)
from foundation.domains.ai_config.services.credential_binding import (
    validate_credential_binding,
)
from foundation.domains.qa.services.qa_config_resolver import invalidate_qa_config_cache

logger = logging.getLogger(__name__)


class WebSearchConfigCRUDService:
    def __init__(self, session: AsyncSession):
        self.session = session
        self.repo = WebSearchConfigRepository(session)

    @staticmethod
    def _invalidate_runtime_caches() -> None:
        """使 WebSearch 配置变更对下一次问答立即生效。"""
        invalidate_qa_config_cache()

    async def list_all(self, provider: str | None = None) -> list[WebSearchConfig]:
        return await self.repo.list_by_provider(provider)

    async def get_by_id(self, config_id: int) -> WebSearchConfig | None:
        return await self.repo.get_by_id(config_id)

    async def create(self, data: dict[str, Any]) -> WebSearchConfig:
        await validate_credential_binding(
            self.session, "websearch", data.get("credential_id"), data.get("provider")
        )
        config = await self.repo.add(WebSearchConfig(**data))
        self._invalidate_runtime_caches()
        return config

    async def update(self, config_id: int, data: dict[str, Any]) -> WebSearchConfig | None:
        config = await self.repo.get_by_id(config_id)
        if not config:
            return None
        await validate_credential_binding(
            self.session,
            "websearch",
            data.get("credential_id", config.credential_id),
            data.get("provider", config.provider),
        )
        config = await self.repo.update_fields(config, data)
        self._invalidate_runtime_caches()
        return config

    async def toggle_enable(self, config_id: int, enable: bool) -> WebSearchConfig | None:
        config = await self.repo.get_by_id(config_id)
        if not config:
            return None
        config.is_enabled = enable
        config = await self.repo.save(config)
        self._invalidate_runtime_caches()
        return config

    async def soft_delete(self, config_id: int) -> bool:
        config = await self.repo.get_by_id(config_id)
        if not config:
            return False
        ok = await self.repo.soft_delete(config)
        self._invalidate_runtime_caches()
        return ok
