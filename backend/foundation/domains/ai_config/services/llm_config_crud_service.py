"""LLM 配置 CRUD 服务。

只做编排与运行时缓存失效，实体持久化委托给 ``LLMConfigRepository``
（Handler → Service → Repository → DB 四层中的 Service 层）。
"""

import logging
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from foundation.domains.ai_config.models.llm_config import LLMConfig
from foundation.domains.ai_config.repository.llm_config import LLMConfigRepository
from foundation.domains.ai_config.services.credential_binding import (
    validate_credential_binding,
)
from foundation.domains.ai_config.services.llm_config_service import LLMConfigService
from foundation.domains.qa.services.qa_config_resolver import (
    invalidate_qa_config_cache,
)

logger = logging.getLogger(__name__)


class LLMConfigCRUDService:
    def __init__(self, session: AsyncSession):
        self.session = session
        self.repo = LLMConfigRepository(session)

    @staticmethod
    def _invalidate_runtime_caches() -> None:
        """使模型启停与参数修改对下一次问答立即生效。"""
        LLMConfigService.clear_cache()
        invalidate_qa_config_cache()

    async def list_all(self, provider: str | None = None) -> list[LLMConfig]:
        return await self.repo.list_by_provider(provider)

    async def get_by_id(self, config_id: int) -> LLMConfig | None:
        return await self.repo.get_by_id(config_id)

    async def create(self, data: dict[str, Any]) -> LLMConfig:
        await validate_credential_binding(
            self.session, "llm", data.get("credential_id"), data.get("provider")
        )
        config = await self.repo.add(LLMConfig(**data))
        self._invalidate_runtime_caches()
        return config

    async def update(self, config_id: int, data: dict[str, Any]) -> LLMConfig | None:
        config = await self.repo.get_by_id(config_id)
        if not config:
            return None
        await validate_credential_binding(
            self.session,
            "llm",
            data.get("credential_id", config.credential_id),
            data.get("provider", config.provider),
        )
        config = await self.repo.update_fields(config, data)
        self._invalidate_runtime_caches()
        return config

    async def toggle_enable(self, config_id: int, enable: bool) -> LLMConfig | None:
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
