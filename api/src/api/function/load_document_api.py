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

from src.core.database import get_session
from src.services.function.load_document_service import LoadingService
from src.core.config import DATABASE_URL, LOAD_DIR, ORIGINAL_DOCUMENT_DIR
from src.core.logger import setup_logger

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
        _SyncSessionLocal = sessionmaker(bind=_sync_engine, autocommit=False, autoflush=False)

    return _SyncSessionLocal()


@router.post("/start", summary="开始加载文档")
async def start_load_document(
    file: UploadFile = File(..., description="上传的文件"),
    loader_id: str = Form(..., description="加载器ID"),
    loader_params: str = Form(None, description="加载器参数（JSON字符串）"),
    session: AsyncSession = Depends(get_session),
):
    """
    开始加载文档

    流程：
    1. 接收上传的文件
    2. 将文件保存到临时目录
    3. 解析加载器参数（JSON格式）
    4. 调用加载服务进行文档加载
    5. 返回加载结果（包含文件ID、文档数量等信息）

    Args:
        file: 上传的文件
        loader_id: 加载器ID（对应 document_loaders 表的 loader_code）
        loader_params: 加载器参数（JSON字符串，可选）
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
                    "timestamp": "时间戳",
                    "total_documents": 文档数量,
                    "load_duration": 加载耗时（秒）
                }
            }
        }
    """
    temp_file_path = None
    try:
        # 1. 保存上传的文件到 original_document 目录（不删除，保持原始文件名）
        # 确保目录存在
        ORIGINAL_DOCUMENT_DIR.mkdir(parents=True, exist_ok=True)

        # 使用原始文件名（不添加时间戳，以便再次加载时能找到文件）
        original_filename = file.filename or "unknown"
        # 处理文件名中的路径分隔符，确保安全
        safe_filename = Path(original_filename).name
        temp_file_path = ORIGINAL_DOCUMENT_DIR / safe_filename

        # 读取并保存文件内容
        content = await file.read()
        file_size = len(content)
        with open(temp_file_path, "wb") as f:
            f.write(content)

        logger.info(
            f"文件上传成功: filename={file.filename}, "
            f"size={file_size} bytes, saved_path={temp_file_path}"
        )
        
        # 获取文件扩展名，用于确定文件类型
        file_extension = Path(file.filename or "").suffix.lower().lstrip(".")

        # 2. 解析JSON参数
        loader_params_dict = None
        if loader_params:
            try:
                loader_params_dict = json.loads(loader_params)
                logger.info(f"解析加载器参数: {loader_params_dict}")
            except json.JSONDecodeError as e:
                logger.error(f"加载器参数JSON解析失败: {str(e)}")
                raise HTTPException(status_code=400, detail=f"加载器参数格式错误: {str(e)}")

        # 3. 调用加载服务
        # 注意：LoadingService 使用的是同步 Session
        sync_db = get_sync_db()
        try:
            loading_service = LoadingService()
            result = loading_service.load_document(
                file_path=temp_file_path,
                loader_id=loader_id,
                loader_params=loader_params_dict,
                file_size=file_size,
                file_extension=file_extension,
                db=sync_db,
            )

            if not result.get("success", False):
                raise HTTPException(status_code=500, detail=result.get("message", "文档加载失败"))

            # 转换数据结构以匹配前端期望的格式
            metadata = result.get("metadata", {})
            documents = result.get("documents", [])
            loading_info = metadata.get("loading", {})
            
            # 构建前端期望的 metadata 格式
            transformed_metadata = {
                "file_id": metadata.get("doc_id", ""),  # doc_id 对应前端的 file_id
                "file_name": metadata.get("doc_name", ""),  # doc_name 对应前端的 file_name
                "file_type": metadata.get("doc_category", ""),  # doc_category 对应前端的 file_type
                "file_size": metadata.get("doc_size"),  # doc_size 对应前端的 file_size
                "loader_name": loading_info.get("loading_name", ""),  # loading_name 对应前端的 loader_name
                "total_documents": len(documents),  # 从 documents 数组长度计算
                "load_duration": loading_info.get("loading_duration", 0.0),  # loading_duration 对应前端的 load_duration
                "timestamp": metadata.get("timestamp", ""),  # timestamp 保持不变
                "loader_params": loading_info.get("loading_params", {}),  # loading_params 对应前端的 loader_params
            }
            
            # 构建转换后的返回数据
            transformed_result = {
                "metadata": transformed_metadata,
                "documents": documents,
            }
            
            logger.info(
                f"文档加载成功: file_id={transformed_metadata.get('file_id')}, "
                f"total_documents={transformed_metadata.get('total_documents')}"
            )

            # 文件已保存到 original_document 目录，不删除
            logger.info(f"源文件已保存: {temp_file_path}")

            return {"success": True, "data": transformed_result}
        finally:
            sync_db.close()

    except HTTPException:
        # 文件已保存到 original_document 目录，不删除
        if temp_file_path:
            logger.info(f"异常时源文件已保存: {temp_file_path}")
        raise
    except Exception as e:
        logger.error(f"文档加载失败: {str(e)}", exc_info=True)
        # 文件已保存到 original_document 目录，不删除
        if temp_file_path:
            logger.info(f"异常时源文件已保存: {temp_file_path}")
        raise HTTPException(status_code=500, detail=f"文档加载失败: {str(e)}")
