"""Embedding 配置聚合根仓库。"""
from __future__ import annotations

from typing import List, Optional

from sqlalchemy import select

from foundation.domains.ai_config.models.embedding_config import EmbeddingConfig
from foundation.domains.ai_config.repository.base import BaseRepository


class EmbeddingConfigRepository(BaseRepository[EmbeddingConfig]):
    model = EmbeddingConfig

    async def list_by_provider(self, provider: Optional[str] = None) -> List[EmbeddingConfig]:
        stmt = select(EmbeddingConfig).where(EmbeddingConfig.deleted_flag.is_(False))
        if provider:
            stmt = stmt.where(EmbeddingConfig.provider == provider)
        stmt = stmt.order_by(EmbeddingConfig.provider, EmbeddingConfig.id)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_by_provider_and_model(
        self, provider: str, model_name: str
    ) -> Optional[EmbeddingConfig]:
        stmt = select(EmbeddingConfig).where(
            EmbeddingConfig.provider == provider,
            EmbeddingConfig.model_name == model_name,
            EmbeddingConfig.deleted_flag.is_(False),
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()
