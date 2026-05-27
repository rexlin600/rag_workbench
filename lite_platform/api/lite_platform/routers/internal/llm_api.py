"""Internal LLM endpoints — non-streaming invoke and SSE streaming."""
from __future__ import annotations

import json
import logging
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from lite_platform.core.database import get_session
from lite_platform.models.llm_config import LLMConfig
from lite_platform.services.llm.runnable import LLMRunnable
from lite_platform.services.llm.types import LLMResponse, StreamChunkType

router = APIRouter()
logger = logging.getLogger(__name__)


class LLMInvokeRequest(BaseModel):
    llm_config_id: int
    messages: List[Dict[str, str]]
    runtime_params: Optional[Dict[str, Any]] = None


async def _load_llm_config(llm_config_id: int, session: AsyncSession) -> LLMConfig:
    stmt = select(LLMConfig).where(
        LLMConfig.id == llm_config_id,
        LLMConfig.deleted_flag == False,
        LLMConfig.is_enabled == True,
    )
    result = await session.execute(stmt)
    cfg = result.scalar_one_or_none()
    if cfg is None:
        raise HTTPException(status_code=404, detail=f"LLMConfig {llm_config_id} 不存在或未启用")
    return cfg


@router.post("/invoke", response_model=LLMResponse)
async def llm_invoke(
    body: LLMInvokeRequest,
    session: AsyncSession = Depends(get_session),
) -> LLMResponse:
    """非流式 LLM 调用，返回完整 LLMResponse。"""
    cfg = await _load_llm_config(body.llm_config_id, session)
    runnable = LLMRunnable(cfg, runtime_params=body.runtime_params or {})
    try:
        return await runnable.ainvoke(body.messages)
    except ValueError as exc:
        raise HTTPException(status_code=502, detail=str(exc))
    except Exception as exc:
        logger.error("[internal/llm/invoke] 失败 config_id=%d 错误=%s", body.llm_config_id, exc)
        raise HTTPException(status_code=500, detail=str(exc))


@router.post("/stream")
async def llm_stream(
    body: LLMInvokeRequest,
    session: AsyncSession = Depends(get_session),
) -> StreamingResponse:
    """SSE 流式 LLM 调用。每个 chunk 以 data: <json>\n\n 格式推送。"""
    cfg = await _load_llm_config(body.llm_config_id, session)
    runnable = LLMRunnable(cfg, runtime_params=body.runtime_params or {})

    async def _generate():
        try:
            async for chunk in runnable.astream_chunks(body.messages):
                payload = chunk.model_dump()
                yield f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"
        except Exception as exc:
            err = {"type": StreamChunkType.ERROR, "error": str(exc)}
            yield f"data: {json.dumps(err, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        _generate(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
