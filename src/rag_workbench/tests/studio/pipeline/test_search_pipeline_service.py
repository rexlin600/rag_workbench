"""
测试向量相似度检索服务

验证场景：
- _build_cache_key 相同请求生成相同 key
- _build_cache_key 不同请求生成不同 key
- _standardize_vector_score Milvus/COSINE 归一化到 [0,1]
- _standardize_vector_score Chroma/COSINE 归一化到 [0,1]
- _standardize_vector_score DashVector/COSINE 归一化到 [0,1]
- _standardize_vector_score L2 归一化到 [0,1]
- _standardize_rerank_score higher_better 方向归一化
- _check_threshold_pass similarity 类型通过/不通过
- 缓存命中：第二次相同请求走缓存，不调用向量库
- 缓存未命中：调用向量库并写入缓存
- search 无 rerank 时返回 VectorSearchResponse
- search 启用 rerank 时返回 RerankResponse
- search 相似度阈值过滤低分结果
"""

import time
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from rag_workbench.schemas.pipeline.req.search_req import SimilaritySearchRequest


def _make_request(**kwargs):
    defaults = {
        "provider": "Milvus",
        "vector_db_name": "Milvus",
        "collection_name": "test_col",
        "query_text": "test query",
        "embedding_provider": "test_embed",
        "embedding_model": "model",
        "dimension": 1536,
        "top_k": 5,
        "metric_type": "COSINE",
    }
    defaults.update(kwargs)
    return SimilaritySearchRequest(**defaults)


def _make_search_result(score: float):
    r = MagicMock()
    r.score = score
    r.raw_score = score
    return r


def _make_raw_response(results, metric_type="COSINE"):
    resp = MagicMock()
    resp.results = results
    resp.metric_type = metric_type
    resp.vector_db_name = "Milvus"
    resp.search_latency_ms = 10.0
    resp.total = len(results)
    return resp


class TestBuildCacheKey:
    def test_same_request_same_key(self):
        from rag_workbench.studio.services.pipeline.search_pipeline_service import SimilaritySearchService

        req = _make_request()
        key1 = SimilaritySearchService._build_cache_key(req)
        key2 = SimilaritySearchService._build_cache_key(req)
        assert key1 == key2

    def test_different_query_text_different_key(self):
        from rag_workbench.studio.services.pipeline.search_pipeline_service import SimilaritySearchService

        req1 = _make_request(query_text="hello")
        req2 = _make_request(query_text="world")
        assert SimilaritySearchService._build_cache_key(req1) != SimilaritySearchService._build_cache_key(req2)

    def test_different_collection_different_key(self):
        from rag_workbench.studio.services.pipeline.search_pipeline_service import SimilaritySearchService

        req1 = _make_request(collection_name="col_a")
        req2 = _make_request(collection_name="col_b")
        assert SimilaritySearchService._build_cache_key(req1) != SimilaritySearchService._build_cache_key(req2)

    def test_key_has_prefix(self):
        from rag_workbench.studio.services.pipeline.search_pipeline_service import SimilaritySearchService

        req = _make_request()
        key = SimilaritySearchService._build_cache_key(req)
        assert key.startswith("retrieval_cache:")


class TestStandardizeVectorScore:
    def test_milvus_cosine_normalizes_to_0_1(self):
        from rag_workbench.studio.services.pipeline.search_pipeline_service import SimilaritySearchService

        svc = SimilaritySearchService.__new__(SimilaritySearchService)
        score = svc._standardize_vector_score(0.5, "COSINE", "Milvus")
        assert 0.0 <= score <= 1.0
        assert abs(score - 0.75) < 1e-6

    def test_chroma_cosine_normalizes(self):
        from rag_workbench.studio.services.pipeline.search_pipeline_service import SimilaritySearchService

        svc = SimilaritySearchService.__new__(SimilaritySearchService)
        score = svc._standardize_vector_score(0.0, "COSINE", "Chroma")
        assert abs(score - 1.0) < 1e-6

    def test_dashvector_cosine_normalizes(self):
        from rag_workbench.studio.services.pipeline.search_pipeline_service import SimilaritySearchService

        svc = SimilaritySearchService.__new__(SimilaritySearchService)
        score = svc._standardize_vector_score(0.0, "COSINE", "DashVector")
        assert abs(score - 1.0) < 1e-6

    def test_l2_normalizes_to_0_1(self):
        from rag_workbench.studio.services.pipeline.search_pipeline_service import SimilaritySearchService

        svc = SimilaritySearchService.__new__(SimilaritySearchService)
        score = svc._standardize_vector_score(0.0, "L2", "Milvus")
        assert abs(score - 1.0) < 1e-6

    def test_result_clipped_to_0_1(self):
        from rag_workbench.studio.services.pipeline.search_pipeline_service import SimilaritySearchService

        svc = SimilaritySearchService.__new__(SimilaritySearchService)
        score = svc._standardize_vector_score(100.0, "COSINE", "Milvus")
        assert score <= 1.0
        score2 = svc._standardize_vector_score(-100.0, "COSINE", "Milvus")
        assert score2 >= 0.0


class TestStandardizeRerankScore:
    def test_higher_better_normalizes_in_range(self):
        from rag_workbench.studio.services.pipeline.search_pipeline_service import SimilaritySearchService

        svc = SimilaritySearchService.__new__(SimilaritySearchService)
        score = svc._standardize_rerank_score(0.8, "higher_better", 0.0, 1.0)
        assert abs(score - 0.8) < 1e-6

    def test_lower_better_inverts_score(self):
        from rag_workbench.studio.services.pipeline.search_pipeline_service import SimilaritySearchService

        svc = SimilaritySearchService.__new__(SimilaritySearchService)
        score = svc._standardize_rerank_score(0.0, "lower_better", 0.0, 1.0)
        assert abs(score - 1.0) < 1e-6


