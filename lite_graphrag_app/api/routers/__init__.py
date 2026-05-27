"""Graph RAG 路由聚合"""

from fastapi import APIRouter

from routers.chat.chat_router import router as chat_router
from routers.chat.document_qa_router import router as document_qa_router
from routers.configuration.qa_config_defaults_router import router as qa_config_router
from routers.configuration.prompt_template_manage_router import router as prompt_template_router
from routers.configuration.rag_graph_router import router as rag_graph_router
from routers.configuration.knowledge_base_router import router as knowledge_base_router

router = APIRouter()
router.include_router(chat_router)
router.include_router(document_qa_router)
router.include_router(qa_config_router)
router.include_router(prompt_template_router)
router.include_router(rag_graph_router)
router.include_router(knowledge_base_router)

__all__ = ["router"]
