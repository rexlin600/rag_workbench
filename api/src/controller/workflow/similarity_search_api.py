from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from typing import Union
from src.core.database import get_session
from src.core.logging import setup_logger
from src.schemas.document.vector_data import (
    SimilaritySearchRequest,
    VectorSearchResponseData,
    VectorSearchResultItem,
    RerankSearchResponseData
)
from src.schemas.document.rerank import RerankResponse
from src.services.workflow.similarity_search_service import SimilaritySearchService
from src.core.api_logger import log_api_call

logger = setup_logger(__name__)

router = APIRouter(prefix="/similarity-search", tags=["相似度检索"])


@router.post("", summary="向量相似度检索（支持可选的 Rerank）")
@log_api_call
async def search(
    request: SimilaritySearchRequest,
    session: AsyncSession = Depends(get_session)
):
    """
    向量相似度检索（支持可选的 Rerank）

    该接口执行向量相似度检索，如果提供了 rerank_provider 和 rerank_model 参数，
    则会对检索结果进行 Rerank 重排序。

    Args:
        request: 检索请求参数

    Returns:
        VectorSearchResponseData（不使用 Rerank）或 RerankSearchResponseData（使用 Rerank）
    """
    try:
        service = SimilaritySearchService(session)

        result = await service.search(
            provider=request.provider,
            vector_db_name=request.vector_db_name,
            collection_name=request.collection_name,
            query_text=request.query_text,
            embedding_provider=request.embedding_provider,
            embedding_model=request.embedding_model,
            dimension=request.dimension,
            top_k=request.top_k,
            filter_expression=request.filter_expression,
            metric_type=request.metric_type,
            search_params=request.search_params,
            output_fields=request.output_fields,
            partition_names=request.partition_names,
            consistency_level=request.consistency_level,
            timeout=request.timeout,
            offset=request.offset,
            threshold=request.threshold,
            threshold_type=request.threshold_type,
            # Rerank 参数（可选）
            rerank_provider=request.rerank_provider,
            rerank_model=request.rerank_model,
            recall_top_k=request.recall_top_k,
            rerank_top_n=request.rerank_top_n,
            rerank_threshold=request.rerank_threshold,
        )

        # 判断返回类型并转换为对应的响应格式
        # 如果包含 rerank_score 字段，说明是 Rerank 响应
        if hasattr(result, 'results') and len(result.results) > 0:
            first_result = result.results[0]
            if hasattr(first_result, 'rerank_score'):
                # Rerank 响应
                response_data = RerankSearchResponseData(
                    results=[
                        {
                            "id": r.id,
                            "original_rank": r.original_rank,
                            "original_score": r.original_score,
                            "original_raw_score": r.original_raw_score,
                            "content": r.content,
                            "metadata": r.metadata,
                            "custom_fields": r.custom_fields,
                            "rerank_score": r.rerank_score,
                            "rerank_rank": r.rerank_rank,
                            "score_delta": r.score_delta,
                            "rank_delta": r.rank_delta,
                            "provider_raw_data": r.provider_raw_data
                        }
                        for r in result.results
                    ],
                    total=result.total,
                    query=result.query,
                    model_used=result.model_used,
                    execution_time=result.execution_time,
                    provider=result.provider,
                    recall_count=result.recall_count,
                    rerank_count=result.rerank_count,
                    metric_type=getattr(result, 'metric_type', None),
                    vector_db_name=getattr(result, 'vector_db_name', None)
                )
            else:
                # 普通向量检索响应
                response_data = VectorSearchResponseData(
                    results=[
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
                    ],
                    total=result.total,
                    query_vector=getattr(result, 'query_vector', None),
                    metric_type=getattr(result, 'metric_type', None),
                    vector_db_name=getattr(result, 'vector_db_name', None)
                )
        else:
            # 空结果，根据是否有 rerank_provider 判断返回类型
            if request.rerank_provider and request.rerank_model:
                response_data = RerankSearchResponseData(
                    results=[],
                    total=0,
                    query=request.query_text,
                    model_used=request.rerank_model,
                    execution_time=0.0,
                    provider=request.rerank_provider,
                    recall_count=0,
                    rerank_count=0,
                    metric_type=getattr(result, 'metric_type', None),
                    vector_db_name=getattr(result, 'vector_db_name', None)
                )
            else:
                response_data = VectorSearchResponseData(
                    results=[],
                    total=0,
                    query_vector=None,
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
