"""WebSearch 配置聚合根仓库。"""
from __future__ import annotations

from typing import List, Optional

from sqlalchemy import select

from foundation.domains.ai_config.models.web_search_config import WebSearchConfig
from foundation.domains.ai_config.repository.base import BaseRepository


class WebSearchConfigRepository(BaseRepository[WebSearchConfig]):
    model = WebSearchConfig

    async def list_by_provider(self, provider: Optional[str] = None) -> List[WebSearchConfig]:
        stmt = select(WebSearchConfig).where(WebSearchConfig.deleted_flag.is_(False))
        if provider:
            stmt = stmt.where(WebSearchConfig.provider == provider)
        stmt = stmt.order_by(WebSearchConfig.id)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
