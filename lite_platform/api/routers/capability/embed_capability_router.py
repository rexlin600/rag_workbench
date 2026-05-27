"""POST /api/v1/capability/embedding/embed — 文本向量化"""
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from core.database import get_session
from schemas.capability.embed_req import EmbedRequest
from schemas.capability.embed_resp import EmbedResponse
from services.capability.embed_capability_service import EmbedCapabilityService

router = APIRouter(tags=["capability-embedding"])


@router.post("/embedding/embed", response_model=EmbedResponse)
async def compute_embeddings(
    body: EmbedRequest,
    session: AsyncSession = Depends(get_session),
) -> EmbedResponse:
    svc = EmbedCapabilityService(session)
    embeddings = await svc.embed(body.provider, body.model_name, body.texts, body.dimension)
    return EmbedResponse(embeddings=embeddings)
