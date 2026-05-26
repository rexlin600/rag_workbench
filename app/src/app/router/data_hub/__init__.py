"""
Data Hub 路由聚合

将 data_hub 目录下所有子路由汇集，供 app/main.py 挂载。
"""

from fastapi import APIRouter

from app.router.data_hub.configuration.document_loader_api import router as document_loader_router
from app.router.data_hub.configuration.chunk_strategy_api import router as chunk_strategy_router
from app.router.data_hub.configuration.vector_database_api import router as vector_database_router
from app.router.data_hub.pipeline.load_document_api import router as load_document_router
from app.router.data_hub.pipeline.chunk_document_api import router as chunk_document_router
from app.router.data_hub.pipeline.embedding_document_api import router as embedding_document_router
from app.router.data_hub.pipeline.collection_func_api import router as collection_func_router
from app.router.data_hub.pipeline.vector_store_api import router as vector_store_router
from app.router.data_hub.pipeline.similarity_search_api import router as similarity_search_router
from app.router.data_hub.resource.loaded_document_api import router as loaded_document_router
from app.router.data_hub.resource.chunked_document_api import router as chunked_document_router
from app.router.data_hub.resource.embedded_document_api import router as embedded_document_router
from app.router.data_hub.resource.collection_manage_api import router as collection_manage_router
from app.router.data_hub.resource.vector_data_manage_api import router as vector_data_manage_router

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
