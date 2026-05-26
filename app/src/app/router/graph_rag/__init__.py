"""
Graph RAG 路由聚合

将 graph_rag 目录下所有子路由汇集，供 app/main.py 挂载。
"""

from fastapi import APIRouter

from app.router.graph_rag.chat.chat_api import router as chat_router
from app.router.graph_rag.chat.document_qa_api import router as document_qa_router
from app.router.graph_rag.configuration.qa_config_defaults_api import router as qa_config_router
from app.router.graph_rag.configuration.prompt_template_manage_api import router as prompt_template_router
from app.router.graph_rag.configuration.rag_graph_api import router as rag_graph_router
from app.router.graph_rag.configuration.knowledge_base_api import router as knowledge_base_router

router = APIRouter()
router.include_router(chat_router)
router.include_router(document_qa_router)
router.include_router(qa_config_router)
router.include_router(prompt_template_router)
router.include_router(rag_graph_router)
router.include_router(knowledge_base_router)

__all__ = ["router"]
