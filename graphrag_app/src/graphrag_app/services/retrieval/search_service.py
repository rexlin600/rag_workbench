"""本地检索服务 — 使用内嵌 engine 直接执行向量检索和 Rerank"""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any, Dict, List, Optional, Union

from graphrag_app.engine.embed.factory import EmbeddingStrategyFactory
from graphrag_app.engine.search.factory import VectorStoreStrategyFactory
from graphrag_app.engine.rerank.factory import RerankStrategyFactory
from graphrag_app.services.retrieval.search_types import (
    RerankSearchResponseData,
    SimilaritySearchRequest,
    VectorSearchResponseData,
    VectorSearchResultItem,
    RerankResultItem,
)

logger = logging.getLogger(__name__)


async def search(
    request: SimilaritySearchRequest,
) -> Union[VectorSearchResponseData, RerankSearchResponseData]:
    """向量相似度检索（含可选 Rerank）。"""

    # 1. Embedding
    embed_strategy = EmbeddingStrategyFactory.create(
        provider=request.embedding_provider,
        model_name=request.embedding_model,
        model_config={},
    )
    vectors = await asyncio.to_thread(
        embed_strategy.embed, request.query_text, request.dimension or 1024
    )
    query_vector = vectors if isinstance(vectors, list) and vectors and isinstance(vectors[0], float) else vectors[0]

    # 2. Vector Search
    search_start = time.time()
    store = VectorStoreStrategyFactory.get_strategy(
        vector_db_name=request.vector_db_name,
        provider_config={},
    )
    raw_results = await store.similarity_search(
        collection_name=request.collection_name,
        query_vector=query_vector,
        top_k=request.recall_top_k if request.enable_bm25 and request.rerank_provider else request.top_k,
        filter_expression=request.filter_expression,
        output_fields=request.output_fields,
        metric_type=request.metric_type,
        search_params=request.search_params,
        timeout=request.timeout,
    )
    search_time_ms = (time.time() - search_start) * 1000

    # Convert to response items
    results: List[VectorSearchResultItem] = []
    for idx, r in enumerate(raw_results):
        results.append(VectorSearchResultItem(
            id=str(r.id),
            content=r.content or "",
            vector=r.vector if hasattr(r, "vector") else [],
            metadata=r.metadata if hasattr(r, "metadata") else {},
            custom_fields=r.custom_fields if hasattr(r, "custom_fields") else {},
            score=r.score,
            raw_score=getattr(r, "raw_score", r.score),
            rank=idx + 1,
        ))

    # Apply threshold filter
    if request.threshold is not None:
        results = [r for r in results if r.score >= request.threshold]

    # 3. Optional Rerank
    if request.rerank_provider and request.rerank_model:
        rerank_strategy = RerankStrategyFactory.create(
            provider=request.rerank_provider,
            model_name=request.rerank_model,
            model_config={},
        )
        rerank_response = await rerank_strategy.rerank(
            query=request.query_text,
            search_results=results,
            top_n=request.rerank_top_n,
        )

        rerank_items = []
        for rr in rerank_response.results:
            rerank_items.append(RerankResultItem(
                id=rr.id,
                original_rank=rr.original_rank,
                original_score=rr.original_score,
                original_raw_score=rr.original_raw_score,
                content=rr.content,
                metadata=rr.metadata,
                custom_fields=rr.custom_fields,
                rerank_score=rr.rerank_score,
                rerank_rank=rr.rerank_rank,
                score_delta=rr.score_delta,
                rank_delta=rr.rank_delta,
                provider_raw_data=rr.provider_raw_data,
            ))

        if request.rerank_threshold is not None:
            rerank_items = [r for r in rerank_items if r.rerank_score >= request.rerank_threshold]

        return RerankSearchResponseData(
            results=rerank_items,
            total=len(rerank_items),
            query=request.query_text,
            model_used=request.rerank_model,
            execution_time=rerank_response.execution_time,
            provider=request.rerank_provider,
            recall_count=rerank_response.recall_count,
            rerank_count=rerank_response.rerank_count,
            rerank_tokens=rerank_response.rerank_tokens,
            vector_db_name=request.vector_db_name,
            search_latency_ms=search_time_ms,
        )

    # No rerank — return top_k
    results = results[:request.top_k]

    return VectorSearchResponseData(
        results=results,
        total=len(results),
        query_vector=query_vector,
        metric_type=request.metric_type,
        vector_db_name=request.vector_db_name,
        search_latency_ms=search_time_ms,
    )


async def create_embed_fn(
    provider: str,
    model_name: str,
    dimension: Optional[int] = None,
):
    """返回一个异步 embed callable，供 MemoryBuilderService 使用。"""
    embed_strategy = EmbeddingStrategyFactory.create(
        provider=provider,
        model_name=model_name,
        model_config={},
    )
    _dim = dimension or 1024

    async def _embed(texts: List[str]) -> List[List[float]]:
        return await asyncio.to_thread(embed_strategy.embed_batch, texts, _dim)

    _embed._embed_provider = provider
    _embed._embed_model = model_name
    _embed._embed_dimension = dimension
    _embed._embed_source = "local_engine"
    _embed._embed_display = f"{provider}/{model_name}"
    return _embed
