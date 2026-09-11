"""本地检索服务 — 使用内嵌 engine 直接执行向量检索和 Rerank"""

from __future__ import annotations

import asyncio
import logging
import time
import weakref
from typing import List, Optional, Union

from sqlalchemy.ext.asyncio import AsyncSession

from rag_workbench.engine.embed.factory import EmbeddingStrategyFactory
from rag_workbench.engine.vector.search.factory import VectorStoreStrategyFactory
from rag_workbench.engine.rerank.factory import RerankStrategyFactory
from rag_workbench.rag.services.retrieval.search_types import (
    RerankSearchResponseData,
    SimilaritySearchRequest,
    VectorSearchResponseData,
    VectorSearchResultItem,
    RerankResultItem,
)

from rag_workbench.utils.parameter_util import parameters_to_dict
from rag_workbench.services.configuration.vector_database_crud_service import VectorDatabaseCRUDService
from rag_workbench.services.configuration.embedding_config_crud_service import EmbeddingConfigCRUDService
from rag_workbench.core.rate_limit import SemaphorePool

logger = logging.getLogger(__name__)

# 按 event loop 分离的 SemaphorePool（与 cache.py 的 Redis 客户端同模式）
# 主链路（FastAPI loop）和评测线程（独立 loop）各自持有独立池，避免跨 loop 共享 Semaphore
_embed_sem_pools: weakref.WeakKeyDictionary = weakref.WeakKeyDictionary()
# 无 session.info 时的兜底锁（测试 mock / 异常 session）
_session_locks: weakref.WeakKeyDictionary = weakref.WeakKeyDictionary()


def _get_embed_sem_pool() -> SemaphorePool:
    """获取当前 event loop 对应的 Embedding SemaphorePool（懒创建）。"""
    loop = asyncio.get_running_loop()
    if loop not in _embed_sem_pools:
        _embed_sem_pools[loop] = SemaphorePool()
    return _embed_sem_pools[loop]


def _get_session_lock(session: AsyncSession) -> asyncio.Lock:
    """同一 AsyncSession 上的互斥锁。

    LangGraph 会把 vector_retrieve / bm25_retrieve 并行 fan-out，两者共享图级
    session。AsyncSession 禁止并发 execute，抢用会导致配置读空、dimensions=[]。
    """
    info = getattr(session, "info", None)
    if isinstance(info, dict):
        lock = info.get("_rag_workbench_session_lock")
        if lock is None:
            lock = asyncio.Lock()
            info["_rag_workbench_session_lock"] = lock
        return lock
    lock = _session_locks.get(session)
    if lock is None:
        lock = asyncio.Lock()
        try:
            _session_locks[session] = lock
        except TypeError:
            pass
    return lock


def _embed_config_from_record(emb_record) -> dict:
    """从 EmbeddingConfig ORM 组装策略配置；显式字段覆盖 model_config_extra。"""
    extra = emb_record.model_config_extra or {}
    if not isinstance(extra, dict):
        extra = {}
    return {
        **extra,
        "dimensions": list(emb_record.dimensions or []),
        "max_input_length": emb_record.max_input_length,
        "is_local": emb_record.is_local,
        "tokenizer_path": emb_record.tokenizer_path,
        "base_url": emb_record.base_url,
        "api_key_env": emb_record.api_key_env,
    }


