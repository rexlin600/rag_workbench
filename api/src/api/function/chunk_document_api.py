"""
文档切块 API 路由
提供文档切块的 RESTful API 接口
"""

import json
from typing import Optional, Dict, Any

from fastapi import APIRouter, Depends, HTTPException, Form
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy import create_engine

from src.core.database import get_session
from src.services.function.chunk_document_service import ChunkDocumentService
from src.core.config import DATABASE_URL
from src.core.logger import setup_logger

logger = setup_logger(__name__)

router = APIRouter(prefix="/chunk-document", tags=["文档切块"])

# 创建同步数据库引擎（用于调用同步服务）
_sync_engine = None
_SyncSessionLocal = None


def get_sync_db() -> Session:
    """
    获取同步数据库会话（用于调用同步服务）

    Returns:
        Session: 同步数据库会话
    """
    global _sync_engine, _SyncSessionLocal

    if _sync_engine is None:
        # 将异步数据库URL转换为同步URL
        sync_db_url = DATABASE_URL.replace("mysql+aiomysql://", "mysql+pymysql://")
        _sync_engine = create_engine(
            sync_db_url,
            pool_pre_ping=True,
            pool_size=5,
            max_overflow=10,
            pool_recycle=3600,
        )
        _SyncSessionLocal = sessionmaker(
            bind=_sync_engine, autocommit=False, autoflush=False
        )

    return _SyncSessionLocal()


@router.post("/start", summary="开始切块文档")
async def start_chunk_document(
    file_id: str = Form(..., description="已加载文档的文件ID"),
    chunk_strategy: str = Form(..., description="切块策略代码"),
    chunk_strategy_params: str = Form(None, description="切块策略参数（JSON字符串）"),
    session: AsyncSession = Depends(get_session),
):
    """
    开始对已加载的文档进行切块处理

    流程：
    1. 接收已加载文档的文件ID
    2. 解析切块策略参数（JSON格式）
    3. 调用切块服务进行文档切块
    4. 返回切块结果（包含切块文件ID、切块数量等信息）

    Args:
        file_id: 已加载文档的文件ID（UUID，无横线）
        chunk_strategy: 切块策略代码（对应 chunking_strategies 表的 strategy_code）
        chunk_strategy_params: 切块策略参数（JSON字符串，可选）
        session: 数据库会话（依赖注入）

    Returns:
        包含切块结果的响应：
        {
            "success": true,
            "data": {
                "file_path": "保存的JSON文件路径",
                "filename": "文件名",
                "metadata": {
                    "chunk_file_id": "切块文件ID（UUID）",
                    "file_id": "原始文件ID",
                    "file_name": "原始文件名",
                    "loader_id": "加载器ID",
                    "loader_name": "加载器名称",
                    "chunk_strategy_code": "切块策略代码",
                    "chunk_strategy_name": "切块策略名称",
                    "chunk_strategy_params": {...},
                    "timestamp": "时间戳",
                    "total_documents": 文档数量,
                    "total_chunks": 切块数量,
                    "chunk_duration": 切块耗时（秒）
                },
                "chunks": [...]
            }
        }
    """
    try:
        # 1. 解析JSON参数
        chunk_strategy_params_dict = None
        if chunk_strategy_params:
            try:
                chunk_strategy_params_dict = json.loads(chunk_strategy_params)
                logger.info(f"解析切块策略参数: {chunk_strategy_params_dict}")
            except json.JSONDecodeError as e:
                logger.error(f"切块策略参数JSON解析失败: {str(e)}")
                raise HTTPException(
                    status_code=400, detail=f"切块策略参数格式错误: {str(e)}"
                )

        # 2. 调用切块服务
        # 注意：ChunkDocumentService 使用的是同步 Session
        sync_db = get_sync_db()
        try:
            chunk_service = ChunkDocumentService()
            result = chunk_service.chunk_document(
                file_id=file_id,
                chunk_strategy_code=chunk_strategy,
                chunk_strategy_params=chunk_strategy_params_dict,
                db=sync_db,
            )

            if not result.get("success", False):
                raise HTTPException(
                    status_code=500, detail=result.get("message", "文档切块失败")
                )

            logger.info(
                f"文档切块成功: chunk_file_id={result.get('metadata', {}).get('chunk_file_id')}, "
                f"total_chunks={result.get('metadata', {}).get('total_chunks')}"
            )

            return {"success": True, "data": result}
        finally:
            sync_db.close()

    except ValueError as e:
        logger.error(f"文档切块失败: {str(e)}")
        raise HTTPException(status_code=404, detail=str(e))
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"文档切块失败: {str(e)}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"文档切块失败: {str(e)}")

