"""图谱域新路由（对齐 openapi-draft tag=graph，15 操作）。"""

from fastapi import APIRouter

from server.routers.graph.graph_data_router import router as graph_data_router
from server.routers.graph.status_router import router as graph_status_router
from server.routers.graph.vocabulary_router import router as graph_vocabulary_router

router = APIRouter(prefix="/graph")
router.include_router(graph_data_router)
router.include_router(graph_vocabulary_router)
router.include_router(graph_status_router)

__all__ = ["router"]
