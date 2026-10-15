import os
from unittest.mock import MagicMock, patch

import pytest

_CLEAN_ENV = {
    "DASHVECTOR_API_KEY": "",
    "DASHSCOPE_API_KEY": "",
    "DASHVECTOR_ENDPOINT": "",
}


def _build_strategy(api_key="test-api-key", endpoint="https://test.dashvector.com"):
    from foundation.engine.provider.vector.providers.dashvector import (
        DashVectorVectorStoreStrategy,
    )

    config = {"api_key": api_key, "endpoint": endpoint}
    strategy = DashVectorVectorStoreStrategy.__new__(DashVectorVectorStoreStrategy)
    strategy.config = config
    strategy._connection_error = None
    strategy.dashvector = MagicMock()
    strategy.client = MagicMock()
    return strategy


def _make_mock_collection():
    col = MagicMock()
    mock_upsert_resp = MagicMock()
    mock_upsert_resp.__bool__ = lambda self: True
    col.upsert.return_value = mock_upsert_resp
    return col


def _make_vectors(n=2, dimension=2):
    return [
        {
            "id": f"emb{i}",
            "content": f"content {i}",
            "vector": [0.1 * i, 0.2 * i],
            "word_count": 10 * i,
            "dimension": dimension,
        }
        for i in range(1, n + 1)
    ]


def _make_search_doc(doc_id, score, fields=None):
    doc = MagicMock()
    doc.id = doc_id
    doc.score = score
    doc.fields = fields or {"content": f"doc {doc_id}", "embedding_id": "emb1", "word_count": 10, "dimension": 2}
    return doc


class TestDashVectorBatchInsertVectors:
    def test_batch_insert_returns_count(self):
        strategy = _build_strategy()
        mock_col = _make_mock_collection()
        strategy.client.get.return_value = mock_col

        vectors = _make_vectors(3)
        result = strategy.batch_insert_vectors("test_col", vectors, dimension=2)

        assert result == 3

    def test_batch_insert_empty_returns_zero(self):
        strategy = _build_strategy()

        result = strategy.batch_insert_vectors("test_col", [], dimension=2)

        assert result == 0

    def test_batch_insert_calls_upsert(self):
        strategy = _build_strategy()
        mock_col = _make_mock_collection()
        strategy.client.get.return_value = mock_col

        vectors = _make_vectors(2)
        strategy.batch_insert_vectors("test_col", vectors, dimension=2)

        mock_col.upsert.assert_called_once()

    def test_batch_insert_collection_not_found_raises(self):
        strategy = _build_strategy()
        strategy.client.get.return_value = None

        with pytest.raises(RuntimeError, match="不存在"):
            strategy.batch_insert_vectors("missing", _make_vectors(1), dimension=2)

    def test_batch_insert_upsert_failure_raises(self):
        strategy = _build_strategy()
        mock_col = MagicMock()
        mock_resp = MagicMock()
        mock_resp.__bool__ = lambda self: False
        mock_resp.message = "server error"
        mock_col.upsert.return_value = mock_resp
        strategy.client.get.return_value = mock_col

        with pytest.raises(RuntimeError):
            strategy.batch_insert_vectors("test_col", _make_vectors(1), dimension=2)

    def test_batch_insert_with_hybrid_search_adds_sparse_vector(self):
        strategy = _build_strategy()
        mock_col = _make_mock_collection()
        strategy.client.get.return_value = mock_col

        vectors = [{
            "id": "emb1",
            "content": "测试文本 hello world",
            "vector": [0.1, 0.2],
            "word_count": 5,
            "dimension": 2,
        }]
        strategy.batch_insert_vectors("test_col", vectors, dimension=2, enable_hybrid_search=True)

        upsert_call_args = mock_col.upsert.call_args[0][0]
        assert len(upsert_call_args) == 1

    def test_batch_insert_with_custom_schema_fields(self):
        strategy = _build_strategy()
        mock_col = _make_mock_collection()
        strategy.client.get.return_value = mock_col

        vectors = [{
            "id": "emb1",
            "content": "text",
            "vector": [0.1, 0.2],
            "word_count": 5,
            "dimension": 2,
            "author": "alice",
        }]
        strategy.batch_insert_vectors("test_col", vectors, dimension=2)

        doc_arg = strategy.dashvector.Doc.call_args[1]
        assert "author" in doc_arg["fields"]

    def test_batch_insert_exception_raises_runtime(self):
        strategy = _build_strategy()
        strategy.client.get.side_effect = Exception("network error")

        with pytest.raises(RuntimeError):
            strategy.batch_insert_vectors("test_col", _make_vectors(1), dimension=2)


