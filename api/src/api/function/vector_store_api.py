"""
向量存储 API 路由
提供向量存储的 RESTful API 接口
"""
from typing import Optional

from fastapi import APIRouter, Depends, Form, HTTPException
from sqlalchemy import create_engine
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session, sessionmaker

from src.core.config import DATABASE_URL
from src.core.database import get_session
from src.core.logger import setup_logger
from src.services.function.vector_store_service import VectorStoreService

logger = setup_logger(__name__)

router = APIRouter(prefix="/vector-store", tags=["向量存储"])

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


@router.post("/start", summary="开始向量存储")
async def start_vector_store(
    file_path: str = Form(..., description="嵌入文档文件路径"),
    provider: str = Form(..., description="向量数据库提供商"),
    vector_db_name: str = Form(..., description="向量数据库名称"),
    collection_name: str = Form(..., description="Collection 名称"),
    dimension: int = Form(..., description="向量维度"),
    batch_size: Optional[int] = Form(10, description="批量插入大小（默认 10）"),
    session: AsyncSession = Depends(get_session),
):
    """
    将嵌入文档批量存储到向量数据库的指定 Collection

    流程：
    1. 验证向量数据库配置是否存在且已启用
    2. 通过文件路径直接加载嵌入文档数据
    3. 验证向量维度是否匹配
    4. 使用策略模式批量插入向量到 Collection
    5. 记录存储进度和结果
    6. 保存操作日志到 temp/vector_store_logs/
    7. 返回存储结果（成功数、失败数、耗时等）

    Args:
        file_path: 嵌入文档文件的完整路径（从嵌入文档列表 API 返回）
        provider: 向量数据库提供商（如 "milvus"）
        vector_db_name: 向量数据库名称（如 "milvus_lite"）
        collection_name: Collection 名称（必须已存在）
        dimension: 向量维度（必须与嵌入文档的维度一致）
        batch_size: 批量插入大小（可选，默认 10）
        session: 数据库会话（异步）

    Returns:
        {
            "success": true,
            "data": {
                "store_id": "唯一存储ID",
                "total_vectors": 1000,
                "stored_count": 998,
                "failed_count": 2,
                "duration": 5.23,
                "success_rate": 99.8,
                "batch_count": 10,
                "log_file": "/path/to/log.jsonl"
            }
        }

    Raises:
        HTTPException 404: 向量数据库配置不存在、嵌入文档文件不存在
        HTTPException 500: 向量存储失败
    """
    try:
        # 参数验证
        if batch_size <= 0:
            raise HTTPException(status_code=400, detail="batch_size 必须大于 0")

        if dimension <= 0:
            raise HTTPException(status_code=400, detail="dimension 必须大于 0")

        # 创建同步 DB 会话
        sync_db = get_sync_db()
        try:
            # 调用 Service
            service = VectorStoreService()
            result = service.store_vectors(
                file_path=file_path,
                provider=provider,
                vector_db_name=vector_db_name,
                collection_name=collection_name,
                dimension=dimension,
                batch_size=batch_size,
                db=sync_db,
            )

            if not result.get("success", False):
                raise HTTPException(
                    status_code=500,
                    detail=result.get("message", "向量存储失败")
                )

            logger.info(
                f"向量存储成功: store_id={result.get('store_id')}, "
                f"stored={result.get('stored_count')}/{result.get('total_vectors')}"
            )

            return {"success": True, "data": result}

        finally:
            sync_db.close()

    except ValueError as e:
        logger.error(f"向量存储失败（参数错误）: {str(e)}")
        raise HTTPException(status_code=404, detail=str(e))
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"向量存储失败: {str(e)}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"向量存储失败: {str(e)}")
