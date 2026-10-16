"""切块策略路由（阶段 2 · 目录表退役后仅保留实切预览）。

行为来源：``chunk_document_router``（preview-separators / validate-separator
合并为 POST /chunk/strategies/previews）。策略目录（清单 / 详情 / CRUD /
启停）已随 kb_chunking_strategies 目录表退役——事实源改为代码注册表
ChunkStrategyFactory，配置 CRUD 端点不再存在。
"""

from __future__ import annotations

import asyncio
import re

from fastapi import APIRouter

from foundation.infra.logger import setup_logger
from server.bootstrap.errors import invalid_request, not_found
from server.routers.pipeline.schemas import (
    ChunkPreviewRequest,
    ChunkPreviewResult,
    default_error_responses,
)

logger = setup_logger(__name__)

router = APIRouter(prefix="/chunk/strategies", tags=["pipeline"])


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
