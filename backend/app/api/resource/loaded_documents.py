"""
已加载文档管理 API
"""

from typing import Dict, Any, Optional
from fastapi import APIRouter, HTTPException, Query, Depends
from sqlalchemy.orm import Session
from app.config import get_db
from app.utils.logger import setup_logger

logger = setup_logger(__name__)

router = APIRouter()


@router.get("/load/files")
async def get_loaded_documents(
    # TODO: 定义查询参数（如分页、过滤等）
    db: Session = Depends(get_db),
):
    """
    获取已加载文档列表

    TODO: 实现已加载文档列表查询
    """
    try:
        # TODO: 实现查询逻辑
        pass
    except Exception as e:
        logger.error(f"获取已加载文档列表失败: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))
