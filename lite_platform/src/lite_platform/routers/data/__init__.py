"""Data Hub 路由聚合"""

from fastapi import APIRouter

from lite_platform.routers.data.configuration.document_loader_api import router as document_loader_router
from lite_platform.routers.data.configuration.chunk_strategy_api import router as chunk_strategy_router
from lite_platform.routers.data.configuration.vector_database_api import router as vector_database_router
from lite_platform.routers.data.pipeline.load_document_api import router as load_document_router
from lite_platform.routers.data.pipeline.chunk_document_api import router as chunk_document_router
from lite_platform.routers.data.pipeline.embedding_document_api import router as embedding_document_router
from lite_platform.routers.data.pipeline.collection_func_api import router as collection_func_router
from lite_platform.routers.data.pipeline.vector_store_api import router as vector_store_router
from lite_platform.routers.data.pipeline.similarity_search_api import router as similarity_search_router
from lite_platform.routers.data.resource.loaded_document_api import router as loaded_document_router
from lite_platform.routers.data.resource.chunked_document_api import router as chunked_document_router
from lite_platform.routers.data.resource.embedded_document_api import router as embedded_document_router
from lite_platform.routers.data.resource.collection_manage_api import router as collection_manage_router
from lite_platform.routers.data.resource.vector_data_manage_api import router as vector_data_manage_router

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