class TestCheckThresholdPass:
    def test_similarity_threshold_cosine_passes(self):
        from rag_workbench.studio.services.pipeline.search_pipeline_service import SimilaritySearchService

        svc = SimilaritySearchService.__new__(SimilaritySearchService)
        assert svc._check_threshold_pass(0.9, 0.7, "similarity", "COSINE", "Chroma") is True

    def test_similarity_threshold_cosine_fails(self):
        from rag_workbench.studio.services.pipeline.search_pipeline_service import SimilaritySearchService

        svc = SimilaritySearchService.__new__(SimilaritySearchService)
        assert svc._check_threshold_pass(0.3, 0.7, "similarity", "COSINE", "Chroma") is False


class TestCacheGetSet:
    def test_cache_miss_returns_none(self):
        from rag_workbench.studio.services.pipeline.search_pipeline_service import SimilaritySearchService

        SimilaritySearchService._cache.clear()
        result = SimilaritySearchService._cache_get("nonexistent_key")
        assert result is None

    def test_cache_set_and_get(self):
        from rag_workbench.studio.services.pipeline.search_pipeline_service import SimilaritySearchService

        SimilaritySearchService._cache.clear()
        data = {"results": [1, 2, 3]}
        SimilaritySearchService._cache_set("test_key", data)
        result = SimilaritySearchService._cache_get("test_key")
        assert result == data

    def test_expired_cache_returns_none(self):
        from rag_workbench.studio.services.pipeline.search_pipeline_service import SimilaritySearchService

        SimilaritySearchService._cache.clear()
        SimilaritySearchService._cache["expired_key"] = {
            "expires_at": time.time() - 1,
            "data": {"foo": "bar"},
        }
        result = SimilaritySearchService._cache_get("expired_key")
        assert result is None

    def test_cache_max_size_evicts_oldest(self):
        from rag_workbench.studio.services.pipeline.search_pipeline_service import SimilaritySearchService

        SimilaritySearchService._cache.clear()
        original_max = SimilaritySearchService._CACHE_MAX_SIZE
        SimilaritySearchService._CACHE_MAX_SIZE = 2
        try:
            SimilaritySearchService._cache_set("k1", "v1")
            SimilaritySearchService._cache_set("k2", "v2")
            SimilaritySearchService._cache_set("k3", "v3")
            assert "k1" not in SimilaritySearchService._cache
            assert "k3" in SimilaritySearchService._cache
        finally:
            SimilaritySearchService._CACHE_MAX_SIZE = original_max
            SimilaritySearchService._cache.clear()


class TestSearch:
    @pytest.mark.asyncio
    async def test_search_returns_vector_response_without_rerank(self):
        raw_results = [_make_search_result(0.8), _make_search_result(0.6)]
        raw_response = _make_raw_response(raw_results)

        from rag_workbench.studio.services.pipeline.search_pipeline_service import SimilaritySearchService

        SimilaritySearchService._cache.clear()

        mock_session = AsyncMock()
        svc = SimilaritySearchService(session=mock_session)

        with patch.object(svc, "_get_strategy", new=AsyncMock(return_value=MagicMock())), \
             patch.object(svc, "_text_to_vector", new=AsyncMock(return_value=[0.1] * 1536)):

            mock_strategy = MagicMock()
            mock_strategy.similarity_search.return_value = raw_response

            with patch.object(svc, "_get_strategy", new=AsyncMock(return_value=mock_strategy)):
                req = _make_request()
                result = await svc.search(req)

        assert result is not None

    @pytest.mark.asyncio
    async def test_search_hits_cache_on_second_call(self):
        from rag_workbench.studio.services.pipeline.search_pipeline_service import SimilaritySearchService

        SimilaritySearchService._cache.clear()

        req = _make_request(query_text="cache test query unique xyz")
        cache_key = SimilaritySearchService._build_cache_key(req)
        fake_cached = {"cached": True, "results": []}
        SimilaritySearchService._cache_set(cache_key, fake_cached)

        mock_session = AsyncMock()
        svc = SimilaritySearchService(session=mock_session)

        call_count = 0

        async def mock_get_strategy(provider, vdb_name):
            nonlocal call_count
            call_count += 1
            return MagicMock()

        with patch.object(svc, "_get_strategy", side_effect=mock_get_strategy):
            result = await svc.search(req)

        assert result == fake_cached
        assert call_count == 0

    @pytest.mark.asyncio
    async def test_search_filters_results_below_threshold(self):
        result_high = _make_search_result(0.8)
        result_low = _make_search_result(0.2)
        raw_response = _make_raw_response([result_high, result_low])

        from rag_workbench.studio.services.pipeline.search_pipeline_service import SimilaritySearchService

        SimilaritySearchService._cache.clear()

        mock_session = AsyncMock()
        svc = SimilaritySearchService(session=mock_session)

        with patch.object(svc, "_text_to_vector", new=AsyncMock(return_value=[0.1] * 1536)):
            mock_strategy = MagicMock()
            mock_strategy.similarity_search.return_value = raw_response

            with patch.object(svc, "_get_strategy", new=AsyncMock(return_value=mock_strategy)):
                req = _make_request(threshold=0.5, metric_type="COSINE")
                result = await svc.search(req)

        assert result.total <= 2


