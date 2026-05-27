"""POST /api/v1/capability/rerank/invoke — 独立文本重排序"""
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from core.database import get_session
from schemas.capability.rerank_req import RerankInvokeRequest
from schemas.capability.rerank_resp import RerankInvokeResponse
from services.capability.rerank_capability_service import RerankCapabilityService

router = APIRouter(tags=["capability-rerank"])


@router.post("/rerank/invoke", response_model=RerankInvokeResponse)
async def rerank_invoke(
    body: RerankInvokeRequest,
    session: AsyncSession = Depends(get_session),
) -> RerankInvokeResponse:
    svc = RerankCapabilityService(session)
    return await svc.rerank(
        provider=body.provider,
        model_name=body.model_name,
        query=body.query,
        documents=body.documents,
        top_n=body.top_n,
    )
