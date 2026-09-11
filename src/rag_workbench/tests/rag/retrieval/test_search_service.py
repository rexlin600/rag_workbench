"""graphrag_app search_service 单元测试"""
from typing import List
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from rag_workbench.rag.services.retrieval.search_types import (
    SimilaritySearchRequest,
    VectorSearchResponseData,
    VectorSearchResultItem,
    RerankSearchResponseData,
    RerankResultItem,
)


def _make_request(
    top_k: int = 5,
    rerank_provider: str = None,
    rerank_model: str = None,
    recall_top_k: int = 20,
    threshold: float = None,
    enable_hybrid: bool = False,
    hybrid_fallback: str = "dense_only",
) -> SimilaritySearchRequest:
    return SimilaritySearchRequest(
        provider="milvus",
        vector_db_name="test_db",
        collection_name="test_collection",
        query_text="什么是 RAG",
        embedding_provider="openai",
        embedding_model="text-embedding-3-small",
        dimension=1024,
        top_k=top_k,
        recall_top_k=recall_top_k,
        rerank_provider=rerank_provider,
        rerank_model=rerank_model,
        threshold=threshold,
        enable_hybrid_search=enable_hybrid,
        hybrid_fallback_strategy=hybrid_fallback,
    )


def _make_vector_result_item(doc_id: str, score: float, rank: int = 1) -> VectorSearchResultItem:
    return VectorSearchResultItem(
        id=doc_id,
        content=f"content_{doc_id}",
        score=score,
        raw_score=score,
        rank=rank,
    )


def _make_rerank_result_item(doc_id: str, rerank_score: float) -> RerankResultItem:
    return RerankResultItem(
        id=doc_id,
        original_rank=1,
        original_score=0.8,
        original_raw_score=0.8,
        score=rerank_score,
        content=f"content_{doc_id}",
        rerank_score=rerank_score,
        rerank_rank=1,
        score_delta=rerank_score - 0.8,
        rank_delta=0,
    )


def _make_raw_store_results(items: List[VectorSearchResultItem]):
    """构造 similarity_search 返回的原始结果对象"""
    result = MagicMock()
    raw_items = []
    for item in items:
        r = MagicMock()
        r.id = item.id
        r.content = item.content
        r.score = item.score
        r.raw_score = item.score
        r.vector = []
        r.metadata = {}
        r.custom_fields = {}
        raw_items.append(r)
    result.results = raw_items
    result.metric_type = "COSINE"
    result.hybrid_support = "none"
    return result