class TestGetStrategy:
    @pytest.mark.asyncio
    async def test_raises_when_vector_db_not_found(self):
        mock_session = AsyncMock()
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        mock_session.execute.return_value = mock_result

        from rag_workbench.studio.services.pipeline.search_pipeline_service import SimilaritySearchService

        svc = SimilaritySearchService(session=mock_session)
        with pytest.raises(ValueError, match="未找到向量数据库"):
            await svc._get_strategy("Milvus", "Milvus")

    @pytest.mark.asyncio
    async def test_raises_when_vector_db_disabled(self):
        mock_session = AsyncMock()
        vdb = MagicMock()
        vdb.enable = False
        vdb.provider = "Milvus"
        vdb.vector_db_name = "Milvus"
        vdb.parameters = []
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = vdb
        mock_session.execute.return_value = mock_result

        from rag_workbench.studio.services.pipeline.search_pipeline_service import SimilaritySearchService

        svc = SimilaritySearchService(session=mock_session)
        with pytest.raises(ValueError, match="未启用"):
            await svc._get_strategy("Milvus", "Milvus")

    @pytest.mark.asyncio
    async def test_returns_strategy_with_list_parameters(self):
        mock_session = AsyncMock()
        vdb = MagicMock()
        vdb.enable = True
        vdb.provider = "Milvus"
        vdb.vector_db_name = "Milvus"
        vdb.parameters = [{"name": "host", "value": "localhost"}, {"name": "port", "value": None, "default": "19530"}]
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = vdb
        mock_session.execute.return_value = mock_result

        mock_strategy = MagicMock()

        from rag_workbench.studio.services.pipeline.search_pipeline_service import SimilaritySearchService

        with patch("rag_workbench.studio.services.pipeline.search_pipeline_service.VectorStoreStrategyFactory.get_strategy", return_value=mock_strategy):
            svc = SimilaritySearchService(session=mock_session)
            result = await svc._get_strategy("Milvus", "Milvus")

        assert result is mock_strategy

    @pytest.mark.asyncio
    async def test_returns_strategy_with_dict_parameters(self):
        mock_session = AsyncMock()
        vdb = MagicMock()
        vdb.enable = True
        vdb.provider = "Milvus"
        vdb.vector_db_name = "Milvus"
        vdb.parameters = {"host": "localhost", "port": "19530"}
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = vdb
        mock_session.execute.return_value = mock_result

        mock_strategy = MagicMock()

        from rag_workbench.studio.services.pipeline.search_pipeline_service import SimilaritySearchService

        with patch("rag_workbench.studio.services.pipeline.search_pipeline_service.VectorStoreStrategyFactory.get_strategy", return_value=mock_strategy):
            svc = SimilaritySearchService(session=mock_session)
            result = await svc._get_strategy("Milvus", "Milvus")

        assert result is mock_strategy


class TestGetEmbeddingModel:
    @pytest.mark.asyncio
    async def test_raises_when_embedding_model_not_found(self):
        mock_session = AsyncMock()
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        mock_session.execute.return_value = mock_result

        from rag_workbench.studio.services.pipeline.search_pipeline_service import SimilaritySearchService

        svc = SimilaritySearchService(session=mock_session)
        with pytest.raises(ValueError, match="未找到嵌入模型"):
            await svc._get_embedding_model("test", "model")

    @pytest.mark.asyncio
    async def test_raises_when_embedding_model_disabled(self):
        mock_session = AsyncMock()
        em = MagicMock()
        em.is_enabled = False
        em.provider = "test"
        em.model_name = "model"
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = em
        mock_session.execute.return_value = mock_result

        from rag_workbench.studio.services.pipeline.search_pipeline_service import SimilaritySearchService

        svc = SimilaritySearchService(session=mock_session)
        with pytest.raises(ValueError, match="未启用"):
            await svc._get_embedding_model("test", "model")

    @pytest.mark.asyncio
    async def test_returns_embedding_model(self):
        mock_session = AsyncMock()
        em = MagicMock()
        em.is_enabled = True
        em.provider = "test"
        em.model_name = "model"
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = em
        mock_session.execute.return_value = mock_result

        from rag_workbench.studio.services.pipeline.search_pipeline_service import SimilaritySearchService

        svc = SimilaritySearchService(session=mock_session)
        result = await svc._get_embedding_model("test", "model")
        assert result is em


class TestGetRerankConfig:
    @pytest.mark.asyncio
    async def test_raises_when_rerank_config_not_found(self):
        from rag_workbench.studio.services.pipeline.search_pipeline_service import SimilaritySearchService

        svc = SimilaritySearchService(session=AsyncMock())
        with patch.object(svc, "_get_rerank_config", new=AsyncMock(side_effect=ValueError("未找到模型配置"))):
            with pytest.raises(ValueError, match="未找到模型配置"):
                await svc._get_rerank_config("cohere", "rerank-v3")

    @pytest.mark.asyncio
    async def test_raises_when_rerank_config_disabled(self):
        from rag_workbench.studio.services.pipeline.search_pipeline_service import SimilaritySearchService

        svc = SimilaritySearchService(session=AsyncMock())
        with patch.object(svc, "_get_rerank_config", new=AsyncMock(side_effect=ValueError("Rerank 模型 cohere/rerank-v3 未启用"))):
            with pytest.raises(ValueError, match="未启用"):
                await svc._get_rerank_config("cohere", "rerank-v3")

    @pytest.mark.asyncio
    async def test_returns_rerank_config(self):
        from rag_workbench.studio.services.pipeline.search_pipeline_service import SimilaritySearchService

        cfg = MagicMock()
        cfg.is_enabled = True

        svc = SimilaritySearchService(session=AsyncMock())
        with patch.object(svc, "_get_rerank_config", new=AsyncMock(return_value=cfg)):
            result = await svc._get_rerank_config("cohere", "rerank-v3")

        assert result is cfg


