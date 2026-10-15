import os
from unittest.mock import MagicMock, patch

import pytest


def _build_strategy():
    mock_dashvector = MagicMock()
    mock_client = MagicMock()
    mock_dashvector.Client.return_value = mock_client

    import sys
    sys.modules.setdefault("dashvector", mock_dashvector)

    with patch.dict(os.environ, {"DASHVECTOR_API_KEY": "test-dv-key", "DASHVECTOR_ENDPOINT": "test-endpoint"}):
        from foundation.engine.provider.vector.providers.dashvector import (
            DashVectorSearchStrategy,
        )
        strategy = DashVectorSearchStrategy.__new__(DashVectorSearchStrategy)
        strategy.config = {"api_key": "test-key", "endpoint": "test-endpoint"}
        strategy.dashvector = mock_dashvector
        strategy.client = mock_client
        strategy._dense_dimension_cache = {}

    return strategy, mock_dashvector, mock_client


class TestDashVectorSearchStrategy:
    def test_init_raises_without_api_key(self):
        import sys
        mock_dv = MagicMock()
        sys.modules["dashvector"] = mock_dv

        with patch.dict(os.environ, {}, clear=True):
            from foundation.engine.provider.vector.providers.dashvector import (
                DashVectorSearchStrategy,
            )
            with patch(
                "foundation.engine.provider.credentials.resolve_runtime_credential",
                return_value=None,
            ), pytest.raises(ValueError, match="Api-Key"):
                DashVectorSearchStrategy({"endpoint": "ep"})

    def test_similarity_search_success(self):
        strategy, mock_dv, mock_client = _build_strategy()

        mock_collection = MagicMock()
        mock_client.get.return_value = mock_collection

        mock_doc = MagicMock()
        mock_doc.id = "doc1"
        mock_doc.score = 0.9
        mock_doc.fields = {"content": "text", "embedding_id": "e1", "word_count": 10}
        mock_doc.vector = [0.1] * 4

        mock_resp = MagicMock()
        mock_resp.output = [mock_doc]
        mock_collection.query.return_value = mock_resp

        result = strategy.similarity_search("test_col", [0.1, 0.2, 0.3, 0.4], top_k=5)

        assert result.total == 1
        assert result.results[0].id == "doc1"

    def test_similarity_search_empty_result(self):
        strategy, mock_dv, mock_client = _build_strategy()

        mock_collection = MagicMock()
        mock_client.get.return_value = mock_collection

        mock_resp = MagicMock()
        mock_resp.output = []
        mock_collection.query.return_value = mock_resp

        result = strategy.similarity_search("test_col", [0.1], top_k=5)
        assert result.total == 0

    def test_similarity_search_collection_none_raises(self):
        strategy, mock_dv, mock_client = _build_strategy()
        mock_client.get.return_value = None

        with pytest.raises(RuntimeError, match="不存在"):
            strategy.similarity_search("missing", [0.1], top_k=5)

    def test_batch_insert_vectors_success(self):
        strategy, mock_dv, mock_client = _build_strategy()

        mock_collection = MagicMock()
        mock_client.get.return_value = mock_collection
        mock_resp = MagicMock()
        mock_collection.upsert.return_value = mock_resp

        mock_dv.Doc = MagicMock(side_effect=lambda id, vector, fields: MagicMock())

        vectors = [
            {"content": "text1", "vector": [0.1] * 4, "metadata": {"embedding_id": "e1", "word_count": 5, "dimension": 4}},
        ]
        count = strategy.batch_insert_vectors("col", vectors, 4)
        assert count == 1

    def test_batch_insert_empty_returns_zero(self):
        strategy, _, _ = _build_strategy()
        count = strategy.batch_insert_vectors("col", [], 4)
        assert count == 0

    def test_query_vectors_returns_empty(self):
        strategy, _, _ = _build_strategy()
        result = strategy.query_vectors("col", page=1, page_size=10)
        assert result.total == 0
        assert result.items == []

    def test_delete_vectors_not_implemented(self):
        strategy, _, _ = _build_strategy()
        with pytest.raises(NotImplementedError):
            strategy.delete_vectors("col", ["id1"])

    def test_hybrid_search_encodes_sparse(self):
        strategy, mock_dv, mock_client = _build_strategy()

        mock_collection = MagicMock()
        mock_client.get.return_value = mock_collection

        mock_doc = MagicMock()
        mock_doc.id = "doc1"
        mock_doc.score = 0.8
        mock_doc.fields = {"content": "text"}
        mock_resp = MagicMock()
        mock_resp.output = [mock_doc]
        mock_collection.query.return_value = mock_resp

        fake = MagicMock()
        fake.encode_query.return_value = {1: 0.5, 2: 0.5}
        with patch(
            "foundation.engine.provider.vector.providers.dashvector.get_dashvector_sparse_encoder",
            return_value=fake,
        ):
            result = strategy.hybrid_search("col", [0.1] * 4, "test query", top_k=5)
        assert result.total == 1
        fake.encode_query.assert_called_once_with("test query")
        assert mock_collection.query.call_args.kwargs["sparse_vector"] == {1: 0.5, 2: 0.5}

    def test_sparse_search_sends_placeholder_dense_vector(self):
        """DashVector 服务端只有收到 vector/id 才会按相似度排序，
        单独传 sparse_vector 会被降级为无排序的 filter-only 查询（sparse_vector 被忽略）。
        因此 sparse_search 必须同时带一个与集合维度一致的全 0 占位稠密向量。"""
        strategy, mock_dv, mock_client = _build_strategy()

        mock_collection = MagicMock()
        mock_client.get.return_value = mock_collection

        mock_desc_resp = MagicMock()
        mock_desc_resp.code = 0
        mock_desc_resp.output = MagicMock(dimension=4)
        mock_client.describe.return_value = mock_desc_resp

        mock_doc = MagicMock()
        mock_doc.id = "doc1"
        mock_doc.score = 0.8
        mock_doc.fields = {"content": "天哭先生"}
        mock_resp = MagicMock()
        mock_resp.output = [mock_doc]
        mock_collection.query.return_value = mock_resp

        fake = MagicMock()
        fake.encode_query.return_value = {42: 1.0}
        with patch(
            "foundation.engine.provider.vector.providers.dashvector.get_dashvector_sparse_encoder",
            return_value=fake,
        ):
            result = strategy.sparse_search("col", "天哭", top_k=5)
        assert result.total == 1
        kwargs = mock_collection.query.call_args.kwargs
        assert kwargs.get("sparse_vector") == {42: 1.0}
        assert kwargs.get("vector") == [0.0, 0.0, 0.0, 0.0]
        fake.encode_query.assert_called_once_with("天哭")

    def test_sparse_search_raises_when_dimension_unavailable(self):
        strategy, mock_dv, mock_client = _build_strategy()

        mock_collection = MagicMock()
        mock_client.get.return_value = mock_collection

        mock_desc_resp = MagicMock()
        mock_desc_resp.code = 1
        mock_desc_resp.output = None
        mock_client.describe.return_value = mock_desc_resp

        fake = MagicMock()
        fake.encode_query.return_value = {1: 1.0}
        with patch(
            "foundation.engine.provider.vector.providers.dashvector.get_dashvector_sparse_encoder",
            return_value=fake,
        ):
            with pytest.raises(RuntimeError, match="维度"):
                strategy.sparse_search("col", "天哭", top_k=5)

    def test_sparse_search_caches_dimension_across_calls(self):
        """维度在集合生命周期内不变，重复检索不应重复发 describe() RPC。"""
        strategy, mock_dv, mock_client = _build_strategy()

        mock_collection = MagicMock()
        mock_client.get.return_value = mock_collection

        mock_desc_resp = MagicMock()
        mock_desc_resp.code = 0
        mock_desc_resp.output = MagicMock(dimension=4)
        mock_client.describe.return_value = mock_desc_resp

        mock_doc = MagicMock()
        mock_doc.id = "doc1"
        mock_doc.score = 0.8
        mock_doc.fields = {"content": "x"}
        mock_resp = MagicMock()
        mock_resp.output = [mock_doc]
        mock_collection.query.return_value = mock_resp

        fake = MagicMock()
        fake.encode_query.return_value = {7: 1.0}
        with patch(
            "foundation.engine.provider.vector.providers.dashvector.get_dashvector_sparse_encoder",
            return_value=fake,
        ):
            strategy.sparse_search("col", "天哭", top_k=5)
            strategy.sparse_search("col", "天哭", top_k=5)
        assert mock_client.describe.call_count == 1