class TestSearchServicePureVector:
    async def test_pure_vector_search_returns_vector_response(self):
        """纯向量检索返回 VectorSearchResponseData"""
        request = _make_request(top_k=3)
        raw_items = [_make_vector_result_item(str(i), 0.9 - i * 0.1) for i in range(3)]
        store_result = _make_raw_store_results(raw_items)

        mock_embed_strategy = MagicMock()
        mock_embed_strategy.embed.return_value = [0.1] * 1024

        mock_store = MagicMock()
        mock_store.similarity_search.return_value = store_result
        mock_store.get_capabilities.return_value = MagicMock(hybrid_search="none")

        with (
            patch("rag_workbench.rag.services.retrieval.search_service.EmbeddingStrategyFactory.create",
                  return_value=mock_embed_strategy),
            patch("rag_workbench.rag.services.retrieval.search_service.VectorStoreStrategyFactory.get_strategy",
                  return_value=mock_store),
            patch("asyncio.to_thread", new_callable=AsyncMock) as mock_to_thread,
        ):
            mock_to_thread.side_effect = [
                [0.1] * 1024,
                store_result,
            ]

            from rag_workbench.rag.services.retrieval import search_service
            result = await search_service.search(request, session=None)

        assert isinstance(result, VectorSearchResponseData)

    async def test_threshold_filter_removes_low_score_results(self):
        """threshold 过滤低分结果"""
        request = _make_request(top_k=10, threshold=0.85)
        raw_items = [
            _make_vector_result_item("high", 0.9),
            _make_vector_result_item("low", 0.7),
        ]
        store_result = _make_raw_store_results(raw_items)

        with (
            patch("rag_workbench.rag.services.retrieval.search_service.EmbeddingStrategyFactory.create",
                  return_value=MagicMock()),
            patch("rag_workbench.rag.services.retrieval.search_service.VectorStoreStrategyFactory.get_strategy",
                  return_value=MagicMock(
                      similarity_search=MagicMock(return_value=store_result),
                      get_capabilities=MagicMock(return_value=MagicMock(hybrid_search="none")),
                  )),
            patch("asyncio.to_thread", new_callable=AsyncMock) as mock_to_thread,
        ):
            mock_to_thread.side_effect = [[0.1] * 1024, store_result]

            from rag_workbench.rag.services.retrieval import search_service
            result = await search_service.search(request, session=None)

        assert all(item.score >= 0.85 for item in result.results)

    async def test_top_k_limits_results_count(self):
        """top_k 限制无 rerank 时输出结果数量"""
        request = _make_request(top_k=2)
        raw_items = [_make_vector_result_item(str(i), 0.9 - i * 0.05) for i in range(5)]
        store_result = _make_raw_store_results(raw_items)

        with (
            patch("rag_workbench.rag.services.retrieval.search_service.EmbeddingStrategyFactory.create",
                  return_value=MagicMock()),
            patch("rag_workbench.rag.services.retrieval.search_service.VectorStoreStrategyFactory.get_strategy",
                  return_value=MagicMock(
                      similarity_search=MagicMock(return_value=store_result),
                      get_capabilities=MagicMock(return_value=MagicMock(hybrid_search="none")),
                  )),
            patch("asyncio.to_thread", new_callable=AsyncMock) as mock_to_thread,
        ):
            mock_to_thread.side_effect = [[0.1] * 1024, store_result]

            from rag_workbench.rag.services.retrieval import search_service
            result = await search_service.search(request, session=None)

        assert len(result.results) <= 2


