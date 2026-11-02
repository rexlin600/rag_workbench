"""五域路由装配（166 操作目标契约）。

五域 = model_management / pipeline / graph / qa / eval，
路径/operationId/响应码与 docs/frontend-redesign/api/openapi-draft.json 一一对应
（核查：backend/scripts/check_contract_alignment.py；system 域 3 操作随服务拓扑页下线移除）。
"""

from fastapi import APIRouter

from server.routers.eval import router as eval_router
from server.routers.graph import router as graph_router
from server.routers.model_management import router as model_management_router
from server.routers.pipeline import router as pipeline_router
from server.routers.qa import router as qa_router

router = APIRouter()
router.include_router(model_management_router)
router.include_router(pipeline_router)
router.include_router(graph_router)
router.include_router(qa_router)
router.include_router(eval_router)

__all__ = ["router"]
