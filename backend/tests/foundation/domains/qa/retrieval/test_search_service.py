"""graphrag_app search_service 单元测试"""
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from foundation.domains.qa.services.retrieval.search_types import (
    RerankResultItem,
    RerankSearchResponseData,
    SimilaritySearchRequest,
    VectorSearchResponseData,
    VectorSearchResultItem,
)


def _make_request(
    top_k: int = 5,
    rerank_provider: str = None,
    rerank_model: str = None,
    recall_top_k: int = 20,
    threshold: float = None,
    enable_hybrid: bool = False,
    hybrid_fallback: str = "dense_only",
    exclude_parent_chunks: bool = False,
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
        exclude_parent_chunks=exclude_parent_chunks,
    )


def _make_vector_result_item(
    doc_id: str, score: float, rank: int = 1, custom_fields: dict | None = None,
) -> VectorSearchResultItem:
    return VectorSearchResultItem(
        id=doc_id,
        content=f"content_{doc_id}",
        score=score,
        raw_score=score,
        rank=rank,
        custom_fields=custom_fields or {},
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


def _make_raw_store_results(items: list[VectorSearchResultItem]):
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
        r.custom_fields = getattr(item, "custom_fields", None) or {}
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
            patch("foundation.domains.qa.services.retrieval.search_service.EmbeddingStrategyFactory.create",
                  return_value=mock_embed_strategy),
            patch("foundation.domains.qa.services.retrieval.search_service.VectorSearchStrategyFactory.get_strategy",
                  return_value=mock_store),
            patch("asyncio.to_thread", new_callable=AsyncMock) as mock_to_thread,
        ):
            mock_to_thread.side_effect = [
                [0.1] * 1024,
                store_result,
            ]

            from foundation.domains.qa.services.retrieval import search_service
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
            patch("foundation.domains.qa.services.retrieval.search_service.EmbeddingStrategyFactory.create",
                  return_value=MagicMock()),
            patch("foundation.domains.qa.services.retrieval.search_service.VectorSearchStrategyFactory.get_strategy",
                  return_value=MagicMock(
                      similarity_search=MagicMock(return_value=store_result),
                      get_capabilities=MagicMock(return_value=MagicMock(hybrid_search="none")),
                  )),
            patch("foundation.domains.qa.services.retrieval.search_service.run_query_embedding",
                  new_callable=AsyncMock, return_value=[0.1] * 1024),
            patch("asyncio.to_thread", new_callable=AsyncMock) as mock_to_thread,
        ):
            mock_to_thread.side_effect = [store_result]

            from foundation.domains.qa.services.retrieval import search_service
            result = await search_service.search(request, session=None)

        assert all(item.score >= 0.85 for item in result.results)

    async def test_top_k_limits_results_count(self):
        """top_k 限制无 rerank 时输出结果数量"""
        request = _make_request(top_k=2)
        raw_items = [_make_vector_result_item(str(i), 0.9 - i * 0.05) for i in range(5)]
        store_result = _make_raw_store_results(raw_items)

        with (
            patch("foundation.domains.qa.services.retrieval.search_service.EmbeddingStrategyFactory.create",
                  return_value=MagicMock()),
            patch("foundation.domains.qa.services.retrieval.search_service.VectorSearchStrategyFactory.get_strategy",
                  return_value=MagicMock(
                      similarity_search=MagicMock(return_value=store_result),
                      get_capabilities=MagicMock(return_value=MagicMock(hybrid_search="none")),
                  )),
            patch("asyncio.to_thread", new_callable=AsyncMock) as mock_to_thread,
        ):
            mock_to_thread.side_effect = [[0.1] * 1024, store_result]

            from foundation.domains.qa.services.retrieval import search_service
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
            patch("foundation.domains.qa.services.retrieval.search_service.EmbeddingStrategyFactory.create",
                  return_value=MagicMock()),
            patch("foundation.domains.qa.services.retrieval.search_service.VectorSearchStrategyFactory.get_strategy",
                  return_value=MagicMock(
                      similarity_search=MagicMock(return_value=store_result),
                      get_capabilities=MagicMock(return_value=MagicMock(hybrid_search="none")),
                  )),
            patch("foundation.domains.qa.services.retrieval.search_service.RerankStrategyFactory.create",
                  return_value=mock_rerank_strategy),
            patch("asyncio.to_thread", new_callable=AsyncMock) as mock_to_thread,
        ):
            mock_to_thread.side_effect = [[0.1] * 1024, store_result]

            from foundation.domains.qa.services.retrieval import search_service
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
            # 生产代码会把本地闭包（如配额校验）也丢进 to_thread：
            # 非 MagicMock 的真实可调用直接执行，桩对象继续走下方原分支
            if not isinstance(func, MagicMock):
                return func(*args, **kwargs)
            if hasattr(func, '__name__') and 'embed' in func.__name__.lower():
                return [0.1] * 1024
            return store_result

        with (
            patch("foundation.domains.qa.services.retrieval.search_service.EmbeddingStrategyFactory.create",
                  return_value=MagicMock()),
            patch("foundation.domains.qa.services.retrieval.search_service.VectorSearchStrategyFactory.get_strategy",
                  return_value=MagicMock(
                      similarity_search=MagicMock(return_value=store_result),
                      get_capabilities=MagicMock(return_value=MagicMock(hybrid_search="none")),
                  )),
            patch("foundation.domains.qa.services.retrieval.search_service.RerankStrategyFactory.create",
                  return_value=mock_rerank_strategy),
            patch("asyncio.to_thread", new_callable=AsyncMock) as mock_to_thread,
        ):
            mock_to_thread.side_effect = [[0.1] * 1024, store_result]

            from foundation.domains.qa.services.retrieval import search_service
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
            patch("foundation.domains.qa.services.retrieval.search_service.EmbeddingStrategyFactory.create",
                  return_value=MagicMock()),
            patch("foundation.domains.qa.services.retrieval.search_service.VectorSearchStrategyFactory.get_strategy",
                  return_value=mock_store),
            patch("asyncio.to_thread", new_callable=AsyncMock) as mock_to_thread,
        ):
            mock_to_thread.side_effect = [[0.1] * 1024, store_result]

            from foundation.domains.qa.services.retrieval import search_service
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
            patch("foundation.domains.qa.services.retrieval.search_service.EmbeddingStrategyFactory.create",
                  return_value=MagicMock()),
            patch("foundation.domains.qa.services.retrieval.search_service.VectorSearchStrategyFactory.get_strategy",
                  return_value=mock_store),
            patch("asyncio.to_thread", new_callable=AsyncMock) as mock_to_thread,
        ):
            mock_to_thread.side_effect = [[0.1] * 1024, store_result]

            from foundation.domains.qa.services.retrieval import search_service
            with pytest.raises(RuntimeError, match="不支持混合检索"):
                await search_service.search(request, session=None)


