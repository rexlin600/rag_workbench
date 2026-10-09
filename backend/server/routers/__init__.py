from fastapi import APIRouter

from server.routers.ai_config import router as ai_config_router
from server.routers.chat.document_qa_router import router as document_qa_router
from server.routers.chat.rag_graph_router import router as rag_graph_router
from server.routers.eval.eval_run_router import router as eval_run_router
from server.routers.eval.eval_set_router import router as eval_set_router
from server.routers.qa_config import router as qa_config_router
from server.routers.configuration import router as configuration_router
from server.routers.pipeline import router as pipeline_router

router = APIRouter()
router.include_router(ai_config_router)
router.include_router(document_qa_router)
router.include_router(rag_graph_router)
router.include_router(qa_config_router)
router.include_router(eval_set_router)
router.include_router(eval_run_router)
router.include_router(configuration_router)
router.include_router(pipeline_router)

__all__ = ["router"]
