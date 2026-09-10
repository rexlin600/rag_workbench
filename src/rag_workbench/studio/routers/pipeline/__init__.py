from fastapi import APIRouter

from rag_workbench.studio.routers.pipeline.chunk_document_router import router as chunk_document_router
from rag_workbench.studio.routers.pipeline.collection_func_router import router as collection_func_router
from rag_workbench.studio.routers.pipeline.embedding_document_router import router as embedding_document_router
from rag_workbench.studio.routers.pipeline.load_document_router import router as load_document_router
from rag_workbench.studio.routers.pipeline.vector_store_router import router as vector_store_router

router = APIRouter()
router.include_router(load_document_router)
router.include_router(chunk_document_router)
router.include_router(embedding_document_router)
router.include_router(collection_func_router)
router.include_router(vector_store_router)

__all__ = ["router"]