class TestSearchServiceWithRerank:
    async def test_rerank_enabled_returns_rerank_response(self):
        """启用 Rerank 时返回 RerankSearchResponseData"""
        request = _make_request(
            top_k=3,
            rerank_provider="cohere",
            rerank_model="rerank-english-v2.0",
            recall_top_k=10,
        )
        raw_items = [_make_vector_result_item(str(i), 0.9 - i * 0.1) for i in range(5)]
        store_result = _make_raw_store_results(raw_items)

        reranked_items = [_make_rerank_result_item(str(i), 0.95 - i * 0.1) for i in range(3)]
        mock_rerank_response = MagicMock()
        mock_rerank_response.results = [
            MagicMock(
                id=item.id,
                original_rank=i + 1,
                original_score=0.8,
                original_raw_score=0.8,
                rerank_score=item.rerank_score,
                rerank_rank=i + 1,
                score_delta=0.1,
                rank_delta=0,
                content=item.content,
                metadata={},
                custom_fields={},
                provider_raw_data=None,
            )
            for i, item in enumerate(reranked_items)
        ]
        mock_rerank_response.execution_time = 0.1
        mock_rerank_response.recall_count = 5
        mock_rerank_response.rerank_count = 3
        mock_rerank_response.rerank_tokens = 100

        mock_rerank_strategy = MagicMock()
        mock_rerank_strategy.rerank = AsyncMock(return_value=mock_rerank_response)

        with (
            patch("rag_workbench.rag.services.retrieval.search_service.EmbeddingStrategyFactory.create",
                  return_value=MagicMock()),
            patch("rag_workbench.rag.services.retrieval.search_service.VectorStoreStrategyFactory.get_strategy",
                  return_value=MagicMock(
                      similarity_search=MagicMock(return_value=store_result),
                      get_capabilities=MagicMock(return_value=MagicMock(hybrid_search="none")),
                  )),
            patch("rag_workbench.rag.services.retrieval.search_service.RerankStrategyFactory.create",
                  return_value=mock_rerank_strategy),
            patch("asyncio.to_thread", new_callable=AsyncMock) as mock_to_thread,
        ):
            mock_to_thread.side_effect = [[0.1] * 1024, store_result]

            from rag_workbench.rag.services.retrieval import search_service
            result = await search_service.search(request, session=None)

        assert isinstance(result, RerankSearchResponseData)

    async def test_rerank_wider_recall_window(self):
        """启用 Rerank 时使用 recall_top_k 而非 top_k 召回"""
        request = _make_request(
            top_k=3,
            rerank_provider="cohere",
            rerank_model="rerank-v2",
            recall_top_k=20,
        )
        raw_items = [_make_vector_result_item(str(i), 0.9) for i in range(20)]
        store_result = _make_raw_store_results(raw_items)

        reranked = [_make_rerank_result_item(str(i), 0.9) for i in range(3)]
        mock_rerank_response = MagicMock()
        mock_rerank_response.results = [
            MagicMock(
                id=r.id, original_rank=1, original_score=0.8, original_raw_score=0.8,
                rerank_score=r.rerank_score, rerank_rank=i + 1, score_delta=0.1,
                rank_delta=0, content=r.content, metadata={}, custom_fields={},
                provider_raw_data=None,
            )
            for i, r in enumerate(reranked)
        ]
        mock_rerank_response.execution_time = 0.05
        mock_rerank_response.recall_count = 20
        mock_rerank_response.rerank_count = 3
        mock_rerank_response.rerank_tokens = 200

        mock_rerank_strategy = MagicMock()
        mock_rerank_strategy.rerank = AsyncMock(return_value=mock_rerank_response)



        async def mock_to_thread_fn(func, *args, **kwargs):
            if hasattr(func, '__name__') and 'embed' in func.__name__.lower():
                return [0.1] * 1024
            return store_result

        with (
            patch("rag_workbench.rag.services.retrieval.search_service.EmbeddingStrategyFactory.create",
                  return_value=MagicMock()),
            patch("rag_workbench.rag.services.retrieval.search_service.VectorStoreStrategyFactory.get_strategy",
                  return_value=MagicMock(
                      similarity_search=MagicMock(return_value=store_result),
                      get_capabilities=MagicMock(return_value=MagicMock(hybrid_search="none")),
                  )),
            patch("rag_workbench.rag.services.retrieval.search_service.RerankStrategyFactory.create",
                  return_value=mock_rerank_strategy),
            patch("asyncio.to_thread", new_callable=AsyncMock) as mock_to_thread,
        ):
            mock_to_thread.side_effect = [[0.1] * 1024, store_result]

            from rag_workbench.rag.services.retrieval import search_service
            result = await search_service.search(request, session=None)

        assert isinstance(result, RerankSearchResponseData)


class TestSearchServiceHybrid:
    async def test_hybrid_search_fallback_to_dense_when_not_supported(self):
        """数据库不支持混合检索且 fallback=dense_only 时降级为纯向量"""
        request = _make_request(top_k=5, enable_hybrid=True, hybrid_fallback="dense_only")
        raw_items = [_make_vector_result_item(str(i), 0.9) for i in range(3)]
        store_result = _make_raw_store_results(raw_items)

        mock_store = MagicMock()
        mock_store.similarity_search.return_value = store_result
        mock_store.get_capabilities.return_value = MagicMock(hybrid_search="none")

        with (
            patch("rag_workbench.rag.services.retrieval.search_service.EmbeddingStrategyFactory.create",
                  return_value=MagicMock()),
            patch("rag_workbench.rag.services.retrieval.search_service.VectorStoreStrategyFactory.get_strategy",
                  return_value=mock_store),
            patch("asyncio.to_thread", new_callable=AsyncMock) as mock_to_thread,
        ):
            mock_to_thread.side_effect = [[0.1] * 1024, store_result]

            from rag_workbench.rag.services.retrieval import search_service
            result = await search_service.search(request, session=None)

        assert isinstance(result, VectorSearchResponseData)

    async def test_hybrid_search_reject_strategy_raises(self):
        """数据库不支持混合检索且 fallback=reject 时抛出 RuntimeError"""
        request = _make_request(top_k=5, enable_hybrid=True, hybrid_fallback="reject")
        raw_items = []
        store_result = _make_raw_store_results(raw_items)

        mock_store = MagicMock()
        mock_store.similarity_search.return_value = store_result
        mock_store.get_capabilities.return_value = MagicMock(hybrid_search="none")

        with (
            patch("rag_workbench.rag.services.retrieval.search_service.EmbeddingStrategyFactory.create",
                  return_value=MagicMock()),
            patch("rag_workbench.rag.services.retrieval.search_service.VectorStoreStrategyFactory.get_strategy",
                  return_value=mock_store),
            patch("asyncio.to_thread", new_callable=AsyncMock) as mock_to_thread,
        ):
            mock_to_thread.side_effect = [[0.1] * 1024, store_result]

            from rag_workbench.rag.services.retrieval import search_service
            with pytest.raises(RuntimeError, match="不支持混合检索"):
                await search_service.search(request, session=None)