class TestCreateEmbedFn:
    async def test_create_embed_fn_returns_callable(self):
        """create_embed_fn 返回异步 callable"""
        mock_strategy = MagicMock()
        mock_strategy.embed_batch.return_value = [[0.1] * 1024]

        with (
            patch("foundation.domains.qa.services.retrieval.search_service.EmbeddingStrategyFactory.create",
                  return_value=mock_strategy),
            patch("asyncio.to_thread", new_callable=AsyncMock, return_value=[[0.1] * 1024]),
        ):
            from foundation.domains.qa.services.retrieval import search_service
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

        with patch("foundation.domains.qa.services.retrieval.search_service.EmbeddingStrategyFactory.create",
                   return_value=mock_strategy):
            from foundation.domains.qa.services.retrieval import search_service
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
            patch("foundation.domains.qa.services.retrieval.search_service.EmbeddingConfigCRUDService",
                  return_value=mock_emb_svc),
            patch("foundation.domains.qa.services.retrieval.search_service.VectorDatabaseCRUDService",
                  return_value=mock_vdb_svc),
            patch("foundation.domains.qa.services.retrieval.search_service.EmbeddingStrategyFactory.create",
                  return_value=MagicMock()),
            patch("foundation.domains.qa.services.retrieval.search_service.VectorSearchStrategyFactory.get_strategy",
                  return_value=MagicMock(
                      similarity_search=MagicMock(return_value=store_result),
                      get_capabilities=MagicMock(return_value=MagicMock(hybrid_search="none")),
                  )),
            patch("foundation.domains.qa.services.retrieval.search_service.run_query_embedding",
                  new_callable=AM, return_value=[0.1] * 1024),
            patch("asyncio.to_thread", new_callable=AM) as mock_to_thread,
        ):
            mock_to_thread.side_effect = [store_result]

            from foundation.domains.qa.services.retrieval import search_service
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
            patch("foundation.domains.qa.services.retrieval.search_service.EmbeddingConfigCRUDService",
                  return_value=mock_emb_svc),
            patch("foundation.domains.qa.services.retrieval.search_service.VectorDatabaseCRUDService",
                  return_value=MagicMock(get_by_provider_and_name=AM(return_value=None))),
            patch("foundation.domains.qa.services.retrieval.search_service.EmbeddingStrategyFactory.create",
                  return_value=MagicMock()),
            patch("foundation.domains.qa.services.retrieval.search_service.VectorSearchStrategyFactory.get_strategy",
                  return_value=MagicMock(
                      similarity_search=MagicMock(return_value=store_result),
                      get_capabilities=MagicMock(return_value=MagicMock(hybrid_search="none")),
                  )),
            patch("foundation.domains.qa.services.retrieval.search_service.run_query_embedding",
                  new_callable=AM, return_value=[0.1] * 1024),
            patch("asyncio.to_thread", new_callable=AM) as mock_to_thread,
        ):
            mock_to_thread.side_effect = [store_result]

            from foundation.domains.qa.services.retrieval import search_service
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
            patch("foundation.domains.qa.services.retrieval.search_service.EmbeddingConfigCRUDService",
                  return_value=MagicMock(get_by_provider_and_model=AM(return_value=None))),
            patch("foundation.domains.qa.services.retrieval.search_service.VectorDatabaseCRUDService",
                  return_value=mock_vdb_svc),
            patch("foundation.domains.qa.services.retrieval.search_service.EmbeddingStrategyFactory.create",
                  return_value=MagicMock()),
            patch("foundation.domains.qa.services.retrieval.search_service.VectorSearchStrategyFactory.get_strategy",
                  return_value=MagicMock(
                      similarity_search=MagicMock(return_value=store_result),
                      get_capabilities=MagicMock(return_value=MagicMock(hybrid_search="none")),
                  )),
            patch("asyncio.to_thread", new_callable=AM) as mock_to_thread,
        ):
            mock_to_thread.side_effect = [[0.1] * 1024, store_result]

            from foundation.domains.qa.services.retrieval import search_service
            result = await search_service.search(request, session=mock_session)

        assert isinstance(result, VectorSearchResponseData)

    def test_embed_config_extra_does_not_override_dimensions(self):
        """model_config_extra 里的 dimensions 不能覆盖 ORM 列。"""
        from foundation.domains.qa.services.retrieval.search_service import (
            _embed_config_from_record,
        )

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
            patch("foundation.domains.qa.services.retrieval.search_service.EmbeddingConfigCRUDService",
                  return_value=mock_emb_svc),
            patch("foundation.domains.qa.services.retrieval.search_service.VectorDatabaseCRUDService",
                  return_value=mock_vdb_svc),
            patch("foundation.domains.qa.services.retrieval.search_service.EmbeddingStrategyFactory.create",
                  return_value=MagicMock()),
            patch("foundation.domains.qa.services.retrieval.search_service.VectorSearchStrategyFactory.get_strategy",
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
            from foundation.domains.qa.services.retrieval import search_service
            results = await asyncio.gather(
                search_service.search(request, session=session),
                search_service.search(request, session=session),
            )

        assert all(isinstance(r, VectorSearchResponseData) for r in results)
        assert max_in_flight == 1


class TestSearchServiceHybridNative:
    async def test_hybrid_native_success_returns_vector_response(self):
        """数据库支持混合检索时跑稠密+稀疏双路再 RRF"""
        request = _make_request(top_k=3, enable_hybrid=True, hybrid_fallback="dense_only")
        dense_items = [_make_vector_result_item(f"d{i}", 0.9) for i in range(3)]
        sparse_items = [_make_vector_result_item("tianku", 1.0)] + [
            _make_vector_result_item(f"s{i}", 0.5) for i in range(2)
        ]
        dense_result = _make_raw_store_results(dense_items)
        sparse_result = _make_raw_store_results(sparse_items)

        mock_store = MagicMock()
        mock_store.similarity_search.return_value = dense_result
        mock_store.sparse_search.return_value = sparse_result
        mock_store.get_capabilities.return_value = MagicMock(hybrid_search="native")

        async def mock_to_thread(func, *args, **kwargs):
            # 生产代码会把本地闭包（如配额校验）也丢进 to_thread：
            # 非 MagicMock 的真实可调用直接执行，桩对象继续走下方原分支
            if not isinstance(func, MagicMock):
                return func(*args, **kwargs)
            if func is mock_store.sparse_search:
                return sparse_result
            if func is mock_store.similarity_search:
                return dense_result
            return [0.1] * 1024

        with (
            patch("foundation.domains.qa.services.retrieval.search_service.EmbeddingStrategyFactory.create",
                  return_value=MagicMock()),
            patch("foundation.domains.qa.services.retrieval.search_service.VectorSearchStrategyFactory.get_strategy",
                  return_value=mock_store),
            patch("asyncio.to_thread", side_effect=mock_to_thread),
        ):
            from foundation.domains.qa.services.retrieval import search_service
            result = await search_service.search(request, session=None)

        assert isinstance(result, VectorSearchResponseData)
        assert "tianku" in [item.id for item in result.results]
        mock_store.hybrid_search.assert_not_called()

    async def test_hybrid_skips_similarity_threshold_on_fused_scores(self):
        """混合检索不对 RRF 融合分套相似度阈值"""
        request = _make_request(top_k=5, enable_hybrid=True, hybrid_fallback="dense_only")
        request.threshold = 0.8
        dense_items = [_make_vector_result_item("d0", 0.4)]
        sparse_items = [_make_vector_result_item("tianku", 0.3)]
        dense_result = _make_raw_store_results(dense_items)
        sparse_result = _make_raw_store_results(sparse_items)
        mock_store = MagicMock()
        mock_store.similarity_search.return_value = dense_result
        mock_store.sparse_search.return_value = sparse_result
        mock_store.get_capabilities.return_value = MagicMock(hybrid_search="native")

        async def mock_to_thread(func, *args, **kwargs):
            # 生产代码会把本地闭包（如配额校验）也丢进 to_thread：
            # 非 MagicMock 的真实可调用直接执行，桩对象继续走下方原分支
            if not isinstance(func, MagicMock):
                return func(*args, **kwargs)
            if func is mock_store.sparse_search:
                return sparse_result
            if func is mock_store.similarity_search:
                return dense_result
            return [0.1] * 1024

        with (
            patch("foundation.domains.qa.services.retrieval.search_service.EmbeddingStrategyFactory.create",
                  return_value=MagicMock()),
            patch("foundation.domains.qa.services.retrieval.search_service.VectorSearchStrategyFactory.get_strategy",
                  return_value=mock_store),
            patch("asyncio.to_thread", side_effect=mock_to_thread),
        ):
            from foundation.domains.qa.services.retrieval import search_service
            result = await search_service.search(request, session=None)

        assert len(result.results) >= 1

    async def test_hybrid_native_failure_with_reject_raises(self):
        """混合检索抛出异常且降级策略为 reject 时抛出 RuntimeError"""
        request = _make_request(top_k=3, enable_hybrid=True, hybrid_fallback="reject")

        mock_store = MagicMock()
        mock_store.get_capabilities.return_value = MagicMock(hybrid_search="native")
        mock_store.sparse_search.side_effect = RuntimeError("hybrid search failed")

        async def mock_to_thread_fn(func, *args, **kwargs):
            # 生产代码会把本地闭包（如配额校验）也丢进 to_thread：
            # 非 MagicMock 的真实可调用直接执行，桩对象继续走下方原分支
            if not isinstance(func, MagicMock):
                return func(*args, **kwargs)
            if func is mock_store.sparse_search:
                raise RuntimeError("hybrid search failed")
            if func is mock_store.similarity_search:
                return _make_raw_store_results([])
            return [0.1] * 1024

        with (
            patch("foundation.domains.qa.services.retrieval.search_service.EmbeddingStrategyFactory.create",
                  return_value=MagicMock()),
            patch("foundation.domains.qa.services.retrieval.search_service.VectorSearchStrategyFactory.get_strategy",
                  return_value=mock_store),
            patch("asyncio.to_thread", side_effect=mock_to_thread_fn),
        ):
            from foundation.domains.qa.services.retrieval import search_service
            with pytest.raises(RuntimeError):
                await search_service.search(request, session=None)

    async def test_hybrid_native_failure_with_fallback_uses_dense(self):
        """混合检索抛出异常且降级策略为 dense_only 时降级为纯向量"""
        request = _make_request(top_k=3, enable_hybrid=True, hybrid_fallback="dense_only")
        raw_items = [_make_vector_result_item("0", 0.9)]
        store_result = _make_raw_store_results(raw_items)

        mock_store = MagicMock()
        mock_store.sparse_search.side_effect = RuntimeError("hybrid failed")
        mock_store.similarity_search.return_value = store_result
        mock_store.get_capabilities.return_value = MagicMock(hybrid_search="native")

        async def mock_to_thread(func, *args, **kwargs):
            # 生产代码会把本地闭包（如配额校验）也丢进 to_thread：
            # 非 MagicMock 的真实可调用直接执行，桩对象继续走下方原分支
            if not isinstance(func, MagicMock):
                return func(*args, **kwargs)
            if func is mock_store.sparse_search:
                raise RuntimeError("hybrid failed")
            if func is mock_store.similarity_search:
                return store_result
            return [0.1] * 1024

        with (
            patch("foundation.domains.qa.services.retrieval.search_service.EmbeddingStrategyFactory.create",
                  return_value=MagicMock()),
            patch("foundation.domains.qa.services.retrieval.search_service.VectorSearchStrategyFactory.get_strategy",
                  return_value=mock_store),
            patch("asyncio.to_thread", side_effect=mock_to_thread),
        ):
            from foundation.domains.qa.services.retrieval import search_service
            result = await search_service.search(request, session=None)

        assert isinstance(result, VectorSearchResponseData)


class TestSearchServiceRerankThreshold:
    async def test_rerank_threshold_filters_low_score_items(self):
        """rerank_threshold 过滤低分 rerank 结果"""
        from foundation.domains.qa.services.retrieval.search_types import (
            SimilaritySearchRequest,
        )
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
            patch("foundation.domains.qa.services.retrieval.search_service.EmbeddingStrategyFactory.create",
                  return_value=MagicMock()),
            patch("foundation.domains.qa.services.retrieval.search_service.VectorSearchStrategyFactory.get_strategy",
                  return_value=MagicMock(
                      similarity_search=MagicMock(return_value=store_result),
                      get_capabilities=MagicMock(return_value=MagicMock(hybrid_search="none")),
                  )),
            patch("foundation.domains.qa.services.retrieval.search_service.RerankStrategyFactory.create",
                  return_value=mock_rerank_strategy),
            patch("asyncio.to_thread", new_callable=AsyncMock) as mock_to_thread,
        ):
            mock_to_thread.side_effect = [[0.1] * 1024, store_result]

            from foundation.domains.qa.services.retrieval import search_service
            result = await search_service.search(request, session=None)

        assert isinstance(result, RerankSearchResponseData)
        assert all(item.rerank_score >= 0.8 for item in result.results)


