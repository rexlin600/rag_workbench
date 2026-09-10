"""
集合文档加工 API 路由
提供集合创建（文档加工）的 RESTful API 接口
"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from rag_workbench.core.database import get_session
from rag_workbench.core.logger import setup_logger
from rag_workbench.schemas.configuration.req.collection_req import CollectionCreate
from rag_workbench.studio.services.pipeline.collection_pipeline_service import CollectionService

logger = setup_logger(__name__)

router = APIRouter(prefix="/collections-func", tags=["集合文档加工"])


@router.post("/{provider}/{vector_db_name}", summary="新增集合")
async def create_collection(
    provider: str,
    vector_db_name: str,
    data: CollectionCreate,
    session: AsyncSession = Depends(get_session)
):
    """
    在指定向量数据库中新增一个集合（文档加工）

    Args:
        provider: 向量数据库提供商
        vector_db_name: 向量数据库名称
        data: 集合创建参数
        session: 数据库会话（依赖注入）

    Returns:
        包含集合创建结果的响应
    """
    try:
        service = CollectionService(session)
        # 从 parameters 中提取 index_type
        data.parameters.get("index_type") if data.parameters else None
        result = await service.create_collection(provider, vector_db_name, data)
        return {"success": True, "data": result, "message": "集合创建成功"}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from None
    except Exception as e:
        logger.error("创建集合失败 错误=%s", e)
        raise HTTPException(status_code=500, detail=f"创建失败: {str(e)}") from None
