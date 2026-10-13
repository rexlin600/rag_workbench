"""pipeline 域路由包（六域之一，tag=pipeline，31 个操作）。

由协调者挂载到 ``/api/v1``；行为来源 ``server/routers_legacy/pipeline/``。
"""

from fastapi import APIRouter

from server.routers.pipeline.chunk_strategy_router import (
    router as chunk_strategy_router,
)
from server.routers.pipeline.document_view_router import router as document_view_router
from server.routers.pipeline.file_upload_router import router as file_upload_router
from server.routers.pipeline.loader_router import router as loader_router
from server.routers.pipeline.pipeline_job_router import router as pipeline_job_router
from server.routers.pipeline.record_router import router as record_router
from server.routers.pipeline.vector_collection_router import (
    router as vector_collection_router,
)

router = APIRouter()
router.include_router(pipeline_job_router)
router.include_router(file_upload_router)
router.include_router(document_view_router)
router.include_router(record_router)
router.include_router(loader_router)
router.include_router(chunk_strategy_router)
router.include_router(vector_collection_router)

__all__ = ["router"]