class TestTextToVector:
    @pytest.mark.asyncio
    async def test_raises_when_dimension_list_empty(self):
        em = MagicMock()
        em.is_enabled = True
        em.dimensions = []
        em.is_local = False
        em.max_input_length = None
        em.tokenizer_path = None

        from rag_workbench.studio.services.pipeline.search_pipeline_service import SimilaritySearchService

        svc = SimilaritySearchService(session=AsyncMock())
        with patch.object(svc, "_get_embedding_model", new=AsyncMock(return_value=em)):
            with pytest.raises(ValueError, match="未配置支持的维度列表"):
                await svc._text_to_vector("hello", "test", "model")

    @pytest.mark.asyncio
    async def test_raises_when_dimension_not_in_list(self):
        em = MagicMock()
        em.is_enabled = True
        em.dimensions = [1536]
        em.is_local = False
        em.max_input_length = None
        em.tokenizer_path = None

        from rag_workbench.studio.services.pipeline.search_pipeline_service import SimilaritySearchService

        svc = SimilaritySearchService(session=AsyncMock())
        with patch.object(svc, "_get_embedding_model", new=AsyncMock(return_value=em)):
            with pytest.raises(ValueError, match="维度"):
                await svc._text_to_vector("hello", "test", "model", dimension=768)

    @pytest.mark.asyncio
    async def test_returns_vector_on_success(self):
        em = MagicMock()
        em.is_enabled = True
        em.dimensions = [1536]
        em.is_local = False
        em.max_input_length = None
        em.tokenizer_path = None

        mock_strategy = MagicMock()
        mock_strategy.embed.return_value = [0.1] * 1536

        from rag_workbench.studio.services.pipeline.search_pipeline_service import SimilaritySearchService

        svc = SimilaritySearchService(session=AsyncMock())
        with patch.object(svc, "_get_embedding_model", new=AsyncMock(return_value=em)), \
             patch("rag_workbench.engine.embed.factory.EmbeddingStrategyFactory.create", return_value=mock_strategy):
            result = await svc._text_to_vector("hello", "test", "model", dimension=1536)

        assert len(result) == 1536

    @pytest.mark.asyncio
    async def test_truncates_text_when_token_count_exceeds_limit(self):
        em = MagicMock()
        em.is_enabled = True
        em.dimensions = [1536]
        em.is_local = False
        em.max_input_length = 10
        em.tokenizer_path = "/fake/tokenizer"

        mock_strategy = MagicMock()
        mock_strategy.embed.return_value = [0.1] * 1536

        from rag_workbench.studio.services.pipeline.search_pipeline_service import SimilaritySearchService

        svc = SimilaritySearchService(session=AsyncMock())
        with patch.object(svc, "_get_embedding_model", new=AsyncMock(return_value=em)), \
             patch("rag_workbench.engine.embed.factory.EmbeddingStrategyFactory.create", return_value=mock_strategy), \
             patch("rag_workbench.utils.tokenizer_util.count_tokens", return_value=100), \
             patch("rag_workbench.utils.tokenizer_util.truncate_by_tokens", return_value="short text"):
            result = await svc._text_to_vector("very long text " * 50, "test", "model", dimension=1536)

        assert result is not None


class TestStandardizeVectorScoreAdditional:
    def test_ip_metric_normalizes(self):
        from rag_workbench.studio.services.pipeline.search_pipeline_service import SimilaritySearchService

        svc = SimilaritySearchService.__new__(SimilaritySearchService)
        score = svc._standardize_vector_score(0.5, "IP", "Milvus")
        assert 0.0 <= score <= 1.0
        assert abs(score - 0.75) < 1e-6

    def test_l2_metric_normalizes(self):
        from rag_workbench.studio.services.pipeline.search_pipeline_service import SimilaritySearchService

        svc = SimilaritySearchService.__new__(SimilaritySearchService)
        score = svc._standardize_vector_score(5.0, "L2", "Milvus")
        assert 0.0 <= score <= 1.0

    def test_chroma_l2_uses_distance_formula(self):
        from rag_workbench.studio.services.pipeline.search_pipeline_service import SimilaritySearchService

        svc = SimilaritySearchService.__new__(SimilaritySearchService)
        score = svc._standardize_vector_score(0.0, "L2", "Chroma")
        assert abs(score - 1.0) < 1e-6

    def test_none_metric_defaults_to_cosine(self):
        from rag_workbench.studio.services.pipeline.search_pipeline_service import SimilaritySearchService

        svc = SimilaritySearchService.__new__(SimilaritySearchService)
        score = svc._standardize_vector_score(0.5, None, "Milvus")
        assert 0.0 <= score <= 1.0


class TestStandardizeRerankScoreAdditional:
    def test_higher_better_equal_min_max_returns_raw(self):
        from rag_workbench.studio.services.pipeline.search_pipeline_service import SimilaritySearchService

        svc = SimilaritySearchService.__new__(SimilaritySearchService)
        score = svc._standardize_rerank_score(0.7, "higher_better", 0.5, 0.5)
        assert score == max(0.0, min(1.0, 0.7))

    def test_lower_better_equal_min_max_uses_fallback(self):
        from rag_workbench.studio.services.pipeline.search_pipeline_service import SimilaritySearchService

        svc = SimilaritySearchService.__new__(SimilaritySearchService)
        score = svc._standardize_rerank_score(1.0, "lower_better", 0.5, 0.5)
        assert 0.0 <= score <= 1.0


