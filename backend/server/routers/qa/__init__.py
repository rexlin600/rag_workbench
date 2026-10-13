"""qa 域路由包（G1 会话 / G5 模版 / 问答主链 / 编排配置 / 兼容编排图）。"""

from fastapi import APIRouter

from server.routers.qa.answers_router import router as answers_router
from server.routers.qa.config_router import router as config_router
from server.routers.qa.flow_router import router as flow_router
from server.routers.qa.presets_router import router as presets_router
from server.routers.qa.sessions_router import router as sessions_router

router = APIRouter()
router.include_router(sessions_router)
router.include_router(presets_router)
router.include_router(config_router)
router.include_router(answers_router)
router.include_router(flow_router)

__all__ = ["router"]
