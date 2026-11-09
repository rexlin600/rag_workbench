"""本地检索服务 — 使用内嵌 engine 直接执行向量检索和 Rerank"""

from __future__ import annotations

import asyncio
import logging
import time
import weakref
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from foundation.domains.ai_config.services.embedding_config_crud_service import (
    EmbeddingConfigCRUDService,
)
from foundation.domains.ai_config.services.vector_database_crud_service import (
    VectorDatabaseCRUDService,
)
from foundation.domains.qa.pipeline_steps import PipelineTraceRecorder
from foundation.domains.qa.services.retrieval.rrf import (
    merge_required_candidates,
    rrf_fuse,
)
from foundation.domains.qa.services.retrieval.search_types import (
    RerankResultItem,
    RerankSearchResponseData,
    SimilaritySearchRequest,
    VectorSearchResponseData,
    VectorSearchResultItem,
)
from foundation.engine.provider.adapters.embed.factory import EmbeddingStrategyFactory
from foundation.engine.provider.adapters.embed.query_executor import run_query_embedding
from foundation.engine.provider.adapters.rerank.factory import RerankStrategyFactory
from foundation.engine.provider.vector.factory import VectorSearchStrategyFactory
from foundation.engine.retrieval.sparse import _tokenize, pick_quota_terms
from foundation.infra.rate_limit import get_process_semaphore_pool
from foundation.infra.settings.gateway import (
    embed_query_max_retries_alibaba,
    embed_query_max_retries_zhipuai,
    embed_query_request_timeout_alibaba,
    embed_query_request_timeout_zhipuai,
)
from foundation.infra.settings.retrieval import RERANK_TIMEOUT_SECONDS
from foundation.utils.parameter_util import parameters_to_dict

logger = logging.getLogger(__name__)

# 精排预算：超时/失败降级为精排前排序，保证回答可用性优先于精排收益。
# 该值同时传给策略的 httpx timeout（此前 model_config 恒为空 dict，
# 策略 timeout 永远是代码里的 30s 默认值，环境配置根本进不去）
# _GRAPH_BRIDGE_PIN_MAX：纯图路保送桥块钉回窗口的席位数上限（防小 top_k 场景被桥块占满）
_GRAPH_BRIDGE_PIN_MAX = 6

_ALIBABA_EMBED_PROVIDERS = {"alibaba", "alibaba_cloud"}
_ZHIPU_EMBED_PROVIDERS = {"zhipuai", "zhipu_ai", "bigmodel", "z.ai"}


def _query_embed_config(provider: str, config: dict) -> dict:
    """为在线查询覆盖有限预算；离线建库配置不受影响。"""
    normalized = (provider or "").lower()
    if normalized in _ALIBABA_EMBED_PROVIDERS:
        return {
            **config,
            "request_timeout": embed_query_request_timeout_alibaba(),
            "max_retries": embed_query_max_retries_alibaba(),
            "short_connection": True,
        }
    if normalized in _ZHIPU_EMBED_PROVIDERS:
        return {
            **config,
            "request_timeout": embed_query_request_timeout_zhipuai(),
            "max_retries": embed_query_max_retries_zhipuai(),
        }
    return config


class ConfigLoadStrictError(RuntimeError):
    """严格模式下 Embedding/向量库配置加载异常（区别于稀疏编码为空等业务性检索失败），
    调用方应据此判断是否需要向上中止整题，而不是当作普通检索失败静默降级。"""


_provider_call_pool = get_process_semaphore_pool()
# 无 session.info 时的兜底锁（测试 mock / 异常 session）
_session_locks: weakref.WeakKeyDictionary = weakref.WeakKeyDictionary()


def _get_session_lock(session: AsyncSession) -> asyncio.Lock:
    """同一 AsyncSession 上的互斥锁。

    LangGraph 会把 vector_retrieve / bm25_retrieve 并行 fan-out，两者共享图级
    session。AsyncSession 禁止并发 execute，抢用会导致配置读空、dimensions=[]。
    """
    info = getattr(session, "info", None)
    if isinstance(info, dict):
        lock = info.get("_foundation_session_lock")
        if lock is None:
            lock = asyncio.Lock()
            info["_foundation_session_lock"] = lock
        return lock
    lock = _session_locks.get(session)
    if lock is None:
        lock = asyncio.Lock()
        try:
            _session_locks[session] = lock
        except TypeError:
            pass
    return lock


