"""Data Hub 路由聚合"""

from fastapi import APIRouter

from routers.data.configuration.document_loader_router import router as document_loader_router
from routers.data.configuration.chunk_strategy_router import router as chunk_strategy_router
from routers.data.configuration.vector_database_router import router as vector_database_router
from routers.data.pipeline.load_document_router import router as load_document_router
from routers.data.pipeline.chunk_document_router import router as chunk_document_router
from routers.data.pipeline.embedding_document_router import router as embedding_document_router
from routers.data.pipeline.collection_func_router import router as collection_func_router
from routers.data.pipeline.vector_store_router import router as vector_store_router
from routers.data.pipeline.similarity_search_router import router as similarity_search_router
from routers.data.resource.loaded_document_router import router as loaded_document_router
from routers.data.resource.chunked_document_router import router as chunked_document_router
from routers.data.resource.embedded_document_router import router as embedded_document_router
from routers.data.resource.collection_manage_router import router as collection_manage_router
from routers.data.resource.vector_data_manage_router import router as vector_data_manage_router

router = APIRouter()
router.include_router(document_loader_router)
router.include_router(chunk_strategy_router)
router.include_router(vector_database_router)
router.include_router(load_document_router)
router.include_router(chunk_document_router)
router.include_router(embedding_document_router)
router.include_router(collection_func_router)
router.include_router(vector_store_router)
router.include_router(similarity_search_router)
router.include_router(loaded_document_router)
router.include_router(chunked_document_router)
router.include_router(embedded_document_router)
router.include_router(collection_manage_router)
router.include_router(vector_data_manage_router)

__all__ = ["router"]