class TestSearchServiceHybridRerank:
    async def test_hybrid_rerank_keeps_low_scores_without_threshold(self):
        """混合检索开启时精排忽略 rerank_threshold，只按 Top-N 返回"""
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
            enable_hybrid_search=True,
            rerank_provider="cohere",
            rerank_model="rerank-v3",
            rerank_threshold=0.8,
            rerank_top_n=2,
        )
        dense_result = _make_raw_store_results([_make_vector_result_item("0", 0.9)])
        sparse_result = _make_raw_store_results([_make_vector_result_item("1", 0.4)])
        mock_store = MagicMock()
        mock_store.similarity_search.return_value = dense_result
        mock_store.sparse_search.return_value = sparse_result
        mock_store.get_capabilities.return_value = MagicMock(hybrid_search="native")

        mock_rerank_response = MagicMock()
        mock_rerank_response.results = [
            MagicMock(
                id="0", original_rank=1, original_score=0.9, original_raw_score=0.9,
                rerank_score=0.9, rerank_rank=1, score_delta=0.0, rank_delta=0,
                content="high", metadata={}, custom_fields={}, provider_raw_data=None,
            ),
            MagicMock(
                id="1", original_rank=2, original_score=0.4, original_raw_score=0.4,
                rerank_score=0.5, rerank_rank=2, score_delta=0.1, rank_delta=0,
                content="low", metadata={}, custom_fields={}, provider_raw_data=None,
            ),
        ]
        mock_rerank_response.execution_time = 0.05
        mock_rerank_response.recall_count = 2
        mock_rerank_response.rerank_count = 2
        mock_rerank_response.rerank_tokens = 10
        mock_rerank_strategy = MagicMock()
        mock_rerank_strategy.rerank = AsyncMock(return_value=mock_rerank_response)

        async def mock_to_thread(func, *args, **kwargs):
            # 生产代码会把本地闭包（如配额校验）也丢进 to_thread：
            # 非 MagicMock 的真实可调用直接执行，桩对象继续走下方原分支
            if not isinstance(func, MagicMock):
                return func(*args, **kwargs)
            if func is mock_store.sparse_search:
                return sparse_result
            if func is mock_store.similarity_search:
                return dense_result
            return [0.1] * 1024

        with (
            patch("foundation.domains.qa.services.retrieval.search_service.EmbeddingStrategyFactory.create",
                  return_value=MagicMock()),
            patch("foundation.domains.qa.services.retrieval.search_service.VectorSearchStrategyFactory.get_strategy",
                  return_value=mock_store),
            patch("foundation.domains.qa.services.retrieval.search_service.RerankStrategyFactory.create",
                  return_value=mock_rerank_strategy),
            patch("asyncio.to_thread", side_effect=mock_to_thread),
        ):
            from foundation.domains.qa.services.retrieval import search_service
            result = await search_service.search(request, session=None)

        assert isinstance(result, RerankSearchResponseData)
        assert len(result.results) == 2
        assert any(item.rerank_score < 0.8 for item in result.results)


class TestSearchServiceSparseOnly:
    async def test_sparse_only_skips_embedding(self):
        request = _make_request(top_k=3)
        request.sparse_only = True
        store_result = _make_raw_store_results([_make_vector_result_item("tianku", 0.9)])
        mock_store = MagicMock()
        mock_store.sparse_search.return_value = store_result
        mock_store.get_capabilities.return_value = MagicMock(hybrid_search="native")
        mock_embed = MagicMock()

        async def mock_to_thread(func, *args, **kwargs):
            # 生产代码会把本地闭包（如配额校验）也丢进 to_thread：
            # 非 MagicMock 的真实可调用直接执行，桩对象继续走下方原分支
            if not isinstance(func, MagicMock):
                return func(*args, **kwargs)
            if func is mock_store.sparse_search:
                return store_result
            raise AssertionError(f"unexpected to_thread target: {func}")

        with (
            patch("foundation.domains.qa.services.retrieval.search_service.EmbeddingStrategyFactory.create",
                  return_value=mock_embed),
            patch("foundation.domains.qa.services.retrieval.search_service.VectorSearchStrategyFactory.get_strategy",
                  return_value=mock_store),
            patch("asyncio.to_thread", side_effect=mock_to_thread),
        ):
            from foundation.domains.qa.services.retrieval import search_service
            result = await search_service.search(request, session=None)

        mock_embed.embed.assert_not_called()
        assert result.results[0].id == "tianku"