def _raw_to_items(
    raw_results,
    request: SimilaritySearchRequest,
) -> list[VectorSearchResultItem]:
    """将向量库原始命中转为检索条目，并按需丢掉父块。"""
    results: list[VectorSearchResultItem] = []
    dropped = 0
    for r in getattr(raw_results, "results", []) or []:
        custom_fields = r.custom_fields if hasattr(r, "custom_fields") else {}
        if request.exclude_parent_chunks and (custom_fields or {}).get("chunk_level") == "parent":
            dropped += 1
            continue
        results.append(VectorSearchResultItem(
            id=str(r.id),
            content=r.content or "",
            vector=r.vector if hasattr(r, "vector") else [],
            metadata=r.metadata if hasattr(r, "metadata") else {},
            custom_fields=custom_fields,
            score=r.score,
            raw_score=getattr(r, "raw_score", r.score),
            rank=len(results) + 1,
        ))
    if dropped:
        logger.info(
            "[检索] 父子切块过滤：剔除父块命中 %d 条 collection=%s",
            dropped, request.collection_name,
        )
    return results


def _embed_config_from_record(emb_record) -> dict:
    """从 EmbeddingConfig ORM 组装策略配置；显式字段覆盖 model_config_extra。

    凭据库是唯一合法密钥源：只带 credential_id（策略侧实时查库解密），
    环境变量与配置行密文都不是密钥来源。
    """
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
        "credential_id": getattr(emb_record, "credential_id", None),
    }


def _source_counts(items: list[VectorSearchResultItem]) -> dict[str, int]:
    """按召回来源统计条数（漏斗归因：vector / sparse / graph）。

    图检索块由 graph_retrieve 打 ``source=graph`` 标记；稀疏配额保底块带
    ``sparse_quota_term``；其余视为向量路命中。融合分不出身的条目计入
    ``unknown``，正常双路 RRF 命中均可归到 vector/sparse。
    """
    counts: dict[str, int] = {}
    for item in items:
        fields = item.custom_fields or {}
        if str(item.id).startswith("graph:") or fields.get("source") == "graph":
            key = "graph"
        elif fields.get("sparse_quota_term"):
            key = "sparse"
        else:
            key = "vector"
        counts[key] = counts.get(key, 0) + 1
    return counts


