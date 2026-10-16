"""pipeline 域门面（跨域与 server 访问本域的唯一入口）。

架构约定（tests/architecture 强制）：域间互引与 server 只准 import
``foundation.domains.pipeline.api`` + ``foundation.contracts``；本模块聚合：

- 公开操作：服务公开方法的一行委托门面（``pipeline_api.xxx(...)``，签名等价）；
- 加载器访问：engine LoaderFactory 经这里转出（server 不准直接 import
  foundation.engine）；
- 契约视图：server 路由 / 系统监控所需的模型与函数再导出；
- 事件接线：``register_event_handlers(bus)``（订阅关系见 ``pipeline.events``）。

本域 services 的既有实现不变；新增跨域操作先在这里挂门面再使用。
阶段 3（产物登记退役）：登记表门面（find_artifact / list_artifacts_paginated /
delete_artifact_record / 资源删除服务 / 占位行联动）随 kb_pipeline_artifacts 下线。
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from foundation.domains.pipeline.events import register_event_handlers  # noqa: F401
from foundation.domains.pipeline.models.pipeline_job import (  # noqa: F401
    PipelineJob,
)
from foundation.domains.pipeline.services.chunk_pipeline_service import (
    ChunkDocumentService,
)
from foundation.domains.pipeline.services.collection_pipeline_service import (
    CollectionService,
)
from foundation.domains.pipeline.services.pipeline_job_manager import (
    get_pipeline_job_manager,
)
from foundation.domains.pipeline.services.vector_store_resource_service import (
    VectorDataManageService,
)
from foundation.engine.processing.loader.factory import LoaderFactory

__all__ = [
    "PipelineJob",
    "create_collection",
    "delete_collection",
    "delete_vectors",
    "get_collection",
    "get_pipeline_job_manager",
    "get_vector_by_id",
    "job_manager",
    "list_collections",
    "list_jobs_paged",
    "load_document_by_id",
    "preview_separator_chunks",
    "query_vectors",
    "register_event_handlers",
    "supported_loader_file_types",
]

# ─── 加工任务（manager）──────────────────────────────────────────────────────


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


# ─── 切块预览（POST /chunk/strategies/previews）────────────────────────────
# 阶段 2（目录表退役）：策略目录 CRUD 门面随 kb_chunking_strategies 下线，
# 事实源改为代码注册表 ChunkStrategyFactory；仅保留实切预览委托。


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


# ─── 加载器访问（engine LoaderFactory 转出）─────────────────────────────────
# 阶段 2（目录表退役）：/loaders CRUD 门面随 kb_document_loaders 下线，
# 事实源改为代码注册表 LoaderFactory；保留文件类型口径供域外使用。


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
