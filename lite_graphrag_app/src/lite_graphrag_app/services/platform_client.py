"""
lite_platform HTTP Client

lite_graphrag_app 通过此 Client 调用 lite_platform 的内部 API：
  - POST /api/v1/internal/llm/invoke  — 非流式 LLM 调用
  - POST /api/v1/internal/llm/stream  — SSE 流式 LLM 调用
  - POST /api/v1/internal/search/similarity — 向量检索（含可选 Rerank）
  - POST /api/v1/internal/search/embed — 计算文本向量

内部接口不需要 JWT 鉴权（通过 AUTH_EXEMPT_PATHS 豁免），依赖网络隔离保障安全。
"""
from __future__ import annotations

import json
import logging
import os
from typing import Any, AsyncGenerator, Dict, List, Optional, Union

import httpx

from lite_graphrag_app.core.config import PLATFORM_BASE_URL
from lite_graphrag_app.schemas.internal.llm_types import (
    LLMResponse,
    LLMStreamChunk,
    LLMStreamChunkType,
)
from lite_graphrag_app.schemas.internal.search_types import (
    RerankSearchResponseData,
    SimilaritySearchRequest,
    VectorSearchResponseData,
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


# ── LLM ───────────────────────────────────────────────────────────────────


async def llm_invoke(
    llm_config_id: int,
    messages: List[Dict[str, str]],
    runtime_params: Optional[Dict[str, Any]] = None,
) -> LLMResponse:
    """非流式 LLM 调用，返回完整响应。"""
    url = f"{PLATFORM_BASE_URL}/api/v1/internal/llm/invoke"
    payload = {
        "llm_config_id": llm_config_id,
        "messages": messages,
        "runtime_params": runtime_params or {},
    }
    async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
        try:
            resp = await client.post(url, json=payload)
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
    url = f"{PLATFORM_BASE_URL}/api/v1/internal/llm/stream"
    payload = {
        "llm_config_id": llm_config_id,
        "messages": messages,
        "runtime_params": runtime_params or {},
    }
    async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
        try:
            async with client.stream("POST", url, json=payload) as resp:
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
                        logger.warning("[platform_client] SSE chunk 解析失败 raw=%r 错误=%s", raw, exc)
        except httpx.RequestError as exc:
            raise PlatformClientError(f"无法连接 lite_platform: {exc}") from exc


# ── Search ─────────────────────────────────────────────────────────────────


async def search(
    request: SimilaritySearchRequest,
) -> Union[VectorSearchResponseData, RerankSearchResponseData]:
    """向量相似度检索，返回 VectorSearchResponseData 或 RerankSearchResponseData。"""
    url = f"{PLATFORM_BASE_URL}/api/v1/internal/search/similarity"
    async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
        try:
            resp = await client.post(url, json=request.model_dump())
        except httpx.RequestError as exc:
            raise PlatformClientError(f"无法连接 lite_platform: {exc}") from exc

    if resp.status_code != 200:
        raise PlatformClientError(
            f"lite_platform search 失败 status={resp.status_code} body={resp.text[:300]}"
        )
    envelope = resp.json()
    result_type = envelope.get("type")
    data = envelope.get("data", {})
    if result_type == "rerank":
        return RerankSearchResponseData.model_validate(data)
    return VectorSearchResponseData.model_validate(data)


async def create_embed_fn(
    provider: str,
    model_name: str,
    dimension: Optional[int] = None,
):
    """
    返回一个异步 embed callable，供 MemoryBuilder 做语义相关性评分。

    callable 签名: async (texts: list[str]) -> list[list[float]]
    """
    url = f"{PLATFORM_BASE_URL}/api/v1/internal/search/embed"
    _provider = provider
    _model = model_name
    _dim = dimension

    async def _embed(texts: List[str]) -> List[List[float]]:
        payload = {"provider": _provider, "model_name": _model, "texts": texts, "dimension": _dim}
        async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
            try:
                resp = await client.post(url, json=payload)
            except httpx.RequestError as exc:
                raise PlatformClientError(f"无法连接 lite_platform embed: {exc}") from exc
        if resp.status_code != 200:
            raise PlatformClientError(
                f"lite_platform embed 失败 status={resp.status_code} body={resp.text[:200]}"
            )
        return resp.json()["embeddings"]

    _embed._embed_provider = provider
    _embed._embed_model = model_name
    _embed._embed_dimension = dimension
    _embed._embed_source = "platform_client.create_embed_fn"
    _embed._embed_display = f"{provider}/{model_name}"
    return _embed