class TestDashVectorQueryVectors:
    def test_query_vectors_returns_empty(self):
        strategy = _build_strategy()

        result = strategy.query_vectors("test_col", page=1, page_size=20)

        assert result.total == 0
        assert result.items == []

    def test_query_vectors_page_and_page_size_reflected(self):
        strategy = _build_strategy()

        result = strategy.query_vectors("test_col", page=3, page_size=10)

        assert result.page == 3
        assert result.page_size == 10

    def test_query_vectors_total_pages_zero(self):
        strategy = _build_strategy()

        result = strategy.query_vectors("test_col")

        assert result.total_pages == 0


class TestDashVectorGetVectorById:
    def test_get_vector_by_id_found(self):
        strategy = _build_strategy()
        mock_col = MagicMock()
        strategy.client.get.return_value = mock_col

        mock_doc = MagicMock()
        mock_doc.id = "emb1"
        mock_doc.fields = {"content": "test content", "embedding_id": "emb1", "word_count": 10, "dimension": 2}
        mock_doc.vector = [0.1, 0.2]

        mock_resp = MagicMock()
        mock_resp.__bool__ = lambda self: True
        mock_resp.output = [mock_doc]
        mock_col.query.return_value = mock_resp

        result = strategy.get_vector_by_id("test_col", "emb1")

        assert result is not None
        assert result.id == "emb1"
        assert result.content == "test content"

    def test_get_vector_by_id_not_found_returns_none(self):
        strategy = _build_strategy()
        mock_col = MagicMock()
        strategy.client.get.return_value = mock_col

        mock_resp = MagicMock()
        mock_resp.__bool__ = lambda self: True
        mock_resp.output = []
        mock_col.query.return_value = mock_resp

        result = strategy.get_vector_by_id("test_col", "nonexistent")

        assert result is None

    def test_get_vector_by_id_collection_not_found_returns_none(self):
        strategy = _build_strategy()
        strategy.client.get.return_value = None

        result = strategy.get_vector_by_id("missing", "id1")

        assert result is None

    def test_get_vector_by_id_custom_fields_extracted(self):
        strategy = _build_strategy()
        mock_col = MagicMock()
        strategy.client.get.return_value = mock_col

        mock_doc = MagicMock()
        mock_doc.id = "emb1"
        mock_doc.fields = {
            "content": "text",
            "embedding_id": "emb1",
            "word_count": 5,
            "dimension": 2,
            "category": "novel",
        }
        mock_doc.vector = [0.1, 0.2]

        mock_resp = MagicMock()
        mock_resp.__bool__ = lambda self: True
        mock_resp.output = [mock_doc]
        mock_col.query.return_value = mock_resp

        result = strategy.get_vector_by_id("test_col", "emb1")

        assert result.custom_fields.get("category") == "novel"

    def test_get_vector_by_id_none_resp_returns_none(self):
        strategy = _build_strategy()
        mock_col = MagicMock()
        strategy.client.get.return_value = mock_col

        mock_resp = MagicMock()
        mock_resp.__bool__ = lambda self: True
        mock_resp.output = None
        mock_col.query.return_value = mock_resp

        result = strategy.get_vector_by_id("test_col", "emb1")

        assert result is None

    def test_get_vector_by_id_not_found_exception_returns_none(self):
        strategy = _build_strategy()
        mock_col = MagicMock()
        strategy.client.get.return_value = mock_col
        mock_col.query.side_effect = Exception("not found")

        result = strategy.get_vector_by_id("test_col", "emb1")

        assert result is None