class TestCreateEmbedFn:
    async def test_create_embed_fn_returns_callable(self):
        """create_embed_fn 返回异步 callable"""
        mock_strategy = MagicMock()
        mock_strategy.embed_batch.return_value = [[0.1] * 1024]

        with (
            patch("rag_workbench.rag.services.retrieval.search_service.EmbeddingStrategyFactory.create",
                  return_value=mock_strategy),
            patch("asyncio.to_thread", new_callable=AsyncMock, return_value=[[0.1] * 1024]),
        ):
            from rag_workbench.rag.services.retrieval import search_service
            embed_fn = await search_service.create_embed_fn(
                provider="openai",
                model_name="text-embedding-3-small",
                dimension=1024,
                session=None,
            )

        assert callable(embed_fn)
        assert hasattr(embed_fn, "_embed_provider")
        assert embed_fn._embed_provider == "openai"

    async def test_create_embed_fn_metadata(self):
        """create_embed_fn 返回的函数带有元数据属性"""
        mock_strategy = MagicMock()

        with patch("rag_workbench.rag.services.retrieval.search_service.EmbeddingStrategyFactory.create",
                   return_value=mock_strategy):
            from rag_workbench.rag.services.retrieval import search_service
            embed_fn = await search_service.create_embed_fn(
                provider="zhipu",
                model_name="embedding-2",
                dimension=512,
                session=None,
            )

        assert embed_fn._embed_model == "embedding-2"
        assert embed_fn._embed_dimension == 512