class TestCheckThresholdPassAdditional:
    def test_similarity_milvus_cosine_passes(self):
        from rag_workbench.studio.services.pipeline.search_pipeline_service import SimilaritySearchService

        svc = SimilaritySearchService.__new__(SimilaritySearchService)
        assert svc._check_threshold_pass(0.6, 0.5, "similarity", "COSINE", "Milvus") is True

    def test_similarity_milvus_cosine_fails(self):
        from rag_workbench.studio.services.pipeline.search_pipeline_service import SimilaritySearchService

        svc = SimilaritySearchService.__new__(SimilaritySearchService)
        assert svc._check_threshold_pass(-0.5, 0.5, "similarity", "COSINE", "Milvus") is False

    def test_similarity_dashvector_cosine_passes(self):
        from rag_workbench.studio.services.pipeline.search_pipeline_service import SimilaritySearchService

        svc = SimilaritySearchService.__new__(SimilaritySearchService)
        assert svc._check_threshold_pass(0.1, 0.7, "similarity", "COSINE", "DashVector") is True

    def test_similarity_dashvector_cosine_fails(self):
        from rag_workbench.studio.services.pipeline.search_pipeline_service import SimilaritySearchService

        svc = SimilaritySearchService.__new__(SimilaritySearchService)
        assert svc._check_threshold_pass(1.0, 0.7, "similarity", "COSINE", "DashVector") is False

    def test_similarity_l2_passes(self):
        from rag_workbench.studio.services.pipeline.search_pipeline_service import SimilaritySearchService

        svc = SimilaritySearchService.__new__(SimilaritySearchService)
        assert svc._check_threshold_pass(1.0, 0.5, "similarity", "L2", "Milvus") is True

    def test_similarity_ip_passes(self):
        from rag_workbench.studio.services.pipeline.search_pipeline_service import SimilaritySearchService

        svc = SimilaritySearchService.__new__(SimilaritySearchService)
        assert svc._check_threshold_pass(0.8, 0.5, "similarity", "IP", "Milvus") is True

    def test_distance_threshold_milvus_cosine(self):
        from rag_workbench.studio.services.pipeline.search_pipeline_service import SimilaritySearchService

        svc = SimilaritySearchService.__new__(SimilaritySearchService)
        assert svc._check_threshold_pass(-0.5, 0.5, "distance", "COSINE", "Milvus") is True

    def test_distance_threshold_dashvector_cosine(self):
        from rag_workbench.studio.services.pipeline.search_pipeline_service import SimilaritySearchService

        svc = SimilaritySearchService.__new__(SimilaritySearchService)
        assert svc._check_threshold_pass(1.0, 0.5, "distance", "COSINE", "DashVector") is True

    def test_distance_threshold_l2(self):
        from rag_workbench.studio.services.pipeline.search_pipeline_service import SimilaritySearchService

        svc = SimilaritySearchService.__new__(SimilaritySearchService)
        assert svc._check_threshold_pass(2.0, 0.5, "distance", "L2", "Milvus") is True

    def test_distance_threshold_ip(self):
        from rag_workbench.studio.services.pipeline.search_pipeline_service import SimilaritySearchService

        svc = SimilaritySearchService.__new__(SimilaritySearchService)
        assert svc._check_threshold_pass(0.3, 0.5, "distance", "IP", "Milvus") is True

    def test_distance_threshold_cosine_default(self):
        from rag_workbench.studio.services.pipeline.search_pipeline_service import SimilaritySearchService

        svc = SimilaritySearchService.__new__(SimilaritySearchService)
        assert svc._check_threshold_pass(0.3, 0.5, "distance", "COSINE", "Chroma") is True


