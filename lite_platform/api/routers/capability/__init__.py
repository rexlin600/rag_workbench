from fastapi import APIRouter

from routers.capability.llm_capability_router import router as llm_capability_router
from routers.capability.embed_capability_router import router as embed_capability_router
from routers.capability.rerank_capability_router import router as rerank_capability_router
from routers.capability.search_capability_router import router as search_capability_router

router = APIRouter(prefix="/capability")
router.include_router(llm_capability_router)
router.include_router(embed_capability_router)
router.include_router(rerank_capability_router)
router.include_router(search_capability_router)

__all__ = ["router"]
