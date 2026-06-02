"""{{APP_NAME}} 路由聚合"""

from fastapi import APIRouter

from routers.auth import router as auth_router

router = APIRouter()
router.include_router(auth_router)

__all__ = ["router"]