async def search(
    request: SimilaritySearchRequest,
    session: Optional[AsyncSession] = None,
) -> Union[VectorSearchResponseData, RerankSearchResponseData]:
    """向量相似度检索（含可选 BM25 RRF 融合和可选 Rerank）。"""

    # 1. 先在同一把 session 锁下读完 Embedding / 向量库配置，再做耗时的 embed + 检索。
    #    并行 fan-out 节点共享 session 时，必须串行 execute，否则配置会读空。
    embed_config: dict = {}
    provider_config: dict = {}

    async def _load_db_configs() -> None:
        nonlocal embed_config, provider_config
        try:
            emb_svc = EmbeddingConfigCRUDService(session)
            emb_record = await emb_svc.get_by_provider_and_model(
                request.embedding_provider, request.embedding_model
            )
            if emb_record:
                embed_config = _embed_config_from_record(emb_record)
            else:
                logger.warning(
                    "[检索服务] 未找到嵌入配置 provider=%s model=%s，将跳过维度白名单",
                    request.embedding_provider, request.embedding_model,
                )
        except Exception as e:
            logger.warning("[检索服务] 加载嵌入配置失败，使用默认配置 错误=%s", e)
        try:
            svc = VectorDatabaseCRUDService(session)
            db_config = await svc.get_by_provider_and_name(request.provider, request.vector_db_name)
            if db_config:
                provider_config = parameters_to_dict(db_config.parameters)
                # hybrid_support 是 vector_database 表的独立列，不在 parameters JSON 内，
                # 需显式合并，否则策略的 get_capabilities() 永远拿不到 native，会被静默降级。
                provider_config["hybrid_support"] = db_config.hybrid_support
                logger.debug(
                    "[检索服务] 已加载数据库配置 provider=%s db=%s",
                    request.provider, request.vector_db_name,
                )
        except Exception as e:
            logger.warning("[检索服务] 加载数据库配置失败，将尝试使用环境变量 错误=%s", e)

    if session:
        async with _get_session_lock(session):
            await _load_db_configs()

    embed_strategy = EmbeddingStrategyFactory.create(
        provider=request.embedding_provider,
        model_name=request.embedding_model,
        model_config=embed_config,
    )
    # Provider-Aware Semaphore：限制同时进入 embed API 的并发数，防止多用户叠加触发厂商限速
    # 并发上限由 get_concurrency_limit(provider, "embed") 决定，支持环境变量覆盖
    # 例：EMBED_CONCURRENCY_ALIBABA=5  EMBED_CONCURRENCY_ZHIPUAI=8
    async with _get_embed_sem_pool().acquire(request.embedding_provider, "embed"):
        vectors = await asyncio.to_thread(
            embed_strategy.embed, request.query_text, request.dimension or 1024
        )
    query_vector = vectors if isinstance(vectors, list) and vectors and isinstance(vectors[0], float) else vectors[0]

    # 2. Vector Search
    # Rerank 需要更宽的召回窗口（recall_top_k），否则只取 top_k
    search_start = time.time()
    # Rerank 与父块回补（keep_candidates）均需要更宽的召回窗口
    _need_wider_recall = bool(request.rerank_provider) or request.keep_candidates
    _vector_top_k = (request.recall_top_k or request.top_k) if _need_wider_recall else request.top_k

    store = VectorStoreStrategyFactory.get_strategy(
        vector_db_name=request.vector_db_name,
        provider_config=provider_config,
    )

    search_kwargs = request.search_params or {}
    if request.metric_type:
        search_kwargs["metric_type"] = request.metric_type

    # 父子切块：在查询前将父块排除，避免父块占用召回槽位后再丢弃
    # 只在启用父块注入时生效，不影响普通集合
    _effective_filter = request.filter_expression
    if request.exclude_parent_chunks:
        _parent_exclusion = "chunk_level = 'child'"
        _effective_filter = (
            f"({_effective_filter}) AND ({_parent_exclusion})"
            if _effective_filter
            else _parent_exclusion
        )
        logger.debug("[检索] 父子切块模式：搜索前注入过滤器 filter=%r", _effective_filter)

    async def _dense_search():
        return await asyncio.to_thread(
            store.similarity_search,
            collection_name=request.collection_name,
            query_vector=query_vector,
            top_k=_vector_top_k,
            expr=_effective_filter,
            output_fields=request.output_fields,
            **search_kwargs,
        )

    # 三态路由：原生混合 / 不支持时按策略降级 / 纯向量
    capability = store.get_capabilities()
    want_hybrid = bool(request.enable_hybrid_search)
    can_hybrid = capability.hybrid_search == "native"

    if want_hybrid and can_hybrid:
        logger.debug(
            "[检索] 模式=BM25 混合检索（稀疏+稠密 RRF 融合）提供方=%s db=%s collection=%s dense_top_k=%d sparse_top_k=%d 降级策略=%s",
            request.provider, request.vector_db_name, request.collection_name,
            _vector_top_k, _vector_top_k * 3, request.hybrid_fallback_strategy,
        )
        try:
            raw_results = await asyncio.to_thread(
                store.hybrid_search,
                collection_name=request.collection_name,
                query_vector=query_vector,
                query_text=request.query_text,
                top_k=_vector_top_k,
                sparse_top_k=_vector_top_k * 3,
                expr=_effective_filter,
                metric_type=search_kwargs.get("metric_type", "COSINE"),
                dense_search_params=search_kwargs.get("params"),
            )
        except (RuntimeError, NotImplementedError) as hybrid_err:
            if request.hybrid_fallback_strategy == "reject":
                logger.error(
                    "[检索] 混合检索失败且降级策略=reject provider=%s db=%s: %s",
                    request.provider, request.vector_db_name, hybrid_err,
                )
                # 统一上抛 RuntimeError；与下方"能力不支持+reject"分支共用一种异常类型
                raise RuntimeError(
                    f"向量数据库 '{request.vector_db_name}' 混合检索失败: {hybrid_err}"
                ) from hybrid_err
            logger.warning(
                "[检索] 混合检索降级为纯向量 provider=%s db=%s 原因=%s",
                request.provider, request.vector_db_name, hybrid_err,
            )
            raw_results = await _dense_search()
    elif want_hybrid and not can_hybrid:
        if request.hybrid_fallback_strategy == "reject":
            raise RuntimeError(
                f"向量数据库 '{request.vector_db_name}' 不支持混合检索（hybrid_support=none），"
                f"请在向量库配置中将 hybrid_support 改为 native，或关闭混合检索开关。"
            )
        logger.warning(
            "[检索] 数据库不支持混合检索，静默降级为纯向量 provider=%s db=%s",
            request.provider, request.vector_db_name,
        )
        raw_results = await _dense_search()
    else:
        logger.info(
            "[检索] 模式=纯向量检索 提供方=%s db=%s collection=%s top_k=%d hybrid_request=%s",
            request.provider, request.vector_db_name, request.collection_name,
            _vector_top_k, want_hybrid,
        )
        raw_results = await _dense_search()
    search_time_ms = (time.time() - search_start) * 1000

    # Convert to response items
    results: List[VectorSearchResultItem] = []
    _parent_hits_dropped = 0
    for r in raw_results.results:
        _custom_fields = r.custom_fields if hasattr(r, "custom_fields") else {}
        # 父子切块：父块记录不参与召回排序（客户端后过滤，三后端/混合/legacy 集合均安全）
        if request.exclude_parent_chunks and (_custom_fields or {}).get("chunk_level") == "parent":
            _parent_hits_dropped += 1
            continue
        results.append(VectorSearchResultItem(
            id=str(r.id),
            content=r.content or "",
            vector=r.vector if hasattr(r, "vector") else [],
            metadata=r.metadata if hasattr(r, "metadata") else {},
            custom_fields=_custom_fields,
            score=r.score,
            raw_score=getattr(r, "raw_score", r.score),
            rank=len(results) + 1,
        ))
    if _parent_hits_dropped:
        logger.info(
            "[检索] 父子切块过滤：剔除父块命中 %d 条 collection=%s",
            _parent_hits_dropped, request.collection_name,
        )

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
                score=rr.rerank_score,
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
            # Rerank 前的召回池供父块去重后回补
            candidates=results if request.keep_candidates else None,
        )

    # No rerank — 截取 top_k（keep_candidates 时保留截断前候选池供父块回补）
    candidates = results if request.keep_candidates else None
    results = results[:request.top_k]

    return VectorSearchResponseData(
        results=results,
        total=len(results),
        query_vector=query_vector,
        metric_type=raw_results.metric_type or request.metric_type,
        vector_db_name=request.vector_db_name,
        search_latency_ms=search_time_ms,
        candidates=candidates,
    )


