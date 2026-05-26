"""
lite_graph_rag_app 包路由聚合

将 controller/ 下所有子路由汇集，供 app/main.py 挂载。
"""

from fastapi import APIRouter

from lite_graph_rag_app.controller.chat.chat_api import router as chat_router
from lite_graph_rag_app.controller.chat.document_qa_api import router as document_qa_router
from lite_graph_rag_app.controller.configuration.qa_config_defaults_api import router as qa_config_router
from lite_graph_rag_app.controller.configuration.prompt_template_manage_api import router as prompt_template_router
from lite_graph_rag_app.controller.configuration.rag_graph_api import router as rag_graph_router
from lite_graph_rag_app.controller.configuration.knowledge_base_api import router as knowledge_base_router

router = APIRouter()

router.include_router(chat_router)
router.include_router(document_qa_router)
router.include_router(qa_config_router)
router.include_router(prompt_template_router)
router.include_router(rag_graph_router)
router.include_router(knowledge_base_router)
