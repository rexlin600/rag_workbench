"""
集合资源管理 API 路由
"""
import logging
import asyncio
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.encoders import jsonable_encoder
from sqlalchemy.ext.asyncio import AsyncSession

from graphrag_app.core.database import get_session
from graphrag_app.services.configuration.vector_database_crud_service import VectorDatabaseCRUDService
from graphrag_app.engine.search.factory import VectorStoreStrategyFactory
from graphrag_app.utils.parameter_util import parameters_to_dict

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/collections", tags=["集合资源管理"])


@router.get("/{provider}/{vector_db_name}", summary="查询集合列表")
async def list_collections(
    provider: str,
    vector_db_name: str,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    session: AsyncSession = Depends(get_session)
):
    """
    查询指定向量数据库中的集合列表
    """
    try:
        # 1. 获取数据库配置
        svc = VectorDatabaseCRUDService(session)
        db_config = await svc.get_by_provider_and_name(provider, vector_db_name)
        if not db_config:
            raise HTTPException(status_code=404, detail="向量数据库配置不存在")
        
        # 2. 获取策略并查询
        # 注意：此处必须使用 db_config.vector_db_name (如 Milvus/DashVector) 而非提供商名称
        # 且需要将参数列表转换为平铺字典
        provider_config = parameters_to_dict(db_config.parameters)
        strategy = VectorStoreStrategyFactory.get_strategy(
            db_config.vector_db_name, provider_config
        )
        items = await asyncio.to_thread(strategy.list_collections, page, page_size)
        
        return {
            "success": True, 
            "data": {
                "items": jsonable_encoder(items),
                "pagination": {
                    "page": page,
                    "page_size": page_size,
                    "total": len(items),
                    "total_pages": 1
                }
            }
        }
    except Exception as e:
        import traceback
        logger.error(f"查询集合失败详情:\n{traceback.format_exc()}")
        raise HTTPException(status_code=500, detail=f"查询集合失败: {str(e)}")