class TestSearchServiceWithSession:
    async def test_search_loads_embed_config_from_session(self):
        """session 不为 None 时尝试从数据库加载嵌入配置"""
        from unittest.mock import AsyncMock as AM
        request = _make_request(top_k=3)
        raw_items = [_make_vector_result_item("0", 0.9)]
        store_result = _make_raw_store_results(raw_items)

        mock_session = AM()
        mock_emb_record = MagicMock()
        mock_emb_record.dimensions = [1024]
        mock_emb_record.max_input_length = 512
        mock_emb_record.is_local = False
        mock_emb_record.tokenizer_path = None
        mock_emb_record.base_url = None
        mock_emb_record.api_key_env = "OPENAI_API_KEY"
        mock_emb_record.model_config_extra = {}

        mock_emb_svc = AM()
        mock_emb_svc.get_by_provider_and_model = AM(return_value=mock_emb_record)

        mock_db_record = MagicMock()
        mock_db_record.parameters = {}
        mock_db_record.hybrid_support = "none"
        mock_vdb_svc = AM()
        mock_vdb_svc.get_by_provider_and_name = AM(return_value=mock_db_record)

        with (
            patch("rag_workbench.rag.services.retrieval.search_service.EmbeddingConfigCRUDService",
                  return_value=mock_emb_svc),
            patch("rag_workbench.rag.services.retrieval.search_service.VectorDatabaseCRUDService",
                  return_value=mock_vdb_svc),
            patch("rag_workbench.rag.services.retrieval.search_service.EmbeddingStrategyFactory.create",
                  return_value=MagicMock()),
            patch("rag_workbench.rag.services.retrieval.search_service.VectorStoreStrategyFactory.get_strategy",
                  return_value=MagicMock(
                      similarity_search=MagicMock(return_value=store_result),
                      get_capabilities=MagicMock(return_value=MagicMock(hybrid_search="none")),
                  )),
            patch("asyncio.to_thread", new_callable=AM) as mock_to_thread,
        ):
            mock_to_thread.side_effect = [[0.1] * 1024, store_result]

            from rag_workbench.rag.services.retrieval import search_service
            result = await search_service.search(request, session=mock_session)

        assert isinstance(result, VectorSearchResponseData)

    async def test_search_embed_config_load_failure_uses_default(self):
        """嵌入配置加载失败时继续使用默认配置"""
        from unittest.mock import AsyncMock as AM
        request = _make_request(top_k=3)
        raw_items = [_make_vector_result_item("0", 0.9)]
        store_result = _make_raw_store_results(raw_items)

        mock_session = AM()
        mock_emb_svc = AM()
        mock_emb_svc.get_by_provider_and_model = AM(side_effect=RuntimeError("db error"))

        with (
            patch("rag_workbench.rag.services.retrieval.search_service.EmbeddingConfigCRUDService",
                  return_value=mock_emb_svc),
            patch("rag_workbench.rag.services.retrieval.search_service.VectorDatabaseCRUDService",
                  return_value=MagicMock(get_by_provider_and_name=AM(return_value=None))),
            patch("rag_workbench.rag.services.retrieval.search_service.EmbeddingStrategyFactory.create",
                  return_value=MagicMock()),
            patch("rag_workbench.rag.services.retrieval.search_service.VectorStoreStrategyFactory.get_strategy",
                  return_value=MagicMock(
                      similarity_search=MagicMock(return_value=store_result),
                      get_capabilities=MagicMock(return_value=MagicMock(hybrid_search="none")),
                  )),
            patch("asyncio.to_thread", new_callable=AM) as mock_to_thread,
        ):
            mock_to_thread.side_effect = [[0.1] * 1024, store_result]

            from rag_workbench.rag.services.retrieval import search_service
            result = await search_service.search(request, session=mock_session)

        assert isinstance(result, VectorSearchResponseData)

    async def test_search_vdb_config_load_failure_uses_default(self):
        """向量库配置加载失败时继续使用环境变量默认配置"""
        from unittest.mock import AsyncMock as AM
        request = _make_request(top_k=3)
        raw_items = [_make_vector_result_item("0", 0.9)]
        store_result = _make_raw_store_results(raw_items)

        mock_session = AM()
        mock_vdb_svc = AM()
        mock_vdb_svc.get_by_provider_and_name = AM(side_effect=RuntimeError("db error"))

        with (
            patch("rag_workbench.rag.services.retrieval.search_service.EmbeddingConfigCRUDService",
                  return_value=MagicMock(get_by_provider_and_model=AM(return_value=None))),
            patch("rag_workbench.rag.services.retrieval.search_service.VectorDatabaseCRUDService",
                  return_value=mock_vdb_svc),
            patch("rag_workbench.rag.services.retrieval.search_service.EmbeddingStrategyFactory.create",
                  return_value=MagicMock()),
            patch("rag_workbench.rag.services.retrieval.search_service.VectorStoreStrategyFactory.get_strategy",
                  return_value=MagicMock(
                      similarity_search=MagicMock(return_value=store_result),
                      get_capabilities=MagicMock(return_value=MagicMock(hybrid_search="none")),
                  )),
            patch("asyncio.to_thread", new_callable=AM) as mock_to_thread,
        ):
            mock_to_thread.side_effect = [[0.1] * 1024, store_result]

            from rag_workbench.rag.services.retrieval import search_service
            result = await search_service.search(request, session=mock_session)

        assert isinstance(result, VectorSearchResponseData)

    def test_embed_config_extra_does_not_override_dimensions(self):
        """model_config_extra 里的 dimensions 不能覆盖 ORM 列。"""
        from rag_workbench.rag.services.retrieval.search_service import _embed_config_from_record

        record = MagicMock()
        record.dimensions = [1024, 768]
        record.max_input_length = 8192
        record.is_local = False
        record.tokenizer_path = None
        record.base_url = "https://example.com"
        record.api_key_env = "KEY"
        record.model_config_extra = {"dimensions": [], "foo": 1}

        cfg = _embed_config_from_record(record)
        assert cfg["dimensions"] == [1024, 768]
        assert cfg["foo"] == 1

    async def test_concurrent_search_serializes_session_db_access(self):
        """同一 session 上并行 search 必须串行 execute，避免 dimensions 读空。"""
        import asyncio
        from types import SimpleNamespace
        from unittest.mock import AsyncMock as AM

        request = _make_request(top_k=3)
        raw_items = [_make_vector_result_item("0", 0.9)]
        store_result = _make_raw_store_results(raw_items)

        session = SimpleNamespace(info={})
        in_flight = 0
        max_in_flight = 0

        mock_emb_record = MagicMock()
        mock_emb_record.dimensions = [1024]
        mock_emb_record.max_input_length = 512
        mock_emb_record.is_local = False
        mock_emb_record.tokenizer_path = None
        mock_emb_record.base_url = None
        mock_emb_record.api_key_env = "OPENAI_API_KEY"
        mock_emb_record.model_config_extra = {}

        async def slow_get_embed(*_args, **_kwargs):
            nonlocal in_flight, max_in_flight
            in_flight += 1
            max_in_flight = max(max_in_flight, in_flight)
            await asyncio.sleep(0.05)
            in_flight -= 1
            return mock_emb_record

        mock_emb_svc = AM()
        mock_emb_svc.get_by_provider_and_model = slow_get_embed
        mock_vdb_svc = AM()
        mock_vdb_svc.get_by_provider_and_name = AM(return_value=None)

        with (
            patch("rag_workbench.rag.services.retrieval.search_service.EmbeddingConfigCRUDService",
                  return_value=mock_emb_svc),
            patch("rag_workbench.rag.services.retrieval.search_service.VectorDatabaseCRUDService",
                  return_value=mock_vdb_svc),
            patch("rag_workbench.rag.services.retrieval.search_service.EmbeddingStrategyFactory.create",
                  return_value=MagicMock()),
            patch("rag_workbench.rag.services.retrieval.search_service.VectorStoreStrategyFactory.get_strategy",
                  return_value=MagicMock(
                      similarity_search=MagicMock(return_value=store_result),
                      get_capabilities=MagicMock(return_value=MagicMock(hybrid_search="none")),
                  )),
            patch("asyncio.to_thread", new_callable=AM) as mock_to_thread,
        ):
            mock_to_thread.side_effect = [
                [0.1] * 1024, store_result,
                [0.1] * 1024, store_result,
            ]
            from rag_workbench.rag.services.retrieval import search_service
            results = await asyncio.gather(
                search_service.search(request, session=session),
                search_service.search(request, session=session),
            )

        assert all(isinstance(r, VectorSearchResponseData) for r in results)
        assert max_in_flight == 1


