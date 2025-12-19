"""
文档加载 API 路由
提供文档加载和切块的 RESTful API 接口
"""

import json
import tempfile
from pathlib import Path
from typing import Optional, Dict, Any

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy import create_engine

from app.database.session import get_session
from app.core.function.load_document_service import LoadingService
from app.core.config import DATABASE_URL, LOAD_DIR
from app.utils.logger import setup_logger

logger = setup_logger(__name__)

router = APIRouter(prefix="/load-document", tags=["文档加载"])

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


@router.post("/start", summary="开始加载文档")
async def start_load_document(
    file: UploadFile = File(..., description="上传的文件"),
    loader_id: str = Form(..., description="加载器ID"),
    chunk_strategy: str = Form(..., description="切块策略代码"),
    loader_params: str = Form(None, description="加载器参数（JSON字符串）"),
    chunk_strategy_params: str = Form(None, description="切块策略参数（JSON字符串）"),
    session: AsyncSession = Depends(get_session),
):
    """
    开始加载文档并应用切块策略

    流程：
    1. 接收上传的文件
    2. 将文件保存到临时目录
    3. 解析加载器参数和切块策略参数（JSON格式）
    4. 调用加载服务进行文档加载和切块
    5. 返回加载结果（包含文件ID、切块数量等信息）

    Args:
        file: 上传的文件
        loader_id: 加载器ID（对应 document_loaders 表的 loader_code）
        chunk_strategy: 切块策略代码（对应 chunking_strategies 表的 strategy_code）
        loader_params: 加载器参数（JSON字符串，可选）
        chunk_strategy_params: 切块策略参数（JSON字符串，可选）
        session: 数据库会话（依赖注入）

    Returns:
        包含加载结果的响应：
        {
            "success": true,
            "data": {
                "file_path": "保存的JSON文件路径",
                "filename": "文件名",
                "metadata": {
                    "file_id": "文件ID（UUID）",
                    "file_name": "原始文件名",
                    "loader_id": "加载器ID",
                    "loader_name": "加载器名称",
                    "chunk_strategy_code": "切块策略代码",
                    "chunk_strategy_params": {...},
                    "timestamp": "时间戳",
                    "total_documents": 文档数量,
                    "total_chunks": 切块数量,
                    "load_duration": 加载耗时（秒）
                },
                "chunks": [...]
            }
        }
    """
    temp_file_path = None
    try:
        # 1. 保存上传的文件到临时目录
        file_ext = Path(file.filename).suffix if file.filename else ""
        # 确保目录存在
        LOAD_DIR.mkdir(parents=True, exist_ok=True)
        temp_file = tempfile.NamedTemporaryFile(
            delete=False, suffix=file_ext, dir=str(LOAD_DIR)
        )
        temp_file_path = temp_file.name

        # 读取并保存文件内容
        content = await file.read()
        temp_file.write(content)
        temp_file.close()

        logger.info(
            f"文件上传成功: filename={file.filename}, "
            f"size={len(content)} bytes, temp_path={temp_file_path}"
        )

        # 2. 解析JSON参数
        loader_params_dict = None
        if loader_params:
            try:
                loader_params_dict = json.loads(loader_params)
                logger.info(f"解析加载器参数: {loader_params_dict}")
            except json.JSONDecodeError as e:
                logger.error(f"加载器参数JSON解析失败: {str(e)}")
                raise HTTPException(
                    status_code=400, detail=f"加载器参数格式错误: {str(e)}"
                )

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

        # 3. 调用加载服务
        # 注意：LoadingService 使用的是同步 Session
        sync_db = get_sync_db()
        try:
            loading_service = LoadingService()
            result = loading_service.load_document(
                file_path=temp_file_path,
                loader_id=loader_id,
                chunk_strategy_code=chunk_strategy,
                chunk_strategy_params=chunk_strategy_params_dict,
                loader_params=loader_params_dict,
                db=sync_db,
            )

            if not result.get("success", False):
                raise HTTPException(
                    status_code=500, detail=result.get("message", "文档加载失败")
                )

            logger.info(
                f"文档加载成功: file_id={result.get('metadata', {}).get('file_id')}, "
                f"total_chunks={result.get('metadata', {}).get('total_chunks')}"
            )

            # 文档加载成功后，删除临时上传的源文件
            if temp_file_path and Path(temp_file_path).exists():
                try:
                    Path(temp_file_path).unlink()
                    logger.info(f"已删除临时源文件: {temp_file_path}")
                except Exception as e:
                    logger.warning(
                        f"删除临时源文件失败: {temp_file_path}, 错误: {str(e)}"
                    )

            return {"success": True, "data": result}
        finally:
            sync_db.close()

    except HTTPException:
        # HTTP异常时也尝试删除临时文件
        if temp_file_path and Path(temp_file_path).exists():
            try:
                Path(temp_file_path).unlink()
                logger.info(f"异常时已删除临时源文件: {temp_file_path}")
            except Exception as e:
                logger.warning(f"删除临时源文件失败: {temp_file_path}, 错误: {str(e)}")
        raise
    except Exception as e:
        logger.error(f"文档加载失败: {str(e)}", exc_info=True)
        # 异常时也尝试删除临时文件
        if temp_file_path and Path(temp_file_path).exists():
            try:
                Path(temp_file_path).unlink()
                logger.info(f"异常时已删除临时源文件: {temp_file_path}")
            except Exception as del_error:
                logger.warning(
                    f"删除临时源文件失败: {temp_file_path}, 错误: {str(del_error)}"
                )
        raise HTTPException(status_code=500, detail=f"文档加载失败: {str(e)}")
