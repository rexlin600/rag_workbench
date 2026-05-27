"""LLM Studio 路由聚合"""

from fastapi import APIRouter

from routers.llm.embedding_model_router import router as embedding_model_router
from routers.llm.llm_config_router import router as llm_config_router
from routers.llm.rerank_config_router import router as rerank_config_router

router = APIRouter()
router.include_router(llm_config_router)
router.include_router(embedding_model_router)
router.include_router(rerank_config_router)

__all__ = ["router"]
