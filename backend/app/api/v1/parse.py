"""
文档解析 API 路由
"""
from typing import Dict, Any
from fastapi import APIRouter, HTTPException, Body, UploadFile, File

router = APIRouter()


@router.post("/parse/upload")
async def upload_file_for_parsing(file: UploadFile = File(...)):
    """上传文件用于解析"""
    return {"success": False, "message": "功能待实现"}


@router.post("/parse/document")
async def parse_document(data: Dict[str, Any] = Body(...)):
    """解析文档"""
    return {"success": False, "message": "功能待实现"}

