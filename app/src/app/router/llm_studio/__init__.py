"""
LLM Studio 路由聚合

将 llm_studio 目录下所有子路由汇集，供 app/main.py 挂载。
"""

from fastapi import APIRouter

from app.router.llm_studio.embedding_model_api import router as embedding_model_router
from app.router.llm_studio.llm_config_api import router as llm_config_router
from app.router.llm_studio.rerank_config_api import router as rerank_config_router

router = APIRouter()
router.include_router(llm_config_router)
router.include_router(embedding_model_router)
router.include_router(rerank_config_router)

__all__ = ["router"]
