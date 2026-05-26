"""
lite_model_layer 路由聚合
将所有 Controller 路由注册到统一的 APIRouter
"""

from fastapi import APIRouter

from lite_model_layer.controller.llm_config_api import router as llm_config_router
from lite_model_layer.controller.embedding_model_api import router as embedding_model_router
from lite_model_layer.controller.rerank_config_api import router as rerank_config_router

# 聚合路由，供 app 入口挂载
router = APIRouter()

router.include_router(llm_config_router)
router.include_router(embedding_model_router)
router.include_router(rerank_config_router)

__all__ = ["router"]