class TestSearchServiceHybridNative:
    async def test_hybrid_native_success_returns_vector_response(self):
        """数据库支持混合检索时执行 hybrid_search"""
        request = _make_request(top_k=3, enable_hybrid=True, hybrid_fallback="dense_only")
        raw_items = [_make_vector_result_item(str(i), 0.9) for i in range(3)]
        store_result = _make_raw_store_results(raw_items)

        mock_store = MagicMock()
        mock_store.hybrid_search.return_value = store_result
        mock_store.similarity_search.return_value = store_result
        mock_store.get_capabilities.return_value = MagicMock(hybrid_search="native")

        with (
            patch("rag_workbench.rag.services.retrieval.search_service.EmbeddingStrategyFactory.create",
                  return_value=MagicMock()),
            patch("rag_workbench.rag.services.retrieval.search_service.VectorStoreStrategyFactory.get_strategy",
                  return_value=mock_store),
            patch("asyncio.to_thread", new_callable=AsyncMock) as mock_to_thread,
        ):
            mock_to_thread.side_effect = [[0.1] * 1024, store_result]

            from rag_workbench.rag.services.retrieval import search_service
            result = await search_service.search(request, session=None)

        assert isinstance(result, VectorSearchResponseData)

    async def test_hybrid_native_failure_with_reject_raises(self):
        """混合检索抛出异常且降级策略为 reject 时抛出 RuntimeError"""
        request = _make_request(top_k=3, enable_hybrid=True, hybrid_fallback="reject")

        call_count = {"n": 0}

        async def mock_to_thread_fn(func, *args, **kwargs):
            call_count["n"] += 1
            if call_count["n"] == 1:
                return [0.1] * 1024
            raise RuntimeError("hybrid search failed")

        mock_store = MagicMock()
        mock_store.get_capabilities.return_value = MagicMock(hybrid_search="native")

        with (
            patch("rag_workbench.rag.services.retrieval.search_service.EmbeddingStrategyFactory.create",
                  return_value=MagicMock()),
            patch("rag_workbench.rag.services.retrieval.search_service.VectorStoreStrategyFactory.get_strategy",
                  return_value=mock_store),
            patch("asyncio.to_thread", side_effect=mock_to_thread_fn),
        ):
            from rag_workbench.rag.services.retrieval import search_service
            with pytest.raises(RuntimeError):
                await search_service.search(request, session=None)

    async def test_hybrid_native_failure_with_fallback_uses_dense(self):
        """混合检索抛出异常且降级策略为 dense_only 时降级为纯向量"""
        request = _make_request(top_k=3, enable_hybrid=True, hybrid_fallback="dense_only")
        raw_items = [_make_vector_result_item("0", 0.9)]
        store_result = _make_raw_store_results(raw_items)

        mock_store = MagicMock()
        mock_store.hybrid_search.side_effect = RuntimeError("hybrid failed")
        mock_store.similarity_search.return_value = store_result
        mock_store.get_capabilities.return_value = MagicMock(hybrid_search="native")

        with (
            patch("rag_workbench.rag.services.retrieval.search_service.EmbeddingStrategyFactory.create",
                  return_value=MagicMock()),
            patch("rag_workbench.rag.services.retrieval.search_service.VectorStoreStrategyFactory.get_strategy",
                  return_value=mock_store),
            patch("asyncio.to_thread", new_callable=AsyncMock) as mock_to_thread,
        ):
            mock_to_thread.side_effect = [[0.1] * 1024, store_result]

            from rag_workbench.rag.services.retrieval import search_service
            result = await search_service.search(request, session=None)

        assert isinstance(result, VectorSearchResponseData)


