"""
文档嵌入 API 路由
提供文档向量嵌入的 RESTful API 接口
"""

import json
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Form
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy import create_engine

from src.core.database import get_session
from src.services.function.embedding_document_service import EmbeddingDocumentService
from src.core.config import DATABASE_URL
from src.core.logger import setup_logger

logger = setup_logger(__name__)

router = APIRouter(prefix="/embed-document", tags=["文档嵌入"])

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


@router.post("/start", summary="开始向量嵌入")
async def start_embed_document(
    source_type: str = Form(..., description="源类型：'loaded' 表示已加载文档，'chunked' 表示已切块文档"),
    source_id: str = Form(..., description="源ID：对于 loaded 类型是 file_id，对于 chunked 类型是 chunk_file_id"),
    provider: str = Form(..., description="嵌入模型提供商"),
    model_name: str = Form(..., description="嵌入模型名称"),
    dimension: Optional[int] = Form(None, description="向量维度（可选，必须在模型支持的维度列表中选择，默认使用模型配置中的第一个维度值）"),
    max_input_length: Optional[int] = Form(None, description="最大输入长度（可选，整数，默认使用数据库中维护的对应模型的 max_input_length，提供的值不得超过数据库中的值）"),
    session: AsyncSession = Depends(get_session),
):
    """
    开始对已加载或已切块的文档进行向量嵌入

    流程：
    1. 验证源类型和源ID（必须选择 loaded 或 chunked 之一）
    2. 验证嵌入模型是否存在且已启用
    3. 加载源文档数据（已加载文档或已切块文档）
    4. 对文档内容进行向量嵌入
    5. 保存嵌入结果为JSON文件
    6. 返回嵌入结果（包含文件ID、嵌入数量等信息）

    Args:
        source_type: 源类型，必须是 "loaded" 或 "chunked"
        source_id: 源ID
            - 如果 source_type 是 "loaded"，则 source_id 是 file_id（已加载文档的文件ID）
            - 如果 source_type 是 "chunked"，则 source_id 是 chunk_file_id（已切块文档的切块文件ID）
        provider: 嵌入模型提供商（对应 embedding_models 表的 provider 字段）
        model_name: 嵌入模型名称（对应 embedding_models 表的 model_name 字段）
        dimension: 向量维度（可选，如果不提供则使用模型配置中的第一个维度）
        max_input_length: 最大输入长度（可选，整数，默认使用数据库中维护的对应模型的 max_input_length，提供的值不得超过数据库中的值）
        session: 数据库会话（依赖注入）

    Returns:
        包含嵌入结果的响应：
        {
            "success": true,
            "data": {
                "file_path": "保存的JSON文件路径",
                "filename": "文件名",
                "metadata": {
                    "embed_file_id": "嵌入文件ID（UUID）",
                    "source_type": "loaded" 或 "chunked",
                    "file_id": "原始文件ID（如果是 loaded）",
                    "chunk_file_id": "切块文件ID（如果是 chunked）",
                    "embedding_provider": "嵌入模型提供商",
                    "embedding_model_name": "嵌入模型名称",
                    "embedding_model_display_name": "嵌入模型显示名称",
                    "dimension": 向量维度,
                    "max_input_length": 最大输入长度,
                    "timestamp": "时间戳",
                    "total_items": 嵌入数量,
                    "embed_duration": 嵌入耗时（秒）
                },
                "embeddings": [...]
            }
        }
    """
    try:
        # 1. 验证源类型
        if source_type not in ["loaded", "chunked"]:
            raise HTTPException(
                status_code=400,
                detail=f"源类型必须是 'loaded' 或 'chunked'，当前值为: {source_type}",
            )

        # 2. 调用嵌入服务
        # 注意：EmbeddingDocumentService 使用的是同步 Session
        sync_db = get_sync_db()
        try:
            embedding_service = EmbeddingDocumentService()
            result = embedding_service.embed_document(
                source_type=source_type,
                source_id=source_id,
                provider=provider,
                model_name=model_name,
                dimension=dimension,
                max_input_length=max_input_length,
                db=sync_db,
            )

            if not result.get("success", False):
                raise HTTPException(
                    status_code=500, detail=result.get("message", "文档嵌入失败")
                )

            logger.info(
                f"文档嵌入成功: embed_file_id={result.get('metadata', {}).get('embed_file_id')}, "
                f"total_items={result.get('metadata', {}).get('total_items')}"
            )

            return {"success": True, "data": result}
        finally:
            sync_db.close()

    except ValueError as e:
        logger.error(f"文档嵌入失败: {str(e)}")
        raise HTTPException(status_code=404, detail=str(e))
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"文档嵌入失败: {str(e)}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"文档嵌入失败: {str(e)}")