async def create_embed_fn(
    provider: str,
    model_name: str,
    dimension: Optional[int] = None,
    session: Optional[AsyncSession] = None,
):
    """返回一个异步 embed callable，供 MemoryBuilderService 使用。"""
    embed_config = {}
    if session:
        try:
            async with _get_session_lock(session):
                emb_svc = EmbeddingConfigCRUDService(session)
                emb_record = await emb_svc.get_by_provider_and_model(provider, model_name)
                if emb_record:
                    embed_config = _embed_config_from_record(emb_record)
                else:
                    logger.warning(
                        "[create_embed_fn] 未找到嵌入配置 provider=%s model=%s",
                        provider, model_name,
                    )
        except Exception as e:
            logger.warning("[create_embed_fn] 加载嵌入配置失败 错误=%s", e)

    embed_strategy = EmbeddingStrategyFactory.create(
        provider=provider,
        model_name=model_name,
        model_config=embed_config,
    )
    _dim = dimension or 1024

    async def _embed(texts: List[str]) -> List[List[float]]:
        # 与 search() 保持一致，embed_batch 也受 Provider Semaphore 门控
        async with _get_embed_sem_pool().acquire(provider, "embed"):
            return await asyncio.to_thread(embed_strategy.embed_batch, texts, _dim)

    _embed._embed_provider = provider
    _embed._embed_model = model_name
    _embed._embed_dimension = dimension
    _embed._embed_source = "local_engine"
    _embed._embed_display = f"{provider}/{model_name}"
    return _embed
