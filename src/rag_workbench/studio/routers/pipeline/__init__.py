from fastapi import APIRouter

from rag_workbench.studio.routers.pipeline.chunk_document_records_router import (
    router as chunk_document_records_router,
)
from rag_workbench.studio.routers.pipeline.chunk_document_router import (
    router as chunk_document_router,
)
from rag_workbench.studio.routers.pipeline.collection_router import router as collection_router
from rag_workbench.studio.routers.pipeline.embed_document_records_router import (
    router as embed_document_records_router,
)
from rag_workbench.studio.routers.pipeline.embedding_document_router import (
    router as embedding_document_router,
)
from rag_workbench.studio.routers.pipeline.load_document_records_router import (
    router as load_document_records_router,
)
from rag_workbench.studio.routers.pipeline.load_document_router import (
    router as load_document_router,
)
from rag_workbench.studio.routers.pipeline.pipeline_job_router import router as pipeline_job_router
from rag_workbench.studio.routers.pipeline.vector_store_router import router as vector_store_router
from rag_workbench.studio.routers.pipeline.vector_store_vectors_router import (
    router as vector_store_vectors_router,
)

router = APIRouter()
router.include_router(pipeline_job_router)
router.include_router(load_document_router)
router.include_router(load_document_records_router)
router.include_router(chunk_document_router)
router.include_router(chunk_document_records_router)
router.include_router(embedding_document_router)
router.include_router(embed_document_records_router)
router.include_router(vector_store_router)
router.include_router(vector_store_vectors_router)
router.include_router(collection_router)

__all__ = ["router"]
