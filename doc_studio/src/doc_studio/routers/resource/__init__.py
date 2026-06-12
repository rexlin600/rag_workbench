from fastapi import APIRouter

from routers.resource.chunked_document_router import router as chunked_document_router
from routers.resource.collection_manage_router import router as collection_manage_router
from routers.resource.embedded_document_router import router as embedded_document_router
from routers.resource.loaded_document_router import router as loaded_document_router
from routers.resource.vector_data_manage_router import router as vector_data_manage_router

router = APIRouter()
router.include_router(loaded_document_router)
router.include_router(chunked_document_router)
router.include_router(embedded_document_router)
router.include_router(collection_manage_router)
router.include_router(vector_data_manage_router)

__all__ = ["router"]