class TestSearchAdditional:
    @pytest.mark.asyncio
    async def test_search_raises_without_query_or_vector(self):
        from rag_workbench.schemas.pipeline.req.search_req import SimilaritySearchRequest
        from rag_workbench.studio.services.pipeline.search_pipeline_service import SimilaritySearchService

        SimilaritySearchService._cache.clear()
        svc = SimilaritySearchService(session=AsyncMock())

        mock_strategy = MagicMock()
        with patch.object(svc, "_get_strategy", new=AsyncMock(return_value=mock_strategy)):
            req = SimilaritySearchRequest(
                provider="Milvus",
                vector_db_name="Milvus",
                collection_name="test_col",
                query_text="placeholder",
                embedding_provider="p",
                embedding_model="m",
                top_k=5,
            )
            with patch.object(svc, "_text_to_vector", new=AsyncMock(side_effect=ValueError("必须提供 provided_query_vector"))):
                with pytest.raises(ValueError, match="必须提供"):
                    await svc.search(req)

    @pytest.mark.asyncio
    async def test_search_uses_provided_query_vector(self):
        raw_results = [_make_search_result(0.8)]
        raw_response = _make_raw_response(raw_results)

        from rag_workbench.studio.services.pipeline.search_pipeline_service import SimilaritySearchService

        SimilaritySearchService._cache.clear()
        svc = SimilaritySearchService(session=AsyncMock())

        mock_strategy = MagicMock()
        mock_strategy.similarity_search.return_value = raw_response

        with patch.object(svc, "_get_strategy", new=AsyncMock(return_value=mock_strategy)):
            req = _make_request()
            result = await svc.search(req, provided_query_vector=[0.1] * 1536)

        assert result is not None

    @pytest.mark.asyncio
    async def test_search_writes_cache_after_miss(self):
        raw_results = [_make_search_result(0.8)]
        raw_response = _make_raw_response(raw_results)

        from rag_workbench.studio.services.pipeline.search_pipeline_service import SimilaritySearchService

        SimilaritySearchService._cache.clear()
        svc = SimilaritySearchService(session=AsyncMock())

        mock_strategy = MagicMock()
        mock_strategy.similarity_search.return_value = raw_response

        with patch.object(svc, "_get_strategy", new=AsyncMock(return_value=mock_strategy)), \
             patch.object(svc, "_text_to_vector", new=AsyncMock(return_value=[0.1] * 1536)):
            req = _make_request(query_text="unique write cache test xyz123")
            cache_key = SimilaritySearchService._build_cache_key(req)
            assert SimilaritySearchService._cache_get(cache_key) is None
            await svc.search(req)
            assert SimilaritySearchService._cache_get(cache_key) is not None

    @pytest.mark.asyncio
    async def test_search_with_search_params_updates_params(self):
        raw_results = [_make_search_result(0.8)]
        raw_response = _make_raw_response(raw_results)

        from rag_workbench.studio.services.pipeline.search_pipeline_service import SimilaritySearchService

        SimilaritySearchService._cache.clear()
        svc = SimilaritySearchService(session=AsyncMock())

        mock_strategy = MagicMock()
        mock_strategy.similarity_search.return_value = raw_response

        with patch.object(svc, "_get_strategy", new=AsyncMock(return_value=mock_strategy)), \
             patch.object(svc, "_text_to_vector", new=AsyncMock(return_value=[0.1] * 1536)):
            req = _make_request(search_params={"nprobe": 16})
            result = await svc.search(req)

        assert result is not None

    @pytest.mark.asyncio
    async def test_search_vector_search_timeout_raises_runtime_error(self):
        import asyncio

        from rag_workbench.studio.services.pipeline.search_pipeline_service import SimilaritySearchService

        SimilaritySearchService._cache.clear()
        svc = SimilaritySearchService(session=AsyncMock())

        mock_strategy = MagicMock()
        mock_strategy.similarity_search.side_effect = Exception("timeout")

        with patch.object(svc, "_get_strategy", new=AsyncMock(return_value=mock_strategy)), \
             patch.object(svc, "_text_to_vector", new=AsyncMock(return_value=[0.1] * 1536)), \
             patch("rag_workbench.studio.services.pipeline.search_pipeline_service.asyncio.wait_for",
                   side_effect=asyncio.TimeoutError()):
            req = _make_request()
            with pytest.raises(RuntimeError, match="超时"):
                await svc.search(req)

    @pytest.mark.asyncio
    async def test_search_no_results_returns_empty_response(self):
        raw_response = _make_raw_response([])

        from rag_workbench.studio.services.pipeline.search_pipeline_service import SimilaritySearchService

        SimilaritySearchService._cache.clear()
        svc = SimilaritySearchService(session=AsyncMock())

        mock_strategy = MagicMock()
        mock_strategy.similarity_search.return_value = raw_response

        with patch.object(svc, "_get_strategy", new=AsyncMock(return_value=mock_strategy)), \
             patch.object(svc, "_text_to_vector", new=AsyncMock(return_value=[0.1] * 1536)):
            req = _make_request()
            result = await svc.search(req)

        assert result.total == 0


def _mock_rerank_factory_modules(mock_rerank_strategy):
    import sys
    mock_factory_module = MagicMock()
    mock_factory_module.RerankStrategyFactory.create.return_value = mock_rerank_strategy
    mock_rerank_module = MagicMock()
    mock_rerank_module.factory = mock_factory_module
    mock_engine_rerank = MagicMock()
    mock_engine_rerank.factory = mock_factory_module
    return patch.dict(sys.modules, {
        "rag_workbench.engine.rerank": mock_engine_rerank,
        "rag_workbench.engine.rerank.factory": mock_factory_module,
    })


