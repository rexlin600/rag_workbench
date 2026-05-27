"""
lite_platform Search/Embed Capability HTTP Client

  - POST /api/v1/capability/search/similarity — 向量检索（含可选 Rerank）
  - POST /api/v1/capability/embedding/embed   — 计算文本向量
"""
from __future__ import annotations

import logging
import os
from typing import Any, Dict, List, Optional, Union

import httpx

from core.config import PLATFORM_BASE_URL
from services.platform.capability_auth import service_token_manager
from schemas.platform.search_types import (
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
    url = f"{PLATFORM_BASE_URL}/api/v1/capability/search/similarity"
    token = await service_token_manager.get_token()
    async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
        try:
            resp = await client.post(
                url, json=request.model_dump(), headers={"Authorization": f"Bearer {token}"}
            )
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
    url = f"{PLATFORM_BASE_URL}/api/v1/capability/embedding/embed"
    _provider = provider
    _model = model_name
    _dim = dimension

    async def _embed(texts: List[str]) -> List[List[float]]:
        payload = {"provider": _provider, "model_name": _model, "texts": texts, "dimension": _dim}
        token = await service_token_manager.get_token()
        async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
            try:
                resp = await client.post(
                    url, json=payload, headers={"Authorization": f"Bearer {token}"}
                )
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


async def rerank(
    provider: str,
    model_name: str,
    query: str,
    documents: List[str],
    top_n: Optional[int] = None,
) -> Dict[str, Any]:
    """独立文本重排序，返回 {results, total, rerank_tokens, execution_time_ms}。"""
    url = f"{PLATFORM_BASE_URL}/api/v1/capability/rerank/invoke"
    payload = {
        "provider": provider,
        "model_name": model_name,
        "query": query,
        "documents": documents,
        "top_n": top_n,
    }
    token = await service_token_manager.get_token()
    async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
        try:
            resp = await client.post(
                url, json=payload, headers={"Authorization": f"Bearer {token}"}
            )
        except httpx.RequestError as exc:
            raise PlatformClientError(f"无法连接 lite_platform rerank: {exc}") from exc
    if resp.status_code != 200:
        raise PlatformClientError(
            f"lite_platform rerank 失败 status={resp.status_code} body={resp.text[:300]}"
        )
    return resp.json()
