"""LLM 配置服务 — 从本地 DB 读取配置，返回 LLMRuntimeConfig"""

import logging
import time
from typing import Dict, Optional, Tuple

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from foundation.domains.ai_config.models.llm_config import LLMConfig
from foundation.domains.ai_config.schemas.runtime_config import LLMRuntimeConfig

logger = logging.getLogger(__name__)

_cache: Dict[int, Tuple[LLMRuntimeConfig, float]] = {}
_CACHE_TTL = 60


def _to_runtime_config(orm: LLMConfig) -> LLMRuntimeConfig:
    return LLMRuntimeConfig(
        id=orm.id,
        provider=orm.provider,
        model_name=orm.model_name,
        model_display_name=orm.model_display_name,
        base_url=orm.base_url,
        api_key_env=orm.api_key_env,
        max_input_tokens=orm.max_input_tokens,
        max_output_tokens=orm.max_output_tokens,
        context_window=orm.context_window,
        supports_reasoning=orm.supports_reasoning,
        supports_streaming=orm.supports_streaming,
        supports_vision=orm.supports_vision,
        supports_function=orm.supports_function,
        default_parameters=dict(orm.default_parameters or {}),
        provider_extra=dict(orm.provider_extra or {}),
        extra_headers=dict(orm.extra_headers) if orm.extra_headers else None,
        is_enabled=orm.is_enabled,
        deleted_flag=orm.deleted_flag,
        tokenizer_path=orm.tokenizer_path,
        sort_order=orm.sort_order if hasattr(orm, "sort_order") else 0,
    )


class LLMConfigService:
    """从本地 DB 读取 LLM 配置，带 TTL 缓存。"""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_by_id(self, config_id: int) -> LLMRuntimeConfig:
        now = time.monotonic()
        cached = _cache.get(config_id)
        if cached and cached[1] > now:
            return cached[0]

        stmt = select(LLMConfig).where(
            LLMConfig.id == config_id,
            LLMConfig.deleted_flag.is_(False),
        )
        result = await self.session.execute(stmt)
        orm = result.scalar_one_or_none()
        if not orm:
            raise ValueError(f"LLM config id={config_id} 不存在或已删除")
        if not orm.is_enabled:
            raise ValueError(f"LLM config id={config_id} 未启用")

        runtime = _to_runtime_config(orm)
        _cache[config_id] = (runtime, time.monotonic() + _CACHE_TTL)
        return runtime

    async def get_by_provider_and_model(
        self, provider: str, model_name: str
    ) -> Optional[LLMRuntimeConfig]:
        """通过供应商和模型名称查询配置。"""
        stmt = select(LLMConfig).where(
            LLMConfig.provider == provider,
            LLMConfig.model_name == model_name,
            LLMConfig.deleted_flag.is_(False),
            LLMConfig.is_enabled,
        )
        result = await self.session.execute(stmt)
        orm = result.scalar_one_or_none()
        if not orm:
            return None
        return _to_runtime_config(orm)

    async def get_orm_by_id(self, config_id: int) -> Optional[LLMConfig]:
        stmt = select(LLMConfig).where(
            LLMConfig.id == config_id,
            LLMConfig.deleted_flag.is_(False),
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    @staticmethod
    def clear_cache() -> None:
        _cache.clear()