class TestDashVectorDeleteVectors:
    def test_delete_vectors_raises_not_implemented(self):
        strategy = _build_strategy()

        with pytest.raises(NotImplementedError):
            strategy.delete_vectors("test_col", ["id1"])


class TestDashVectorSimilaritySearch:
    def test_similarity_search_returns_results(self):
        strategy = _build_strategy()
        mock_col = MagicMock()
        strategy.client.get.return_value = mock_col

        doc1 = _make_search_doc("id1", 0.9)
        doc2 = _make_search_doc("id2", 0.8)

        mock_resp = MagicMock()
        mock_resp.__bool__ = lambda self: True
        mock_resp.output = [doc1, doc2]
        mock_col.query.return_value = mock_resp

        response = strategy.similarity_search("test_col", [0.1, 0.2], top_k=2)

        assert response.total == 2
        assert len(response.results) == 2

    def test_similarity_search_empty_result(self):
        strategy = _build_strategy()
        mock_col = MagicMock()
        strategy.client.get.return_value = mock_col

        mock_resp = MagicMock()
        mock_resp.output = []
        mock_col.query.return_value = mock_resp

        response = strategy.similarity_search("test_col", [0.1, 0.2])

        assert response.total == 0
        assert response.results == []

    def test_similarity_search_result_rank_starts_from_one(self):
        strategy = _build_strategy()
        mock_col = MagicMock()
        strategy.client.get.return_value = mock_col

        doc1 = _make_search_doc("id1", 0.9)
        doc2 = _make_search_doc("id2", 0.8)
        mock_resp = MagicMock()
        mock_resp.output = [doc1, doc2]
        mock_col.query.return_value = mock_resp

        response = strategy.similarity_search("test_col", [0.1, 0.2])

        assert response.results[0].rank == 1
        assert response.results[1].rank == 2

    def test_similarity_search_query_vector_in_response(self):
        strategy = _build_strategy()
        mock_col = MagicMock()
        strategy.client.get.return_value = mock_col

        mock_resp = MagicMock()
        mock_resp.output = [_make_search_doc("id1", 0.9)]
        mock_col.query.return_value = mock_resp

        query = [0.1, 0.2]
        response = strategy.similarity_search("test_col", query)

        assert response.query_vector == query

    def test_similarity_search_calls_query_with_topk(self):
        strategy = _build_strategy()
        mock_col = MagicMock()
        strategy.client.get.return_value = mock_col

        mock_resp = MagicMock()
        mock_resp.output = []
        mock_col.query.return_value = mock_resp

        strategy.similarity_search("test_col", [0.1, 0.2], top_k=7)

        call_kwargs = mock_col.query.call_args[1]
        assert call_kwargs.get("topk") == 7

    def test_similarity_search_collection_not_found_raises(self):
        strategy = _build_strategy()
        strategy.client.get.return_value = None

        with pytest.raises(RuntimeError, match="不存在"):
            strategy.similarity_search("missing", [0.1, 0.2])

    def test_similarity_search_exception_raises_runtime(self):
        strategy = _build_strategy()
        strategy.client.get.side_effect = Exception("server error")

        with pytest.raises(RuntimeError):
            strategy.similarity_search("test_col", [0.1, 0.2])

    def test_similarity_search_score_from_doc(self):
        strategy = _build_strategy()
        mock_col = MagicMock()
        strategy.client.get.return_value = mock_col

        doc = _make_search_doc("id1", 0.75)
        mock_resp = MagicMock()
        mock_resp.output = [doc]
        mock_col.query.return_value = mock_resp

        response = strategy.similarity_search("test_col", [0.1, 0.2])

        assert response.results[0].score == 0.75

    def test_similarity_search_with_filter_expr(self):
        strategy = _build_strategy()
        mock_col = MagicMock()
        strategy.client.get.return_value = mock_col

        mock_resp = MagicMock()
        mock_resp.output = []
        mock_col.query.return_value = mock_resp

        strategy.similarity_search("test_col", [0.1, 0.2], expr="year > 2020")

        call_kwargs = mock_col.query.call_args[1]
        assert call_kwargs.get("filter") == "year > 2020"


