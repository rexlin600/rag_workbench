"""六域路由装配。

迭代1 期间：新路由包（model_management/pipeline/graph/qa/eval/system）由各域
施工产出后逐域挂载；挂载前由 ``routers_legacy`` 提供旧表面，保证服务可用。
全部六域就绪后删除 ``routers_legacy`` 与本注释。
"""

from fastapi import APIRouter

from server.routers_legacy.ai_config import router as ai_config_router
from server.routers_legacy.eval import router as eval_router
from server.routers_legacy.graph import router as graph_router
from server.routers_legacy.pipeline import router as pipeline_router
from server.routers_legacy.qa import router as qa_router

router = APIRouter()
router.include_router(ai_config_router)
router.include_router(qa_router)
router.include_router(eval_router)
router.include_router(graph_router)
router.include_router(pipeline_router)

__all__ = ["router"]
