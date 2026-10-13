"""评估接口：评测集与评测 run。"""

from fastapi import APIRouter

from server.routers_legacy.eval.eval_run_router import router as eval_run_router
from server.routers_legacy.eval.eval_set_router import router as eval_set_router

router = APIRouter()
router.include_router(eval_set_router)
router.include_router(eval_run_router)

__all__ = ["router"]
