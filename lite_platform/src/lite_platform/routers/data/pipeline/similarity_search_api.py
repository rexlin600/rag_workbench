"""
相似度检索 API 路由
提供向量相似度检索接口
"""

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

from lite_platform.core.database import get_session
from lite_platform.core.logging import setup_logger
from lite_platform.schemas.datahub.pipeline.req.similarity_search_req import SimilaritySearchRequest
from lite_platform.schemas.datahub.pipeline.resp.similarity_search_resp import (
    RerankSearchResponseData,
    VectorSearchResponseData,
    VectorSearchResultItem,
)
from lite_platform.schemas.datahub.pipeline.dto.rerank_dto import RerankResponse
from lite_platform.services.datahub.search.search_service import SimilaritySearchService

logger = setup_logger(__name__)

router = APIRouter(prefix="/similarity-search", tags=["相似度检索"])


@router.post("", summary="向量相似度检索（支持可选的 Rerank）")
async def search(
    request: SimilaritySearchRequest,
    http_request: Request,
    session: AsyncSession = Depends(get_session)
):
    """
    向量相似度检索（支持可选的 Rerank）

    该接口执行向量相似度检索，如果提供了 rerank_provider 和 rerank_model 参数，
    则会对检索结果进行 Rerank 重排序。

    Args:
        request: 检索请求参数
        http_request: HTTP 请求对象
        session: 数据库会话（依赖注入）

    Returns:
        VectorSearchResponseData（不使用 Rerank）或 RerankSearchResponseData（使用 Rerank）
    """
    try:
        service = SimilaritySearchService(session)

        result = await service.search(request=request)

        # 判断返回类型并转换为对应的响应格式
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
                    rerank_tokens=getattr(result, 'rerank_tokens', None),
                    metric_type=getattr(result, 'metric_type', None),
                    vector_db_name=getattr(result, 'vector_db_name', None),
                    search_latency_ms=getattr(result, 'search_latency_ms', None)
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
                    vector_db_name=getattr(result, 'vector_db_name', None),
                    search_latency_ms=getattr(result, 'search_latency_ms', None)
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
                    rerank_tokens=0,
                    metric_type=getattr(result, 'metric_type', None),
                    vector_db_name=getattr(result, 'vector_db_name', None),
                    search_latency_ms=getattr(result, 'search_latency_ms', None)
                )
            else:
                response_data = VectorSearchResponseData(
                    results=[],
                    total=0,
                    query_vector=None,
                    metric_type=getattr(result, 'metric_type', None),
                    vector_db_name=getattr(result, 'vector_db_name', None),
                    search_latency_ms=getattr(result, 'search_latency_ms', None)
                )

        return {"success": True, "data": response_data}

    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except RuntimeError as e:
        error_msg = str(e)
        if "无法连接" in error_msg or "连接失败" in error_msg or "Connection" in error_msg:
            logger.warning(f"[相似度检索] 向量数据库连接失败 错误={error_msg}")
            raise HTTPException(
                status_code=503,
                detail=f"向量数据库服务不可用: {error_msg}"
            )
        raise HTTPException(status_code=500, detail=f"检索失败: {error_msg}")
    except Exception as e:
        logger.error(f"[相似度检索] 检索失败 错误={str(e)}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"检索失败: {str(e)}")
