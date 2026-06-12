"""评估配置 CRUD 服务"""

import logging
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from graphrag_app.models.eval_config import EvalConfig
from graphrag_app.services.base_service import BaseService

logger = logging.getLogger(__name__)


class EvalConfigService(BaseService):
    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session)

    async def get_active_config(self) -> Optional[EvalConfig]:
        stmt = (
            select(EvalConfig)
            .where(EvalConfig.deleted_flag == False)
            .order_by(EvalConfig.id.desc())
            .limit(1)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def upsert_config(
        self,
        llm_config_id: int,
        embedding_config_id: Optional[int],
        embedding_dimension: int,
        sampling_rate: float,
        daily_token_budget: int,
        is_active: bool = True,
    ) -> EvalConfig:
        existing = await self.get_active_config()
        if existing:
            existing.llm_config_id = llm_config_id
            existing.embedding_config_id = embedding_config_id
            existing.embedding_dimension = embedding_dimension
            existing.sampling_rate = sampling_rate
            existing.daily_token_budget = daily_token_budget
            existing.is_active = is_active
            await self.session.commit()
            await self.session.refresh(existing)
            return existing

        config = EvalConfig(
            llm_config_id=llm_config_id,
            embedding_config_id=embedding_config_id,
            embedding_dimension=embedding_dimension,
            sampling_rate=sampling_rate,
            daily_token_budget=daily_token_budget,
            is_active=is_active,
        )
        self.session.add(config)
        await self.session.commit()
        await self.session.refresh(config)
        logger.info("[EvalConfig] 创建评估配置 id=%d", config.id)
        return config