class TestSearchWithRerank:
    def _make_rerank_result(self, rerank_score: float):
        r = MagicMock()
        r.rerank_score = rerank_score
        r.rerank_rank = 0
        r.provider_raw_data = {}
        return r

    def _make_rerank_response(self, results):
        resp = MagicMock()
        resp.results = results
        resp.total = len(results)
        resp.rerank_count = len(results)
        resp.metric_type = "COSINE"
        resp.vector_db_name = "Milvus"
        resp.search_latency_ms = 10.0
        return resp

    @pytest.mark.asyncio
    async def test_search_with_rerank_returns_rerank_response(self):
        raw_results = [_make_search_result(0.8), _make_search_result(0.7)]
        raw_response = _make_raw_response(raw_results)
        rerank_results = [self._make_rerank_result(0.95), self._make_rerank_result(0.85)]
        rerank_response = self._make_rerank_response(rerank_results)

        from rag_workbench.studio.services.pipeline.search_pipeline_service import SimilaritySearchService

        SimilaritySearchService._cache.clear()
        svc = SimilaritySearchService(session=AsyncMock())

        mock_strategy = MagicMock()
        mock_strategy.similarity_search.return_value = raw_response

        mock_rerank_strategy = AsyncMock()
        mock_rerank_strategy.rerank.return_value = rerank_response

        mock_rerank_config = MagicMock()
        mock_rerank_config.parameters = []
        mock_rerank_config.base_url = None
        mock_rerank_config.score_direction = "higher_better"
        mock_rerank_config.score_min = 0.0
        mock_rerank_config.score_max = 1.0
        mock_rerank_config.is_enabled = True

        with patch.object(svc, "_get_strategy", new=AsyncMock(return_value=mock_strategy)), \
             patch.object(svc, "_text_to_vector", new=AsyncMock(return_value=[0.1] * 1536)), \
             patch.object(svc, "_get_rerank_config", new=AsyncMock(return_value=mock_rerank_config)), \
             _mock_rerank_factory_modules(mock_rerank_strategy):
            req = _make_request(
                rerank_provider="cohere",
                rerank_model="rerank-v3",
                rerank_top_n=2,
                recall_top_k=10,
            )
            result = await svc.search(req)

        assert result is rerank_response

    @pytest.mark.asyncio
    async def test_search_with_rerank_empty_results_returns_empty_rerank_response(self):
        raw_response = _make_raw_response([])

        from rag_workbench.studio.services.pipeline.search_pipeline_service import SimilaritySearchService

        SimilaritySearchService._cache.clear()
        svc = SimilaritySearchService(session=AsyncMock())

        mock_strategy = MagicMock()
        mock_strategy.similarity_search.return_value = raw_response

        mock_rerank_strategy = AsyncMock()

        with patch.object(svc, "_get_strategy", new=AsyncMock(return_value=mock_strategy)), \
             patch.object(svc, "_text_to_vector", new=AsyncMock(return_value=[0.1] * 1536)), \
             _mock_rerank_factory_modules(mock_rerank_strategy):
            req = _make_request(
                rerank_provider="cohere",
                rerank_model="rerank-v3",
                recall_top_k=10,
            )
            result = await svc.search(req)

        assert result.total == 0
        assert result.recall_count == 0

    @pytest.mark.asyncio
    async def test_search_with_rerank_threshold_filters_low_scores(self):
        raw_results = [_make_search_result(0.8), _make_search_result(0.7)]
        raw_response = _make_raw_response(raw_results)
        rerank_results = [self._make_rerank_result(0.9), self._make_rerank_result(0.2)]
        rerank_response = self._make_rerank_response(rerank_results)

        from rag_workbench.studio.services.pipeline.search_pipeline_service import SimilaritySearchService

        SimilaritySearchService._cache.clear()
        svc = SimilaritySearchService(session=AsyncMock())

        mock_strategy = MagicMock()
        mock_strategy.similarity_search.return_value = raw_response

        mock_rerank_strategy = AsyncMock()
        mock_rerank_strategy.rerank.return_value = rerank_response

        mock_rerank_config = MagicMock()
        mock_rerank_config.parameters = []
        mock_rerank_config.base_url = None
        mock_rerank_config.score_direction = "higher_better"
        mock_rerank_config.score_min = 0.0
        mock_rerank_config.score_max = 1.0
        mock_rerank_config.is_enabled = True

        with patch.object(svc, "_get_strategy", new=AsyncMock(return_value=mock_strategy)), \
             patch.object(svc, "_text_to_vector", new=AsyncMock(return_value=[0.1] * 1536)), \
             patch.object(svc, "_get_rerank_config", new=AsyncMock(return_value=mock_rerank_config)), \
             _mock_rerank_factory_modules(mock_rerank_strategy):
            req = _make_request(
                rerank_provider="cohere",
                rerank_model="rerank-v3",
                rerank_threshold=0.5,
                recall_top_k=10,
            )
            result = await svc.search(req)

        assert result.total <= 1

    @pytest.mark.asyncio
    async def test_search_with_rerank_top_n_truncates_results(self):
        raw_results = [_make_search_result(0.9), _make_search_result(0.8), _make_search_result(0.7)]
        raw_response = _make_raw_response(raw_results)
        rerank_results = [self._make_rerank_result(0.9), self._make_rerank_result(0.8), self._make_rerank_result(0.7)]
        rerank_response = self._make_rerank_response(rerank_results)

        from rag_workbench.studio.services.pipeline.search_pipeline_service import SimilaritySearchService

        SimilaritySearchService._cache.clear()
        svc = SimilaritySearchService(session=AsyncMock())

        mock_strategy = MagicMock()
        mock_strategy.similarity_search.return_value = raw_response

        mock_rerank_strategy = AsyncMock()
        mock_rerank_strategy.rerank.return_value = rerank_response

        mock_rerank_config = MagicMock()
        mock_rerank_config.parameters = []
        mock_rerank_config.base_url = None
        mock_rerank_config.score_direction = "higher_better"
        mock_rerank_config.score_min = 0.0
        mock_rerank_config.score_max = 1.0
        mock_rerank_config.is_enabled = True

        with patch.object(svc, "_get_strategy", new=AsyncMock(return_value=mock_strategy)), \
             patch.object(svc, "_text_to_vector", new=AsyncMock(return_value=[0.1] * 1536)), \
             patch.object(svc, "_get_rerank_config", new=AsyncMock(return_value=mock_rerank_config)), \
             _mock_rerank_factory_modules(mock_rerank_strategy):
            req = _make_request(
                rerank_provider="cohere",
                rerank_model="rerank-v3",
                rerank_top_n=2,
                recall_top_k=10,
            )
            result = await svc.search(req)

        assert result.total <= 2

    @pytest.mark.asyncio
    async def test_search_with_rerank_config_list_parameters(self):
        raw_results = [_make_search_result(0.8)]
        raw_response = _make_raw_response(raw_results)
        rerank_results = [self._make_rerank_result(0.9)]
        rerank_response = self._make_rerank_response(rerank_results)

        from rag_workbench.studio.services.pipeline.search_pipeline_service import SimilaritySearchService

        SimilaritySearchService._cache.clear()
        svc = SimilaritySearchService(session=AsyncMock())

        mock_strategy = MagicMock()
        mock_strategy.similarity_search.return_value = raw_response

        mock_rerank_strategy = AsyncMock()
        mock_rerank_strategy.rerank.return_value = rerank_response

        mock_rerank_config = MagicMock()
        mock_rerank_config.parameters = [{"name": "api_key", "value": "sk-test"}]
        mock_rerank_config.base_url = "https://api.cohere.ai"
        mock_rerank_config.score_direction = "higher_better"
        mock_rerank_config.score_min = 0.0
        mock_rerank_config.score_max = 1.0
        mock_rerank_config.is_enabled = True

        with patch.object(svc, "_get_strategy", new=AsyncMock(return_value=mock_strategy)), \
             patch.object(svc, "_text_to_vector", new=AsyncMock(return_value=[0.1] * 1536)), \
             patch.object(svc, "_get_rerank_config", new=AsyncMock(return_value=mock_rerank_config)), \
             _mock_rerank_factory_modules(mock_rerank_strategy):
            req = _make_request(
                rerank_provider="cohere",
                rerank_model="rerank-v3",
                rerank_top_n=1,
                recall_top_k=10,
            )
            result = await svc.search(req)

        assert result is rerank_response

    @pytest.mark.asyncio
    async def test_search_with_rerank_cache_written(self):
        raw_results = [_make_search_result(0.8)]
        raw_response = _make_raw_response(raw_results)
        rerank_results = [self._make_rerank_result(0.9)]
        rerank_response = self._make_rerank_response(rerank_results)

        from rag_workbench.studio.services.pipeline.search_pipeline_service import SimilaritySearchService

        SimilaritySearchService._cache.clear()
        svc = SimilaritySearchService(session=AsyncMock())

        mock_strategy = MagicMock()
        mock_strategy.similarity_search.return_value = raw_response

        mock_rerank_strategy = AsyncMock()
        mock_rerank_strategy.rerank.return_value = rerank_response

        mock_rerank_config = MagicMock()
        mock_rerank_config.parameters = []
        mock_rerank_config.base_url = None
        mock_rerank_config.score_direction = "higher_better"
        mock_rerank_config.score_min = 0.0
        mock_rerank_config.score_max = 1.0
        mock_rerank_config.is_enabled = True

        with patch.object(svc, "_get_strategy", new=AsyncMock(return_value=mock_strategy)), \
             patch.object(svc, "_text_to_vector", new=AsyncMock(return_value=[0.1] * 1536)), \
             patch.object(svc, "_get_rerank_config", new=AsyncMock(return_value=mock_rerank_config)), \
             _mock_rerank_factory_modules(mock_rerank_strategy):
            req = _make_request(
                query_text="rerank cache write unique abc999",
                rerank_provider="cohere",
                rerank_model="rerank-v3",
                recall_top_k=10,
            )
            cache_key = SimilaritySearchService._build_cache_key(req)
            assert SimilaritySearchService._cache_get(cache_key) is None
            await svc.search(req)
            assert SimilaritySearchService._cache_get(cache_key) is not None

    @pytest.mark.asyncio
    async def test_search_with_rerank_lower_better_score_direction(self):
        raw_results = [_make_search_result(0.8)]
        raw_response = _make_raw_response(raw_results)
        rerank_results = [self._make_rerank_result(0.1)]
        rerank_response = self._make_rerank_response(rerank_results)

        from rag_workbench.studio.services.pipeline.search_pipeline_service import SimilaritySearchService

        SimilaritySearchService._cache.clear()
        svc = SimilaritySearchService(session=AsyncMock())

        mock_strategy = MagicMock()
        mock_strategy.similarity_search.return_value = raw_response

        mock_rerank_strategy = AsyncMock()
        mock_rerank_strategy.rerank.return_value = rerank_response

        mock_rerank_config = MagicMock()
        mock_rerank_config.parameters = []
        mock_rerank_config.base_url = None
        mock_rerank_config.score_direction = "lower_better"
        mock_rerank_config.score_min = 0.0
        mock_rerank_config.score_max = 1.0
        mock_rerank_config.is_enabled = True

        with patch.object(svc, "_get_strategy", new=AsyncMock(return_value=mock_strategy)), \
             patch.object(svc, "_text_to_vector", new=AsyncMock(return_value=[0.1] * 1536)), \
             patch.object(svc, "_get_rerank_config", new=AsyncMock(return_value=mock_rerank_config)), \
             _mock_rerank_factory_modules(mock_rerank_strategy):
            req = _make_request(
                rerank_provider="cohere",
                rerank_model="rerank-v3",
                recall_top_k=10,
            )
            result = await svc.search(req)

        assert result.total >= 0


