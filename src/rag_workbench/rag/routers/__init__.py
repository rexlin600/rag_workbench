"""RAG 业务路由：问答、评估、问答配置。不含 auth / AI 配置目录。"""

from fastapi import APIRouter

from rag_workbench.rag.routers.chat.chat_router import router as chat_router
from rag_workbench.rag.routers.chat.document_qa_router import router as document_qa_router
from rag_workbench.rag.routers.chat.memory_router import router as memory_router
from rag_workbench.rag.routers.chat.rag_graph_router import router as rag_graph_router
from rag_workbench.rag.routers.chat.similarity_search_router import router as similarity_search_router
from rag_workbench.rag.routers.eval.eval_config_router import router as eval_config_router
from rag_workbench.rag.routers.eval.eval_run_router import router as eval_run_router
from rag_workbench.rag.routers.eval.eval_set_router import router as eval_set_router
from rag_workbench.rag.routers.qa_config import router as qa_config_router

router = APIRouter()
router.include_router(chat_router)
router.include_router(document_qa_router)
router.include_router(memory_router)
router.include_router(similarity_search_router)
router.include_router(rag_graph_router)
router.include_router(qa_config_router)
router.include_router(eval_config_router)
router.include_router(eval_set_router)
router.include_router(eval_run_router)

__all__ = ["router"]
