"""
向量存储 API 路由
提供向量存储的 RESTful API 接口
"""
from typing import Optional

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

from rag_workbench.core.database import get_session, get_sync_db
from rag_workbench.core.logger import setup_logger
from rag_workbench.engine.structured.record_util import parse_json_object
from rag_workbench.studio.services.pipeline.vector_store_pipeline_service import VectorStoreService

logger = setup_logger(__name__)

router = APIRouter(prefix="/vector-store", tags=["向量存储"])


@router.post("/start", summary="开始向量存储")
async def start_vector_store(
    file_path: str = Form(..., description="嵌入文档文件路径"),
    provider: str = Form(..., description="向量数据库提供商"),
    vector_db_name: str = Form(..., description="向量数据库名称"),
    collection_name: str = Form(..., description="Collection 名称"),
    dimension: int = Form(..., description="向量维度"),
    batch_size: Optional[int] = Form(10, description="批量插入大小（默认 10）"),
    field_map: Optional[str] = Form(None, description="列映射 JSON：集合列 → record 键"),
    schema_types: Optional[str] = Form(None, description="集合列类型 JSON，用于入库转换"),
    session: AsyncSession = Depends(get_session),
):
    """
    将嵌入文档批量存储到向量数据库的指定 Collection

    Args:
        file_path: 嵌入文档文件的完整路径（从嵌入文档列表 API 返回）
        provider: 向量数据库提供商（如 "milvus"）
        vector_db_name: 向量数据库名称（如 "milvus_lite"）
        collection_name: Collection 名称（必须已存在）
        dimension: 向量维度（必须与嵌入文档的维度一致）
        batch_size: 批量插入大小（可选，默认 10）
        session: 数据库会话（异步）

    Returns:
        包含存储结果的响应
    """
    try:
        if batch_size is not None and batch_size <= 0:
            raise HTTPException(status_code=400, detail="batch_size 必须大于 0")

        if dimension <= 0:
            raise HTTPException(status_code=400, detail="dimension 必须大于 0")

        try:
            parsed_field_map = parse_json_object(field_map, "field_map")
            parsed_schema_types = parse_json_object(schema_types, "schema_types")
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        sync_db = get_sync_db()
        try:
            service = VectorStoreService()
            result = service.store_vectors(
                file_path=file_path,
                provider=provider,
                vector_db_name=vector_db_name,
                collection_name=collection_name,
                dimension=dimension,
                batch_size=batch_size,
                db=sync_db,
                field_map=parsed_field_map or None,
                schema_types=parsed_schema_types or None,
            )

            if not result.get("success", False):
                raise HTTPException(
                    status_code=500,
                    detail=result.get("message", "向量存储失败")
                )

            return {"success": True, "data": result}

        finally:
            sync_db.close()

    except ValueError as e:
        logger.error("[向量存储] 参数错误 错误=%s", e)
        raise HTTPException(status_code=404, detail=str(e)) from None
    except HTTPException:
        raise
    except Exception as e:
        logger.error("[向量存储] 存储失败 错误=%s", e, exc_info=True)
        raise HTTPException(status_code=500, detail=f"向量存储失败: {str(e)}") from None


@router.post("/stream", summary="开始向量存储（SSE 流式进度）")
async def stream_vector_store(
    file_path: str = Form(..., description="嵌入文档文件路径"),
    provider: str = Form(..., description="向量数据库提供商"),
    vector_db_name: str = Form(..., description="向量数据库名称"),
    collection_name: str = Form(..., description="Collection 名称"),
    dimension: int = Form(..., description="向量维度"),
    batch_size: Optional[int] = Form(10, description="批量插入大小（默认 10）"),
    field_map: Optional[str] = Form(None, description="列映射 JSON：集合列 → record 键"),
    schema_types: Optional[str] = Form(None, description="集合列类型 JSON，用于入库转换"),
    http_request: Request = None,
    session: AsyncSession = Depends(get_session),
):
    """提交后台写入任务并观看进度。断开连接不会取消任务。"""
    if batch_size is not None and batch_size <= 0:
        raise HTTPException(status_code=400, detail="batch_size 必须大于 0")
    if dimension <= 0:
        raise HTTPException(status_code=400, detail="dimension 必须大于 0")
    try:
        parsed_field_map = parse_json_object(field_map, "field_map")
        parsed_schema_types = parse_json_object(schema_types, "schema_types")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    from rag_workbench.studio.routers.pipeline.pipeline_job_router import stream_job_response
    from rag_workbench.studio.services.pipeline.pipeline_job_manager import get_pipeline_job_manager

    job = get_pipeline_job_manager().submit(
        "store",
        {
            "file_path": file_path,
            "provider": provider,
            "vector_db_name": vector_db_name,
            "collection_name": collection_name,
            "dimension": dimension,
            "batch_size": batch_size,
            "field_map": parsed_field_map or None,
            "schema_types": parsed_schema_types or None,
        },
        label=collection_name,
    )
    return stream_job_response(job.id, http_request, include_snapshot=False)