class TestSparseQuota:
    """稀疏锚点：宽召回后验证正文命中，并通过独立通道返回。"""

    def _make_quota_request(self, query_text: str, sparse_quota_terms: int, sparse_quota_top_k: int = 3):
        request = _make_request(top_k=10)
        request.query_text = query_text
        request.sparse_only = True
        request.sparse_quota_terms = sparse_quota_terms
        request.sparse_quota_top_k = sparse_quota_top_k
        return request

    async def test_quota_uses_original_query_and_returns_independent_candidates(self):
        """锚点从原问题选择，命中不污染稀疏主查询的自然排序。"""
        request = self._make_quota_request("韩立击败对手", sparse_quota_terms=1)
        request.quota_query_text = "韩立如何击杀天哭的"
        main_result = _make_raw_store_results([_make_vector_result_item("main-hit", 0.9)])
        quota_item = _make_vector_result_item("quota-hit", 0.3)
        quota_item.content = "韩立最终击杀了天哭"
        quota_result = _make_raw_store_results([quota_item])

        mock_store = MagicMock()
        mock_store.get_capabilities.return_value = MagicMock(hybrid_search="native")

        async def mock_to_thread(func, *args, **kwargs):
            # 生产代码会把本地闭包（如配额校验）也丢进 to_thread：
            # 非 MagicMock 的真实可调用直接执行，桩对象继续走下方原分支
            if not isinstance(func, MagicMock):
                return func(*args, **kwargs)
            if func is mock_store.sparse_search:
                if kwargs.get("query_text") == request.query_text:
                    return main_result
                return quota_result
            return [0.1] * 1024

        with (
            patch("foundation.domains.qa.services.retrieval.search_service.EmbeddingStrategyFactory.create",
                  return_value=MagicMock()),
            patch("foundation.domains.qa.services.retrieval.search_service.VectorSearchStrategyFactory.get_strategy",
                  return_value=mock_store),
            patch("asyncio.to_thread", side_effect=mock_to_thread),
        ):
            from foundation.domains.qa.services.retrieval import search_service
            result = await search_service.search(request, session=None)

        assert [item.id for item in result.results] == ["main-hit"]
        assert [item.id for item in result.must_recall_candidates] == ["quota-hit"]
        assert result.must_recall_candidates[0].custom_fields["must_recall"] is True

    async def test_quota_hit_tagged_with_source_term(self):
        request = self._make_quota_request("韩立 天哭", sparse_quota_terms=1)
        main_result = _make_raw_store_results([_make_vector_result_item("main-hit", 0.9)])
        quota_item = _make_vector_result_item("quota-hit", 0.3)
        quota_item.content = "韩立与天哭交战"
        quota_result = _make_raw_store_results([quota_item])
        mock_store = MagicMock()
        mock_store.get_capabilities.return_value = MagicMock(hybrid_search="native")

        async def mock_to_thread(func, *args, **kwargs):
            # 生产代码会把本地闭包（如配额校验）也丢进 to_thread：
            # 非 MagicMock 的真实可调用直接执行，桩对象继续走下方原分支
            if not isinstance(func, MagicMock):
                return func(*args, **kwargs)
            if func is mock_store.sparse_search:
                if kwargs.get("query_text") == request.query_text:
                    return main_result
                return quota_result
            return [0.1] * 1024

        with (
            patch("foundation.domains.qa.services.retrieval.search_service.EmbeddingStrategyFactory.create",
                  return_value=MagicMock()),
            patch("foundation.domains.qa.services.retrieval.search_service.VectorSearchStrategyFactory.get_strategy",
                  return_value=mock_store),
            patch("asyncio.to_thread", side_effect=mock_to_thread),
        ):
            from foundation.domains.qa.services.retrieval import search_service
            result = await search_service.search(request, session=None)

        quota_item = result.must_recall_candidates[0]
        assert quota_item.custom_fields.get("sparse_quota_term")
        assert quota_item.custom_fields.get("must_recall") is True

    async def test_quota_uses_wide_recall_filters_and_caps_validated_hits(self):
        request = self._make_quota_request("天哭", sparse_quota_terms=1, sparse_quota_top_k=2)
        request.recall_top_k = 7
        main_result = _make_raw_store_results([_make_vector_result_item("main", 0.9)])
        zero_score = _make_vector_result_item("zero", 0.0)
        zero_score.content = "天哭"
        substring_only = _make_vector_result_item("substring", 0.8)
        substring_only.content = "惊天哭声响起"
        valid_one = _make_vector_result_item("valid-1", 0.7)
        valid_one.content = "天哭 身死"
        valid_duplicate = _make_vector_result_item("valid-1", 0.6)
        valid_duplicate.content = "天哭 元婴"
        valid_two = _make_vector_result_item("valid-2", 0.5)
        valid_two.content = "韩立 击杀 天哭"
        over_cap = _make_vector_result_item("valid-3", 0.4)
        over_cap.content = "天哭 逃遁"
        quota_result = _make_raw_store_results([
            zero_score, substring_only, valid_one, valid_duplicate, valid_two, over_cap,
        ])
        mock_store = MagicMock()
        mock_store.get_capabilities.return_value = MagicMock(hybrid_search="native")
        quota_top_k_values = []
        sparse_calls = 0

        async def mock_to_thread(func, *args, **kwargs):
            # 生产代码会把本地闭包（如配额校验）也丢进 to_thread：
            # 非 MagicMock 的真实可调用直接执行，桩对象继续走下方原分支
            if not isinstance(func, MagicMock):
                return func(*args, **kwargs)
            nonlocal sparse_calls
            if func is mock_store.sparse_search:
                sparse_calls += 1
                if sparse_calls == 1:
                    return main_result
                quota_top_k_values.append(kwargs["top_k"])
                return quota_result
            return [0.1] * 1024

        with (
            patch("foundation.domains.qa.services.retrieval.search_service.EmbeddingStrategyFactory.create",
                  return_value=MagicMock()),
            patch("foundation.domains.qa.services.retrieval.search_service.VectorSearchStrategyFactory.get_strategy",
                  return_value=mock_store),
            patch("asyncio.to_thread", side_effect=mock_to_thread),
        ):
            from foundation.domains.qa.services.retrieval import search_service
            result = await search_service.search(request, session=None)

        assert quota_top_k_values == [100]
        assert [item.id for item in result.must_recall_candidates] == ["valid-1", "valid-2"]
        assert all(item.score > 0 for item in result.must_recall_candidates)

    async def test_quota_recall_window_is_capped_at_provider_limit(self):
        request = self._make_quota_request("天哭", sparse_quota_terms=1)
        request.recall_top_k = 1000
        main_result = _make_raw_store_results([])
        quota_result = _make_raw_store_results([])
        quota_top_k_values = []
        mock_store = MagicMock()
        mock_store.get_capabilities.return_value = MagicMock(hybrid_search="native")
        sparse_calls = 0

        async def mock_to_thread(func, *args, **kwargs):
            # 生产代码会把本地闭包（如配额校验）也丢进 to_thread：
            # 非 MagicMock 的真实可调用直接执行，桩对象继续走下方原分支
            if not isinstance(func, MagicMock):
                return func(*args, **kwargs)
            nonlocal sparse_calls
            if func is mock_store.sparse_search:
                sparse_calls += 1
                if sparse_calls == 1:
                    return main_result
                quota_top_k_values.append(kwargs["top_k"])
                return quota_result
            return [0.1] * 1024

        with (
            patch("foundation.domains.qa.services.retrieval.search_service.EmbeddingStrategyFactory.create",
                  return_value=MagicMock()),
            patch("foundation.domains.qa.services.retrieval.search_service.VectorSearchStrategyFactory.get_strategy",
                  return_value=mock_store),
            patch("asyncio.to_thread", side_effect=mock_to_thread),
        ):
            from foundation.domains.qa.services.retrieval import search_service
            result = await search_service.search(request, session=None)

        assert quota_top_k_values == [1000]
        assert result.must_recall_candidates == []

    def test_must_recall_candidates_are_not_serialized(self):
        response = VectorSearchResponseData(
            results=[],
            must_recall_candidates=[_make_vector_result_item("hidden", 0.5)],
        )

        assert response.must_recall_candidates[0].id == "hidden"
        assert "must_recall_candidates" not in response.model_dump()

    async def test_zero_quota_terms_disables_mechanism(self):
        """sparse_quota_terms=0 时完全不发配额子查询。"""
        request = self._make_quota_request("韩立 天哭", sparse_quota_terms=0)
        main_result = _make_raw_store_results([_make_vector_result_item("main-hit", 0.9)])
        mock_store = MagicMock()
        mock_store.get_capabilities.return_value = MagicMock(hybrid_search="native")

        call_count = {"n": 0}

        async def mock_to_thread(func, *args, **kwargs):
            # 生产代码会把本地闭包（如配额校验）也丢进 to_thread：
            # 非 MagicMock 的真实可调用直接执行，桩对象继续走下方原分支
            if not isinstance(func, MagicMock):
                return func(*args, **kwargs)
            if func is mock_store.sparse_search:
                call_count["n"] += 1
                return main_result
            return [0.1] * 1024

        with (
            patch("foundation.domains.qa.services.retrieval.search_service.EmbeddingStrategyFactory.create",
                  return_value=MagicMock()),
            patch("foundation.domains.qa.services.retrieval.search_service.VectorSearchStrategyFactory.get_strategy",
                  return_value=mock_store),
            patch("asyncio.to_thread", side_effect=mock_to_thread),
        ):
            from foundation.domains.qa.services.retrieval import search_service
            result = await search_service.search(request, session=None)

        assert call_count["n"] == 1  # 只有主查询这一次调用，没有额外的配额子查询
        assert [item.id for item in result.results] == ["main-hit"]

    async def test_quota_not_applied_when_pure_dense_search(self):
        """纯向量检索（未开混合、非 sparse_only）不应触发配额逻辑。"""
        request = _make_request(top_k=5, enable_hybrid=False)
        request.query_text = "韩立 天哭"
        request.sparse_quota_terms = 2
        raw_items = [_make_vector_result_item("d0", 0.9)]
        store_result = _make_raw_store_results(raw_items)
        mock_store = MagicMock()
        mock_store.similarity_search.return_value = store_result
        mock_store.get_capabilities.return_value = MagicMock(hybrid_search="none")

        async def mock_to_thread(func, *args, **kwargs):
            # 生产代码会把本地闭包（如配额校验）也丢进 to_thread：
            # 非 MagicMock 的真实可调用直接执行，桩对象继续走下方原分支
            if not isinstance(func, MagicMock):
                return func(*args, **kwargs)
            if func is mock_store.sparse_search:
                raise AssertionError("纯向量检索不应调用 sparse_search")
            if func is mock_store.similarity_search:
                return store_result
            return [0.1] * 1024

        with (
            patch("foundation.domains.qa.services.retrieval.search_service.EmbeddingStrategyFactory.create",
                  return_value=MagicMock()),
            patch("foundation.domains.qa.services.retrieval.search_service.VectorSearchStrategyFactory.get_strategy",
                  return_value=mock_store),
            patch("asyncio.to_thread", side_effect=mock_to_thread),
        ):
            from foundation.domains.qa.services.retrieval import search_service
            result = await search_service.search(request, session=None)

        assert [item.id for item in result.results] == ["d0"]


