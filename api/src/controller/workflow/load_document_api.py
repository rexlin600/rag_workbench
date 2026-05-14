"""
文档加载 API 路由
提供文档加载和切块的 RESTful API 接口
"""

import asyncio
import json
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session

from src.core.config import ORIGINAL_DOCUMENT_DIR
from src.core.database import get_session, get_sync_db
from src.core.logging import setup_logger
from src.services.workflow.load_document_service import LoadingService
from src.core.api_logger import log_api_call

logger = setup_logger(__name__)

router = APIRouter(prefix="/load-document", tags=["文档加载"])


@router.post("/start", summary="开始加载文档")
@log_api_call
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
        包含加载结果的响应：
        {
            "success": true,
            "data": {
                "file_path": "保存的JSON文件路径",
                "filename": "文件名",
                "metadata": {
                    "file_id": "文件ID（UUID）",
                    "file_name": "原始文件名",
                    "loader_id": "加载器ID",
                    "loader_name": "加载器名称",
                    "timestamp": "时间戳",
                    "total_documents": 文档数量,
                    "load_duration": 加载耗时（秒）
                }
            }
        }
    """
    temp_file_path = None
    try:
        # 1. 保存上传的文件到 original_document 目录（不删除，保持原始文件名）
        # 确保目录存在
        ORIGINAL_DOCUMENT_DIR.mkdir(parents=True, exist_ok=True)

        # 使用原始文件名（不添加时间戳，以便再次加载时能找到文件）
        original_filename = file.filename or "unknown"
        # 处理文件名中的路径分隔符，确保安全
        safe_filename = Path(original_filename).name
        temp_file_path = ORIGINAL_DOCUMENT_DIR / safe_filename

        # 读取并保存文件内容
        content = await file.read()
        file_size = len(content)
        with open(temp_file_path, "wb") as f:
            f.write(content)

        # 获取文件扩展名，用于确定文件类型
        file_extension = Path(file.filename or "").suffix.lower().lstrip(".")

        # 2. 解析JSON参数
        loader_params_dict = None
        if loader_params:
            try:
                loader_params_dict = json.loads(loader_params)
            except json.JSONDecodeError as e:
                logger.error(f"加载器参数JSON解析失败: {str(e)}")
                raise HTTPException(status_code=400, detail=f"加载器参数格式错误: {str(e)}")

        # 3. 调用加载服务（在线程中运行同步服务，避免阻塞事件循环）
        sync_db = get_sync_db()
        try:
            loading_service = LoadingService()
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

            # 转换数据结构以匹配前端期望的格式
            metadata = result.get("metadata", {})
            documents = result.get("documents", [])
            loading_info = metadata.get("loading", {})

            # 构建前端期望的 metadata 格式
            transformed_metadata = {
                "file_id": metadata.get("doc_id", ""),  # doc_id 对应前端的 file_id
                "file_name": metadata.get("doc_name", ""),  # doc_name 对应前端的 file_name
                "file_type": metadata.get("doc_category", ""),  # doc_category 对应前端的 file_type
                "file_size": metadata.get("doc_size"),  # doc_size 对应前端的 file_size
                "loader_name": loading_info.get("loading_name", ""),  # loading_name 对应前端的 loader_name
                "total_documents": len(documents),  # 从 documents 数组长度计算
                "load_duration": loading_info.get("loading_duration", 0.0),  # loading_duration 对应前端的 load_duration
                "timestamp": metadata.get("timestamp", ""),  # timestamp 保持不变
                "loader_params": loading_info.get("loading_params", {}),  # loading_params 对应前端的 loader_params
            }

            # 构建转换后的返回数据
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
        logger.error(f"文档加载失败: {str(e)}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"文档加载失败: {str(e)}")


@router.post("/stream", summary="流式加载文档（SSE）")
async def stream_load_document(
    file: UploadFile = File(..., description="上传的文件"),
    loader_id: str = Form(..., description="加载器ID"),
    loader_params: str = Form(None, description="加载器参数（JSON字符串）"),
    http_request: Request = None,
    session: AsyncSession = Depends(get_session),
    batch_size: int = Form(10, description="每批返回的文档数量"),
):
    """
    流式加载文档（使用 SSE 返回进度和结果）

    流程：
    1. 接收上传的文件并保存
    2. 异步处理文档，通过 SSE 流式返回：
       - progress: 进度更新（0-100）
       - document_batch: 文档批次
       - done: 完成信号
       - error: 错误信息

    SSE 事件格式：
    - data: {"type": "progress", "value": 50, "message": "处理中..."}
    - data: {"type": "document_batch", "documents": [...], "batch_index": 0}
    - data: {"type": "done", "metadata": {...}, "total_documents": 100}
    - data: {"type": "error", "message": "错误信息"}
    """
    async def event_generator():
        temp_file_path = None
        try:
            # 1. 保存上传的文件
            ORIGINAL_DOCUMENT_DIR.mkdir(parents=True, exist_ok=True)

            original_filename = file.filename or "unknown"
            safe_filename = Path(original_filename).name
            temp_file_path = ORIGINAL_DOCUMENT_DIR / safe_filename

            # 流式读取文件（支持大文件）
            content = await file.read()
            file_size = len(content)
            with open(temp_file_path, "wb") as f:
                f.write(content)

            file_extension = Path(file.filename or "").suffix.lower().lstrip(".")

            # 2. 解析参数
            loader_params_dict = None
            if loader_params:
                try:
                    loader_params_dict = json.loads(loader_params)
                except json.JSONDecodeError as e:
                    yield f"data: {json.dumps({'type': 'error', 'message': f'参数格式错误: {str(e)}'})}\n\n"
                    return

            # 3. 发送开始事件
            yield f"data: {json.dumps({'type': 'progress', 'value': 0, 'message': '开始加载文档...'})}\n\n"

            # 4. 调用流式加载服务
            sync_db = get_sync_db()
            try:
                loading_service = LoadingService()

                # 定义进度回调
                def progress_callback(value: int, message: str):
                    return json.dumps({"type": "progress", "value": value, "message": message})

                # 流式处理文档
                async for event in loading_service.load_document_stream(
                    file_path=temp_file_path,
                    loader_id=loader_id,
                    loader_params=loader_params_dict,
                    file_size=file_size,
                    file_extension=file_extension,
                    db=sync_db,
                    batch_size=batch_size,
                    progress_callback=progress_callback
                ):
                    if http_request and await http_request.is_disconnected():
                        logger.info("SSE client disconnected, stop load_document stream")
                        break
                    yield f"data: {event}\n\n"
                    # 确保数据立即发送
                    await asyncio.sleep(0)

            finally:
                sync_db.close()

        except Exception as e:
            logger.error(f"流式文档加载失败: {str(e)}", exc_info=True)
            yield f"data: {json.dumps({'type': 'error', 'message': str(e)})}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",  # 禁用 Nginx 缓冲
        }
    )
