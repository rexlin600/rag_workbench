"""LLM 配置聚合根仓库。"""
from __future__ import annotations

from typing import List, Optional

from sqlalchemy import select

from foundation.domains.ai_config.models.llm_config import LLMConfig
from foundation.domains.ai_config.repository.base import BaseRepository


class LLMConfigRepository(BaseRepository[LLMConfig]):
    model = LLMConfig

    async def list_by_provider(self, provider: Optional[str] = None) -> List[LLMConfig]:
        stmt = select(LLMConfig).where(LLMConfig.deleted_flag.is_(False))
        if provider:
            stmt = stmt.where(LLMConfig.provider == provider)
        stmt = stmt.order_by(LLMConfig.provider, LLMConfig.id)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_by_provider_and_model(self, provider: str, model_name: str) -> Optional[LLMConfig]:
        stmt = select(LLMConfig).where(
            LLMConfig.provider == provider,
            LLMConfig.model_name == model_name,
            LLMConfig.deleted_flag.is_(False),
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()
