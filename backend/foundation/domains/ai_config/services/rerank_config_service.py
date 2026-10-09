"""Rerank 配置服务 — 从本地 DB 读取配置，返回 RerankRuntimeConfig"""

import logging
import time
from typing import Dict, Optional, Tuple

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from foundation.domains.ai_config.models.rerank_config import RerankConfig
from foundation.domains.ai_config.schemas.runtime_config import RerankRuntimeConfig

logger = logging.getLogger(__name__)

_cache: Dict[int, Tuple[RerankRuntimeConfig, float]] = {}
_CACHE_TTL = 60


def _to_runtime_config(orm: RerankConfig) -> RerankRuntimeConfig:
    return RerankRuntimeConfig(
        id=orm.id,
        provider=orm.provider,
        model_name=orm.model_name,
        model_display_name=orm.model_display_name,
        parameters=orm.parameters,
        is_enabled=orm.is_enabled,
        deleted_flag=orm.deleted_flag,
        tokenizer_path=orm.tokenizer_path,
    )


class RerankConfigService:
    """从本地 DB 读取 Rerank 配置，带 TTL 缓存。"""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_by_id(self, config_id: int) -> RerankRuntimeConfig:
        now = time.monotonic()
        cached = _cache.get(config_id)
        if cached and cached[1] > now:
            return cached[0]

        stmt = select(RerankConfig).where(
            RerankConfig.id == config_id,
            RerankConfig.deleted_flag.is_(False),
        )
        result = await self.session.execute(stmt)
        orm = result.scalar_one_or_none()
        if not orm:
            raise ValueError(f"Rerank config id={config_id} 不存在或已删除")
        if not orm.is_enabled:
            raise ValueError(f"Rerank config id={config_id} 未启用")

        runtime = _to_runtime_config(orm)
        _cache[config_id] = (runtime, time.monotonic() + _CACHE_TTL)
        return runtime

    async def get_by_provider_and_model(
        self, provider: str, model_name: str
    ) -> Optional[RerankRuntimeConfig]:
        """通过供应商和模型名称查询配置。"""
        stmt = select(RerankConfig).where(
            RerankConfig.provider == provider,
            RerankConfig.model_name == model_name,
            RerankConfig.deleted_flag.is_(False),
            RerankConfig.is_enabled,
        )
        result = await self.session.execute(stmt)
        orm = result.scalar_one_or_none()
        if not orm:
            return None
        return _to_runtime_config(orm)

    @staticmethod
    def clear_cache() -> None:
        _cache.clear()
