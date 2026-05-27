"""Internal service-to-service router (no JWT required — network-isolated)."""
from fastapi import APIRouter

from routers.internal.llm_router import router as llm_router
from routers.internal.search_router import router as search_router

router = APIRouter(prefix="/internal")
router.include_router(llm_router, prefix="/llm", tags=["internal-llm"])
router.include_router(search_router, prefix="/search", tags=["internal-search"])
