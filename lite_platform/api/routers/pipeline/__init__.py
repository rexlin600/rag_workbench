from fastapi import APIRouter

from routers.pipeline.load_document_router import router as load_document_router
from routers.pipeline.chunk_document_router import router as chunk_document_router
from routers.pipeline.embedding_document_router import router as embedding_document_router
from routers.pipeline.collection_func_router import router as collection_func_router
from routers.pipeline.vector_store_router import router as vector_store_router
from routers.pipeline.similarity_search_router import router as similarity_search_router

router = APIRouter()
router.include_router(load_document_router)
router.include_router(chunk_document_router)
router.include_router(embedding_document_router)
router.include_router(collection_func_router)
router.include_router(vector_store_router)
router.include_router(similarity_search_router)

__all__ = ["router"]
