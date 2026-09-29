"""AI 配置接口：LLM / Embedding / Vector / Rerank / 提示词 / Web Search。"""

from fastapi import APIRouter

from rag_workbench.routers.ai_config.embedding_config_router import router as embedding_router
from rag_workbench.routers.ai_config.llm_config_router import router as llm_router
from rag_workbench.routers.ai_config.model_catalog_router import router as model_catalog_router
from rag_workbench.routers.ai_config.prompt_template_manage_router import (
    router as prompt_template_router,
)
from rag_workbench.routers.ai_config.rerank_config_router import router as rerank_config_router
from rag_workbench.routers.ai_config.vector_database_router import router as vector_router
from rag_workbench.routers.ai_config.web_search_config_router import (
    router as web_search_config_router,
)

router = APIRouter()
router.include_router(llm_router)
router.include_router(embedding_router, prefix="/embedding-configs")
router.include_router(embedding_router, prefix="/embedding-models")
router.include_router(vector_router)
router.include_router(rerank_config_router)
router.include_router(prompt_template_router)
router.include_router(web_search_config_router)
router.include_router(model_catalog_router)

__all__ = ["router"]
