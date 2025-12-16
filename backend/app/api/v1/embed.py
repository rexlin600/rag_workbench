"""
文档嵌入 API 路由
"""
from typing import Dict, Any
from fastapi import APIRouter, HTTPException, Body, Query
from app.config import EMBED_DIR
from app.utils.file_utils import get_file_list

router = APIRouter()


@router.post("/embed/generate")
async def generate_embedding(data: Dict[str, Any] = Body(...)):
    """生成嵌入向量"""
    return {"success": False, "message": "功能待实现"}


@router.get("/embed/files")
async def get_embedding_files(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=1000)
):
    """获取已生成的嵌入文件列表（分页）"""
    try:
        return get_file_list(EMBED_DIR, "*.json", page, page_size)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

