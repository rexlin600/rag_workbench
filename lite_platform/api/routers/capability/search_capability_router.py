"""POST /api/v1/capability/search/similarity — 向量相似度检索（支持可选 Rerank）"""
from __future__ import annotations

import dataclasses
import math
from typing import Any, Dict, Union

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from core.database import get_session
from schemas.pipeline.req.search_req import SimilaritySearchRequest
from schemas.pipeline.dto.rerank_dto import RerankResponse
from services.capability.search_capability_service import SearchCapabilityService
from services.pipeline.engine.vector_store.base import VectorSearchResponse

router = APIRouter(tags=["capability-search"])


def _sanitize_floats(obj: Any) -> Any:
    if isinstance(obj, float):
        return None if (math.isnan(obj) or math.isinf(obj)) else obj
    if isinstance(obj, dict):
        return {k: _sanitize_floats(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_sanitize_floats(i) for i in obj]
    return obj


def _dataclass_to_dict(obj: Any) -> Any:
    if dataclasses.is_dataclass(obj) and not isinstance(obj, type):
        return {k: _dataclass_to_dict(v) for k, v in vars(obj).items()}
    if isinstance(obj, list):
        return [_dataclass_to_dict(i) for i in obj]
    if isinstance(obj, dict):
        return {k: _dataclass_to_dict(v) for k, v in obj.items()}
    return obj


def _serialize(result: Union[VectorSearchResponse, RerankResponse]) -> Dict[str, Any]:
    raw = _dataclass_to_dict(result)
    sanitized = _sanitize_floats(raw)
    tag = "rerank" if isinstance(result, RerankResponse) else "vector"
    return {"type": tag, "data": sanitized}


@router.post("/search/similarity")
async def similarity_search(
    body: SimilaritySearchRequest,
    session: AsyncSession = Depends(get_session),
) -> Dict[str, Any]:
    svc = SearchCapabilityService(session)
    try:
        result = await svc.search(body)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    return _serialize(result)