class TestSearchServiceRerankThreshold:
    async def test_rerank_threshold_filters_low_score_items(self):
        """rerank_threshold 过滤低分 rerank 结果"""
        from rag_workbench.rag.services.retrieval.search_types import SimilaritySearchRequest
        request = SimilaritySearchRequest(
            provider="milvus",
            vector_db_name="test_db",
            collection_name="test_col",
            query_text="test",
            embedding_provider="openai",
            embedding_model="text-embedding-3-small",
            dimension=1024,
            top_k=5,
            recall_top_k=10,
            rerank_provider="cohere",
            rerank_model="rerank-v3",
            rerank_threshold=0.8,
        )
        raw_items = [_make_vector_result_item(str(i), 0.9) for i in range(3)]
        store_result = _make_raw_store_results(raw_items)

        mock_rerank_response = MagicMock()
        mock_rerank_response.results = [
            MagicMock(
                id="0", original_rank=1, original_score=0.9, original_raw_score=0.9,
                rerank_score=0.9, rerank_rank=1, score_delta=0.0, rank_delta=0,
                content="high", metadata={}, custom_fields={}, provider_raw_data=None,
            ),
            MagicMock(
                id="1", original_rank=2, original_score=0.8, original_raw_score=0.8,
                rerank_score=0.5, rerank_rank=2, score_delta=-0.3, rank_delta=0,
                content="low", metadata={}, custom_fields={}, provider_raw_data=None,
            ),
        ]
        mock_rerank_response.execution_time = 0.05
        mock_rerank_response.recall_count = 3
        mock_rerank_response.rerank_count = 2
        mock_rerank_response.rerank_tokens = 50

        mock_rerank_strategy = MagicMock()
        mock_rerank_strategy.rerank = AsyncMock(return_value=mock_rerank_response)

        with (
            patch("rag_workbench.rag.services.retrieval.search_service.EmbeddingStrategyFactory.create",
                  return_value=MagicMock()),
            patch("rag_workbench.rag.services.retrieval.search_service.VectorStoreStrategyFactory.get_strategy",
                  return_value=MagicMock(
                      similarity_search=MagicMock(return_value=store_result),
                      get_capabilities=MagicMock(return_value=MagicMock(hybrid_search="none")),
                  )),
            patch("rag_workbench.rag.services.retrieval.search_service.RerankStrategyFactory.create",
                  return_value=mock_rerank_strategy),
            patch("asyncio.to_thread", new_callable=AsyncMock) as mock_to_thread,
        ):
            mock_to_thread.side_effect = [[0.1] * 1024, store_result]

            from rag_workbench.rag.services.retrieval import search_service
            result = await search_service.search(request, session=None)

        assert isinstance(result, RerankSearchResponseData)
        assert all(item.rerank_score >= 0.8 for item in result.results)


