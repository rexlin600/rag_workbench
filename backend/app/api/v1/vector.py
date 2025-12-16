"""
向量存储 API 路由
"""
from typing import Dict, Any
from fastapi import APIRouter, HTTPException, Body, Query
from app.config import VECTOR_COLLECTION_DIR
from app.utils.file_utils import get_file_list

router = APIRouter()


@router.post("/vector/store")
async def store_vectors(data: Dict[str, Any] = Body(...)):
    """向量存储"""
    return {"success": False, "message": "功能待实现"}


@router.get("/vector/collections")
async def get_vector_collections(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=1000)
):
    """获取向量集合列表（分页）"""
    try:
        return get_file_list(VECTOR_COLLECTION_DIR, "*.json", page, page_size)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

