"""
文档嵌入 API 路由
提供文档向量嵌入的 RESTful API 接口
"""

import asyncio
from typing import Optional

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

from rag_workbench.core.database import get_session, get_sync_db
from rag_workbench.core.logger import setup_logger
from rag_workbench.studio.services.pipeline.embed_pipeline_service import EmbeddingDocumentService

logger = setup_logger(__name__)

router = APIRouter(prefix="/embed-document", tags=["文档嵌入"])


@router.post("/start", summary="开始向量嵌入")
async def start_embed_document(
    source_type: str = Form(..., description="源类型：'loaded' 表示已加载文档，'chunked' 表示已切块文档"),
    source_id: str = Form(..., description="源ID：对于 loaded 类型是 file_id，对于 chunked 类型是 chunk_file_id"),
    provider: str = Form(..., description="嵌入模型提供商"),
    model_name: str = Form(..., description="嵌入模型名称"),
    dimension: Optional[int] = Form(None, description="向量维度（可选，默认使用模型配置中的第一个维度值）"),
    max_input_length: Optional[int] = Form(None, description="最大输入长度（可选，不得超过数据库中的值）"),
    session: AsyncSession = Depends(get_session),
):
    """
    开始对已加载或已切块的文档进行向量嵌入

    Args:
        source_type: 源类型，必须是 "loaded" 或 "chunked"
        source_id: 源ID
        provider: 嵌入模型提供商
        model_name: 嵌入模型名称
        dimension: 向量维度（可选）
        max_input_length: 最大输入长度（可选）
        session: 数据库会话（依赖注入）

    Returns:
        包含嵌入结果的响应
    """
    try:
        if source_type not in ["loaded", "chunked"]:
            raise HTTPException(
                status_code=400,
                detail=f"源类型必须是 'loaded' 或 'chunked'，当前值为: {source_type}",
            )

        sync_db = get_sync_db()
        try:
            embedding_service = EmbeddingDocumentService()
            result = await asyncio.to_thread(
                embedding_service.embed_document,
                source_type=source_type,
                source_id=source_id,
                provider=provider,
                model_name=model_name,
                dimension=dimension,
                max_input_length=max_input_length,
                db=sync_db,
            )

            if not result.get("success", False):
                raise HTTPException(
                    status_code=500, detail=result.get("message", "文档嵌入失败")
                )

            return {"success": True, "data": result}
        finally:
            sync_db.close()

    except ValueError as e:
        logger.error("[文档嵌入] 嵌入失败 错误=%s", e)
        raise HTTPException(status_code=404, detail=str(e)) from None
    except HTTPException:
        raise
    except Exception as e:
        logger.error("[文档嵌入] 嵌入失败 错误=%s", e, exc_info=True)
        raise HTTPException(status_code=500, detail=f"文档嵌入失败: {str(e)}") from None


@router.post("/stream", summary="开始向量嵌入（流式进度）")
async def stream_embed_document(
    source_type: str = Form(..., description="源类型：'loaded' 表示已加载文档，'chunked' 表示已切块文档"),
    source_id: str = Form(..., description="源ID：对于 loaded 类型是 file_id，对于 chunked 类型是 chunk_file_id"),
    provider: str = Form(..., description="嵌入模型提供商"),
    model_name: str = Form(..., description="嵌入模型名称"),
    dimension: Optional[int] = Form(None, description="向量维度（可选）"),
    max_input_length: Optional[int] = Form(None, description="最大输入长度（可选）"),
    http_request: Request = None,
    session: AsyncSession = Depends(get_session),
):
    """提交后台嵌入任务并观看进度。断开连接不会取消任务。"""
    if source_type not in ["loaded", "chunked"]:
        raise HTTPException(
            status_code=400,
            detail=f"源类型必须是 'loaded' 或 'chunked'，当前值为: {source_type}",
        )

    from rag_workbench.studio.routers.pipeline.pipeline_job_router import stream_job_response
    from rag_workbench.studio.services.pipeline.pipeline_job_manager import get_pipeline_job_manager

    job = get_pipeline_job_manager().submit(
        "embed",
        {
            "source_type": source_type,
            "source_id": source_id,
            "provider": provider,
            "model_name": model_name,
            "dimension": dimension,
            "max_input_length": max_input_length,
        },
        label=f"{source_type}:{source_id}",
    )
    return stream_job_response(job.id, http_request, include_snapshot=False)


