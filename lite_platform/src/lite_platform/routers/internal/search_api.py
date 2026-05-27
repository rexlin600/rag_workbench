"""Internal search and embedding endpoints."""
from __future__ import annotations

import dataclasses
import logging
import math
from typing import Any, Dict, List, Optional, Union

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from lite_platform.core.database import get_session
from lite_platform.schemas.datahub.pipeline.req.similarity_search_req import SimilaritySearchRequest
from lite_platform.services.datahub.search.search_service import SimilaritySearchService
from lite_platform.services.datahub.engine.vector_store.base import VectorSearchResponse
from lite_platform.schemas.datahub.pipeline.dto.rerank_dto import RerankResponse

router = APIRouter()
logger = logging.getLogger(__name__)


class EmbedRequest(BaseModel):
    provider: str
    model_name: str
    texts: List[str]
    dimension: Optional[int] = None


class EmbedResponse(BaseModel):
    embeddings: List[List[float]]


def _sanitize_floats(obj: Any) -> Any:
    """Recursively replace NaN/Inf with None for JSON safety."""
    if isinstance(obj, float):
        if math.isnan(obj) or math.isinf(obj):
            return None
        return obj
    if isinstance(obj, dict):
        return {k: _sanitize_floats(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_sanitize_floats(i) for i in obj]
    return obj


def _dataclass_to_dict(obj: Any) -> Any:
    """Recursively convert dataclass (including dynamic attributes) to plain dict."""
    if dataclasses.is_dataclass(obj) and not isinstance(obj, type):
        # Use __dict__ to capture dynamically-added attributes (e.g. search_latency_ms)
        return {k: _dataclass_to_dict(v) for k, v in vars(obj).items()}
    if isinstance(obj, list):
        return [_dataclass_to_dict(i) for i in obj]
    if isinstance(obj, dict):
        return {k: _dataclass_to_dict(v) for k, v in obj.items()}
    return obj


def _serialize_search_result(result: Union[VectorSearchResponse, RerankResponse]) -> Dict[str, Any]:
    """Convert dataclass search result to a JSON-serializable dict with type tag."""
    raw = _dataclass_to_dict(result)
    sanitized = _sanitize_floats(raw)
    if isinstance(result, VectorSearchResponse):
        return {"type": "vector", "data": sanitized}
    return {"type": "rerank", "data": sanitized}


@router.post("/similarity")
async def similarity_search(
    body: SimilaritySearchRequest,
    session: AsyncSession = Depends(get_session),
) -> Dict[str, Any]:
    """向量相似度检索（支持可选 Rerank）。返回 {type: 'vector'|'rerank', data: {...}}"""
    svc = SimilaritySearchService(session)
    try:
        result = await svc.search(body)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    except Exception as exc:
        logger.error("[internal/search/similarity] 失败 collection=%s 错误=%s", body.collection_name, exc)
        raise HTTPException(status_code=500, detail=str(exc))
    return _serialize_search_result(result)


@router.post("/embed", response_model=EmbedResponse)
async def compute_embeddings(
    body: EmbedRequest,
    session: AsyncSession = Depends(get_session),
) -> EmbedResponse:
    """计算文本向量。"""
    svc = SimilaritySearchService(session)
    try:
        embed_fn = await svc.create_embed_fn(body.provider, body.model_name, body.dimension)
        embeddings = await embed_fn(body.texts)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        logger.error("[internal/search/embed] 失败 provider=%s model=%s 错误=%s", body.provider, body.model_name, exc)
        raise HTTPException(status_code=500, detail=str(exc))
    return EmbedResponse(embeddings=embeddings)
