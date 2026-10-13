"""eval 域路由聚合（评测集 + 评测任务 · 目标契约 tag=eval，13 操作）。"""

from fastapi import APIRouter

from server.routers.eval.eval_run_router import router as eval_run_router
from server.routers.eval.eval_set_router import router as eval_set_router

router = APIRouter()
router.include_router(eval_set_router)
router.include_router(eval_run_router)

__all__ = ["router"]
