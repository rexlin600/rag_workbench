"""系统监控域新路由（对齐 openapi-draft tag=system，3 操作）。"""

from fastapi import APIRouter

from server.routers.system.system_router import router as system_monitor_router

router = APIRouter()
router.include_router(system_monitor_router)

__all__ = ["router"]
