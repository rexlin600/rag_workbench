"""切块策略路由。

行为来源：``chunk_strategy_router``（配置 CRUD + by-codes 批量查询）、
``chunk_document_router``（preview-separators / validate-separator 合并为
POST /chunk/strategies/previews，N7 批量操作为 /batch）。
"""

from __future__ import annotations

import asyncio
import re
from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from foundation.domains.pipeline.schemas.req.chunk_strategy_req import (
    ChunkingStrategyCreate,
    ChunkingStrategyUpdate,
)
from foundation.domains.pipeline.services.chunk_configuration_service import (
    ChunkConfigurationService,
)
from foundation.infra.database import get_session
from foundation.infra.logger import setup_logger
from server.bootstrap.errors import conflict, invalid_request, not_found
from server.routers.pipeline.schemas import (
    BatchResult,
    ChunkPreviewRequest,
    ChunkPreviewResult,
    ChunkStrategyBatchRequest,
    ChunkStrategyPage,
    ChunkStrategyView,
    EnabledPatch,
    default_error_responses,
)
from server.web.pagination import Page, PaginationParams, pagination_deps

logger = setup_logger(__name__)

router = APIRouter(prefix="/chunk/strategies", tags=["pipeline"])


def _view(data: Any) -> ChunkStrategyView:
    return ChunkStrategyView.model_validate(
        data.model_dump() if hasattr(data, "model_dump") else data
    )


@router.get(
    "",
    summary="切块策略列表",
    operation_id="listChunkStrategies",
    response_model=ChunkStrategyPage,
    responses=default_error_responses(),
)
async def list_chunk_strategies(
    codes: str | None = Query(None, description="逗号分隔的策略代码"),
    paging: PaginationParams = Depends(pagination_deps()),
    session: AsyncSession = Depends(get_session),
) -> ChunkStrategyPage:
    service = ChunkConfigurationService(session)
    if codes:
        code_list = [c.strip() for c in codes.split(",") if c.strip()]
        result = await service.get_chunk_strategies_by_codes(code_list)
        items = [_view(item) for item in (result.get("data") or [])]
        total = len(items)
        page_items = items[paging.offset : paging.offset + paging.size]
        return Page(items=page_items, total=total, page=paging.page, size=paging.size)

    result = await service.get_chunk_strategies_paginated(
        page=paging.page, page_size=paging.size
    )
    data: dict[str, Any] = result["data"]
    items = [_view(item) for item in data["items"]]
    return Page(
        items=items,
        total=int(data["pagination"]["total"]),
        page=paging.page,
        size=paging.size,
    )


@router.post(
    "",
    summary="创建切块策略",
    operation_id="createChunkStrategy",
    status_code=201,
    response_model=ChunkStrategyView,
    responses=default_error_responses(),
)
async def create_chunk_strategy(
    body: ChunkingStrategyCreate,
    session: AsyncSession = Depends(get_session),
) -> ChunkStrategyView:
    service = ChunkConfigurationService(session)
    result = await service.create_chunk_strategy(body)
    if not result.get("success"):
        raise conflict(result.get("message", "创建失败"))
    return _view(result["data"])


