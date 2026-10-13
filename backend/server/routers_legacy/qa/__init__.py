"""问答与检索接口：文档问答、RAG 流程编排、问答配置。"""

from fastapi import APIRouter

from server.routers_legacy.qa.document_qa_router import router as document_qa_router
from server.routers_legacy.qa.qa_config_defaults_router import router as qa_config_router
from server.routers_legacy.qa.rag_graph_router import router as rag_graph_router

router = APIRouter()
router.include_router(document_qa_router)
router.include_router(rag_graph_router)
router.include_router(qa_config_router)

__all__ = ["router"]
