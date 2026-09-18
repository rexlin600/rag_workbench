from fastapi import APIRouter

from rag_workbench.routers.ai_config import router as ai_config_router

router = APIRouter()
router.include_router(ai_config_router)

__all__ = ["router"]
