"""
文档加载配置管理 API
提供加载器列表查询和启用/禁用功能
"""

from typing import Dict, Any
from fastapi import APIRouter, HTTPException, Body, Query, Depends
from sqlalchemy.orm import Session
from app.config import get_db
from app.services.manage.load_config_service import LoadConfigService

router = APIRouter()


@router.get("/manage/load-config/loaders")
async def get_loaders_by_file_type(
    include_disabled: bool = Query(False, alias="include_disabled"),
    db: Session = Depends(get_db),
):
    """
    获取按文件类型分组的加载器列表

    返回格式：
    {
        "loaders": [...],  # 扁平化的加载器列表
        "document_loaders": [...],  # 按文件类型分组的加载器
        "text_splitters": []  # 切分器模板（需要从 YAML 补充）
    }
    """
    try:
        service = LoadConfigService(db)
        result = service.get_loaders_by_file_type(include_disabled)
        return {"success": True, "data": result}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/manage/load-config/loaders/{loader_code}/toggle")
async def toggle_loader(
    loader_code: str,
    enable: bool = Body(..., embed=True),
    db: Session = Depends(get_db),
):
    """启用/禁用文档加载器"""
    try:
        service = LoadConfigService(db)
        loader = service.toggle_loader_enable(loader_code, enable)
        return {"success": True, "data": loader}
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
