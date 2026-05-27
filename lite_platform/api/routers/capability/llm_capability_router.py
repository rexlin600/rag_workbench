"""POST /api/v1/capability/llm/invoke  — 非流式 LLM 调用
POST /api/v1/capability/llm/stream   — SSE 流式 LLM 调用"""
from __future__ import annotations

import json

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from core.database import get_session
from schemas.capability.llm_req import LLMInvokeRequest
from schemas.capability.llm_resp import LLMResponse, StreamChunkType
from services.capability.llm_capability_service import LLMCapabilityService

router = APIRouter(tags=["capability-llm"])


@router.post("/llm/invoke", response_model=LLMResponse)
async def llm_invoke(
    body: LLMInvokeRequest,
    session: AsyncSession = Depends(get_session),
) -> LLMResponse:
    svc = LLMCapabilityService(session)
    return await svc.invoke(body.llm_config_id, body.messages, body.runtime_params)


@router.post("/llm/stream")
async def llm_stream(
    body: LLMInvokeRequest,
    session: AsyncSession = Depends(get_session),
) -> StreamingResponse:
    svc = LLMCapabilityService(session)

    async def _generate():
        async for chunk in svc.stream(body.llm_config_id, body.messages, body.runtime_params):
            payload = chunk.model_dump()
            yield f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        _generate(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
