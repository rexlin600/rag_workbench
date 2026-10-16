"""pipeline 域路由包（六域之一，tag=pipeline）。

由协调者挂载到 ``/api/v1``；行为来源 ``server/routers_legacy/pipeline/``。
阶段 2（目录表退役）：loader_router 整文件删除，chunk_strategy_router
仅保留 POST /chunk/strategies/previews。
阶段 3（产物登记退役）：record_router / document_view_router /
file_upload_router / pipeline_job_router 随 kb_pipeline_artifacts 与
旧链 load/chunk/embed/store 任务下线——文档加工统一走
``/knowledge-bases/{kb_id}`` 直配链（上传 / 文档 / 任务 / 图谱批次）。
"""

from fastapi import APIRouter

from server.routers.pipeline.chunk_strategy_router import (
    router as chunk_strategy_router,
)
from server.routers.pipeline.knowledge_base_router import (
    router as knowledge_base_router,
)
from server.routers.pipeline.kb_config_router import (
    router as kb_config_router,
)
from server.routers.pipeline.kb_document_router import (
    router as kb_document_router,
)
from server.routers.pipeline.kb_domain_task_router import (
    router as kb_domain_task_router,
)
from server.routers.pipeline.vector_collection_router import (
    router as vector_collection_router,
)

router = APIRouter()
router.include_router(chunk_strategy_router)
router.include_router(vector_collection_router)
router.include_router(kb_config_router)
router.include_router(kb_document_router)
router.include_router(kb_domain_task_router)
router.include_router(knowledge_base_router)

__all__ = ["router"]
