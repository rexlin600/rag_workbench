"""
向量相似度检索服务层（standalone 版本）
移除了 AsyncSession/SQLModel 依赖，通过配置对象直接构造策略。
"""
from __future__ import annotations

import asyncio
import copy
import hashlib
import json
import logging
import os
import time
from collections import OrderedDict
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional, Union

from lite_data_hub.vectorstore.store.base import (
    VectorSearchResponse,
    VectorSearchResult,
)
from lite_data_hub.vectorstore.store.factory import VectorStoreStrategyFactory
from lite_data_hub.vectorstore.store.dto import RerankResponse
from lite_data_hub.embedding.factory import EmbeddingStrategyFactory
from lite_data_hub.utils.tokenizer_utils import count_tokens, truncate_by_tokens
from lite_data_hub.search.request import SimilaritySearchRequest

logger = logging.getLogger(__name__)


@dataclass
class VectorDBConfig:
    """向量数据库配置"""
    provider: str
    vector_db_name: str
    connection_config: Dict[str, Any]


@dataclass
class EmbeddingConfig:
    """嵌入模型配置"""
    provider: str
    model_name: str
    model_config: Dict[str, Any]


class SimilaritySearchService:
    """向量相似度检索服务层（standalone，不依赖数据库）"""

    # L2 距离归一化的最大距离值（可配置）
    MAX_L2_DISTANCE = 10.0
    # 检索缓存（有界 TTL 缓存，使用 OrderedDict 实现 LRU 淘汰）
    _cache: OrderedDict = OrderedDict()
    _cache_ttl_seconds = int(os.getenv("RETRIEVAL_CACHE_TTL", "1800"))
    _CACHE_MAX_SIZE: int = int(os.getenv("RETRIEVAL_CACHE_MAX_SIZE", "256"))

    def __init__(
        self,
        vector_db_config: VectorDBConfig,
        embedding_config: EmbeddingConfig,
        cache_ttl: Optional[int] = None,
        cache_max_size: Optional[int] = None,
    ):
        self._vector_db_config = vector_db_config
        self._embedding_config = embedding_config
        # Cache is class-level (shared across instances); override via env vars
        # RETRIEVAL_CACHE_TTL and RETRIEVAL_CACHE_MAX_SIZE, or pass at construction.
        if cache_ttl is not None:
            type(self)._cache_ttl_seconds = cache_ttl
        if cache_max_size is not None:
            type(self)._CACHE_MAX_SIZE = cache_max_size

        # 从 connection_config 构造向量库策略
        self._strategy = VectorStoreStrategyFactory.get_strategy(
            vector_db_config.vector_db_name,
            vector_db_config.connection_config,
        )
        # 构造 embed 策略
        self._embed_strategy = EmbeddingStrategyFactory.create(
            embedding_config.provider,
            embedding_config.model_name,
            embedding_config.model_config,
        )

    @classmethod
    def create_embed_fn(cls, embedding_config: EmbeddingConfig) -> Callable:
        """独立构造 embed_fn，供外部（如 memory builder）调用。

        返回的 callable 签名：async (texts: list[str]) -> list[list[float]]
        """
        strategy = EmbeddingStrategyFactory.create(
            embedding_config.provider,
            embedding_config.model_name,
            embedding_config.model_config,
        )
        dims = embedding_config.model_config.get("dimensions", [768])
        dim = dims[0] if isinstance(dims, list) and dims else (dims if isinstance(dims, int) else 768)
        _provider = embedding_config.provider
        _model = embedding_config.model_name

        async def _embed(texts: list) -> list:
            _timeout = float(os.getenv("MEMORY_EMBED_TIMEOUT", "30"))
            try:
                result = await asyncio.wait_for(
                    asyncio.to_thread(strategy.embed_batch, texts, dim),
                    timeout=_timeout,
                )
                logger.debug("[记忆向量化] 提供方=%s 文本数=%d 结果=成功", _provider, len(texts))
                return result
            except asyncio.TimeoutError:
                raise RuntimeError(
                    f"[记忆向量化] 超时秒>{_timeout} 提供方={_provider}"
                )

        _embed._embed_provider = _provider  # type: ignore[attr-defined]
        _embed._embed_model = _model  # type: ignore[attr-defined]
        _embed._embed_dimension = dim  # type: ignore[attr-defined]
        _embed._embed_display = f"{_provider}/{_model}"  # type: ignore[attr-defined]
        return _embed

    # ---- 分数标准化 ----

    def _standardize_vector_score(
        self,
        raw_score: float,
        metric_type: str,
        vector_db_name: str,
    ) -> float:
        """将向量检索原始分数标准化为 [0,1] 相似度，越大越好。"""
        metric_type_upper = metric_type.upper() if metric_type else "COSINE"
        vdb = (vector_db_name or "").strip().lower()

        if vdb == "chroma":
            if metric_type_upper in ("COSINE", "IP", "DOTPRODUCT"):
                return max(0.0, min(1.0, 1.0 - raw_score / 2.0))
            else:
                return max(0.0, min(1.0, 1.0 / (1.0 + raw_score / self.MAX_L2_DISTANCE)))

        if vdb == "milvus" and metric_type_upper == "COSINE":
            return max(0.0, min(1.0, (raw_score + 1) / 2))

        if metric_type_upper == "IP":
            return max(0.0, min(1.0, (raw_score + 1) / 2))

        if metric_type_upper == "L2":
            return max(0.0, min(1.0, 1 / (1 + raw_score / self.MAX_L2_DISTANCE)))

        if vdb == "dashvector" and metric_type_upper == "COSINE":
            return max(0.0, min(1.0, 1 - (raw_score / 2)))

        return max(0.0, min(1.0, raw_score))

    def _standardize_rerank_score(
        self,
        raw_score: float,
        score_direction: str,
        score_min: float = 0.0,
        score_max: float = 1.0,
    ) -> float:
        """将 Rerank 原始分数标准化为 [0,1] 相似度，越大越好。"""
        if score_direction == "higher_better":
            if score_max > score_min:
                normalized = (raw_score - score_min) / (score_max - score_min)
            else:
                normalized = raw_score
            return max(0.0, min(1.0, normalized))
        else:
            if score_max > score_min:
                normalized = (raw_score - score_min) / (score_max - score_min)
                similarity = 1.0 - normalized
            else:
                similarity = 1.0 / (1.0 + raw_score)
            return max(0.0, min(1.0, similarity))

    def _check_threshold_pass(
        self,
        raw_score: float,
        threshold: float,
        threshold_type: str,
        metric_type: str,
        vector_db_name: str,
    ) -> bool:
        """检查原始分数是否通过阈值过滤。"""
        metric_type_upper = metric_type.upper() if metric_type else "COSINE"
        vdb = (vector_db_name or "").strip().lower()

        if threshold_type == "similarity":
            if vdb == "milvus" and metric_type_upper == "COSINE":
                # Milvus COSINE: [-1, 1], higher=more similar; sim = (raw+1)/2
                min_threshold = threshold * 2 - 1
                return raw_score >= min_threshold
            elif vdb == "dashvector" and metric_type_upper == "COSINE":
                # DashVector COSINE: [0, 2], lower=more similar; sim = 1 - raw/2
                max_threshold = (1 - threshold) * 2
                return raw_score <= max_threshold
            elif metric_type_upper == "L2":
                # _standardize_vector_score maps L2 as sim = 1/(1 + d/MAX)
                # inverse: d_max = MAX * (1/sim - 1)
                if threshold <= 0:
                    return True
                max_raw_distance = self.MAX_L2_DISTANCE * (1.0 / threshold - 1.0)
                return raw_score <= max_raw_distance
            elif metric_type_upper == "IP":
                # IP: sim = (raw+1)/2; sim >= t → raw >= 2t-1
                return raw_score >= 2.0 * threshold - 1.0
            elif vdb == "chroma" and metric_type_upper in ("L2", "EUCLIDEAN"):
                # Chroma L2/Euclidean: standardized via 1/(1+d/MAX); same inverse as generic L2
                if threshold <= 0:
                    return True
                return raw_score <= self.MAX_L2_DISTANCE * (1.0 / threshold - 1.0)
            elif vdb == "chroma":
                # Chroma COSINE/IP: sim = 1 - raw/2; sim >= t → raw <= 2*(1-t)
                return raw_score <= 2.0 * (1.0 - threshold)
            else:
                return raw_score >= threshold
        else:
            if vdb == "milvus" and metric_type_upper == "COSINE":
                # Milvus COSINE: distance = (1 - raw)/2; distance <= t → raw >= 1 - 2t
                return raw_score >= 1.0 - 2.0 * threshold
            elif vdb == "dashvector" and metric_type_upper == "COSINE":
                # DashVector COSINE: distance = raw/2; distance <= t → raw <= 2t
                return raw_score <= 2.0 * threshold
            elif metric_type_upper == "L2":
                # distance 模式：threshold 本身就是距离上限，直接比较
                return raw_score <= threshold
            elif metric_type_upper == "IP":
                # IP: distance = (1-raw)/2; distance<=t → raw >= 1-2t
                return raw_score >= 1.0 - 2.0 * threshold
            else:
                return raw_score <= threshold

        return False  # unreachable

    # ---- BM25 + RRF 混合检索 ----

    @staticmethod
    def _tokenize_bm25(text: str) -> list:
        """拆分文本为 BM25 检索 token（CJK 字符逐字 + 字二元组，拉丁字符按词）"""
        import re
        text_l = text.lower()
        cjk = re.findall(r'[一-鿿㐀-䶿]', text_l)
        bigrams = [cjk[i] + cjk[i + 1] for i in range(len(cjk) - 1)]
        latin = re.findall(r'[a-z0-9]+', text_l)
        return cjk + bigrams + latin

    @classmethod
    def _bm25_scores(cls, query_text: str, texts: list, k1: float = 1.5, b: float = 0.75) -> list:
        """计算查询对各文档的 BM25 Okapi 分数列表"""
        import math
        query_terms = cls._tokenize_bm25(query_text)
        if not query_terms or not texts:
            return [0.0] * len(texts)

        corpus = [cls._tokenize_bm25(t) for t in texts]
        n_docs = len(corpus)
        avgdl = sum(len(d) for d in corpus) / n_docs if n_docs else 1.0

        doc_freq: dict = {}
        for doc in corpus:
            for term in set(doc):
                doc_freq[term] = doc_freq.get(term, 0) + 1

        def idf(term: str) -> float:
            n = doc_freq.get(term, 0)
            return math.log((n_docs - n + 0.5) / (n + 0.5) + 1)

        scores = []
        for doc in corpus:
            tf: dict = {}
            for term in doc:
                tf[term] = tf.get(term, 0) + 1
            dl = len(doc) or 1
            score = 0.0
            for term in query_terms:
                if term in tf:
                    f = tf[term]
                    score += idf(term) * f * (k1 + 1) / (f + k1 * (1 - b + b * dl / avgdl))
            scores.append(score)
        return scores

    @staticmethod
    def _rrf_fuse(results: list, bm25_scores: list, rrf_k: int = 60) -> list:
        """用 RRF 融合向量排名与 BM25 排名，返回重排序结果（score 替换为归一化 RRF 分）"""
        n = len(results)
        if n == 0:
            return results

        bm25_order = sorted(range(n), key=lambda i: bm25_scores[i], reverse=True)
        bm25_rank = [0] * n
        for rank, orig in enumerate(bm25_order, 1):
            bm25_rank[orig] = rank

        rrf = [1.0 / (rrf_k + (i + 1)) + 1.0 / (rrf_k + bm25_rank[i]) for i in range(n)]
        max_rrf = max(rrf) or 1.0

        rrf_order = sorted(range(n), key=lambda i: rrf[i], reverse=True)
        reranked = []
        for new_rank, orig in enumerate(rrf_order, 1):
            r = results[orig]
            r.score = rrf[orig] / max_rrf
            r.rank = new_rank
            reranked.append(r)
        return reranked

    # ---- 缓存 ----

    @classmethod
    def _normalize_query(cls, text: str) -> str:
        return " ".join((text or "").strip().split())

    @classmethod
    def _cache_get(cls, key: str):
        item = cls._cache.get(key)
        if not item:
            return None
        if item["expires_at"] < time.time():
            cls._cache.pop(key, None)
            return None
        cls._cache.move_to_end(key)  # true LRU: move hit to MRU end
        return copy.deepcopy(item["data"])

    @classmethod
    def _cache_set(cls, key: str, data):
        cls._cache.pop(key, None)
        cls._cache[key] = {
            "expires_at": time.time() + cls._cache_ttl_seconds,
            "data": data,
        }
        while len(cls._cache) > cls._CACHE_MAX_SIZE:
            cls._cache.popitem(last=False)

    def _build_cache_key(self, request: SimilaritySearchRequest) -> str:
        # 包含 backend 连接标识，防止不同向量库实例 key 碰撞
        try:
            conn_fingerprint = hashlib.sha256(
                json.dumps(self._vector_db_config.connection_config, sort_keys=True, default=str).encode()
            ).hexdigest()[:16]
        except Exception:
            conn_fingerprint = str(id(self._vector_db_config))[:16]

        payload = {
            "_backend": f"{self._vector_db_config.vector_db_name}:{conn_fingerprint}",
            "provider": request.provider,
            "vector_db_name": request.vector_db_name,
            "collection_name": request.collection_name,
            "embedding_provider": request.embedding_provider,
            "embedding_model": request.embedding_model,
            "embedding_model_config": json.dumps(self._embedding_config.model_config, sort_keys=True, default=str),
            "dimension": request.dimension,
            "metric_type": request.metric_type,
            "top_k": request.top_k,
            "recall_top_k": request.recall_top_k,
            "threshold": request.threshold,
            "threshold_type": request.threshold_type,
            "filter_expression": request.filter_expression,
            "partition_names": sorted(request.partition_names) if request.partition_names else None,
            "consistency_level": request.consistency_level,
            "search_params": request.search_params,
            "output_fields": request.output_fields,
            "offset": request.offset,
            "rerank_provider": request.rerank_provider,
            "rerank_model": request.rerank_model,
            "rerank_model_config": request.rerank_model_config,
            "rerank_top_n": request.rerank_top_n,
            "rerank_threshold": request.rerank_threshold,
            "enable_bm25": request.enable_bm25,
        }
        raw = self._normalize_query(request.query_text) + "|" + json.dumps(
            payload, sort_keys=True, separators=(",", ":")
        )
        digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]
        return f"retrieval_cache:{digest}"

    async def _text_to_vector(
        self,
        text: str,
        dimension: Optional[int] = None,
    ) -> List[float]:
        """将文本转换为向量（使用构造时注入的 embed 策略）"""
        dims = self._embedding_config.model_config.get("dimensions", [768])
        if dimension is None:
            dimension = dims[0] if isinstance(dims, list) and dims else (dims if isinstance(dims, int) else 768)

        max_input_length = self._embedding_config.model_config.get("max_input_length")
        tokenizer_path = self._embedding_config.model_config.get("tokenizer_path")

        text_to_embed = text
        if max_input_length and tokenizer_path:
            token_count = await asyncio.to_thread(count_tokens, text, tokenizer_path)
            if token_count > max_input_length:
                logger.warning(
                    "文本长度超限，将截断 | token_count=%d | max=%d",
                    token_count, max_input_length,
                )
                text_to_embed = await asyncio.to_thread(
                    truncate_by_tokens, text, max_input_length, tokenizer_path
                )

        _embed_timeout = float(os.getenv("EMBEDDING_TIMEOUT", "60"))
        try:
            vector = await asyncio.wait_for(
                asyncio.to_thread(self._embed_strategy.embed, text_to_embed, dimension),
                timeout=_embed_timeout,
            )
        except asyncio.TimeoutError:
            raise RuntimeError(
                f"Embedding 调用超时（>{_embed_timeout}s），请检查 "
                f"{self._embedding_config.provider} 服务是否可用"
            )
        return vector

    async def search(
        self,
        request: SimilaritySearchRequest,
        provided_query_vector: Optional[List[float]] = None,
    ) -> Union[VectorSearchResponse, RerankResponse]:
        """向量相似度检索（支持可选的 Rerank）。

        与原始实现相同的语义，但不再从数据库查询策略/配置。
        Rerank 配置直接从 request.rerank_model_config 读取。
        """
        cache_key = None
        if provided_query_vector is None and request.query_text:
            cache_key = self._build_cache_key(request)
            cached = self._cache_get(cache_key)
            if cached is not None:
                logger.info("[检索缓存] 状态=命中 知识库=%s 键=%s", request.collection_name, cache_key)
                return cached

        # 判断是否启用 Rerank
        enable_rerank = request.rerank_provider is not None and request.rerank_model is not None

        # 确定向量检索的召回数量
        if enable_rerank:
            recall_count = request.recall_top_k or 20
            if request.top_k != 10:
                logger.debug("[精排配置] 已启用精排 原top_k已忽略 召回上限=%d", recall_count)
        else:
            recall_count = request.top_k

        logger.debug(
            "[文档检索] 状态=开始 知识库=%s 检索方式=%s 精排=%s 召回上限=%d 阈值=%s 度量=%s",
            request.collection_name,
            "混合检索" if request.enable_bm25 else "向量检索",
            "启用" if enable_rerank else "关闭",
            recall_count,
            request.threshold if request.threshold is not None else "无",
            request.metric_type or "COSINE",
        )

        # Step 1: 执行向量相似度检索（召回）
        strategy = self._strategy

        # 确定查询向量
        query_vector: List[float]
        if provided_query_vector is not None:
            query_vector = provided_query_vector
        elif request.query_text:
            query_vector = await self._text_to_vector(
                text=request.query_text,
                dimension=request.dimension,
            )
        else:
            raise ValueError("必须提供 provided_query_vector 或非空的 query_text")

        # 构建搜索参数
        params = {}
        if request.metric_type:
            params["metric_type"] = request.metric_type
        if request.search_params:
            params.update(request.search_params)

        _search_timeout = float(os.getenv("VECTOR_SEARCH_TIMEOUT", "60"))
        search_start = time.time()
        logger.debug(
            "[向量检索] 状态=开始 知识库=%s 召回上限=%d",
            request.collection_name, recall_count,
        )
        try:
            raw_response = await asyncio.wait_for(
                asyncio.to_thread(
                    lambda: strategy.similarity_search(
                        collection_name=request.collection_name,
                        query_vector=query_vector,
                        top_k=recall_count,
                        expr=request.filter_expression,
                        output_fields=request.output_fields,
                        partition_names=request.partition_names,
                        consistency_level=request.consistency_level,
                        timeout=request.timeout,
                        offset=request.offset,
                        **params,
                    )
                ),
                timeout=_search_timeout,
            )
        except asyncio.TimeoutError:
            raise RuntimeError(
                f"向量检索超时（>{_search_timeout}s），请检查 {request.vector_db_name} 服务是否可用"
            )
        search_latency_ms = round((time.time() - search_start) * 1000, 1)
        raw_response.search_latency_ms = search_latency_ms  # type: ignore[attr-defined]

        actual_metric_type = raw_response.metric_type or request.metric_type or "COSINE"
        raw_response.metric_type = actual_metric_type
        raw_response.vector_db_name = request.vector_db_name

        # 应用分数标准化和阈值过滤
        filtered_results = []
        for result in raw_response.results:
            raw_score = result.score
            result.raw_score = raw_score

            standardized_score = self._standardize_vector_score(
                raw_score=raw_score,
                metric_type=actual_metric_type,
                vector_db_name=request.vector_db_name,
            )

            if not enable_rerank and request.threshold is not None:
                if not self._check_threshold_pass(
                    raw_score=raw_score,
                    threshold=request.threshold,
                    threshold_type=request.threshold_type or "similarity",
                    metric_type=actual_metric_type,
                    vector_db_name=request.vector_db_name,
                ):
                    continue

            result.score = standardized_score
            filtered_results.append(result)

        if recall_count and len(filtered_results) > recall_count:
            filtered_results = filtered_results[:recall_count]

        if request.enable_bm25 and filtered_results:
            texts = [r.content for r in filtered_results]
            bm25_sc = self._bm25_scores(request.query_text, texts)
            filtered_results = self._rrf_fuse(filtered_results, bm25_sc)
            logger.debug("[BM25+RRF] 对 %d 条召回结果应用混合检索", len(filtered_results))

        raw_response.results = filtered_results
        raw_response.total = len(filtered_results)

        _scores = [r.score for r in filtered_results] if filtered_results else []
        _retrieval_method = "混合检索" if request.enable_bm25 else "向量检索"
        _threshold_desc = (
            f"相似度阈值>={request.threshold:.2f}过滤"
            if request.threshold and not enable_rerank
            else "无阈值过滤"
        )

        if _scores:
            logger.info(
                "[检索] 步骤=%s，知识库=%s，%s，召回=%d条，分数[%.3f,%.3f]均值%.3f，耗时=%.0fms",
                _retrieval_method, request.collection_name, _threshold_desc,
                len(filtered_results), min(_scores), max(_scores), sum(_scores) / len(_scores),
                search_latency_ms,
            )
        else:
            logger.info(
                "[检索] 步骤=%s，知识库=%s，召回=0条，耗时=%.0fms",
                _retrieval_method, request.collection_name, search_latency_ms,
            )

        if not enable_rerank:
            logger.info("[检索] 输出，送入LLM候选=%d条，未启用Rerank", len(filtered_results))
            if cache_key:
                self._cache_set(cache_key, raw_response)
            return raw_response

        # ========== 以下代码仅在启用 Rerank 时执行 ==========
        # rerank_strategy 由调用方构造后注入到 request 中，lite_data_hub 无需感知具体实现
        rerank_strategy = request.rerank_strategy
        if rerank_strategy is None:
            raise ValueError(
                "启用 Rerank 时（rerank_provider/rerank_model 已设置），"
                "必须在 request.rerank_strategy 中提供已构造的 Rerank 策略实例"
            )

        if len(filtered_results) == 0:
            logger.info(
                "[文档检索] 状态=完成 知识库=%s 检索方式=%s 召回=0 精排=%s/%s 检索耗时毫秒=%.1f",
                request.collection_name, _retrieval_method,
                request.rerank_provider, request.rerank_model,
                search_latency_ms,
            )
            empty_response = RerankResponse(
                results=[],
                total=0,
                query=request.query_text,
                model_used=request.rerank_model,
                execution_time=0.0,
                provider=request.rerank_provider,
                recall_count=0,
                rerank_count=0,
                rerank_tokens=0,
                metric_type=actual_metric_type,
                vector_db_name=request.vector_db_name,
                search_latency_ms=search_latency_ms,
            )
            if cache_key:
                self._cache_set(cache_key, empty_response)
            return empty_response

        # 使用 request 中直接提供的 rerank_model_config（不从 DB 查询）
        model_config: Dict[str, Any] = dict(request.rerank_model_config or {})

        # Step 3: 执行 Rerank（策略实例由调用方通过 request.rerank_strategy 注入）
        _rerank_input_count = len(filtered_results)
        rerank_start = time.time()
        rerank_response = await rerank_strategy.rerank(
            query=request.query_text,
            search_results=filtered_results,
            top_n=request.rerank_top_n,
        )
        _rerank_elapsed = time.time() - rerank_start

        score_direction = model_config.get("score_direction", "higher_better")
        score_min = float(model_config.get("score_min", 0.0))
        score_max = float(model_config.get("score_max", 1.0))

        filtered_rerank_results = []
        for result in rerank_response.results:
            if not hasattr(result, "provider_raw_data") or result.provider_raw_data is None:
                result.provider_raw_data = {}
            result.provider_raw_data["rerank_raw_score"] = result.rerank_score

            standardized_rerank_score = self._standardize_rerank_score(
                raw_score=result.rerank_score,
                score_direction=score_direction,
                score_min=score_min,
                score_max=score_max,
            )
            result.rerank_score = standardized_rerank_score

            if request.rerank_threshold is not None:
                if standardized_rerank_score < request.rerank_threshold:
                    continue

            filtered_rerank_results.append(result)

        if request.rerank_top_n and len(filtered_rerank_results) > request.rerank_top_n:
            filtered_rerank_results = filtered_rerank_results[:request.rerank_top_n]

        for rank, result in enumerate(filtered_rerank_results, start=1):
            result.rerank_rank = rank

        rerank_response.results = filtered_rerank_results
        rerank_response.total = len(filtered_rerank_results)
        rerank_response.rerank_count = len(filtered_rerank_results)

        _rerank_scores = [r.rerank_score for r in filtered_rerank_results] if filtered_rerank_results else []
        _threshold_dropped = _rerank_input_count - len(filtered_rerank_results)
        _final_count = len(filtered_rerank_results)

        if _rerank_scores:
            logger.info(
                "[检索] 步骤=Rerank精排，模型=%s/%s，输入=%d，精排后=%d条，阈值过滤=%d，"
                "分数[%.3f,%.3f]均值%.3f，耗时=%.2fs",
                request.rerank_provider, request.rerank_model,
                _rerank_input_count, _final_count,
                _threshold_dropped, min(_rerank_scores), max(_rerank_scores),
                sum(_rerank_scores) / len(_rerank_scores), _rerank_elapsed,
            )
        else:
            logger.info(
                "[检索] 步骤=Rerank精排，模型=%s/%s，输入=%d，精排后=0条，耗时=%.2fs",
                request.rerank_provider, request.rerank_model,
                _rerank_input_count, _rerank_elapsed,
            )
        logger.info("[检索] 输出，送入LLM候选=%d条", _final_count)

        rerank_response.metric_type = actual_metric_type
        rerank_response.vector_db_name = request.vector_db_name
        rerank_response.search_latency_ms = search_latency_ms

        if cache_key:
            self._cache_set(cache_key, rerank_response)
        return rerank_response
