from fastapi import APIRouter

from server.routers.ai_config import router as ai_config_router
from server.routers.eval import router as eval_router
from server.routers.graph import router as graph_router
from server.routers.pipeline import router as pipeline_router
from server.routers.qa import router as qa_router

router = APIRouter()
router.include_router(ai_config_router)
router.include_router(qa_router)
router.include_router(eval_router)
router.include_router(graph_router)
router.include_router(pipeline_router)

__all__ = ["router"]