class TestDashVectorInitClient:
    def test_init_client_raises_when_missing_api_key(self):
        from foundation.engine.provider.vector.providers.dashvector import (
            DashVectorVectorStoreStrategy,
        )

        mock_dashvector = MagicMock()
        strategy = DashVectorVectorStoreStrategy.__new__(DashVectorVectorStoreStrategy)
        strategy.config = {"endpoint": "https://test.dashvector.com"}
        strategy._connection_error = None
        strategy.dashvector = mock_dashvector

        with patch.dict(os.environ, _CLEAN_ENV):
            for k in _CLEAN_ENV:
                os.environ.pop(k, None)
            with patch(
                "foundation.engine.provider.credentials.resolve_runtime_credential",
                return_value=None,
            ), pytest.raises(ValueError, match="Api-Key"):
                strategy._init_client()

    def test_init_client_raises_when_missing_endpoint(self):
        from foundation.engine.provider.vector.providers.dashvector import (
            DashVectorVectorStoreStrategy,
        )

        mock_dashvector = MagicMock()
        strategy = DashVectorVectorStoreStrategy.__new__(DashVectorVectorStoreStrategy)
        strategy.config = {}
        strategy._connection_error = None
        strategy.dashvector = mock_dashvector

        with patch.dict(os.environ, _CLEAN_ENV):
            for k in _CLEAN_ENV:
                os.environ.pop(k, None)
            # R4 收紧：绑定凭据提供 api_key 但无 endpoint → 报 Endpoint 缺失
            with patch(
                "foundation.engine.provider.credentials.resolve_runtime_credential",
                return_value={"api_key": "sk-bound", "endpoint": None},
            ), pytest.raises(ValueError, match="Endpoint"):
                strategy._init_client()

    def test_init_client_ignores_api_key_from_env(self):
        # R4 收紧：环境变量与配置行明文 Key 都不是密钥来源——未绑定凭据即缺钥报错
        from foundation.engine.provider.vector.providers.dashvector import (
            DashVectorVectorStoreStrategy,
        )

        mock_dashvector = MagicMock()
        strategy = DashVectorVectorStoreStrategy.__new__(DashVectorVectorStoreStrategy)
        strategy.config = {}
        strategy._connection_error = None
        strategy.dashvector = mock_dashvector

        with patch.dict(os.environ, {"DASHVECTOR_API_KEY": "env-key", "DASHVECTOR_ENDPOINT": "https://env.endpoint.com"}):
            with patch(
                "foundation.engine.provider.credentials.resolve_runtime_credential",
                return_value=None,
            ), pytest.raises(ValueError, match="Api-Key"):
                strategy._init_client()

        mock_dashvector.Client.assert_not_called()

    def test_init_client_prefers_credential_store(self):
        # R4 收紧：key + endpoint 只取自绑定凭据，配置行明文 Key/endpoint 不参与
        from foundation.engine.provider.vector.providers.dashvector import (
            DashVectorVectorStoreStrategy,
        )

        mock_dashvector = MagicMock()
        strategy = DashVectorVectorStoreStrategy.__new__(DashVectorVectorStoreStrategy)
        strategy.config = {"api_key": "cfg-key", "endpoint": "cfg-endpoint"}
        strategy._connection_error = None
        strategy.dashvector = mock_dashvector

        with patch(
            "foundation.engine.provider.credentials.resolve_runtime_credential",
            return_value={"api_key": "cred-key", "endpoint": "cred-endpoint"},
        ):
            strategy._init_client()

        mock_dashvector.Client.assert_called_once_with(api_key="cred-key", endpoint="cred-endpoint")
