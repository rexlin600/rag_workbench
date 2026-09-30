"""
集合管理 API 路由
提供向量数据库集合的 CRUD 操作
"""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from rag_workbench.core.database import get_session
from rag_workbench.core.logger import setup_logger
from rag_workbench.core.logger.api_logger import log_api_call
from rag_workbench.schemas.configuration.req.collection_req import CollectionCreate
from rag_workbench.studio.services.pipeline.collection_pipeline_service import CollectionService

logger = setup_logger(__name__)

router = APIRouter(prefix="/collections", tags=["集合管理"])


@router.get("/{provider}/{vector_db_name}", summary="分页查询集合列表")
@log_api_call
async def list_collections(
    provider: str,
    vector_db_name: str,
    page: int = Query(1, ge=1, description="页码"),
    page_size: int = Query(20, ge=1, le=1000, description="每页数量"),
    include_stats: bool = Query(False, description="是否拉取每个集合的文档数，管理页才需要"),
    exclude_graph_derived: bool = Query(
        False,
        description="排除图谱流程自动创建的 {graph_id}_graphrag 摘要集合（知识库选择场景用；管理页保持全量）",
    ),
    session: AsyncSession = Depends(get_session)
):
    """
    分页查询指定向量数据库中的集合列表

    Args:
        provider: 向量数据库提供商
        vector_db_name: 向量数据库名称
        page: 页码
        page_size: 每页数量
        include_stats: 是否拉取每个集合的文档数
        exclude_graph_derived: 是否排除图谱摘要集合
        session: 数据库会话（依赖注入）
    """
    try:
        service = CollectionService(session)
        result = await service.list_collections(
            provider, vector_db_name, page, page_size,
            include_stats=include_stats,
            exclude_graph_derived=exclude_graph_derived,
        )
        return {"success": True, "data": result}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from None
    except Exception as e:
        error_msg = str(e)
        # 连接类错误返回空列表而非报错
        connection_keywords = [
            "无法连接", "连接失败", "Connection", "Inexistent",
            "connect", "timeout", "refused", "unreachable",
        ]
        is_connection_error = any(kw.lower() in error_msg.lower() for kw in connection_keywords)
        if is_connection_error:
            logger.warning("[集合查询] 向量数据库不可用 已返回空列表 错误=%s", error_msg)
            return {
                "success": True,
                "data": {
                    "items": [],
                    "pagination": {"page": page, "page_size": page_size, "total": 0, "total_pages": 0},
                },
            }
        logger.error("[集合查询] 列表查询失败 错误=%s", error_msg)
        raise HTTPException(status_code=500, detail=f"查询失败: {error_msg}") from None


@router.get("/{provider}/{vector_db_name}/{name}", summary="获取集合详情")
@log_api_call
async def get_collection(
    provider: str,
    vector_db_name: str,
    name: str,
    session: AsyncSession = Depends(get_session)
):
    """
    获取指定集合的详细信息

    Args:
        provider: 向量数据库提供商
        vector_db_name: 向量数据库名称
        name: 集合名称
        session: 数据库会话（依赖注入）
    """
    try:
        service = CollectionService(session)
        result = await service.get_collection(provider, vector_db_name, name)
        if not result:
            raise HTTPException(status_code=404, detail=f"集合 {name} 不存在")
        return {"success": True, "data": result}
    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from None
    except RuntimeError as e:
        error_msg = str(e)
        if "无法连接" in error_msg or "连接失败" in error_msg or "Connection" in error_msg:
            logger.warning("[集合查询] 向量数据库连接失败 错误=%s", error_msg)
            raise HTTPException(
                status_code=503,
                detail=f"向量数据库服务不可用: {error_msg}"
            ) from None
        raise HTTPException(status_code=500, detail=f"获取失败: {error_msg}") from None
    except Exception as e:
        logger.error("[集合查询] 详情查询失败 错误=%s", e)
        raise HTTPException(status_code=500, detail=f"获取失败: {str(e)}") from None


@router.post("/{provider}/{vector_db_name}", summary="新增集合")
@log_api_call
async def create_collection(
    provider: str,
    vector_db_name: str,
    data: CollectionCreate,
    session: AsyncSession = Depends(get_session)
):
    """
    创建新的集合

    Args:
        provider: 向量数据库提供商
        vector_db_name: 向量数据库名称
        data: 集合创建参数
        session: 数据库会话（依赖注入）
    """
    try:
        service = CollectionService(session)
        result = await service.create_collection(provider, vector_db_name, data)
        return {"success": True, "data": result}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from None
    except RuntimeError as e:
        error_msg = str(e)
        if "无法连接" in error_msg or "连接失败" in error_msg or "Connection" in error_msg:
            logger.warning("[集合创建] 向量数据库连接失败 错误=%s", error_msg)
            raise HTTPException(
                status_code=503,
                detail=f"向量数据库服务不可用: {error_msg}"
            ) from None
        raise HTTPException(status_code=500, detail=f"创建失败: {error_msg}") from None
    except Exception as e:
        logger.error("[集合创建] 创建失败 错误=%s", e)
        raise HTTPException(status_code=500, detail=f"创建失败: {str(e)}") from None


@router.delete("/{provider}/{vector_db_name}/{name}", summary="删除集合")
@log_api_call
async def delete_collection(
    provider: str,
    vector_db_name: str,
    name: str,
    session: AsyncSession = Depends(get_session)
):
    """
    删除指定的集合

    Args:
        provider: 向量数据库提供商
        vector_db_name: 向量数据库名称
        name: 集合名称
        session: 数据库会话（依赖注入）
    """
    try:
        service = CollectionService(session)
        success = await service.delete_collection(provider, vector_db_name, name)
        if not success:
            raise HTTPException(status_code=404, detail=f"集合 {name} 不存在或删除失败")
        return {"success": True, "message": "集合删除成功"}
    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from None
    except RuntimeError as e:
        error_msg = str(e)
        if "无法连接" in error_msg or "连接失败" in error_msg or "Connection" in error_msg:
            logger.warning("[集合删除] 向量数据库连接失败 错误=%s", error_msg)
            raise HTTPException(
                status_code=503,
                detail=f"向量数据库服务不可用: {error_msg}"
            ) from None
        raise HTTPException(status_code=500, detail=f"删除失败: {error_msg}") from None
    except Exception as e:
        logger.error("[集合删除] 删除失败 错误=%s", e)
        raise HTTPException(status_code=500, detail=f"删除失败: {str(e)}") from None
