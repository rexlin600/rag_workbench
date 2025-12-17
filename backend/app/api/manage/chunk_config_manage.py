"""
文档分块策略配置管理 API
提供策略列表查询和启用/禁用功能
"""

from typing import Dict, Any
from fastapi import APIRouter, HTTPException, Body, Query, Depends
from sqlalchemy.orm import Session
from app.config import get_db
from app.services.manage.chunk_config_service import ChunkConfigService

router = APIRouter()


@router.get("/manage/chunk-config/strategies")
async def get_strategies_by_category(
    include_disabled: bool = Query(False, alias="include_disabled"),
    db: Session = Depends(get_db),
):
    """
    获取按分类分组的策略列表

    返回格式：
    {
        "chunking_strategies": [
            {
                "id": "strategy_code",
                "name": "strategy_code",
                "display_name": "...",
                "description": "...",
                "category": "basic|precise_control|experimental",
                "use_cases": [...],
                "parameters": [...],
                "enable": true/false
            }
        ]
    }
    """
    try:
        service = ChunkConfigService(db)
        result = service.get_strategies_by_category(include_disabled)
        return {"success": True, "data": result}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/manage/chunk-config/strategies/{strategy_code}/toggle")
async def toggle_strategy(
    strategy_code: str,
    enable: bool = Body(..., embed=True),
    db: Session = Depends(get_db),
):
    """启用/禁用文档分块策略"""
    try:
        service = ChunkConfigService(db)
        strategy = service.toggle_strategy_enable(strategy_code, enable)
        return {"success": True, "data": strategy}
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