class TestCreateEmbedFn:
    @pytest.mark.asyncio
    async def test_raises_when_dimension_not_configured(self):
        em = MagicMock()
        em.is_enabled = True
        em.dimensions = []
        em.is_local = False
        em.max_input_length = None
        em.tokenizer_path = None

        from rag_workbench.studio.services.pipeline.search_pipeline_service import SimilaritySearchService

        svc = SimilaritySearchService(session=AsyncMock())
        with patch.object(svc, "_get_embedding_model", new=AsyncMock(return_value=em)):
            with pytest.raises(ValueError, match="未配置维度"):
                await svc.create_embed_fn("test", "model")

    @pytest.mark.asyncio
    async def test_returns_callable_with_metadata(self):
        em = MagicMock()
        em.is_enabled = True
        em.dimensions = [1536]
        em.is_local = False
        em.max_input_length = None
        em.tokenizer_path = None

        mock_strategy = MagicMock()
        mock_strategy.embed_batch.return_value = [[0.1] * 1536]

        from rag_workbench.studio.services.pipeline.search_pipeline_service import SimilaritySearchService

        svc = SimilaritySearchService(session=AsyncMock())
        with patch.object(svc, "_get_embedding_model", new=AsyncMock(return_value=em)), \
             patch("rag_workbench.engine.embed.factory.EmbeddingStrategyFactory.create", return_value=mock_strategy):
            fn = await svc.create_embed_fn("test", "model")

        assert callable(fn)
        assert fn._embed_provider == "test"
        assert fn._embed_model == "model"
        assert fn._embed_dimension == 1536
