"""
lite_platform LLM Capability HTTP Client

  - POST /api/v1/capability/llm/invoke  — 非流式 LLM 调用
  - POST /api/v1/capability/llm/stream  — SSE 流式 LLM 调用
"""
from __future__ import annotations

import json
import logging
import os
from typing import Any, AsyncGenerator, Dict, List, Optional

import httpx

from core.config import PLATFORM_BASE_URL
from services.platform.capability_auth import service_token_manager
from schemas.platform.llm_types import (
    LLMResponse,
    LLMStreamChunk,
    LLMStreamChunkType,
)

logger = logging.getLogger(__name__)

_TIMEOUT = httpx.Timeout(
    connect=5.0,
    read=float(os.getenv("PLATFORM_CLIENT_READ_TIMEOUT", "180")),
    write=30.0,
    pool=5.0,
)


class PlatformClientError(RuntimeError):
    """lite_platform HTTP 调用失败。"""


async def llm_invoke(
    llm_config_id: int,
    messages: List[Dict[str, str]],
    runtime_params: Optional[Dict[str, Any]] = None,
) -> LLMResponse:
    """非流式 LLM 调用，返回完整响应。"""
    url = f"{PLATFORM_BASE_URL}/api/v1/capability/llm/invoke"
    payload = {
        "llm_config_id": llm_config_id,
        "messages": messages,
        "runtime_params": runtime_params or {},
    }
    token = await service_token_manager.get_token()
    async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
        try:
            resp = await client.post(url, json=payload, headers={"Authorization": f"Bearer {token}"})
        except httpx.RequestError as exc:
            raise PlatformClientError(f"无法连接 lite_platform: {exc}") from exc

    if resp.status_code != 200:
        raise PlatformClientError(
            f"lite_platform LLM invoke 失败 status={resp.status_code} body={resp.text[:300]}"
        )
    return LLMResponse.model_validate(resp.json())


async def llm_stream(
    llm_config_id: int,
    messages: List[Dict[str, str]],
    runtime_params: Optional[Dict[str, Any]] = None,
) -> AsyncGenerator[LLMStreamChunk, None]:
    """SSE 流式 LLM 调用，yield LLMStreamChunk。"""
    url = f"{PLATFORM_BASE_URL}/api/v1/capability/llm/stream"
    payload = {
        "llm_config_id": llm_config_id,
        "messages": messages,
        "runtime_params": runtime_params or {},
    }
    token = await service_token_manager.get_token()
    async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
        try:
            async with client.stream(
                "POST", url, json=payload, headers={"Authorization": f"Bearer {token}"}
            ) as resp:
                if resp.status_code != 200:
                    body = await resp.aread()
                    raise PlatformClientError(
                        f"lite_platform LLM stream 失败 status={resp.status_code} body={body[:300]}"
                    )
                async for line in resp.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    raw = line[5:].strip()
                    if not raw:
                        continue
                    try:
                        data = json.loads(raw)
                        yield LLMStreamChunk.model_validate(data)
                    except Exception as exc:
                        logger.warning("[llm_service] SSE chunk 解析失败 raw=%r 错误=%s", raw, exc)
        except httpx.RequestError as exc:
            raise PlatformClientError(f"无法连接 lite_platform: {exc}") from exc
