"""
文档加载 API 路由
提供文档加载和切块的 RESTful API 接口
"""

import asyncio
import json
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from rag_workbench.core.database import get_session, get_sync_db
from rag_workbench.core.logger import setup_logger
from rag_workbench.studio.services.pipeline.load_pipeline_service import LoadDocumentService

logger = setup_logger(__name__)

router = APIRouter(prefix="/load-document", tags=["文档加载"])


@router.post("/start", summary="开始加载文档")
async def start_load_document(
    file: UploadFile = File(..., description="上传的文件"),
    loader_id: str = Form(..., description="加载器ID"),
    loader_params: str = Form(None, description="加载器参数（JSON字符串）"),
    session: AsyncSession = Depends(get_session),
):
    """
    开始加载文档

    流程：
    1. 接收上传的文件
    2. 将文件保存到临时目录
    3. 解析加载器参数（JSON格式）
    4. 调用加载服务进行文档加载
    5. 返回加载结果（包含文件ID、文档数量等信息）

    Args:
        file: 上传的文件
        loader_id: 加载器ID（对应 document_loaders 表的 loader_code）
        loader_params: 加载器参数（JSON字符串，可选）
        session: 数据库会话（依赖注入）

    Returns:
        包含加载结果的响应
    """
    temp_file_path = None
    try:
        from rag_workbench.utils.runtime_paths_util import ORIGINAL_DOCUMENT_DIR

        # 1. 保存上传的文件到 original_document 目录
        ORIGINAL_DOCUMENT_DIR.mkdir(parents=True, exist_ok=True)

        original_filename = file.filename or "unknown"
        safe_filename = Path(original_filename).name
        temp_file_path = ORIGINAL_DOCUMENT_DIR / safe_filename

        content = await file.read()
        file_size = len(content)
        with open(temp_file_path, "wb") as f:
            f.write(content)

        file_extension = Path(file.filename or "").suffix.lower().lstrip(".")

        # 2. 解析JSON参数
        loader_params_dict = None
        if loader_params:
            try:
                loader_params_dict = json.loads(loader_params)
            except json.JSONDecodeError as e:
                logger.error("[文档加载] 加载器参数JSON解析失败 错误=%s", e)
                raise HTTPException(status_code=400, detail=f"加载器参数格式错误: {str(e)}") from None

        # 3. 调用加载服务（在线程中运行同步服务，避免阻塞事件循环）
        sync_db = get_sync_db()
        try:
            loading_service = LoadDocumentService()
            result = await asyncio.to_thread(
                loading_service.load_document,
                file_path=temp_file_path,
                loader_id=loader_id,
                loader_params=loader_params_dict,
                file_size=file_size,
                file_extension=file_extension,
                db=sync_db,
            )

            if not result.get("success", False):
                raise HTTPException(status_code=500, detail=result.get("message", "文档加载失败"))

            metadata = result.get("metadata", {})
            documents = result.get("documents", [])
            loading_info = metadata.get("loading", {})

            transformed_metadata = {
                "file_id": metadata.get("doc_id", ""),
                "file_name": metadata.get("doc_name", ""),
                "file_type": metadata.get("doc_category", ""),
                "file_size": metadata.get("doc_size"),
                "loader_name": loading_info.get("loading_name", ""),
                "total_documents": len(documents),
                "load_duration": loading_info.get("loading_duration", 0.0),
                "timestamp": metadata.get("timestamp", ""),
                "loader_params": loading_info.get("loading_params", {}),
            }

            transformed_result = {
                "metadata": transformed_metadata,
                "documents": documents,
            }

            return {"success": True, "data": transformed_result}
        finally:
            sync_db.close()

    except HTTPException:
        raise
    except Exception as e:
        logger.error("[文档加载] 加载失败 错误=%s", e, exc_info=True)
        raise HTTPException(status_code=500, detail=f"文档加载失败: {str(e)}") from None


@router.post("/stream", summary="流式加载文档（SSE）")
async def stream_load_document(
    file: UploadFile = File(..., description="上传的文件"),
    loader_id: str = Form(..., description="加载器ID"),
    loader_params: str = Form(None, description="加载器参数（JSON字符串）"),
    http_request: Request = None,
    session: AsyncSession = Depends(get_session),
    batch_size: int = Form(10, description="每批返回的文档数量"),
):
    """提交后台加载任务并观看进度。断开连接不会取消任务。"""
    from rag_workbench.engine.structured.record_util import parse_json_object
    from rag_workbench.studio.routers.pipeline.pipeline_job_router import stream_job_response
    from rag_workbench.studio.services.pipeline.pipeline_job_manager import get_pipeline_job_manager
    from rag_workbench.utils.runtime_paths_util import ORIGINAL_DOCUMENT_DIR

    ORIGINAL_DOCUMENT_DIR.mkdir(parents=True, exist_ok=True)
    original_filename = file.filename or "unknown"
    safe_filename = Path(original_filename).name
    temp_file_path = ORIGINAL_DOCUMENT_DIR / safe_filename
    content = await file.read()
    temp_file_path.write_bytes(content)

    loader_params_dict = None
    if loader_params:
        try:
            loader_params_dict = parse_json_object(loader_params, "loader_params") or None
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    job = get_pipeline_job_manager().submit(
        "load",
        {
            "file_path": str(temp_file_path),
            "loader_id": loader_id,
            "loader_params": loader_params_dict,
            "file_size": len(content),
            "file_extension": Path(original_filename).suffix.lower().lstrip("."),
            "batch_size": batch_size,
        },
        label=safe_filename,
    )
    return stream_job_response(job.id, http_request, include_snapshot=False)
