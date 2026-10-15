"""pipeline 域门面（跨域与 server 访问本域的唯一入口）。

架构约定（tests/architecture 强制）：域间互引与 server 只准 import
``foundation.domains.pipeline.api`` + ``foundation.contracts``；本模块聚合：

- 公开操作：服务公开方法的一行委托门面（``pipeline_api.xxx(...)``，签名等价）；
- 加载器访问：engine LoaderFactory 经这里转出（server 不准直接 import
  foundation.engine）；
- 契约视图：server 路由 / 系统监控所需的模型与函数再导出；
- 事件接线：``register_event_handlers(bus)``（订阅关系见 ``pipeline.events``）。

本域 services 的既有实现不变；新增跨域操作先在这里挂门面再使用。
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from foundation.domains.pipeline.events import register_event_handlers  # noqa: F401
from foundation.domains.pipeline.models.pipeline_artifact import (  # noqa: F401
    PipelineArtifact,
)
from foundation.domains.pipeline.models.pipeline_job import (  # noqa: F401
    PipelineJob,
)
from foundation.domains.pipeline.services.artifact_registry_service import (
    ArtifactRegistryService,
    backfill_artifacts_from_dirs,
    backfill_kb_attribution,
    fail_placeholder_safely,
    insert_processing_placeholder_safely,
    register_artifact_safely,
    with_registry,
)
from foundation.domains.pipeline.services.chunk_configuration_service import (
    ChunkConfigurationService,
)
from foundation.domains.pipeline.services.chunk_pipeline_service import (
    ChunkDocumentService,
)
from foundation.domains.pipeline.services.chunk_resource_service import (
    ChunkedDocumentService,
)
from foundation.domains.pipeline.services.collection_pipeline_service import (
    CollectionService,
)
from foundation.domains.pipeline.services.embed_resource_service import (
    EmbeddedDocumentService,
)
from foundation.domains.pipeline.services.load_configuration_service import (
    LoadConfigurationService,
)
from foundation.domains.pipeline.services.load_resource_service import (
    LoadedDocumentService,
)
from foundation.domains.pipeline.services.pipeline_job_manager import (
    get_pipeline_job_manager,
)
from foundation.domains.pipeline.services.knowledge_base_runtime_service import (  # noqa: F401
    KnowledgeBaseResolutionError,
    KnowledgeBaseRuntimeService,
    ResolvedKnowledgeBaseRuntime,
    compute_runtime_fingerprint,
)
from foundation.domains.pipeline.services.vector_store_resource_service import (
    VectorDataManageService,
)
from foundation.engine.processing.loader.factory import LoaderFactory

__all__ = [
    "ArtifactRegistryService",
    "PipelineArtifact",
    "PipelineJob",
    "backfill_artifacts_from_dirs",
    "backfill_kb_attribution",
    "create_chunk_strategy",
    "create_collection",
    "create_loader",
    "delete_artifact_record",
    "delete_chunked_document",
    "delete_collection",
    "delete_embedded_document",
    "delete_loaded_document",
    "delete_vectors",
    "fail_placeholder_safely",
    "find_artifact",
    "get_chunk_strategies_by_codes",
    "get_chunk_strategies_paginated",
    "get_collection",
    "get_pipeline_job_manager",
    "get_vector_by_id",
    "grouped_loaders",
    "insert_processing_placeholder_safely",
    "job_manager",
    "latest_load_artifact_by_doc_id",
    "list_artifacts_paginated",
    "list_collections",
    "list_jobs_paged",
    "list_loaders",
    "load_document_by_id",
    "preview_separator_chunks",
    "query_vectors",
    "register_artifact_safely",
    "register_event_handlers",
    "soft_delete_chunk_strategy",
    "supported_loader_file_types",
    "toggle_chunk_strategy_status",
    "toggle_loader_status",
    "update_chunk_strategy",
    "update_loader",
    "with_registry",
]

# ─── 加工任务（manager + 登记表联动）────────────────────────────────────────


def job_manager():
    """进程内任务管理器单例（submit/enqueue/cancel/list_jobs_paged）。"""
    return get_pipeline_job_manager()


def list_jobs_paged(
    *,
    job_types: list[str] | None = None,
    status: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> dict[str, Any]:
    """任务分页（manager 线程池调用透传）。"""
    return get_pipeline_job_manager().list_jobs_paged(
        job_types=job_types, status=status, page=page, page_size=page_size
    )


# ─── 切块策略（/chunk/strategies）───────────────────────────────────────────


async def get_chunk_strategies_by_codes(db: AsyncSession, codes: list[str]) -> dict[str, Any]:
    return await ChunkConfigurationService(db).get_chunk_strategies_by_codes(codes)


async def get_chunk_strategies_paginated(
    db: AsyncSession, *, page: int = 1, page_size: int = 20
) -> dict[str, Any]:
    return await ChunkConfigurationService(db).get_chunk_strategies_paginated(
        page=page, page_size=page_size
    )


async def get_chunk_strategy_by_code(db: AsyncSession, code: str) -> dict[str, Any]:
    return await ChunkConfigurationService(db).get_chunk_strategy_by_code(code)


async def create_chunk_strategy(db: AsyncSession, body: Any) -> dict[str, Any]:
    return await ChunkConfigurationService(db).create_chunk_strategy(body)


async def update_chunk_strategy(db: AsyncSession, code: str, payload: Any) -> dict[str, Any]:
    return await ChunkConfigurationService(db).update_chunk_strategy(code, payload)


async def toggle_chunk_strategy_status(
    db: AsyncSession, code: str, *, is_enable: bool
) -> dict[str, Any]:
    return await ChunkConfigurationService(db).toggle_enable_status(code, is_enable=is_enable)


async def soft_delete_chunk_strategy(db: AsyncSession, code: str) -> bool:
    return await ChunkConfigurationService(db).soft_delete_by_code(code)


def load_document_by_id(file_id: str) -> dict[str, Any] | None:
    """按 file_id 读已加载文档（切块预览的父层校验用）。"""
    return ChunkDocumentService()._load_document_by_id(file_id)


def preview_separator_chunks(
    file_id: str,
    chunk_strategy_params: dict[str, Any],
    max_examples: int = 2,
    sample_chars: int = 3000,
    max_chunk_chars: int = 160,
) -> dict[str, Any]:
    """切块预览（与正式切块同一策略类的实切实例）。"""
    return ChunkDocumentService().preview_separator_chunks(
        file_id,
        chunk_strategy_params,
        max_examples,
        sample_chars,
        max_chunk_chars,
    )


# ─── 加载器（/loaders + 文件直传类型校验）───────────────────────────────────


async def all_supported_file_types(db: AsyncSession) -> dict[str, Any]:
    return await LoadConfigurationService(db).get_all_supported_file_types()


async def grouped_loaders(db: AsyncSession) -> dict[str, Any]:
    return await LoadConfigurationService(db).get_document_loaders_grouped_by_file_type()


async def list_loaders(db: AsyncSession, *, page: int = 1, page_size: int = 20) -> dict[str, Any]:
    return await LoadConfigurationService(db).get_document_loaders_paginated(
        page=page, page_size=page_size
    )


async def get_loader_by_code(db: AsyncSession, code: str) -> dict[str, Any]:
    return await LoadConfigurationService(db).get_document_loader_by_code(code)


async def create_loader(db: AsyncSession, body: Any) -> dict[str, Any]:
    return await LoadConfigurationService(db).create_document_loader(body)


async def update_loader(db: AsyncSession, code: str, payload: Any) -> dict[str, Any]:
    return await LoadConfigurationService(db).update_document_loader(code, payload)


async def toggle_loader_status(db: AsyncSession, code: str, *, is_enable: bool) -> dict[str, Any]:
    return await LoadConfigurationService(db).toggle_enable_status(code, is_enable=is_enable)


def supported_loader_file_types() -> set[str]:
    """全部已注册加载器支持的扩展名（engine LoaderFactory，无点小写）。"""
    types: set[str] = set()
    for loader_id in LoaderFactory.list_loaders():
        loader_cls = LoaderFactory.get_loader_class(loader_id)
        if loader_cls is None:
            continue
        try:
            types.update(t.lower().lstrip(".") for t in loader_cls.file_types())
        except Exception:  # noqa: BLE001, S112 个别加载器失败不影响整体
            continue
    return types


# ─── 加工记录（登记表；同步口径供线程池调用）────────────────────────────────


def find_artifact(artifact_id: str, *, stage: str | None = None) -> Any:
    """按 artifact_id 查登记行（stage 缺省跨阶段查找）。"""

    def _query(registry: ArtifactRegistryService):
        return registry.find_by_artifact_id(artifact_id, stage=stage)

    return with_registry(_query)


def latest_load_artifact_by_doc_id(doc_id: str) -> Any:
    """load 阶段按 doc_id 取最新登记行（旧路由口径）。"""

    def _query(registry: ArtifactRegistryService):
        return registry.find_latest_load_by_doc_id(doc_id)

    return with_registry(_query)


def list_artifacts_paginated(
    stage: str, *, page: int = 1, page_size: int = 20, search: str | None = None
) -> tuple[list[Any], int]:
    """登记行分页。"""

    def _query(registry: ArtifactRegistryService):
        return registry.list_paginated(stage, page=page, page_size=page_size, search=search)

    return with_registry(_query)


def delete_artifact_record(
    artifact_id: str, *, stage: str, cascade: bool = False
) -> dict[str, Any]:
    """删除登记行（含级联；未找到返回 success=False）。"""

    def _delete(registry: ArtifactRegistryService):
        row = registry.find_by_artifact_id(artifact_id, stage=stage)
        if row is None:
            return {"success": False, "message": f"未找到产物 '{artifact_id}'"}
        ok, message, cascade_deleted = registry.delete(row, cascade=cascade)
        result: dict[str, Any] = {"success": ok, "message": message}
        if cascade_deleted:
            result["cascade_deleted"] = cascade_deleted
        return result

    return with_registry(_delete)


# ─── 加工记录删除（异步资源服务）────────────────────────────────────────────


async def delete_loaded_document(
    db: AsyncSession, record_id: str, *, cascade: bool = False
) -> dict[str, Any]:
    return await LoadedDocumentService(db).delete_loaded_document(
        record_id, cascade=cascade
    )


async def delete_chunked_document(
    db: AsyncSession, record_id: str, *, cascade: bool = False
) -> dict[str, Any]:
    return await ChunkedDocumentService(db).delete_chunked_document(
        record_id, cascade=cascade
    )


async def delete_embedded_document(db: AsyncSession, record_id: str) -> dict[str, Any]:
    return await EmbeddedDocumentService(db).delete_embedded_document(record_id)


# ─── 向量集合与数据（/vector/stores）────────────────────────────────────────


async def list_collections(
    db: AsyncSession,
    provider: str,
    vector_db_name: str,
    page: int,
    size: int,
    *,
    include_stats: bool = False,
    exclude_graph_derived: bool = False,
) -> Any:
    return await CollectionService(db).list_collections(
        provider,
        vector_db_name,
        page,
        size,
        include_stats=include_stats,
        exclude_graph_derived=exclude_graph_derived,
    )


async def create_collection(
    db: AsyncSession, provider: str, vector_db_name: str, data: Any
) -> Any:
    return await CollectionService(db).create_collection(provider, vector_db_name, data)


async def get_collection(
    db: AsyncSession, provider: str, vector_db_name: str, name: str
) -> Any | None:
    return await CollectionService(db).get_collection(provider, vector_db_name, name)


async def delete_collection(
    db: AsyncSession, provider: str, vector_db_name: str, name: str
) -> bool:
    return await CollectionService(db).delete_collection(provider, vector_db_name, name)


async def query_vectors(
    db: AsyncSession,
    provider: str,
    vector_db_name: str,
    name: str,
    page: int,
    size: int,
    expr: str | None = None,
) -> Any:
    return await VectorDataManageService(db).query_vectors(
        provider, vector_db_name, name, page, size, expr
    )


async def get_vector_by_id(
    db: AsyncSession, provider: str, vector_db_name: str, name: str, vector_id: str
) -> Any | None:
    return await VectorDataManageService(db).get_vector_by_id(
        provider, vector_db_name, name, vector_id
    )


async def delete_vectors(
    db: AsyncSession, provider: str, vector_db_name: str, name: str, ids: list[str]
) -> None:
    await VectorDataManageService(db).delete_vectors(provider, vector_db_name, name, ids)


# 门面对象：模块自身（消费方 ``pipeline_api.xxx`` 属性访问与模块函数同源，避免重复维护清单）
import sys as _sys

pipeline_api = _sys.modules[__name__]
