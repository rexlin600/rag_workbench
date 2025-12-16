"""
相似度检索 API 路由
"""
from typing import Dict, Any
from fastapi import APIRouter, HTTPException, Body

router = APIRouter()


@router.post("/retrieval/search")
async def search_vectors(data: Dict[str, Any] = Body(...)):
    """相似度检索"""
    return {"success": False, "message": "功能待实现"}

