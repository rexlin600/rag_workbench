from fastapi import APIRouter

from rag_workbench.studio.routers.configuration import router as configuration_router
from rag_workbench.studio.routers.pipeline import router as pipeline_router

router = APIRouter()
router.include_router(configuration_router)
router.include_router(pipeline_router)

__all__ = ["router"]
