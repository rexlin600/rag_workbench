"""LLM 能力服务：根据 llm_config_id 执行 LLM 调用，对 router 层屏蔽 engine 细节。"""
from __future__ import annotations

import logging
from typing import Any, AsyncGenerator, Dict, List, Optional

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from models.llm_config import LLMConfig
from services.pipeline.engine.llm.runnable import LLMRunnable
from services.pipeline.engine.llm.types import LLMResponse, StreamChunk

logger = logging.getLogger(__name__)


class LLMCapabilityService:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def _load_config(self, llm_config_id: int) -> LLMConfig:
        stmt = select(LLMConfig).where(
            LLMConfig.id == llm_config_id,
            LLMConfig.deleted_flag == False,
            LLMConfig.is_enabled == True,
        )
        cfg = (await self.session.execute(stmt)).scalar_one_or_none()
        if cfg is None:
            raise HTTPException(status_code=404, detail=f"LLMConfig {llm_config_id} 不存在或未启用")
        return cfg

    async def invoke(
        self,
        llm_config_id: int,
        messages: List[Dict[str, str]],
        runtime_params: Optional[Dict[str, Any]] = None,
    ) -> LLMResponse:
        cfg = await self._load_config(llm_config_id)
        runnable = LLMRunnable(cfg, runtime_params=runtime_params or {})
        try:
            return await runnable.ainvoke(messages)
        except ValueError as exc:
            raise HTTPException(status_code=502, detail=str(exc))
        except Exception as exc:
            logger.error("[LLMCapability/invoke] config_id=%d 错误=%s", llm_config_id, exc)
            raise HTTPException(status_code=500, detail=str(exc))

    async def stream(
        self,
        llm_config_id: int,
        messages: List[Dict[str, str]],
        runtime_params: Optional[Dict[str, Any]] = None,
    ) -> AsyncGenerator[StreamChunk, None]:
        cfg = await self._load_config(llm_config_id)
        runnable = LLMRunnable(cfg, runtime_params=runtime_params or {})
        try:
            async for chunk in runnable.astream_chunks(messages):
                yield chunk
        except Exception as exc:
            logger.error("[LLMCapability/stream] config_id=%d 错误=%s", llm_config_id, exc)
            raise HTTPException(status_code=500, detail=str(exc))
