from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from typing import Optional
from src.core.database import get_session
from src.core.logging import setup_logger
from src.schemas.document.vector_data import (
    VectorDataListResponse,
    VectorDataQueryResult,
    VectorDataDeleteRequest,
    VectorSearchRequest,
    VectorSearchResponseData,
    VectorSearchResultItem,
)
from src.services.resource.vector_data_manage_service import VectorDataManageService
from src.services.workflow.similarity_search_service import SimilaritySearchService
from src.core.api_logger import log_api_call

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
        # 连接错误返回 503 Service Unavailable
        error_msg = str(e)
        if "无法连接" in error_msg or "连接失败" in error_msg or "Connection" in error_msg:
            logger.warning(f"向量数据库连接失败: {error_msg}")
            raise HTTPException(
                status_code=503,
                detail=f"向量数据库服务不可用: {error_msg}"
            )
        raise HTTPException(status_code=500, detail=f"查询失败: {error_msg}")
    except Exception as e:
        logger.error(f"查询向量数据失败: {str(e)}")
        raise HTTPException(status_code=500, detail=f"查询失败: {str(e)}")


@router.get("/{provider}/{vector_db_name}/{collection_name}/{vector_id}", summary="获取向量数据详情")
@log_api_call
async def get_vector_by_id(
    provider: str,
    vector_db_name: str,
    collection_name: str,
    vector_id: str,  # 改为字符串类型
    session: AsyncSession = Depends(get_session)
):
    """
    获取指定向量数据的详细信息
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
        # 连接错误返回 503 Service Unavailable
        error_msg = str(e)
        if "无法连接" in error_msg or "连接失败" in error_msg or "Connection" in error_msg:
            logger.warning(f"向量数据库连接失败: {error_msg}")
            raise HTTPException(
                status_code=503,
                detail=f"向量数据库服务不可用: {error_msg}"
            )
        raise HTTPException(status_code=500, detail=f"获取失败: {error_msg}")
    except Exception as e:
        logger.error(f"获取向量数据详情失败: {str(e)}")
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
        # 连接错误返回 503 Service Unavailable
        error_msg = str(e)
        if "无法连接" in error_msg or "连接失败" in error_msg or "Connection" in error_msg:
            logger.warning(f"向量数据库连接失败: {error_msg}")
            raise HTTPException(
                status_code=503,
                detail=f"向量数据库服务不可用: {error_msg}"
            )
        raise HTTPException(status_code=500, detail=f"删除失败: {error_msg}")
    except Exception as e:
        logger.error(f"删除向量数据失败: {str(e)}")
        raise HTTPException(status_code=500, detail=f"删除失败: {str(e)}")


@router.post("/{provider}/{vector_db_name}/{collection_name}/search", summary="向量相似度检索（支持多种查询模式）")
@log_api_call
async def similarity_search(
    provider: str,
    vector_db_name: str,
    collection_name: str,
    data: VectorSearchRequest,
    session: AsyncSession = Depends(get_session)
):
    """
    向量相似度检索（支持多种查询模式）

    支持三种查询方式：
    1. 直接提供 query_vector 进行向量检索
    2. 提供 entity_id，先查询该实体的向量，然后使用该向量进行检索
    3. 提供 query_text，先转换为向量，然后进行检索（需提供 embedding_provider 和 embedding_model）

    注意：此端点仅用于向量检索，不支持 Rerank。如需 Rerank 功能，请使用 /api/v1/similarity-search
    """
    try:
        service = SimilaritySearchService(session)

        # 确定查询向量
        query_vector = data.query_vector

        # 如果提供了 entity_id，先查询该实体的向量
        if data.entity_id:
            logger.info(f"使用实体ID进行检索: {data.entity_id}")
            vector_data_service = VectorDataManageService(session)
            entity_result = await vector_data_service.get_vector_by_id(
                provider=provider,
                vector_db_name=vector_db_name,
                collection_name=collection_name,
                vector_id=data.entity_id
            )

            if not entity_result:
                raise HTTPException(
                    status_code=404,
                    detail=f"实体ID {data.entity_id} 不存在"
                )

            # 使用查询到的向量进行检索
            query_vector = entity_result.vector

            if not query_vector:
                raise HTTPException(
                    status_code=400,
                    detail=f"实体ID {data.entity_id} 没有关联的向量数据"
                )

            logger.info(f"成功获取实体 {data.entity_id} 的向量，维度: {len(query_vector)}")

        # 验证请求参数
        if not query_vector and not data.query_text:
            raise HTTPException(
                status_code=400,
                detail="必须提供 query_vector、entity_id 或 query_text 参数进行向量检索"
            )

        # 如果使用 query_text，验证 embedding 参数
        if data.query_text and (not data.embedding_provider or not data.embedding_model):
            raise HTTPException(
                status_code=400,
                detail="使用 query_text 时必须提供 embedding_provider 和 embedding_model 参数"
            )

        # 执行向量检索（不启用 Rerank）
        result = await service.search(
            provider=provider,
            vector_db_name=vector_db_name,
            collection_name=collection_name,
            query_text=data.query_text or "",
            embedding_provider=data.embedding_provider or "",
            embedding_model=data.embedding_model or "",
            dimension=data.dimension,
            top_k=data.top_k,
            filter_expression=data.filter_expression,
            metric_type=data.metric_type,
            search_params=data.search_params,
            output_fields=data.output_fields,
            partition_names=data.partition_names,
            consistency_level=data.consistency_level,
            timeout=data.timeout,
            offset=data.offset,
            threshold=data.threshold,
            threshold_type=data.threshold_type,
            # 不启用 Rerank
            rerank_provider=None,
            rerank_model=None,
            recall_top_k=None,
            rerank_top_n=None,
            # 提供查询向量（如果有）
            provided_query_vector=query_vector,
        )

        # 转换结果为 API 响应格式
        results = [
            VectorSearchResultItem(
                id=r.id,
                content=r.content,
                vector=r.vector,
                metadata=r.metadata,
                custom_fields=r.custom_fields,
                score=r.score,
                raw_score=getattr(r, 'raw_score', None),
                rank=r.rank
            )
            for r in result.results
        ]

        response_data = VectorSearchResponseData(
            results=results,
            total=result.total,
            query_vector=getattr(result, 'query_vector', None),
            metric_type=getattr(result, 'metric_type', None),
            vector_db_name=getattr(result, 'vector_db_name', None)
        )

        return {"success": True, "data": response_data}

    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except RuntimeError as e:
        # 连接错误返回 503 Service Unavailable
        error_msg = str(e)
        if "无法连接" in error_msg or "连接失败" in error_msg or "Connection" in error_msg:
            logger.warning(f"向量数据库连接失败: {error_msg}")
            raise HTTPException(
                status_code=503,
                detail=f"向量数据库服务不可用: {error_msg}"
            )
        raise HTTPException(status_code=500, detail=f"检索失败: {error_msg}")
    except Exception as e:
        logger.error(f"向量相似度检索失败: {str(e)}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"检索失败: {str(e)}")

