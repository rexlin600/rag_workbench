"""文件直传路由（G4）。

multipart 上传 → 落盘到现有上传目录（ORIGINAL_DOCUMENT_DIR）→ 返回 file_id；
后续 POST /pipeline/jobs 的 load 任务以 file_id 触发加载（§7.2 JSON body 不承载二进制）。
行为来源：``pipeline_job_router.submit_load_job`` 的落盘逻辑（分块接收不整文件进内存）。
"""

from __future__ import annotations

import asyncio
import uuid
from pathlib import Path

from fastapi import APIRouter, File, Form, UploadFile

from foundation.infra.logger import setup_logger
from server.bootstrap.errors import invalid_request
from server.routers.pipeline.schemas import FileUploadResult

logger = setup_logger(__name__)

router = APIRouter(prefix="/pipeline/files", tags=["pipeline"])

# 上传大小上限（字节）：512MB——现有代码无显式上限，此处按 15 类 loader
# 常见文档体量与内存安全折中固定（方案 B §7.3 G4 口径）
MAX_UPLOAD_SIZE_BYTES = 512 * 1024 * 1024


def _supported_file_types() -> set[str]:
    """全部已注册加载器支持的扩展名（与旧 /document-loaders/supported-file-types 同源；
    LoaderFactory 返回带点形式如 ``.txt``，统一归一为无点小写）"""
    from foundation.engine.processing.loader.factory import LoaderFactory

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


async def _stream_write_upload(file: UploadFile, target: Path) -> int:
    """分块接收并落盘：不整文件进内存，写盘下线程不阻塞事件循环"""
    total = 0
    with open(target, "wb") as out:  # noqa: ASYNC230 打开句柄非阻塞热点（旧路由同款）
        while True:
            chunk = await file.read(1024 * 1024)
            if not chunk:
                break
            total += len(chunk)
            if total > MAX_UPLOAD_SIZE_BYTES:
                out.close()
                target.unlink(missing_ok=True)
                raise invalid_request(
                    f"文件超过大小上限 {MAX_UPLOAD_SIZE_BYTES // (1024 * 1024)}MB"
                )
            await asyncio.to_thread(out.write, chunk)
    return total


@router.post(
    "/uploads",
    summary="文件直传",
    operation_id="uploadPipelineFile",
    response_model=FileUploadResult,
)
async def upload_pipeline_file(
    file: UploadFile = File(..., description="上传文件（15 类 loader 支持格式）"),
    library_id: int | None = Form(None, description="归属知识库（可选，暂未落库绑定）"),
) -> FileUploadResult:
    from foundation.utils.runtime_paths_util import ORIGINAL_DOCUMENT_DIR

    ORIGINAL_DOCUMENT_DIR.mkdir(parents=True, exist_ok=True)
    original_filename = file.filename or "unknown"
    safe_filename = Path(original_filename).name
    # 重名防覆盖：冲突时加 uuid 前缀；file_id 即落盘文件名（load 任务引用句柄）
    file_id = safe_filename
    target = ORIGINAL_DOCUMENT_DIR / file_id
    if target.exists():
        file_id = f"{uuid.uuid4().hex[:8]}_{safe_filename}"
        target = ORIGINAL_DOCUMENT_DIR / file_id

    size_bytes = await _stream_write_upload(file, target)
    file_type = Path(safe_filename).suffix.lower().lstrip(".")

    supported = _supported_file_types()
    valid = file_type in supported
    reason: str | None = None
    if not valid:
        reason = f"不支持的文件类型: {file_type or '(无扩展名)'}"
        logger.warning("[文件上传] 类型校验未通过 file=%s type=%s", safe_filename, file_type)

    return FileUploadResult(
        file_id=file_id,
        file_name=safe_filename,
        file_type=file_type,
        size_bytes=size_bytes,
        valid=valid,
        reason=reason,
    )
