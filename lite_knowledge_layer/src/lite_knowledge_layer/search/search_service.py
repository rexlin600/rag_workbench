"""
向量相似度检索服务层
提供向量相似度检索功能，支持可选的 Rerank 重排序
"""
from __future__ import annotations

import asyncio
import copy
import hashlib
import json
import os
import time
from collections import OrderedDict
from typing import TYPE_CHECKING, List, Optional, Union

from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

import logging

from lite_knowledge_layer.engine.vector_store.base import (
    VectorDataQueryResult,
    VectorSearchResponse,
    VectorSearchResult,
)
from lite_knowledge_layer.engine.vector_store.factory import VectorStoreStrategyFactory
from lite_knowledge_layer.schemas.pipeline.req.similarity_search_req import SimilaritySearchRequest
from lite_knowledge_layer.schemas.pipeline.dto.rerank_dto import RerankResponse

logger = logging.getLogger(__name__)


class SimilaritySearchService:
    """向量相似度检索服务层"""

    MAX_L2_DISTANCE = 10.0
    _cache: OrderedDict[str, dict] = OrderedDict()
    _cache_ttl_seconds = int(os.getenv("RETRIEVAL_CACHE_TTL", "1800"))
    _CACHE_MAX_SIZE: int = int(os.getenv("RETRIEVAL_CACHE_MAX_SIZE", "256"))

    def __init__(self, session: AsyncSession):
        self.session = session

    async def _get_strategy(self, provider: str, vector_db_name: str):
        """获取对应的向量存储策略实例"""
        from lite_knowledge_layer.models.vector_database import VectorDatabase

        stmt = select(VectorDatabase).where(
            and_(
                VectorDatabase.provider == provider,
                VectorDatabase.vector_db_name == vector_db_name
            )
        )
        result = await self.session.execute(stmt)
        vector_db = result.scalar_one_or_none()

        if not vector_db:
            raise ValueError(f"未找到向量数据库配置: {provider}/{vector_db_name}")

        if not vector_db.enable:
            raise ValueError(f"向量数据库 {provider}/{vector_db_name} 未启用")

        config = {}
        if isinstance(vector_db.parameters, list):
            for param in vector_db.parameters:
                name = param.get("name")
                value = param.get("value")
                if value is None or value == "":
                    value = param.get("default")
                if name:
                    config[name] = value
        else:
            config = vector_db.parameters

        return VectorStoreStrategyFactory.get_strategy(vector_db_name, config)

    async def _get_embedding_model(self, provider: str, model_name: str):
        """获取嵌入模型配置"""
        from lite_model_layer.models.embedding_model import EmbeddingModel

        stmt = select(EmbeddingModel).where(
            and_(
                EmbeddingModel.provider == provider,
                EmbeddingModel.model_name == model_name
            )
        )
        result = await self.session.execute(stmt)
        embedding_model = result.scalar_one_or_none()

        if not embedding_model:
            raise ValueError(f"未找到嵌入模型: {provider}/{model_name}")

        if not embedding_model.is_enabled:
            raise ValueError(f"嵌入模型 {provider}/{model_name} 未启用")

        return embedding_model

    async def create_embed_fn(
        self,
        provider: str,
        model_name: str,
        dimension: Optional[int] = None,
    ):
        """
        返回异步 embed callable，供 MemoryBuilder 做语义相关性评分

        返回的 callable 签名：async (texts: list[str]) -> list[list[float]]
        """
        from lite_model_layer.providers.embedding.factory import EmbeddingStrategyFactory

        embedding_model = await self._get_embedding_model(provider, model_name)
        if dimension is None:
            if not embedding_model.dimensions:
                raise ValueError(f"嵌入模型 {provider}/{model_name} 未配置维度")
            dimension = embedding_model.dimensions[0]

        model_config = {
            "dimensions": embedding_model.dimensions,
            "is_local": embedding_model.is_local,
            "max_input_length": embedding_model.max_input_length,
            "tokenizer_path": embedding_model.tokenizer_path,
        }
        strategy = await asyncio.to_thread(
            EmbeddingStrategyFactory.create, provider, model_name, model_config,
        )
        _dim = dimension
        _provider = provider

        async def _embed(texts: list) -> list:
            _timeout = float(os.getenv("MEMORY_EMBED_TIMEOUT", "30"))
            try:
                result = await asyncio.wait_for(
                    asyncio.to_thread(strategy.embed_batch, texts, _dim),
                    timeout=_timeout,
                )
                logger.debug("[记忆向量化] 提供方=%s 文本数=%d 结果=成功", _provider, len(texts))
                return result
            except asyncio.TimeoutError:
                raise RuntimeError(
                    f"[记忆向量化] 超时秒>{_timeout} 提供方={_provider}"
                )

        _embed._embed_provider = provider
        _embed._embed_model = model_name
        _embed._embed_dimension = _dim
        _embed._embed_is_local = bool(embedding_model.is_local)
        _embed._embed_source = "SimilaritySearchService.create_embed_fn"
        _embed._embed_display = f"{provider}/{model_name}"

        return _embed

    def _standardize_vector_score(
        self,
        raw_score: float,
        metric_type: str,
        vector_db_name: str
    ) -> float:
        """将向量检索的原始分数标准化为相似度分数 [0, 1]"""
        metric_type_upper = metric_type.upper() if metric_type else "COSINE"

        if vector_db_name == "Chroma":
            if metric_type_upper in ("COSINE", "IP", "DOTPRODUCT"):
                return max(0.0, min(1.0, 1.0 - raw_score / 2.0))
            else:
                return max(0.0, min(1.0, 1.0 / (1.0 + raw_score / self.MAX_L2_DISTANCE)))

        if vector_db_name == "Milvus" and metric_type_upper == "COSINE":
            return max(0.0, min(1.0, (raw_score + 1) / 2))

        if metric_type_upper == "IP":
            return max(0.0, min(1.0, (raw_score + 1) / 2))

        if metric_type_upper == "L2":
            return max(0.0, min(1.0, 1 / (1 + raw_score / self.MAX_L2_DISTANCE)))

        if vector_db_name == "DashVector" and metric_type_upper == "COSINE":
            return max(0.0, min(1.0, 1 - (raw_score / 2)))

        return max(0.0, min(1.0, raw_score))

    def _standardize_rerank_score(
        self,
        raw_score: float,
        score_direction: str,
        score_min: float = 0.0,
        score_max: float = 1.0
    ) -> float:
        """将 Rerank 的原始分数标准化为相似度分数 [0, 1]"""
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
        vector_db_name: str
    ) -> bool:
        """检查原始分数是否通过阈值过滤"""
        metric_type_upper = metric_type.upper() if metric_type else "COSINE"

        if threshold_type == "similarity":
            if vector_db_name == "Milvus" and metric_type_upper == "COSINE":
                min_threshold = threshold * 2 - 1
                return raw_score >= min_threshold
            elif vector_db_name == "DashVector" and metric_type_upper == "COSINE":
                max_threshold = (1 - threshold) * 2
                return raw_score <= max_threshold
            elif metric_type_upper == "L2":
                return raw_score <= (threshold * self.MAX_L2_DISTANCE)
            elif metric_type_upper == "IP":
                return raw_score >= threshold
            else:
                return raw_score >= threshold
        else:
            if vector_db_name == "Milvus" and metric_type_upper == "COSINE":
                max_threshold = threshold * 2 - 1
                return raw_score <= max_threshold
            elif vector_db_name == "DashVector" and metric_type_upper == "COSINE":
                min_threshold = (1 - threshold) * 2
                return raw_score >= min_threshold
            elif metric_type_upper == "L2":
                return raw_score <= (threshold * self.MAX_L2_DISTANCE)
            elif metric_type_upper == "IP":
                return raw_score <= threshold
            else:
                return raw_score <= threshold

        return False

    @staticmethod
    def _tokenize_bm25(text: str) -> list:
        """拆分文本为 BM25 检索 token"""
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
        """用 RRF 融合向量排名与 BM25 排名"""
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

    @classmethod
    def _build_cache_key(cls, request: SimilaritySearchRequest) -> str:
        payload = {
            "provider": request.provider,
            "vector_db_name": request.vector_db_name,
            "collection_name": request.collection_name,
            "embedding_provider": request.embedding_provider,
            "embedding_model": request.embedding_model,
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
            "rerank_top_n": request.rerank_top_n,
            "rerank_threshold": request.rerank_threshold,
            "enable_bm25": request.enable_bm25,
        }
        raw = cls._normalize_query(request.query_text) + "|" + json.dumps(
            payload, sort_keys=True, separators=(",", ":")
        )
        digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]
        return f"retrieval_cache:{digest}"

    async def _text_to_vector(
        self,
        text: str,
        provider: str,
        model_name: str,
        dimension: Optional[int] = None
    ) -> List[float]:
        """将文本转换为向量"""
        from lite_model_layer.providers.embedding.factory import EmbeddingStrategyFactory
        from lite_knowledge_layer.utils.tokenizer_utils import count_tokens, truncate_by_tokens

        embedding_model = await self._get_embedding_model(provider, model_name)

        if dimension is None:
            if not embedding_model.dimensions:
                raise ValueError(f"嵌入模型 {provider}/{model_name} 未配置支持的维度列表")
            dimension = embedding_model.dimensions[0]
        elif dimension not in embedding_model.dimensions:
            raise ValueError(
                f"维度 {dimension} 不在模型支持的维度列表 {embedding_model.dimensions} 中"
            )

        model_config = {
            "dimensions": embedding_model.dimensions,
            "is_local": embedding_model.is_local,
            "max_input_length": embedding_model.max_input_length,
            "tokenizer_path": embedding_model.tokenizer_path,
        }
        embedding_strategy = await asyncio.to_thread(
            EmbeddingStrategyFactory.create,
            provider,
            model_name,
            model_config,
        )

        text_to_embed = text
        if embedding_model.max_input_length and embedding_model.tokenizer_path:
            token_count = await asyncio.to_thread(count_tokens, text, embedding_model.tokenizer_path)
            if token_count > embedding_model.max_input_length:
                logger.warning(
                    "文本长度超限，将截断, token_count=%d, max=%d", token_count, embedding_model.max_input_length
                )
                text_to_embed = await asyncio.to_thread(
                    truncate_by_tokens, text, embedding_model.max_input_length, embedding_model.tokenizer_path
                )

        _embed_timeout = float(os.getenv("EMBEDDING_TIMEOUT", "60"))
        try:
            vector = await asyncio.wait_for(
                asyncio.to_thread(embedding_strategy.embed, text_to_embed, dimension),
                timeout=_embed_timeout,
            )
        except asyncio.TimeoutError:
            raise RuntimeError(f"Embedding 调用超时（>{_embed_timeout}s），请检查 {provider} 服务是否可用")

        return vector

    async def _get_rerank_config(self, provider: str, model_name: str):
        """获取 Rerank 模型配置"""
        from lite_model_layer.models.rerank_config import RerankConfig

        stmt = select(RerankConfig).where(
            and_(
                RerankConfig.provider == provider,
                RerankConfig.model_name == model_name
            )
        )
        result = await self.session.execute(stmt)
        rerank_config = result.scalar_one_or_none()

        if not rerank_config:
            all_stmt = select(RerankConfig).where(RerankConfig.provider == provider)
            all_result = await self.session.execute(all_stmt)
            all_configs = all_result.scalars().all()
            available_models = [c.model_name for c in all_configs]
            raise ValueError(
                f"[精排配置] 未找到模型配置 提供方='{provider}' 模型='{model_name}' "
                f"可用模型={available_models if available_models else '(无)'}"
            )

        if not rerank_config.is_enabled:
            raise ValueError(f"Rerank 模型 {provider}/{model_name} 未启用")

        return rerank_config

    async def search(
        self,
        request: SimilaritySearchRequest,
        provided_query_vector: Optional[List[float]] = None,
    ) -> Union[VectorSearchResponse, RerankResponse]:
        """
        向量相似度检索（支持可选的 Rerank）

        Args:
            request: 相似度检索请求对象
            provided_query_vector: 内部使用：直接提供查询向量

        Returns:
            VectorSearchResponse 或 RerankResponse
        """
        cache_key = None
        if provided_query_vector is None and request.query_text:
            cache_key = self._build_cache_key(request)
            cached = self._cache_get(cache_key)
            if cached is not None:
                logger.info("[检索缓存] 状态=命中 知识库=%s 键=%s", request.collection_name, cache_key)
                return cached

        enable_rerank = request.rerank_provider is not None and request.rerank_model is not None

        if enable_rerank:
            recall_count = request.recall_top_k or 20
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

        strategy = await self._get_strategy(request.provider, request.vector_db_name)

        query_vector: List[float]
        if provided_query_vector is not None:
            query_vector = provided_query_vector
        elif request.query_text and request.embedding_provider and request.embedding_model:
            query_vector = await self._text_to_vector(
                text=request.query_text,
                provider=request.embedding_provider,
                model_name=request.embedding_model,
                dimension=request.dimension
            )
        else:
            raise ValueError("必须提供 provided_query_vector 或 (query_text + embedding_provider + embedding_model)")

        params = {}
        if request.metric_type:
            params["metric_type"] = request.metric_type
        if request.search_params:
            params.update(request.search_params)

        _search_timeout = float(os.getenv("VECTOR_SEARCH_TIMEOUT", "60"))
        search_start = time.time()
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
                        **params
                    )
                ),
                timeout=_search_timeout,
            )
        except asyncio.TimeoutError:
            raise RuntimeError(f"向量检索超时（>{_search_timeout}s），请检查 {request.vector_db_name} 服务是否可用")
        search_latency_ms = round((time.time() - search_start) * 1000, 1)
        raw_response.search_latency_ms = search_latency_ms

        actual_metric_type = raw_response.metric_type or request.metric_type or "COSINE"
        raw_response.metric_type = actual_metric_type
        raw_response.vector_db_name = request.vector_db_name

        filtered_results = []
        for result in raw_response.results:
            raw_score = result.score
            result.raw_score = raw_score

            standardized_score = self._standardize_vector_score(
                raw_score=raw_score,
                metric_type=actual_metric_type,
                vector_db_name=request.vector_db_name
            )

            if not enable_rerank and request.threshold is not None:
                if standardized_score < request.threshold:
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
        _threshold_desc = f"相似度阈值>={request.threshold:.2f}过滤" if request.threshold and not enable_rerank else "无阈值过滤"

        if _scores:
            logger.info(
                "[检索] 步骤=%s, 知识库=%s, %s, 召回=%d条, 分数[%.3f,%.3f]均值%.3f, 耗时=%.0fms",
                _retrieval_method, request.collection_name, _threshold_desc,
                len(filtered_results), min(_scores), max(_scores), sum(_scores) / len(_scores),
                search_latency_ms,
            )
        else:
            logger.info(
                "[检索] 步骤=%s, 知识库=%s, 召回=0条, 耗时=%.0fms",
                _retrieval_method, request.collection_name, search_latency_ms,
            )

        if not enable_rerank:
            logger.info("[检索] 输出, 送入LLM候选=%d条, 未启用Rerank", len(filtered_results))
            if cache_key:
                self._cache_set(cache_key, raw_response)
            return raw_response

        from lite_model_layer.providers.rerank.factory import RerankStrategyFactory

        if len(filtered_results) == 0:
            logger.info(
                "[文档检索] 状态=完成 知识库=%s 精排=%s/%s 检索耗时毫秒=%.1f",
                request.collection_name,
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
                search_latency_ms=search_latency_ms
            )
            if cache_key:
                self._cache_set(cache_key, empty_response)
            return empty_response

        rerank_config = await self._get_rerank_config(request.rerank_provider, request.rerank_model)

        model_config = {}
        if isinstance(rerank_config.parameters, list):
            for param in rerank_config.parameters:
                name = param.get("name")
                value = param.get("value")
                if value is None or value == "":
                    value = param.get("default")
                if name:
                    model_config[name] = value
        else:
            model_config = rerank_config.parameters

        if rerank_config.base_url:
            model_config["base_url"] = rerank_config.base_url

        rerank_strategy = RerankStrategyFactory.create(
            request.rerank_provider,
            request.rerank_model,
            model_config
        )

        _rerank_input_count = len(filtered_results)
        rerank_start = time.time()
        rerank_response = await rerank_strategy.rerank(
            query=request.query_text,
            search_results=filtered_results,
            top_n=request.rerank_top_n
        )
        _rerank_elapsed = time.time() - rerank_start

        score_direction = getattr(rerank_config, 'score_direction', 'higher_better')
        score_min = getattr(rerank_config, 'score_min', 0.0)
        score_max = getattr(rerank_config, 'score_max', 1.0)

        filtered_rerank_results = []
        for result in rerank_response.results:
            if not hasattr(result, 'provider_raw_data'):
                result.provider_raw_data = {}
            result.provider_raw_data['rerank_raw_score'] = result.rerank_score

            standardized_rerank_score = self._standardize_rerank_score(
                raw_score=result.rerank_score,
                score_direction=score_direction,
                score_min=score_min,
                score_max=score_max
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
                "[检索] 步骤=Rerank精排, 模型=%s/%s, 输入=%d, 精排后=%d条, 阈值过滤=%d, 分数[%.3f,%.3f]均值%.3f, 耗时=%.2fs",
                request.rerank_provider, request.rerank_model,
                _rerank_input_count, _final_count,
                _threshold_dropped, min(_rerank_scores), max(_rerank_scores),
                sum(_rerank_scores) / len(_rerank_scores), _rerank_elapsed,
            )
        else:
            logger.info(
                "[检索] 步骤=Rerank精排, 模型=%s/%s, 输入=%d, 精排后=0条, 耗时=%.2fs",
                request.rerank_provider, request.rerank_model,
                _rerank_input_count, _rerank_elapsed,
            )
        logger.info("[检索] 输出, 送入LLM候选=%d条", _final_count)

        rerank_response.metric_type = actual_metric_type
        rerank_response.vector_db_name = request.vector_db_name
        rerank_response.search_latency_ms = search_latency_ms

        if cache_key:
            self._cache_set(cache_key, rerank_response)
        return rerank_response


# 向后兼容别名
SearchService = SimilaritySearchService
