"""Embedding 配置 CRUD 服务。

实体持久化委托给 ``EmbeddingConfigRepository``。
"""

import logging
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from foundation.domains.ai_config.models.embedding_config import EmbeddingConfig
from foundation.domains.ai_config.repository.embedding_config import (
    EmbeddingConfigRepository,
)
from foundation.domains.ai_config.services.credential_binding import (
    validate_credential_binding,
)

logger = logging.getLogger(__name__)


class EmbeddingConfigCRUDService:
    def __init__(self, session: AsyncSession):
        self.session = session
        self.repo = EmbeddingConfigRepository(session)

    async def list_all(self, provider: str | None = None) -> list[EmbeddingConfig]:
        return await self.repo.list_by_provider(provider)

    async def get_by_provider_and_model(
        self, provider: str, model_name: str
    ) -> EmbeddingConfig | None:
        return await self.repo.get_by_provider_and_model(provider, model_name)

    async def get_by_id(self, config_id: int) -> EmbeddingConfig | None:
        return await self.repo.get_by_id(config_id)

    async def create(self, data: dict[str, Any]) -> EmbeddingConfig:
        await validate_credential_binding(
            self.session, "embedding", data.get("credential_id"), data.get("provider")
        )
        return await self.repo.add(EmbeddingConfig(**data))

    async def update(self, config_id: int, data: dict[str, Any]) -> EmbeddingConfig | None:
        config = await self.repo.get_by_id(config_id)
        if not config:
            return None
        await validate_credential_binding(
            self.session,
            "embedding",
            data.get("credential_id", config.credential_id),
            data.get("provider", config.provider),
        )
        return await self.repo.update_fields(config, data)

    async def toggle_enable(self, config_id: int, enable: bool) -> EmbeddingConfig | None:
        config = await self.repo.get_by_id(config_id)
        if not config:
            return None
        config.is_enabled = enable
        return await self.repo.save(config)

    async def soft_delete(self, config_id: int) -> bool:
        config = await self.repo.get_by_id(config_id)
        if not config:
            return False
        return await self.repo.soft_delete(config)