@router.post(
    "/previews",
    summary="切块预览",
    operation_id="previewChunkStrategy",
    response_model=ChunkPreviewResult,
    responses=default_error_responses(),
)
async def preview_chunk_strategy(body: ChunkPreviewRequest) -> ChunkPreviewResult:
    """用当前策略参数对已加载文档实切（与正式切块同一策略类），返回前 N 块示例。

    行为来源：旧 ``/chunk-document/preview-separators``（实切示例）+
    ``/chunk-document/validate-separator``（父层分隔符校验，异常并入 warnings）。
    """
    from foundation.domains.pipeline.services.chunk_pipeline_service import (
        ChunkDocumentService,
    )

    warnings: list[str] = []

    # 父层分隔符校验（可选）：正则编译失败/零命中并入 warnings，不阻断预览
    if body.parent_separator:
        try:
            service = ChunkDocumentService()
            loaded = await asyncio.to_thread(service._load_document_by_id, body.file_id)
            if not loaded:
                raise not_found("已加载文档", body.file_id)
            full_text = "\n".join(
                (d.get("content", "") if isinstance(d, dict) else str(d))
                for d in loaded.get("documents", [])
            )
            pattern = (
                body.parent_separator
                if (body.is_separator_regex is not False)
                else re.escape(body.parent_separator)
            )
            matches = list(re.finditer(pattern, full_text))
            if not matches:
                warnings.append("父层分隔符未命中任何内容，将退化为单块输出")
        except re.error as exc:
            warnings.append(f"父层分隔符正则无效: {exc}")
        except ValueError as exc:
            raise not_found("已加载文档", body.file_id) from exc

    try:
        result = await asyncio.to_thread(
            ChunkDocumentService().preview_separator_chunks,
            body.file_id,
            body.chunk_strategy_params or {},
            body.max_examples or 2,
            body.sample_chars or 3000,
            160,
        )
    except ValueError as exc:
        message = str(exc)
        if "未找到" in message:
            raise not_found("已加载文档", body.file_id) from exc
        raise invalid_request(message) from exc

    if result.get("sample_truncated"):
        warnings.append("样本已按 sample_chars 截断，尾部块可能不完整")
    chunks = [str(ex.get("content", "")) for ex in result.get("examples", [])]
    return ChunkPreviewResult(
        chunks=chunks,
        total=int(result.get("sample_chunk_count") or 0),
        warnings=warnings,
    )


@router.post(
    "/batch",
    summary="批量操作切块策略",
    operation_id="batchChunkStrategies",
    response_model=BatchResult,
    responses=default_error_responses(),
)
async def batch_chunk_strategies(
    body: ChunkStrategyBatchRequest,
    session: AsyncSession = Depends(get_session),
) -> BatchResult:
    if body.op not in ("enable", "disable", "delete"):
        raise invalid_request("op 仅支持 enable / disable / delete")
    service = ChunkConfigurationService(session)
    affected = 0
    failed: list[str] = []
    for code in body.codes:
        try:
            if body.op == "delete":
                ok = await service.soft_delete_by_code(code)
            else:
                result = await service.toggle_enable_status(
                    code, is_enable=(body.op == "enable")
                )
                ok = bool(result.get("success"))
            if ok:
                affected += 1
            else:
                failed.append(code)
        except Exception:
            logger.warning("[批量操作] 切块策略操作失败 op=%s code=%s", body.op, code, exc_info=True)
            failed.append(code)
    return BatchResult(affected_count=affected, failed_ids=failed)


@router.get(
    "/{code}",
    summary="切块策略详情",
    operation_id="getChunkStrategy",
    response_model=ChunkStrategyView,
    responses=default_error_responses(),
)
async def get_chunk_strategy(
    code: str, session: AsyncSession = Depends(get_session)
) -> ChunkStrategyView:
    service = ChunkConfigurationService(session)
    result = await service.get_chunk_strategy_by_code(code)
    if not result.get("success"):
        raise not_found("切块策略", code)
    return _view(result["data"])


@router.put(
    "/{code}",
    summary="更新切块策略",
    operation_id="updateChunkStrategy",
    response_model=ChunkStrategyView,
    responses=default_error_responses(),
)
async def update_chunk_strategy(
    code: str,
    body: ChunkingStrategyCreate,
    session: AsyncSession = Depends(get_session),
) -> ChunkStrategyView:
    service = ChunkConfigurationService(session)
    payload = ChunkingStrategyUpdate(**body.model_dump(exclude={"strategy_code"}))
    result = await service.update_chunk_strategy(code, payload)
    if not result.get("success"):
        raise not_found("切块策略", code)
    return _view(result["data"])


@router.patch(
    "/{code}/status",
    summary="切块策略状态更新",
    operation_id="setChunkStrategyStatus",
    response_model=ChunkStrategyView,
    responses=default_error_responses(),
)
async def set_chunk_strategy_status(
    code: str,
    body: EnabledPatch,
    session: AsyncSession = Depends(get_session),
) -> ChunkStrategyView:
    service = ChunkConfigurationService(session)
    result = await service.toggle_enable_status(code, is_enable=body.enabled)
    if not result.get("success"):
        raise not_found("切块策略", code)
    return _view(result["data"])
