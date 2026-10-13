from fastapi import APIRouter

from server.routers_legacy.pipeline.chunk_document_records_router import (
    router as chunk_document_records_router,
)
from server.routers_legacy.pipeline.chunk_document_router import (
    router as chunk_document_router,
)
from server.routers_legacy.pipeline.chunk_strategy_router import (
    router as chunk_strategy_router,
)
from server.routers_legacy.pipeline.collection_router import router as collection_router
from server.routers_legacy.pipeline.document_loader_router import (
    router as document_loader_router,
)
from server.routers_legacy.pipeline.embed_document_records_router import (
    router as embed_document_records_router,
)
from server.routers_legacy.pipeline.load_document_records_router import (
    router as load_document_records_router,
)
from server.routers_legacy.pipeline.pipeline_job_router import router as pipeline_job_router
from server.routers_legacy.pipeline.vector_store_vectors_router import (
    router as vector_store_vectors_router,
)

router = APIRouter()
router.include_router(pipeline_job_router)
router.include_router(load_document_records_router)
router.include_router(chunk_document_router)
router.include_router(chunk_document_records_router)
router.include_router(embed_document_records_router)
router.include_router(vector_store_vectors_router)
router.include_router(collection_router)
router.include_router(document_loader_router)
router.include_router(chunk_strategy_router)

__all__ = ["router"]
