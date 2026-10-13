"""图谱接口：图谱数据纠偏（浏览 / 删除 / 合并）。"""

from fastapi import APIRouter

from server.routers_legacy.graph.graph_data_router import router as graph_data_router

router = APIRouter()
router.include_router(graph_data_router)

__all__ = ["router"]