class TestSparseQuotaWithRerank:
    """配额保底必须并入精排池：此前 must_recall_candidates 无消费方，保底从未生效。"""

    async def test_quota_candidates_merge_into_rerank_pool(self):
        request = _make_request(
            top_k=5,
            rerank_provider="cohere",
            rerank_model="rerank-v3",
            recall_top_k=10,
        )
        request.query_text = "天哭 击杀"
        request.enable_hybrid_search = True
        request.sparse_quota_terms = 1
        request.sparse_quota_top_k = 2

        dense_result = _make_raw_store_results([_make_vector_result_item("d0", 0.9)])
        sparse_main = _make_raw_store_results([_make_vector_result_item("s0", 0.4)])
        quota_item = _make_vector_result_item("quota-hit", 0.3)
        # 空格保证 jieba 将「天哭」切为独立 token，正文校验才能命中锚点词
        quota_item.content = "韩立 天哭 交战"
        quota_result = _make_raw_store_results([quota_item])

        mock_store = MagicMock()
        mock_store.similarity_search.return_value = dense_result
        mock_store.sparse_search.return_value = sparse_main
        mock_store.get_capabilities.return_value = MagicMock(hybrid_search="native")

        mock_rerank_response = MagicMock()
        mock_rerank_response.results = [
            MagicMock(
                id="s0", original_rank=1, original_score=0.4, original_raw_score=0.4,
                rerank_score=0.9, rerank_rank=1, score_delta=0.5, rank_delta=0,
                content="content_s0", metadata={}, custom_fields={}, provider_raw_data=None,
            ),
        ]
        mock_rerank_response.execution_time = 0.05
        mock_rerank_response.recall_count = 3
        mock_rerank_response.rerank_count = 1
        mock_rerank_response.rerank_tokens = 10
        mock_rerank_strategy = MagicMock()
        mock_rerank_strategy.rerank = AsyncMock(return_value=mock_rerank_response)

        async def mock_to_thread(func, *args, **kwargs):
            # 生产代码会把本地闭包（如配额校验）也丢进 to_thread：
            # 非 MagicMock 的真实可调用直接执行，桩对象继续走下方原分支
            if not isinstance(func, MagicMock):
                return func(*args, **kwargs)
            if func is mock_store.similarity_search:
                return dense_result
            if func is mock_store.sparse_search:
                # 第一次调用是稀疏主查询，之后是配额锚点词子查询
                if kwargs.get("query_text") == "天哭 击杀":
                    return sparse_main
                return quota_result
            return [0.1] * 1024

        with (
            patch("foundation.domains.qa.services.retrieval.search_service.EmbeddingStrategyFactory.create",
                  return_value=MagicMock()),
            patch("foundation.domains.qa.services.retrieval.search_service.VectorSearchStrategyFactory.get_strategy",
                  return_value=mock_store),
            patch("foundation.domains.qa.services.retrieval.search_service.RerankStrategyFactory.create",
                  return_value=mock_rerank_strategy),
            patch("asyncio.to_thread", side_effect=mock_to_thread),
        ):
            from foundation.domains.qa.services.retrieval import search_service
            result = await search_service.search(request, session=None)

        # 保底候选必须进入精排入参
        pool_ids = [
            item.id for item in mock_rerank_strategy.rerank.call_args.kwargs["search_results"]
        ]
        assert "quota-hit" in pool_ids
        assert set(pool_ids) == {"d0", "s0", "quota-hit"}
        # 精排结果照常返回
        assert isinstance(result, RerankSearchResponseData)
        assert [item.id for item in result.results] == ["s0"]

    async def test_quota_dedupes_items_already_in_main_pool(self):
        """保底候选已在主池时不重复送入精排。"""
        request = _make_request(
            top_k=5,
            rerank_provider="cohere",
            rerank_model="rerank-v3",
            recall_top_k=10,
        )
        request.query_text = "天哭 击杀"
        request.enable_hybrid_search = True
        request.sparse_quota_terms = 1
        request.sparse_quota_top_k = 2

        dense_result = _make_raw_store_results([_make_vector_result_item("d0", 0.9)])
        # 主稀疏路已命中同一片段，保底子查询再次命中
        shared_item = _make_vector_result_item("shared", 0.4)
        shared_item.content = "韩立 天哭 交战"
        sparse_main = _make_raw_store_results([shared_item])
        quota_result = _make_raw_store_results([shared_item])

        mock_store = MagicMock()
        mock_store.similarity_search.return_value = dense_result
        mock_store.sparse_search.return_value = sparse_main
        mock_store.get_capabilities.return_value = MagicMock(hybrid_search="native")

        mock_rerank_response = MagicMock()
        mock_rerank_response.results = [
            MagicMock(
                id="shared", original_rank=1, original_score=0.4, original_raw_score=0.4,
                rerank_score=0.9, rerank_rank=1, score_delta=0.5, rank_delta=0,
                content="content_shared", metadata={}, custom_fields={}, provider_raw_data=None,
            ),
        ]
        mock_rerank_response.execution_time = 0.05
        mock_rerank_response.recall_count = 2
        mock_rerank_response.rerank_count = 1
        mock_rerank_response.rerank_tokens = 10
        mock_rerank_strategy = MagicMock()
        mock_rerank_strategy.rerank = AsyncMock(return_value=mock_rerank_response)

        async def mock_to_thread(func, *args, **kwargs):
            # 生产代码会把本地闭包（如配额校验）也丢进 to_thread：
            # 非 MagicMock 的真实可调用直接执行，桩对象继续走下方原分支
            if not isinstance(func, MagicMock):
                return func(*args, **kwargs)
            if func is mock_store.similarity_search:
                return dense_result
            if func is mock_store.sparse_search:
                if kwargs.get("query_text") == "天哭 击杀":
                    return sparse_main
                return quota_result
            return [0.1] * 1024

        with (
            patch("foundation.domains.qa.services.retrieval.search_service.EmbeddingStrategyFactory.create",
                  return_value=MagicMock()),
            patch("foundation.domains.qa.services.retrieval.search_service.VectorSearchStrategyFactory.get_strategy",
                  return_value=mock_store),
            patch("foundation.domains.qa.services.retrieval.search_service.RerankStrategyFactory.create",
                  return_value=mock_rerank_strategy),
            patch("asyncio.to_thread", side_effect=mock_to_thread),
        ):
            from foundation.domains.qa.services.retrieval import search_service
            result = await search_service.search(request, session=None)

        pool_ids = [
            item.id for item in mock_rerank_strategy.rerank.call_args.kwargs["search_results"]
        ]
        assert pool_ids.count("shared") == 1
        assert set(pool_ids) == {"d0", "shared"}


