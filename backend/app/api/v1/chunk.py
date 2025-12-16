"""
文档分片 API 路由
"""
from typing import Dict, Any
from fastapi import APIRouter, HTTPException, Body, Query
from app.config import CHUNK_DIR
from app.utils.file_utils import get_file_list

router = APIRouter()


@router.post("/chunk/document")
async def chunk_document(data: Dict[str, Any] = Body(...)):
    """文档分片"""
    return {"success": False, "message": "功能待实现"}


@router.get("/chunk/files")
async def get_chunk_files(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=1000)
):
    """获取已分块的文件列表（分页）"""
    try:
        return get_file_list(CHUNK_DIR, "*.json", page, page_size)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

