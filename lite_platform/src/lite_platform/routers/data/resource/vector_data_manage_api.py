"""
向量数据管理 API 路由
提供向量数据的查询、详情、删除接口
"""

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from lite_platform.core.database import get_session
from lite_platform.core.logging import setup_logger
from lite_platform.schemas.datahub.resource.req.vector_data_req import VectorDataDeleteRequest
from lite_platform.schemas.datahub.resource.resp.vector_data_resp import (
    VectorDataListResponse,
    VectorDataQueryResult,
)
from lite_platform.services.datahub.services.vector_data_manage_service import VectorDataManageService
from lite_platform.core.api_logger.api_logger import log_api_call

logger = setup_logger(__name__)

router = APIRouter(prefix="/vector-data", tags=["向量数据管理"])


@router.get("/{provider}/{vector_db_name}/{collection_name}", summary="分页查询向量数据")
@log_api_call
async def query_vectors(
    provider: str,
    vector_db_name: str,
    collection_name: str,
    page: int = Query(1, ge=1, description="页码"),
    page_size: int = Query(20, ge=1, le=1000, description="每页数量"),
    expr: Optional[str] = Query(None, description="过滤表达式，如 'age > 18'"),
    session: AsyncSession = Depends(get_session)
):
    """
    分页查询指定集合中的向量数据

    Args:
        provider: 向量数据库提供商
        vector_db_name: 向量数据库名称
        collection_name: 集合名称
        page: 页码
        page_size: 每页数量
        expr: 过滤表达式（可选）
        session: 数据库会话（依赖注入）
    """
    try:
        service = VectorDataManageService(session)
        result = await service.query_vectors(
            provider, vector_db_name, collection_name, page, page_size, expr
        )
        return {"success": True, "data": result}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except RuntimeError as e:
        error_msg = str(e)
        if "无法连接" in error_msg or "连接失败" in error_msg or "Connection" in error_msg:
            logger.warning(f"[向量数据查询] 向量数据库连接失败 错误={error_msg}")
            raise HTTPException(
                status_code=503,
                detail=f"向量数据库服务不可用: {error_msg}"
            )
        raise HTTPException(status_code=500, detail=f"查询失败: {error_msg}")
    except Exception as e:
        logger.error(f"[向量数据查询] 列表查询失败 错误={str(e)}")
        raise HTTPException(status_code=500, detail=f"查询失败: {str(e)}")


@router.get("/{provider}/{vector_db_name}/{collection_name}/{vector_id}", summary="获取向量数据详情")
@log_api_call
async def get_vector_by_id(
    provider: str,
    vector_db_name: str,
    collection_name: str,
    vector_id: str,
    session: AsyncSession = Depends(get_session)
):
    """
    获取指定向量数据的详细信息

    Args:
        provider: 向量数据库提供商
        vector_db_name: 向量数据库名称
        collection_name: 集合名称
        vector_id: 向量数据ID
        session: 数据库会话（依赖注入）
    """
    try:
        service = VectorDataManageService(session)
        result = await service.get_vector_by_id(
            provider, vector_db_name, collection_name, vector_id
        )
        if not result:
            raise HTTPException(status_code=404, detail=f"向量数据 {vector_id} 不存在")
        return {"success": True, "data": result}
    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except RuntimeError as e:
        error_msg = str(e)
        if "无法连接" in error_msg or "连接失败" in error_msg or "Connection" in error_msg:
            logger.warning(f"[向量数据查询] 向量数据库连接失败 错误={error_msg}")
            raise HTTPException(
                status_code=503,
                detail=f"向量数据库服务不可用: {error_msg}"
            )
        raise HTTPException(status_code=500, detail=f"获取失败: {error_msg}")
    except Exception as e:
        logger.error(f"[向量数据查询] 详情查询失败 错误={str(e)}")
        raise HTTPException(status_code=500, detail=f"获取失败: {str(e)}")


@router.delete("/{provider}/{vector_db_name}/{collection_name}", summary="删除向量数据")
@log_api_call
async def delete_vectors(
    provider: str,
    vector_db_name: str,
    collection_name: str,
    data: VectorDataDeleteRequest,
    session: AsyncSession = Depends(get_session)
):
    """
    批量删除向量数据

    Args:
        provider: 向量数据库提供商
        vector_db_name: 向量数据库名称
        collection_name: 集合名称
        data: 包含待删除向量ID列表的请求体
        session: 数据库会话（依赖注入）
    """
    try:
        service = VectorDataManageService(session)
        count = await service.delete_vectors(
            provider, vector_db_name, collection_name, data.ids
        )
        return {"success": True, "message": f"成功删除 {count} 条向量数据"}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except RuntimeError as e:
        error_msg = str(e)
        if "无法连接" in error_msg or "连接失败" in error_msg or "Connection" in error_msg:
            logger.warning(f"[向量数据删除] 向量数据库连接失败 错误={error_msg}")
            raise HTTPException(
                status_code=503,
                detail=f"向量数据库服务不可用: {error_msg}"
            )
        raise HTTPException(status_code=500, detail=f"删除失败: {error_msg}")
    except Exception as e:
        logger.error(f"[向量数据删除] 删除失败 错误={str(e)}")
        raise HTTPException(status_code=500, detail=f"删除失败: {str(e)}")