class TestExternalMustRecallItems:
    """图检索保底块：开精排时并入精排池参与打分；未开精排时置于头部截入 top_k。"""

    @staticmethod
    def _graph_item(item_id: str = "graph:r1") -> VectorSearchResultItem:
        return VectorSearchResultItem(
            id=item_id,
            content="张三丰 -[师承]-> 张翠山",
            score=0.0,
            raw_score=0.0,
            rank=1,
            custom_fields={
                "source": "graph",
                "doc_id": "d1",
                "chunk_id": "c1",
                "must_recall": True,
            },
        )

    async def test_graph_items_join_rerank_pool_when_rerank_enabled(self):
        request = _make_request(
            top_k=5, rerank_provider="cohere", rerank_model="rerank-v3", recall_top_k=10,
        )
        dense_result = _make_raw_store_results([_make_vector_result_item("d0", 0.9)])

        mock_store = MagicMock()
        mock_store.similarity_search.return_value = dense_result
        mock_store.get_capabilities.return_value = MagicMock(hybrid_search="none")

        mock_rerank_response = MagicMock()
        mock_rerank_response.results = [
            MagicMock(
                id="d0", original_rank=1, original_score=0.9, original_raw_score=0.9,
                rerank_score=0.95, rerank_rank=1, score_delta=0.05, rank_delta=0,
                content="content_d0", metadata={}, custom_fields={}, provider_raw_data=None,
            ),
        ]
        mock_rerank_response.execution_time = 0.05
        mock_rerank_response.recall_count = 2
        mock_rerank_response.rerank_count = 1
        mock_rerank_response.rerank_tokens = 10
        mock_rerank_strategy = MagicMock()
        mock_rerank_strategy.rerank = AsyncMock(return_value=mock_rerank_response)

        async def mock_to_thread(func, *args, **kwargs):
            # 生产代码会把本地闭包（如配额校验）也丢进 to_thread：
            # 非 MagicMock 的真实可调用直接执行，桩对象继续走下方原分支
            if not isinstance(func, MagicMock):
                return func(*args, **kwargs)
            if func is mock_store.similarity_search:
                return dense_result
            return [0.1] * 1024

        with (
            patch("foundation.domains.qa.services.retrieval.search_service.EmbeddingStrategyFactory.create",
                  return_value=MagicMock()),
            patch("foundation.domains.qa.services.retrieval.search_service.VectorSearchStrategyFactory.get_strategy",
                  return_value=mock_store),
            patch("foundation.domains.qa.services.retrieval.search_service.RerankStrategyFactory.create",
                  return_value=mock_rerank_strategy),
            patch("asyncio.to_thread", side_effect=mock_to_thread),
        ):
            from foundation.domains.qa.services.retrieval import search_service
            result = await search_service.search(
                request, session=None, must_recall_items=[self._graph_item()]
            )

        # 图块进入精排入参，保送不绕过排序
        pool_ids = [
            item.id for item in mock_rerank_strategy.rerank.call_args.kwargs["search_results"]
        ]
        assert set(pool_ids) == {"d0", "graph:r1"}
        assert isinstance(result, RerankSearchResponseData)

    async def test_graph_items_placed_at_head_without_rerank(self):
        request = _make_request(top_k=2)
        # 主路 3 条结果；图块 1 条。头部保送后 top_k 窗口 = 图块 + 1 条主路结果
        dense_result = _make_raw_store_results(
            [_make_vector_result_item(f"v{i}", 0.9 - i * 0.1) for i in range(3)]
        )

        mock_store = MagicMock()
        mock_store.similarity_search.return_value = dense_result
        mock_store.get_capabilities.return_value = MagicMock(hybrid_search="none")

        async def mock_to_thread(func, *args, **kwargs):
            # 生产代码会把本地闭包（如配额校验）也丢进 to_thread：
            # 非 MagicMock 的真实可调用直接执行，桩对象继续走下方原分支
            if not isinstance(func, MagicMock):
                return func(*args, **kwargs)
            if func is mock_store.similarity_search:
                return dense_result
            return [0.1] * 1024

        with (
            patch("foundation.domains.qa.services.retrieval.search_service.EmbeddingStrategyFactory.create",
                  return_value=MagicMock()),
            patch("foundation.domains.qa.services.retrieval.search_service.VectorSearchStrategyFactory.get_strategy",
                  return_value=mock_store),
            patch("asyncio.to_thread", side_effect=mock_to_thread),
        ):
            from foundation.domains.qa.services.retrieval import search_service
            result = await search_service.search(
                request,
                session=None,
                must_recall_items=[self._graph_item("graph:r1")],
            )

        assert isinstance(result, VectorSearchResponseData)
        ids = [item.id for item in result.results]
        assert ids == ["graph:r1", "v0"]
        head = result.results[0]
        assert head.custom_fields["source"] == "graph"
        assert head.custom_fields["must_recall"] is True

    async def test_no_external_items_keeps_behavior_unchanged(self):
        """不传 must_recall_items 时行为与原路径完全一致。"""
        request = _make_request(top_k=2)
        dense_result = _make_raw_store_results(
            [_make_vector_result_item(f"v{i}", 0.9 - i * 0.1) for i in range(3)]
        )
        mock_store = MagicMock()
        mock_store.similarity_search.return_value = dense_result
        mock_store.get_capabilities.return_value = MagicMock(hybrid_search="none")

        async def mock_to_thread(func, *args, **kwargs):
            # 生产代码会把本地闭包（如配额校验）也丢进 to_thread：
            # 非 MagicMock 的真实可调用直接执行，桩对象继续走下方原分支
            if not isinstance(func, MagicMock):
                return func(*args, **kwargs)
            if func is mock_store.similarity_search:
                return dense_result
            return [0.1] * 1024

        with (
            patch("foundation.domains.qa.services.retrieval.search_service.EmbeddingStrategyFactory.create",
                  return_value=MagicMock()),
            patch("foundation.domains.qa.services.retrieval.search_service.VectorSearchStrategyFactory.get_strategy",
                  return_value=mock_store),
            patch("asyncio.to_thread", side_effect=mock_to_thread),
        ):
            from foundation.domains.qa.services.retrieval import search_service
            result = await search_service.search(request, session=None)

        assert [item.id for item in result.results] == ["v0", "v1"]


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
            patch("foundation.domains.qa.services.retrieval.search_service.EmbeddingConfigCRUDService",
                  return_value=mock_emb_svc),
            patch("foundation.domains.qa.services.retrieval.search_service.EmbeddingStrategyFactory.create",
                  return_value=MagicMock()),
        ):
            from foundation.domains.qa.services.retrieval import search_service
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
            patch("foundation.domains.qa.services.retrieval.search_service.EmbeddingConfigCRUDService",
                  return_value=mock_emb_svc),
            patch("foundation.domains.qa.services.retrieval.search_service.EmbeddingStrategyFactory.create",
                  return_value=MagicMock()),
        ):
            from foundation.domains.qa.services.retrieval import search_service
            embed_fn = await search_service.create_embed_fn(
                provider="openai",
                model_name="text-embedding-3-small",
                session=mock_session,
            )

        assert callable(embed_fn)


