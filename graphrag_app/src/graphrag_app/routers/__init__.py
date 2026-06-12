"""Graph RAG 路由聚合"""

from fastapi import APIRouter

from graphrag_app.routers.auth import router as auth_router
from graphrag_app.routers.chat.chat_router import router as chat_router
from graphrag_app.routers.chat.document_qa_router import router as document_qa_router
from graphrag_app.routers.chat.similarity_search_router import router as similarity_search_router
from graphrag_app.routers.configuration.embedding_config_router import router as embedding_config_router
from graphrag_app.routers.configuration.llm_config_router import router as llm_config_router
from graphrag_app.routers.configuration.qa_config_defaults_router import router as qa_config_router
from graphrag_app.routers.configuration.prompt_template_manage_router import router as prompt_template_router
from graphrag_app.routers.configuration.rag_graph_router import router as rag_graph_router
from graphrag_app.routers.configuration.rerank_config_router import router as rerank_config_router
from graphrag_app.routers.configuration.vector_database_router import router as vector_database_router
from graphrag_app.routers.resource.collection_router import router as collection_router
from graphrag_app.routers.eval.eval_config_router import router as eval_config_router
from graphrag_app.routers.eval.online_eval_router import router as online_eval_router
from graphrag_app.routers.eval.operational_metrics_router import router as operational_metrics_router
from graphrag_app.routers.eval.eval_set_router import router as eval_set_router
from graphrag_app.routers.eval.eval_run_router import router as eval_run_router

router = APIRouter()
router.include_router(auth_router)
router.include_router(chat_router)
router.include_router(document_qa_router)
router.include_router(similarity_search_router)
router.include_router(embedding_config_router)
router.include_router(llm_config_router)
router.include_router(qa_config_router)
router.include_router(prompt_template_router)
router.include_router(rag_graph_router)
router.include_router(rerank_config_router)
router.include_router(vector_database_router)
router.include_router(collection_router)
router.include_router(eval_config_router)
router.include_router(online_eval_router)
router.include_router(operational_metrics_router)
router.include_router(eval_set_router)
router.include_router(eval_run_router)

__all__ = ["router"]