async def search(
    request: SimilaritySearchRequest,
    session: AsyncSession | None = None,
    recorder: PipelineTraceRecorder | None = None,
    must_recall_items: list[VectorSearchResultItem] | None = None,
) -> VectorSearchResponseData | RerankSearchResponseData:
    """向量相似度检索（含可选 BM25 RRF 融合和可选 Rerank）。

    Args:
        recorder: 执行链路记录器；检索各阶段经它发射进度事件并留下
            耗时与分来源计数的 trace 明细。
        must_recall_items: 调用方预计算的保底证据块（图检索产物）。开启精排时
            并入精排候选池参与打分（保送不绕过排序）；未开精排时置于候选头部
            截入 top_k。与稀疏配额保底同一通道。
    """
    if recorder is None:
        recorder = PipelineTraceRecorder()

    # 1. 先在同一把 session 锁下读完 Embedding / 向量库配置，再做耗时的 embed + 检索。
    #    并行 fan-out 节点共享 session 时，必须串行 execute，否则配置会读空。
    embed_config: dict = {}
    provider_config: dict = {}
    resolved_engine: str | None = None

    async def _load_db_configs() -> None:
        nonlocal embed_config, provider_config, resolved_engine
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
            # 区别于「未配置」：这里是基础设施异常（DB 连接池耗尽/超时等），继续用空配置
            # 会让 EmbeddingStrategyFactory 用未经校验的默认维度/base_url 编码，产生与
            # 集合实际写入模型不一致的向量而不报错——必须显式告警，严格模式下直接失败，
            # 避免脏数据静默混入检索结果 / 评测统计。
            logger.error(
                "[检索服务][ALERT] 加载嵌入配置失败 provider=%s model=%s strict=%s 错误=%s",
                request.embedding_provider, request.embedding_model,
                request.strict_config_load, e,
            )
            if request.strict_config_load:
                raise ConfigLoadStrictError(
                    f"加载嵌入配置失败（严格模式已开启，禁止静默降级为默认配置）："
                    f"provider={request.embedding_provider} model={request.embedding_model} 错误={e}"
                ) from e
        try:
            svc = VectorDatabaseCRUDService(session)
            db_config = await svc.get_by_provider_and_name(request.provider, request.vector_db_name)
            if db_config:
                provider_config = parameters_to_dict(db_config.parameters)
                # hybrid_support 是 vector_database 表的独立列，不在 parameters JSON 内，
                # 需显式合并，否则策略的 get_capabilities() 永远拿不到 native，会被静默降级。
                provider_config["hybrid_support"] = db_config.hybrid_support
                # credential_id 同为独立列：R3 显式绑定的运行时取钥依据（策略侧实时查库解密）
                provider_config["credential_id"] = db_config.credential_id
                # 引擎标识标准化：策略解析绑定 engine_type slug，实例标识只做身份寻址
                resolved_engine = db_config.engine_type
                logger.debug(
                    "[检索服务] 已加载数据库配置 provider=%s db=%s engine=%s",
                    request.provider, request.vector_db_name, resolved_engine,
                )
            else:
                logger.warning(
                    "[检索服务] 未找到向量库实例 provider=%s db=%s，无法解析引擎类型",
                    request.provider, request.vector_db_name,
                )
        except Exception as e:
            logger.error(
                "[检索服务][ALERT] 加载数据库配置失败 provider=%s db=%s strict=%s 错误=%s",
                request.provider, request.vector_db_name, request.strict_config_load, e,
            )
            if request.strict_config_load:
                raise ConfigLoadStrictError(
                    f"加载向量库配置失败（严格模式已开启，禁止静默降级为环境变量默认配置）："
                    f"provider={request.provider} db={request.vector_db_name} 错误={e}"
                ) from e

    if session:
        async with _get_session_lock(session):
            await _load_db_configs()
            try:
                from foundation.domains.pipeline.services.collection_facts_service import (
                    CollectionFactsService,
                )
                _pc_enabled = await CollectionFactsService(session).is_parent_child_enabled(
                    request.provider, request.vector_db_name, request.collection_name
                )
                if _pc_enabled and not request.exclude_parent_chunks:
                    request.exclude_parent_chunks = True
                    logger.info(
                        "[检索] 集合为父子切块，自动剔除父块召回 collection=%s",
                        request.collection_name,
                    )
                elif request.exclude_parent_chunks and not _pc_enabled:
                    logger.warning(
                        "[检索][ALERT] 父子切块配置不一致：请求要求剔除父块（父块上下文注入），"
                        "但集合未声明父子切块，chunk_level='child' 过滤可能命中 0 条导致检索为空 "
                        "collection=%s",
                        request.collection_name,
                    )
            except Exception as exc:
                logger.debug("[检索] 读取父子切块标志失败，按请求参数处理 错误=%s", exc)

    if not resolved_engine:
        # 实例未绑定（直连模式 / 实例缺失 / 配置加载故障）：沿用 fail-open
        # 契约按调用方声明的标识装配；工厂精确匹配 slug，非法值显式报错
        resolved_engine = request.vector_db_name
    store = VectorSearchStrategyFactory.get_strategy(
        engine_type=resolved_engine,
        provider_config=provider_config,
    )
    search_kwargs = request.search_params or {}
    if request.metric_type:
        search_kwargs["metric_type"] = request.metric_type

    # 父子过滤器数据防御：集合声明父子切块、数据却全为递归切块入库
    # （chunk_level 无值）时，chunk_level 过滤必然 0 召回（静默空答）。
    # 注入前抽样实查集合内是否存在父子层级数据，不存在则撤下过滤器并告警——
    # 配置与数据错位时降级为全库检索，只损失父子召回精度，不致不可检索。
    # 注意不可用带 chunk_level 谓词的 query 探测：Milvus query 计划器对全
    # NULL 标量列的比较会匹配全部行（与 search 的严格语义相反），假阳性。
    # 探测失败保留过滤器（维持既有语义）；抽样为全量递归数据时判定准确，
    # 混合数据下极端误撤的代价只是父块混入（有 ALERT 日志），远好于 0 召回。
    if request.exclude_parent_chunks:
        try:
            _sample = await asyncio.to_thread(
                store.query_vectors,
                request.collection_name,
                1,
                50,
                None,
                ["chunk_level"],
            )
            _sample_items = list(getattr(_sample, "items", None) or [])

            def _chunk_level_of(item: Any) -> str | None:
                md = getattr(item, "metadata", None)
                if isinstance(md, dict) and md.get("chunk_level"):
                    return str(md["chunk_level"])
                cf = getattr(item, "custom_fields", None)
                if isinstance(cf, dict):
                    return str(cf["chunk_level"]) if cf.get("chunk_level") else None
                return None

            _levels = {lv for it in _sample_items if (lv := _chunk_level_of(it))}
            _has_parent_child_data = bool(_levels & {"parent", "child"})
        except Exception as probe_err:  # noqa: BLE001 — 探测失败不阻断主检索
            _has_parent_child_data = True
            logger.warning(
                "[检索] 父子数据抽样探测失败，保留 chunk_level 过滤器 collection=%s 错误=%s",
                request.collection_name, probe_err,
            )
        if not _has_parent_child_data:
            request.exclude_parent_chunks = False
            logger.warning(
                "[检索][ALERT] 集合声明父子切块但抽样未见任何 chunk_level 数据"
                "（疑为递归切块入库），撤下 chunk_level 过滤器避免 0 召回 collection=%s",
                request.collection_name,
            )

    _effective_filter = request.filter_expression
    if request.exclude_parent_chunks:
        # 过滤表达式按引擎方言构造：Milvus 标量过滤用 ==/双引号（= 会被
        # query 计划器拒绝）；DashVector/pgvector 沿用 SQL 风格单等号
        if resolved_engine == "milvus":
            _parent_exclusion = 'chunk_level == "child"'
        else:
            _parent_exclusion = "chunk_level = 'child'"
        _effective_filter = (
            f"({_effective_filter}) AND ({_parent_exclusion})"
            if _effective_filter
            else _parent_exclusion
        )
        logger.debug("[检索] 父子切块模式：搜索前注入过滤器 filter=%r", _effective_filter)

    capability = store.get_capabilities()
    want_hybrid = bool(request.enable_hybrid_search)
    can_hybrid = capability.hybrid_search == "native"
    # 混合 / 精排 / 父块回补都需要宽召回窗口；融合前禁止按 top_k 截断
    _need_wider_recall = bool(request.rerank_provider) or request.keep_candidates or want_hybrid
    _vector_top_k = (request.recall_top_k or request.top_k) if _need_wider_recall else request.top_k

    async def _sparse_search():
        return await asyncio.to_thread(
            store.sparse_search,
            collection_name=request.collection_name,
            query_text=request.query_text,
            top_k=_vector_top_k,
            expr=_effective_filter,
        )

    async def _collect_sparse_quota_candidates() -> list[VectorSearchResultItem]:
        """宽召回锚点词，并只返回正文中存在精确 token 的正分命中。

        返回值通过 must_recall_candidates 独立通道交给图融合层，不修改主稀疏
        结果的分数、排序或截断语义。
        """
        if request.sparse_quota_terms <= 0:
            return []
        quota_source = request.quota_query_text or request.query_text
        quota_terms = pick_quota_terms(
            quota_source,
            request.query_text,
            request.sparse_quota_terms,
        )
        if not quota_terms:
            return []

        quota_recall_k = min(
            max(request.recall_top_k or request.top_k, 100),
            1024,
        )
        logger.info(
            "[检索] 稀疏配额补召回开始 collection=%s terms=%s 每词召回=%d 每词配额=%d",
            request.collection_name,
            quota_terms,
            quota_recall_k,
            request.sparse_quota_top_k,
        )

        async def _quota_term_search(term: str):
            try:
                raw = await asyncio.to_thread(
                    store.sparse_search,
                    collection_name=request.collection_name,
                    query_text=term,
                    top_k=quota_recall_k,
                    expr=_effective_filter,
                )
                logger.info(
                    "[检索] 稀疏配额子查询完成 collection=%s term=%r 结果数=%d",
                    request.collection_name,
                    term,
                    len(raw.results) if hasattr(raw, "results") else len(raw or []),
                )
                return term, raw
            except (RuntimeError, NotImplementedError) as e:
                logger.warning("[检索] 稀疏配额子查询失败 term=%r 错误=%s", term, e)
                return term, None

        term_responses = await asyncio.gather(*[_quota_term_search(t) for t in quota_terms])

        def _validate_and_merge() -> list[VectorSearchResultItem]:
            # jieba 正文校验是持 GIL 的 CPU 段，整段下线程跑
            must_recall: list[VectorSearchResultItem] = []
            seen_ids: set[str] = set()
            raw_count = 0
            positive_count = 0
            validated_count = 0
            for term, raw in term_responses:
                if raw is None:
                    continue
                kept_for_term = 0
                for item in _raw_to_items(raw, request):
                    raw_count += 1
                    if item.score <= 0:
                        continue
                    positive_count += 1
                    if term not in set(_tokenize(item.content or "")):
                        continue
                    validated_count += 1
                    if item.id in seen_ids:
                        continue
                    if kept_for_term >= request.sparse_quota_top_k:
                        continue
                    seen_ids.add(item.id)
                    kept_for_term += 1
                    item.custom_fields = {
                        **(item.custom_fields or {}),
                        "must_recall": True,
                        "sparse_quota_term": term,
                    }
                    must_recall.append(item)
            logger.info(
                "[检索] 稀疏配额补召回完成 collection=%s terms=%s recall_k=%d "
                "原始=%d 正分=%d 正文校验=%d 配额保留=%d",
                request.collection_name,
                quota_terms,
                quota_recall_k,
                raw_count,
                positive_count,
                validated_count,
                len(must_recall),
            )
            return must_recall

        return await asyncio.to_thread(_validate_and_merge)

    search_start = time.time()
    query_vector = None
    raw_results = None
    skip_similarity_threshold = False
    sparse_path_used = False
    must_recall_candidates: list[VectorSearchResultItem] = []
    # 配额补召回任务（混合检索路径与主检索并行启动，降级时取消）
    quota_task: asyncio.Task | None = None

    if request.graph_only:
        # 纯图路（local 模式契约）：无向量/稀疏检索，主池为空；
        # 图证据块经 must-recall 通道在尾部统一汇入（精排池合并 / 头部保送）
        results = []
        skip_similarity_threshold = True
        logger.info(
            "[检索] 模式=纯图路（local） 图证据块=%d 精排=%s",
            len([m for m in (must_recall_items or []) if m.id]),
            bool(request.rerank_provider),
        )
    elif request.sparse_only:
        logger.info(
            "[检索] 模式=全库稀疏检索 提供方=%s db=%s collection=%s top_k=%d",
            request.provider, request.vector_db_name, request.collection_name, _vector_top_k,
        )
        try:
            await recorder.start("bm25_retrieve", "正在执行稀疏检索")
            raw_results = await _sparse_search()
            await recorder.end("bm25_retrieve", "稀疏检索完成")
        except (RuntimeError, NotImplementedError) as sparse_err:
            raise RuntimeError(
                f"向量数据库 '{request.vector_db_name}' 稀疏检索失败: {sparse_err}"
            ) from sparse_err
        results = _raw_to_items(raw_results, request)
        skip_similarity_threshold = True
        sparse_path_used = True
    else:
        # 查询链路使用更短的超时/重试预算和短连接。建库链路仍可保留更高重试，
        # 避免把在线评测的低延迟策略错误施加到大批量离线任务。
        embed_config = _query_embed_config(request.embedding_provider, embed_config)
        embed_strategy = EmbeddingStrategyFactory.create(
            provider=request.embedding_provider,
            model_name=request.embedding_model,
            model_config=embed_config,
        )

        async def _embed_query(text: str | None = None):
            return await run_query_embedding(
                embed_strategy.embed,
                text if text is not None else request.query_text,
                request.dimension or 1024,
                provider=request.embedding_provider,
            )

        async def _dense_chain(text: str | None = None, track_vector: bool = True):
            # embed → 稠密检索的串行链。稀疏主查询与配额补召回不依赖
            # query_vector，可与本链并行执行。text 覆盖用于查询分解：子查询
            # 各跑一路稠密召回后融合（track_vector=False 的子链不回写
            # query_vector，响应元数据保留主问句向量）
            nonlocal query_vector
            vectors = await _embed_query(text)
            sub_vector = (
                vectors
                if isinstance(vectors, list) and vectors and isinstance(vectors[0], float)
                else vectors[0]
            )
            if track_vector:
                query_vector = sub_vector
            return await asyncio.to_thread(
                store.similarity_search,
                collection_name=request.collection_name,
                query_vector=sub_vector,
                top_k=_vector_top_k,
                expr=_effective_filter,
                output_fields=request.output_fields,
                **search_kwargs,
            )

        # 查询分解：主问句 + 子查询各一路稠密（子查询只挂稠密路——稀疏锚点
        # 与图谱作用域以主问句为准）；去重防同文重复召回
        dense_texts: list[str] = [request.query_text] + [
            t for t in (request.sub_query_texts or []) if t and t.strip() and t != request.query_text
        ]

        async def _dense_all():
            """主问句 + 子查询的全量稠密链（单查询时退化为原一路）。"""
            if len(dense_texts) == 1:
                return [await _dense_chain()]
            return list(
                await asyncio.gather(
                    _dense_chain(),
                    *(_dense_chain(t, track_vector=False) for t in dense_texts[1:]),
                )
            )

        def _fuse_dense_raws(dense_raws: list[Any]) -> list[Any]:
            """纯向量路径的多路稠密融合（单查询时直接转换，不引入 RRF）。"""
            item_lists = [_raw_to_items(r, request) for r in dense_raws]
            if len(item_lists) == 1:
                return item_lists[0]
            # 稠密族分摊权重（与混合路径同款语义：主问句全份，子查询均分一份）
            sub_share = request.dense_weight / (len(item_lists) - 1)
            return rrf_fuse(
                item_lists,
                limit=_vector_top_k,
                weights=[request.dense_weight] + [sub_share] * (len(item_lists) - 1),
            )

        # 配额补召回与主检索三路并行；混合检索失败降级时再取消
        if want_hybrid and can_hybrid:
            quota_task = asyncio.create_task(_collect_sparse_quota_candidates())

        if want_hybrid and can_hybrid:
            logger.info(
                "[检索] 模式=双路全库 RRF 提供方=%s db=%s collection=%s 窗口=%d 降级策略=%s",
                request.provider, request.vector_db_name, request.collection_name,
                _vector_top_k, request.hybrid_fallback_strategy,
            )
            try:
                await recorder.start("vector_retrieve", "正在执行向量检索")
                await recorder.start("bm25_retrieve", "正在执行稀疏检索")
                dense_raws, sparse_raw = await asyncio.gather(_dense_all(), _sparse_search())
                logger.info(
                    "[检索] 稠密召回完成 collection=%s 查询数=%d 主路结果数=%d",
                    request.collection_name,
                    len(dense_texts),
                    len(dense_raws[0].results) if hasattr(dense_raws[0], "results") else len(dense_raws[0] or []),
                )
                logger.info(
                    "[检索] 稀疏主查询完成 collection=%s 结果数=%d",
                    request.collection_name,
                    len(sparse_raw.results) if hasattr(sparse_raw, "results") else len(sparse_raw or []),
                )
                await recorder.end("vector_retrieve", "向量检索完成")
                await recorder.end("bm25_retrieve", "稀疏检索完成")
                await recorder.start("merge_results", "正在融合多路检索结果")
                dense_item_lists = [_raw_to_items(r, request) for r in dense_raws]
                sparse_items = _raw_to_items(sparse_raw, request)
                # 稠密族分摊权重：dense_weight 是「稠密路径」的融合权重而非单
                # 查询权重——子查询路均分一份，防止稠密族多路投票把稀疏路与
                # 主问句排序挤出融合窗口（分解首验 CR -0.043 的归因修复）
                sub_share = (
                    request.dense_weight / (len(dense_item_lists) - 1)
                    if len(dense_item_lists) > 1
                    else 0.0
                )
                results = rrf_fuse(
                    [*dense_item_lists, sparse_items],
                    limit=_vector_top_k,
                    weights=[
                        request.dense_weight,
                        *[sub_share] * (len(dense_item_lists) - 1),
                        request.sparse_weight,
                    ],
                )
                await recorder.end(
                    "merge_results",
                    detail=f"RRF 融合完成，保留 {len(results)} 条候选",
                    data={
                        "sources": {
                            "vector": sum(len(x) for x in dense_item_lists),
                            "sub_queries": len(dense_item_lists) - 1,
                            "sparse": len(sparse_items),
                        },
                        "fused": len(results),
                    },
                )
                raw_results = dense_raws[0]
                skip_similarity_threshold = True
                sparse_path_used = True
            except (RuntimeError, NotImplementedError) as hybrid_err:
                if quota_task is not None:
                    quota_task.cancel()
                    quota_task = None
                if request.hybrid_fallback_strategy == "reject":
                    logger.error(
                        "[检索] 混合检索失败且降级策略=reject provider=%s db=%s: %s",
                        request.provider, request.vector_db_name, hybrid_err,
                    )
                    raise RuntimeError(
                        f"向量数据库 '{request.vector_db_name}' 混合检索失败: {hybrid_err}"
                    ) from hybrid_err
                logger.warning(
                    "[检索] 混合检索降级为纯向量 provider=%s db=%s 原因=%s",
                    request.provider, request.vector_db_name, hybrid_err,
                )
                await recorder.start("vector_retrieve", "混合检索降级为向量检索")
                dense_raws = await _dense_all()
                raw_results = dense_raws[0]
                results = _fuse_dense_raws(dense_raws)
                await recorder.end("vector_retrieve", "向量检索完成")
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
            await recorder.start("vector_retrieve", "正在执行向量检索")
            dense_raws = await _dense_all()
            raw_results = dense_raws[0]
            results = _fuse_dense_raws(dense_raws)
            await recorder.end("vector_retrieve", "向量检索完成")
        else:
            logger.info(
                "[检索] 模式=纯向量检索 提供方=%s db=%s collection=%s top_k=%d hybrid_request=%s 查询数=%d",
                request.provider, request.vector_db_name, request.collection_name,
                _vector_top_k, want_hybrid, len(dense_texts),
            )
            await recorder.start("vector_retrieve", "正在执行向量检索")
            dense_raws = await _dense_all()
            raw_results = dense_raws[0]
            results = _fuse_dense_raws(dense_raws)
            await recorder.end(
                "vector_retrieve", "向量检索完成",
                data={"sources": {"vector": len(results), "sub_queries": len(dense_texts) - 1}},
            )

    if sparse_path_used:
        # 配额任务已在主检索期间并行跑完；sparse_only 路径此刻才启动
        if quota_task is not None:
            must_recall_candidates = await quota_task
        else:
            must_recall_candidates = await _collect_sparse_quota_candidates()
    elif quota_task is not None:
        quota_task.cancel()
    # 调用方预计算保底块（图检索）与稀疏配额共用 must-recall 通道
    external_must_recall = [m for m in (must_recall_items or []) if m.id]
    if external_must_recall:
        must_recall_candidates = [*external_must_recall, *must_recall_candidates]

    search_time_ms = (time.time() - search_start) * 1000

    # 相似度阈值只作用于纯稠密路；融合分 / 稀疏分不是余弦，不能套同一阈值
    if request.threshold is not None and not skip_similarity_threshold:
        results = [r for r in results if r.score >= request.threshold]

    # 3. Optional Rerank
    rerank_response = None
    rerank_pool = results
    if request.rerank_provider and request.rerank_model:
        await recorder.start("rerank", "正在对候选片段进行精排")
        rerank_start = time.time()
        # 配额保底并入精排池：锚点词正分且正文精确命中、但 RRF 排名不足的片段，
        # 也应获得被精排评分的机会。此前 must_recall_candidates 只回填响应字段、
        # 无任何消费方，保底从未真正生效。
        if must_recall_candidates:
            main_ids = {item.id for item in results}
            extra = [m for m in must_recall_candidates if m.id not in main_ids]
            if extra:
                rerank_pool = [*results, *extra]
                logger.info(
                    "[检索] 配额保底并入精排池 主池=%d 保底补入=%d",
                    len(results), len(extra),
                )
        logger.info(
            "[检索] 重排开始 提供方=%s 模型=%s 候选=%d top_n=%s 预算=%.1fs",
            request.rerank_provider, request.rerank_model,
            len(rerank_pool), request.rerank_top_n, RERANK_TIMEOUT_SECONDS,
        )
        rerank_strategy = RerankStrategyFactory.create(
            provider=request.rerank_provider,
            model_name=request.rerank_model,
            model_config={
                "timeout": RERANK_TIMEOUT_SECONDS,
                "credential_id": getattr(request, "rerank_credential_id", None),
            },
        )
        try:
            async with _provider_call_pool.acquire(request.rerank_provider, "rerank"):
                rerank_response = await asyncio.wait_for(
                    rerank_strategy.rerank(
                        query=request.query_text,
                        search_results=rerank_pool,
                        top_n=request.rerank_top_n,
                    ),
                    timeout=RERANK_TIMEOUT_SECONDS,
                )
        except asyncio.TimeoutError:
            await recorder.end(
                "rerank",
                status="error",
                detail=f"精排超时（>{int(RERANK_TIMEOUT_SECONDS * 1000)}ms），已降级为原序候选",
            )
            logger.warning(
                "[检索] 精排超时降级 提供方=%s 模型=%s 候选=%d 预算=%.1fs",
                request.rerank_provider, request.rerank_model,
                len(rerank_pool), RERANK_TIMEOUT_SECONDS,
            )
        except Exception as rerank_err:
            await recorder.end(
                "rerank",
                status="error",
                detail=f"精排失败，已降级为原序候选：{rerank_err}",
            )
            logger.warning(
                "[检索] 精排失败降级 提供方=%s 模型=%s 错误=%s",
                request.rerank_provider, request.rerank_model, rerank_err,
            )

    if rerank_response is not None:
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

        if request.rerank_threshold is not None and not want_hybrid:
            rerank_items = [r for r in rerank_items if r.rerank_score >= request.rerank_threshold]

        # mix 系图块席位上限（P2）：图三元组块与问句实体词高度重叠，精排会把
        # 大量图块排到前列，挤占承载事实细节的散文块（六模式基线 mix CP -0.045、
        # 全局题集 CP 0.688 归因）。按精排序保留前 quota 块图块，超额图块让位
        # 给向量块回填（后续条目自然上移）；纯图路（graph_only）不受此配额约束
        mix_graph_quota = int(getattr(request, "graph_mix_inject_quota", 0) or 0)
        if (
            mix_graph_quota > 0
            and not request.graph_only
            and external_must_recall
        ):
            graph_ids = {m.id for m in external_must_recall if m.id}
            kept, graph_seen, dropped = [], 0, 0
            for item in rerank_items:
                if item.id in graph_ids:
                    graph_seen += 1
                    if graph_seen > mix_graph_quota:
                        dropped += 1
                        continue
                kept.append(item)
            if dropped:
                rerank_items = kept
                logger.info(
                    "[检索] mix图块席位治理 配额=%d 图块超额让位=%d 保留候选=%d",
                    mix_graph_quota, dropped, len(rerank_items),
                )

        # rerank_top_n controls how many recalled candidates reach the reranker;
        # top_k remains the final context budget passed to answer generation.
        await recorder.end(
            "rerank",
            detail=f"精排完成，得到 {len(rerank_items)} 条候选",
            data={"pool": len(rerank_pool), "sources": _source_counts(rerank_items)},
        )
        logger.info(
            "[检索] 重排完成 提供方=%s 模型=%s 输入=%d 保留=%d 阈值=%s 耗时=%.2fs",
            request.rerank_provider, request.rerank_model,
            len(rerank_pool), len(rerank_items), request.rerank_threshold,
            time.time() - rerank_start,
        )
        # 保送桥块钉回证据窗口（纯图路）：桥边块与问句词面无关（向量难
        # 构造口径），rerank 相关性排序必然把它压出 RAGAS 上下文窗口与
        # 生成注入头部——保送链（专查入池→保送入块）必须贯穿到最终注入序，
        # 否则前两层保送被最后一层排序清零（实测 CR 0.290→0.316 贴地）
        if request.graph_only:
            pinned = [
                i for i in rerank_items
                if (getattr(i, "custom_fields", None) or {}).get("guaranteed_bridge")
            ][: min(_GRAPH_BRIDGE_PIN_MAX, max(request.top_k // 3, 1))]
            if pinned:
                pinned_ids = {i.id for i in pinned}
                rest = [i for i in rerank_items if i.id not in pinned_ids]
                keep = max(request.top_k - len(pinned), 1)
                rerank_items = rest[:1] + pinned + rest[1:keep]
        await recorder.start("top_k_filter", "正在筛选最终证据")
        rerank_items = rerank_items[:request.top_k]
        await recorder.end(
            "top_k_filter",
            detail=f"已筛选 {len(rerank_items)} 条证据",
            data={"sources": _source_counts(rerank_items)},
        )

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
            must_recall_candidates=must_recall_candidates,
        )

    # No rerank — 截取 top_k（keep_candidates 时保留截断前候选池供父块回补）
    candidates = results if request.keep_candidates else None
    if external_must_recall:
        # 未开精排时无重打分机会：外部保底块（图检索）置于候选头部截入 top_k，
        # 对齐旧 merge_results 对图块的保送语义
        results = merge_required_candidates(results, external_must_recall, request.top_k)
    await recorder.start("top_k_filter", "正在筛选最终证据")
    results = results[:request.top_k]
    await recorder.end(
        "top_k_filter",
        detail=f"已筛选 {len(results)} 条证据",
        data={"sources": _source_counts(results)},
    )

    return VectorSearchResponseData(
        results=results,
        total=len(results),
        query_vector=query_vector,
        metric_type=(getattr(raw_results, "metric_type", None) if raw_results is not None else None)
        or request.metric_type,
        vector_db_name=request.vector_db_name,
        search_latency_ms=search_time_ms,
        candidates=candidates,
        must_recall_candidates=must_recall_candidates,
    )


async def create_embed_fn(
    provider: str,
    model_name: str,
    dimension: int | None = None,
    session: AsyncSession | None = None,
):
    """返回一个异步 embed callable，供调用方的检索扩展使用。"""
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

    embed_config = _query_embed_config(provider, embed_config)
    embed_strategy = EmbeddingStrategyFactory.create(
        provider=provider,
        model_name=model_name,
        model_config=embed_config,
    )
    _dim = dimension or 1024

    async def _embed(texts: list[str]) -> list[list[float]]:
        # Provider 槽位由执行器持有到真实线程结束，协程取消不会提前释放。
        return await run_query_embedding(
            embed_strategy.embed_batch, texts, _dim, provider=provider
        )

    _embed._embed_provider = provider
    _embed._embed_model = model_name
    _embed._embed_dimension = dimension
    _embed._embed_source = "local_engine"
    _embed._embed_display = f"{provider}/{model_name}"
    return _embed