class TestSearchServiceParentChild:
    @staticmethod
    def _pc_probe(with_levels: bool = True):
        """父子数据抽样探测桩：search_service 注入过滤器前抽样 50 行查 chunk_level。"""
        from types import SimpleNamespace
        if with_levels:
            items = [SimpleNamespace(metadata={"chunk_level": "child"}, custom_fields={})]
        else:
            items = [SimpleNamespace(metadata={}, custom_fields={})]
        return SimpleNamespace(items=items, total=len(items), page=1, page_size=50, total_pages=1)

    async def test_exclude_parent_chunks_drops_parent_hits(self):
        request = _make_request(top_k=10, exclude_parent_chunks=True)
        store_result = _make_raw_store_results([
            _make_vector_result_item("parent", 0.99, custom_fields={"chunk_level": "parent"}),
            _make_vector_result_item("child", 0.88, custom_fields={"chunk_level": "child"}),
        ])

        with (
            patch("foundation.domains.qa.services.retrieval.search_service.EmbeddingStrategyFactory.create",
                  return_value=MagicMock()),
            patch("foundation.domains.qa.services.retrieval.search_service.VectorSearchStrategyFactory.get_strategy",
                  return_value=MagicMock(
                      similarity_search=MagicMock(return_value=store_result),
                      get_capabilities=MagicMock(return_value=MagicMock(hybrid_search="none")),
                  )),
            patch("foundation.domains.qa.services.retrieval.search_service.run_query_embedding",
                  new_callable=AsyncMock, return_value=[0.1] * 1024),
            patch("asyncio.to_thread", new_callable=AsyncMock) as mock_to_thread,
        ):
            mock_to_thread.side_effect = [self._pc_probe(), store_result]
            from foundation.domains.qa.services.retrieval import search_service
            result = await search_service.search(request, session=None)

        assert [item.id for item in result.results] == ["child"]

    async def test_parent_child_collection_auto_excludes_parents(self):
        from unittest.mock import AsyncMock as AM
        request = _make_request(top_k=10)
        store_result = _make_raw_store_results([
            _make_vector_result_item("parent", 0.99, custom_fields={"chunk_level": "parent"}),
            _make_vector_result_item("child", 0.88, custom_fields={"chunk_level": "child"}),
        ])
        mock_session = AM()
        mock_facts_svc = AM()
        mock_facts_svc.is_parent_child_enabled = AM(return_value=True)

        with (
            patch("foundation.domains.qa.services.retrieval.search_service.EmbeddingConfigCRUDService",
                  return_value=AM(get_by_provider_and_model=AM(return_value=None))),
            patch("foundation.domains.qa.services.retrieval.search_service.VectorDatabaseCRUDService",
                  return_value=AM(get_by_provider_and_name=AM(return_value=None))),
            patch(
                "foundation.domains.pipeline.services.collection_facts_service.CollectionFactsService",
                return_value=mock_facts_svc,
            ),
            patch("foundation.domains.qa.services.retrieval.search_service.EmbeddingStrategyFactory.create",
                  return_value=MagicMock()),
            patch("foundation.domains.qa.services.retrieval.search_service.VectorSearchStrategyFactory.get_strategy",
                  return_value=MagicMock(
                      similarity_search=MagicMock(return_value=store_result),
                      get_capabilities=MagicMock(return_value=MagicMock(hybrid_search="none")),
                  )),
            patch("foundation.domains.qa.services.retrieval.search_service.run_query_embedding",
                  new_callable=AM, return_value=[0.1] * 1024),
            patch("asyncio.to_thread", new_callable=AM) as mock_to_thread,
        ):
            mock_to_thread.side_effect = [self._pc_probe(), store_result]
            from foundation.domains.qa.services.retrieval import search_service
            result = await search_service.search(request, session=mock_session)

        assert [item.id for item in result.results] == ["child"]
        assert request.exclude_parent_chunks is True

    async def test_auto_exclude_degrades_when_no_child_rows(self, caplog):
        """集合声明父子切块但数据无任何 chunk_level 值（递归切块入库）：
        探测 0 子块 → 撤下 chunk_level 过滤器降级为全库检索，避免静默 0 召回。"""
        import logging
        from unittest.mock import AsyncMock as AM
        request = _make_request(top_k=10)
        store_result = _make_raw_store_results([
            _make_vector_result_item("doc1", 0.99, custom_fields={}),
            _make_vector_result_item("doc2", 0.88, custom_fields={}),
        ])
        mock_session = AM()
        mock_facts_svc = AM()
        mock_facts_svc.is_parent_child_enabled = AM(return_value=True)

        with (
            patch("foundation.domains.qa.services.retrieval.search_service.EmbeddingConfigCRUDService",
                  return_value=AM(get_by_provider_and_model=AM(return_value=None))),
            patch("foundation.domains.qa.services.retrieval.search_service.VectorDatabaseCRUDService",
                  return_value=AM(get_by_provider_and_name=AM(return_value=None))),
            patch(
                "foundation.domains.pipeline.services.collection_facts_service.CollectionFactsService",
                return_value=mock_facts_svc,
            ),
            patch("foundation.domains.qa.services.retrieval.search_service.EmbeddingStrategyFactory.create",
                  return_value=MagicMock()),
            patch("foundation.domains.qa.services.retrieval.search_service.VectorSearchStrategyFactory.get_strategy",
                  return_value=MagicMock(
                      similarity_search=MagicMock(return_value=store_result),
                      get_capabilities=MagicMock(return_value=MagicMock(hybrid_search="none")),
                  )),
            patch("foundation.domains.qa.services.retrieval.search_service.run_query_embedding",
                  new_callable=AM, return_value=[0.1] * 1024),
            patch("asyncio.to_thread", new_callable=AM) as mock_to_thread,
        ):
            mock_to_thread.side_effect = [self._pc_probe(with_levels=False), store_result]
            from foundation.domains.qa.services.retrieval import search_service
            with caplog.at_level(logging.WARNING):
                result = await search_service.search(request, session=mock_session)

        assert [item.id for item in result.results] == ["doc1", "doc2"]
        assert request.exclude_parent_chunks is False
        assert any("撤下 chunk_level 过滤器" in rec.getMessage() for rec in caplog.records)

    async def test_exclude_parent_chunks_with_plain_collection_logs_warning(self, caplog):
        """exclude_parent_chunks=True 但集合未声明父子切块：记 WARNING，行为不变"""
        import logging
        from unittest.mock import AsyncMock as AM
        request = _make_request(top_k=10, exclude_parent_chunks=True)
        store_result = _make_raw_store_results([
            _make_vector_result_item("parent", 0.99, custom_fields={"chunk_level": "parent"}),
            _make_vector_result_item("child", 0.88, custom_fields={"chunk_level": "child"}),
        ])
        mock_session = AM()
        mock_facts_svc = AM()
        mock_facts_svc.is_parent_child_enabled = AM(return_value=False)

        with (
            patch("foundation.domains.qa.services.retrieval.search_service.EmbeddingConfigCRUDService",
                  return_value=AM(get_by_provider_and_model=AM(return_value=None))),
            patch("foundation.domains.qa.services.retrieval.search_service.VectorDatabaseCRUDService",
                  return_value=AM(get_by_provider_and_name=AM(return_value=None))),
            patch(
                "foundation.domains.pipeline.services.collection_facts_service.CollectionFactsService",
                return_value=mock_facts_svc,
            ),
            patch("foundation.domains.qa.services.retrieval.search_service.EmbeddingStrategyFactory.create",
                  return_value=MagicMock()),
            patch("foundation.domains.qa.services.retrieval.search_service.VectorSearchStrategyFactory.get_strategy",
                  return_value=MagicMock(
                      similarity_search=MagicMock(return_value=store_result),
                      get_capabilities=MagicMock(return_value=MagicMock(hybrid_search="none")),
                  )),
            patch("foundation.domains.qa.services.retrieval.search_service.run_query_embedding",
                  new_callable=AM, return_value=[0.1] * 1024),
            patch("asyncio.to_thread", new_callable=AM) as mock_to_thread,
        ):
            mock_to_thread.side_effect = [self._pc_probe(), store_result]
            from foundation.domains.qa.services.retrieval import search_service
            with caplog.at_level(logging.WARNING):
                result = await search_service.search(request, session=mock_session)

        assert [item.id for item in result.results] == ["child"]
        assert request.exclude_parent_chunks is True
        assert any("父子切块配置不一致" in rec.getMessage() for rec in caplog.records)
# 在线查询必须覆盖远端嵌入预算，但不能污染离线建库配置。
def test_query_embed_config_is_provider_specific(monkeypatch):
    from foundation.domains.qa.services.retrieval.search_service import (
        _query_embed_config,
    )

    monkeypatch.setenv("EMBED_QUERY_TIMEOUT_ALIBABA", "12")
    monkeypatch.setenv("EMBED_QUERY_MAX_RETRIES_ALIBABA", "1")
    alibaba = _query_embed_config("Alibaba", {"dimensions": [1024]})
    assert alibaba["request_timeout"] == 12.0
    assert alibaba["max_retries"] == 1
    assert alibaba["short_connection"] is True

    untouched = {"dimensions": [384]}
    assert _query_embed_config("huggingface", untouched) is untouched