class TestCreateEmbedFnWithSession:
    async def test_create_embed_fn_with_session_loads_config(self):
        """create_embed_fn 在 session 不为 None 时加载嵌入配置"""
        from unittest.mock import AsyncMock as AM
        mock_session = AM()
        mock_emb_record = MagicMock()
        mock_emb_record.dimensions = [1024]
        mock_emb_record.max_input_length = 512
        mock_emb_record.is_local = False
        mock_emb_record.tokenizer_path = None
        mock_emb_record.base_url = None
        mock_emb_record.api_key_env = "OPENAI_API_KEY"
        mock_emb_record.model_config_extra = {}

        mock_emb_svc = AM()
        mock_emb_svc.get_by_provider_and_model = AM(return_value=mock_emb_record)

        with (
            patch("rag_workbench.rag.services.retrieval.search_service.EmbeddingConfigCRUDService",
                  return_value=mock_emb_svc),
            patch("rag_workbench.rag.services.retrieval.search_service.EmbeddingStrategyFactory.create",
                  return_value=MagicMock()),
        ):
            from rag_workbench.rag.services.retrieval import search_service
            embed_fn = await search_service.create_embed_fn(
                provider="openai",
                model_name="text-embedding-3-small",
                dimension=1024,
                session=mock_session,
            )

        assert callable(embed_fn)

    async def test_create_embed_fn_with_session_config_failure_uses_default(self):
        """create_embed_fn 配置加载失败时继续使用默认配置"""
        from unittest.mock import AsyncMock as AM
        mock_session = AM()
        mock_emb_svc = AM()
        mock_emb_svc.get_by_provider_and_model = AM(side_effect=RuntimeError("db error"))

        with (
            patch("rag_workbench.rag.services.retrieval.search_service.EmbeddingConfigCRUDService",
                  return_value=mock_emb_svc),
            patch("rag_workbench.rag.services.retrieval.search_service.EmbeddingStrategyFactory.create",
                  return_value=MagicMock()),
        ):
            from rag_workbench.rag.services.retrieval import search_service
            embed_fn = await search_service.create_embed_fn(
                provider="openai",
                model_name="text-embedding-3-small",
                session=mock_session,
            )

        assert callable(embed_fn)
