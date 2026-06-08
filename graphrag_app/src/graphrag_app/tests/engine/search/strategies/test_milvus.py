import pytest
from unittest.mock import MagicMock, patch


def _build_strategy(config=None):
    cfg = config or {"host": "localhost", "port": 19530}

    mock_pymilvus = MagicMock()
    mock_connections = MagicMock()
    mock_connections.list_connections.return_value = []
    mock_pymilvus.connections = mock_connections

    import sys
    sys.modules.setdefault("pymilvus", mock_pymilvus)

    from graphrag_app.engine.search.strategies.milvus_standalone import MilvusStandaloneVectorStoreStrategy
    strategy = MilvusStandaloneVectorStoreStrategy.__new__(MilvusStandaloneVectorStoreStrategy)
    strategy.config = cfg
    strategy._sparse_field_cache = {}
    strategy._is_connected = True
    strategy._connection_error = None
    strategy._connection_alias = "test_alias"
    import logging
    strategy.logger = logging.getLogger("test")

    return strategy, mock_pymilvus


class TestMilvusStandaloneVectorStoreStrategy:
    def test_ensure_connected_success(self):
        strategy, mock_pymilvus = _build_strategy()
        strategy._is_connected = False

        mock_conn = MagicMock()
        mock_conn.list_connections.return_value = []
        mock_pymilvus.connections = mock_conn

        with patch("pymilvus.connections", mock_conn):
            strategy._ensure_connected()

        mock_conn.connect.assert_called_once()

    def test_ensure_connected_already_connected(self):
        strategy, mock_pymilvus = _build_strategy()
        strategy._is_connected = True

        mock_conn = MagicMock()
        strategy._ensure_connected()
        mock_conn.connect.assert_not_called()

    def test_similarity_search_success(self):
        strategy, mock_pymilvus = _build_strategy()

        mock_collection = MagicMock()
        mock_pymilvus.Collection.return_value = mock_collection
        mock_collection.load.return_value = None

        mock_field = MagicMock()
        mock_field.name = "id"
        mock_field.is_primary = True
        mock_field.dtype = 5
        mock_vector_field = MagicMock()
        mock_vector_field.name = "vector"
        mock_vector_field.dim = 4
        mock_collection.schema.fields = [mock_field, mock_vector_field]

        mock_hit = MagicMock()
        mock_hit.distance = 0.9
        mock_entity = MagicMock()
        mock_entity.content = "doc content"
        mock_entity.vector = [0.1, 0.2, 0.3, 0.4]
        mock_hit.entity = mock_entity
        mock_collection.search.return_value = [[mock_hit]]

        with patch("pymilvus.Collection", return_value=mock_collection), \
             patch("pymilvus.MilvusException", Exception):
            result = strategy.similarity_search("test_col", [0.1, 0.2, 0.3, 0.4], top_k=5)

        assert result.total == 1

    def test_similarity_search_dimension_mismatch_raises(self):
        strategy, mock_pymilvus = _build_strategy()

        mock_collection = MagicMock()
        mock_collection.load.return_value = None

        mock_id_field = MagicMock()
        mock_id_field.name = "id"
        mock_id_field.is_primary = True
        mock_id_field.dtype = 5
        mock_vec_field = MagicMock()
        mock_vec_field.name = "vector"
        mock_vec_field.dim = 1536
        mock_collection.schema.fields = [mock_id_field, mock_vec_field]

        with patch("pymilvus.Collection", return_value=mock_collection), \
             patch("pymilvus.MilvusException", Exception):
            with pytest.raises((ValueError, RuntimeError), match="维度不匹配"):
                strategy.similarity_search("col", [0.1, 0.2, 0.3, 0.4], top_k=5)

    def test_batch_insert_empty_returns_zero(self):
        strategy, _ = _build_strategy()
        count = strategy.batch_insert_vectors("col", [], 4)
        assert count == 0

    def test_delete_vectors_empty_returns_zero(self):
        strategy, _ = _build_strategy()
        count = strategy.delete_vectors("col", [])
        assert count == 0

    def test_detect_sparse_field_cached(self):
        strategy, _ = _build_strategy()
        strategy._sparse_field_cache["test_col"] = "sparse_field"

        mock_collection = MagicMock()
        mock_collection.name = "test_col"

        result = strategy._detect_sparse_field(mock_collection)
        assert result == "sparse_field"

    def test_detect_sparse_field_not_found(self):
        strategy, _ = _build_strategy()

        mock_collection = MagicMock()
        mock_collection.name = "new_col"

        mock_field = MagicMock()
        mock_field.dtype = 100
        mock_field.name = "vector"
        mock_collection.schema.fields = [mock_field]

        with patch("pymilvus.DataType") as mock_dt:
            mock_dt.SPARSE_FLOAT_VECTOR = 104
            result = strategy._detect_sparse_field(mock_collection)

        assert result is None
        assert "new_col" in strategy._sparse_field_cache

    def test_hybrid_search_raises_without_sparse_field(self):
        strategy, _ = _build_strategy()

        mock_collection = MagicMock()
        mock_collection.name = "col"
        mock_collection.load.return_value = None
        mock_collection.schema.fields = []
        strategy._sparse_field_cache["col"] = None

        with patch("pymilvus.Collection", return_value=mock_collection), \
             patch("pymilvus.AnnSearchRequest", MagicMock()), \
             patch("pymilvus.RRFRanker", MagicMock()), \
             patch("pymilvus.MilvusException", Exception):
            with pytest.raises(RuntimeError, match="SPARSE_FLOAT_VECTOR"):
                import asyncio
                strategy.hybrid_search("col", [0.1] * 4, "test", top_k=5)
