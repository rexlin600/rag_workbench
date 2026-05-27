"""
lite_platform Search HTTP Client

调用 lite_platform 内部检索接口：
  - POST /api/v1/internal/search/similarity — 向量检索（含可选 Rerank）
  - POST /api/v1/internal/search/embed      — 计算文本向量
"""
from __future__ import annotations

import logging
import os
from typing import List, Optional, Union

import httpx

from core.config import PLATFORM_BASE_URL
from schemas.internal.search_types import (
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
    返回一个异步 embed callable，供 MemoryBuilderService 做语义相关性评分。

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
    _embed._embed_source = "search_service.create_embed_fn"
    _embed._embed_display = f"{provider}/{model_name}"
    return _embed