class TestMixGraphInjectQuota:
    """P2：mix 系图块席位上限——精排后超额图块让位，向量块回填。"""

    async def test_excess_graph_blocks_yield_to_vector_blocks(self):
        request = _make_request(
            top_k=5,
            rerank_provider="Alibaba",
            rerank_model="qwen3-rerank",
            recall_top_k=10,
        )
        request.graph_mix_inject_quota = 2
        # 主池 3 个向量块；must-recall 3 个图块（g1/g2/g3）
        raw_items = [_make_vector_result_item(f"v{i}", 0.8 - i * 0.05) for i in range(3)]
        store_result = _make_raw_store_results(raw_items)
        graph_blocks = [
            _make_vector_result_item(f"g{i}", 0.5, custom_fields={"ref_type": "relation"})
            for i in range(3)
        ]

        # 精排结果序：g1, g2, v0, g3, v1 —— 图块占 3 席，超出配额 2
        rank_order = ["g0", "g1", "v0", "g2", "v1"]
        rerank_response = MagicMock()
        rerank_response.results = [
            MagicMock(
                id=doc_id, original_rank=i + 1, original_score=0.8, original_raw_score=0.8,
                rerank_score=0.9 - i * 0.05, rerank_rank=i + 1, score_delta=0.1,
                rank_delta=0, content=f"content_{doc_id}", metadata={}, custom_fields={},
                provider_raw_data=None,
            )
            for i, doc_id in enumerate(rank_order)
        ]
        rerank_response.execution_time = 0.1
        rerank_response.recall_count = 6
        rerank_response.rerank_count = 5
        rerank_response.rerank_tokens = 100

        mock_rerank = MagicMock()
        mock_rerank.rerank = AsyncMock(return_value=rerank_response)

        with (
            patch("foundation.domains.qa.services.retrieval.search_service.EmbeddingStrategyFactory.create",
                  return_value=MagicMock()),
            patch("foundation.domains.qa.services.retrieval.search_service.VectorSearchStrategyFactory.get_strategy",
                  return_value=MagicMock(
                      similarity_search=MagicMock(return_value=store_result),
                      get_capabilities=MagicMock(return_value=MagicMock(hybrid_search="none")),
                  )),
            patch("foundation.domains.qa.services.retrieval.search_service.RerankStrategyFactory.create",
                  return_value=mock_rerank),
            patch("asyncio.to_thread", new_callable=AsyncMock) as mock_to_thread,
        ):
            mock_to_thread.side_effect = [[0.1] * 1024, store_result]
            from foundation.domains.qa.services.retrieval import search_service
            result = await search_service.search(
                request, session=None, must_recall_items=graph_blocks
            )

        # g2 让位，v1 回填：最终序 g0, g1, v0, v1（v2 未进精排 top_n 不回补）
        assert [item.id for item in result.results] == ["g0", "g1", "v0", "v1"]

    async def test_quota_zero_keeps_all_graph_blocks(self):
        request = _make_request(
            top_k=5,
            rerank_provider="Alibaba",
            rerank_model="qwen3-rerank",
            recall_top_k=10,
        )
        request.graph_mix_inject_quota = 0
        raw_items = [_make_vector_result_item(f"v{i}", 0.8 - i * 0.05) for i in range(3)]
        store_result = _make_raw_store_results(raw_items)
        graph_blocks = [
            _make_vector_result_item(f"g{i}", 0.5) for i in range(3)
        ]
        rank_order = ["g0", "g1", "v0", "g2", "v1"]
        rerank_response = MagicMock()
        rerank_response.results = [
            MagicMock(
                id=doc_id, original_rank=i + 1, original_score=0.8, original_raw_score=0.8,
                rerank_score=0.9 - i * 0.05, rerank_rank=i + 1, score_delta=0.1,
                rank_delta=0, content=f"content_{doc_id}", metadata={}, custom_fields={},
                provider_raw_data=None,
            )
            for i, doc_id in enumerate(rank_order)
        ]
        rerank_response.execution_time = 0.1
        rerank_response.recall_count = 6
        rerank_response.rerank_count = 5
        rerank_response.rerank_tokens = 100
        mock_rerank = MagicMock()
        mock_rerank.rerank = AsyncMock(return_value=rerank_response)

        with (
            patch("foundation.domains.qa.services.retrieval.search_service.EmbeddingStrategyFactory.create",
                  return_value=MagicMock()),
            patch("foundation.domains.qa.services.retrieval.search_service.VectorSearchStrategyFactory.get_strategy",
                  return_value=MagicMock(
                      similarity_search=MagicMock(return_value=store_result),
                      get_capabilities=MagicMock(return_value=MagicMock(hybrid_search="none")),
                  )),
            patch("foundation.domains.qa.services.retrieval.search_service.RerankStrategyFactory.create",
                  return_value=mock_rerank),
            patch("asyncio.to_thread", new_callable=AsyncMock) as mock_to_thread,
        ):
            mock_to_thread.side_effect = [[0.1] * 1024, store_result]
            from foundation.domains.qa.services.retrieval import search_service
            result = await search_service.search(
                request, session=None, must_recall_items=graph_blocks
            )

        # 配额关闭：图块不受限，精排序原样保留
        assert [item.id for item in result.results] == rank_order


class TestSubQueryFusion:
    """查询分解多路稠密：主问句 + 子查询各一路稠密召回后加权 RRF 融合。"""

    def _build_store(self, dense_results):
        mock_store = MagicMock()
        mock_store.similarity_search.side_effect = dense_results
        mock_store.get_capabilities.return_value = MagicMock(hybrid_search="native")
        return mock_store

    async def _run_search(self, mock_store, request):
        from foundation.domains.qa.services.retrieval import search_service

        async def mock_to_thread(func, *args, **kwargs):
            if not isinstance(func, MagicMock):
                return func(*args, **kwargs)
            return func(*args, **kwargs)

        with (
            patch("foundation.domains.qa.services.retrieval.search_service.EmbeddingStrategyFactory.create",
                  return_value=MagicMock()),
            patch("foundation.domains.qa.services.retrieval.search_service.VectorSearchStrategyFactory.get_strategy",
                  return_value=mock_store),
            patch("asyncio.to_thread", side_effect=mock_to_thread),
        ):
            return await search_service.search(request, session=None)

    async def test_sub_queries_each_run_one_dense_chain_and_fuse(self):
        """两条子查询 → 三路稠密（主问句+2 子查询）各自召回并融合。"""
        main_items = [_make_vector_result_item(f"d{i}", 0.9) for i in range(3)]
        sub1_items = [_make_vector_result_item("sub1_only", 0.8)]
        sub2_items = [_make_vector_result_item("sub2_only", 0.8)]
        store = self._build_store([
            _make_raw_store_results(main_items),
            _make_raw_store_results(sub1_items),
            _make_raw_store_results(sub2_items),
        ])
        request = _make_request(top_k=5)
        request.sub_query_texts = ["子查询一 财报", "子查询二 门店"]
        result = await self._run_search(store, request)
        assert store.similarity_search.call_count == 3, "主问句与每条子查询应各跑一路稠密"
        ids = [item.id for item in result.results]
        # 子查询独占命中必须进入融合结果（多路召回价值主张）
        assert "sub1_only" in ids and "sub2_only" in ids
        assert "d0" in ids

    async def test_no_sub_queries_single_chain_unchanged(self):
        """未启用分解：仍是一路稠密（现状行为零改动）。"""
        main_items = [_make_vector_result_item(f"d{i}", 0.9) for i in range(3)]
        store = self._build_store([_make_raw_store_results(main_items)])
        request = _make_request(top_k=5)
        result = await self._run_search(store, request)
        assert store.similarity_search.call_count == 1
        assert [item.id for item in result.results][:3] == ["d0", "d1", "d2"]

    async def test_duplicate_sub_query_deduped(self):
        """与主问句相同的子查询不重复召回。"""
        main_items = [_make_vector_result_item("d0", 0.9)]
        sub_items = [_make_vector_result_item("d1", 0.85)]
        store = self._build_store([
            _make_raw_store_results(main_items),
            _make_raw_store_results(sub_items),
        ])
        request = _make_request(top_k=5)
        request.sub_query_texts = ["什么是 RAG", "  ", "另一条"]
        result = await self._run_search(store, request)
        assert store.similarity_search.call_count == 2, "空串与重复主问句应被剔除"
        assert result is not None


class TestSubQueryFamilyWeights:
    """查询分解的稠密族分摊权重：子查询均分一份，主问句保全份。"""

    def _build_store(self, dense_results):
        mock_store = MagicMock()
        mock_store.similarity_search.side_effect = dense_results
        mock_store.get_capabilities.return_value = MagicMock(hybrid_search="native")
        return mock_store

    async def _run_search(self, mock_store, request):
        from foundation.domains.qa.services.retrieval import search_service

        async def mock_to_thread(func, *args, **kwargs):
            if not isinstance(func, MagicMock):
                return func(*args, **kwargs)
            return func(*args, **kwargs)

        with (
            patch("foundation.domains.qa.services.retrieval.search_service.EmbeddingStrategyFactory.create",
                  return_value=MagicMock()),
            patch("foundation.domains.qa.services.retrieval.search_service.VectorSearchStrategyFactory.get_strategy",
                  return_value=mock_store),
            patch("asyncio.to_thread", side_effect=mock_to_thread),
        ):
            return await search_service.search(request, session=None)

    async def test_main_query_rank1_not_displaced_by_sub_rank1(self):
        """主问句第 1 名不得被子查询第 1 名挤出融合头名（族分摊权重语义）。"""
        # 主路: [d0(第1), d1(第2)]; 子查询1/2 各自第 1 名 s1a, s2a
        main = [_make_vector_result_item("d0", 0.95), _make_vector_result_item("d1", 0.8)]
        sub1 = [_make_vector_result_item("s1a", 0.9)]
        sub2 = [_make_vector_result_item("s2a", 0.9)]
        store = self._build_store([
            _make_raw_store_results(main),
            _make_raw_store_results(sub1),
            _make_raw_store_results(sub2),
        ])
        request = _make_request(top_k=4)
        request.sub_query_texts = ["子查询一", "子查询二"]
        result = await self._run_search(store, request)
        ids = [item.id for item in result.results]
        # 等权时 s1a/s2a 各拿满额 1/60 会与 d0 并列甚至抢占；分摊后 d0 稳居第 1
        assert ids[0] == "d0", f"主问句头名被挤占: {ids}"
        # 子查询召回仍进入窗口（多路召回价值保留）
        assert "s1a" in ids and "s2a" in ids
