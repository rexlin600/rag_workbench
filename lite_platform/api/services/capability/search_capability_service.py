"""Search 能力服务：代理 SimilaritySearchService，对 capability router 暴露统一入口。"""
from __future__ import annotations

from typing import Union

from sqlalchemy.ext.asyncio import AsyncSession

from schemas.pipeline.req.search_req import SimilaritySearchRequest
from schemas.pipeline.dto.rerank_dto import RerankResponse
from services.pipeline.engine.vector_store.base import VectorSearchResponse
from services.pipeline.search_pipeline_service import SimilaritySearchService


class SearchCapabilityService:
    def __init__(self, session: AsyncSession):
        self._svc = SimilaritySearchService(session)

    async def search(
        self, request: SimilaritySearchRequest
    ) -> Union[VectorSearchResponse, RerankResponse]:
        return await self._svc.search(request)
