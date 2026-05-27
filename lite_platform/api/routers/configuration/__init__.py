from fastapi import APIRouter

from routers.configuration.document_loader_router import router as document_loader_router
from routers.configuration.chunk_strategy_router import router as chunk_strategy_router
from routers.configuration.vector_database_router import router as vector_database_router
from routers.configuration.llm_config_router import router as llm_config_router
from routers.configuration.embed_config_router import router as embed_config_router
from routers.configuration.rerank_config_router import router as rerank_config_router

router = APIRouter()
router.include_router(document_loader_router)
router.include_router(chunk_strategy_router)
router.include_router(vector_database_router)
router.include_router(llm_config_router)
router.include_router(embed_config_router)
router.include_router(rerank_config_router)

__all__ = ["router"]
