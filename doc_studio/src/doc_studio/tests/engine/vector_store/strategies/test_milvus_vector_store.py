import pytest
from unittest.mock import MagicMock, patch, PropertyMock


def _build_strategy(host="localhost", port=19530):
    from services.pipeline.engine.vector_store.strategies.milvus_standalone import MilvusStandaloneVectorStoreStrategy

    MilvusStandaloneVectorStoreStrategy._alias_cache = {}
    MilvusStandaloneVectorStoreStrategy._logged_collections = set()

    config = {"host": host, "port": port}
    strategy = MilvusStandaloneVectorStoreStrategy.__new__(MilvusStandaloneVectorStoreStrategy)
    strategy.config = config
    strategy._is_connected = True
    strategy._connection_error = None
    strategy._connection_alias = "milvus_store_test"
    strategy._logged_collections = set()
    return strategy


def _make_schema_field(name, is_primary=False, dim=None):
    f = MagicMock()
    f.name = name
    f.is_primary = is_primary
    if dim is not None:
        f.dim = dim
    return f


def _make_mock_collection(num_entities=3, primary_field_type="INT64"):
    col = MagicMock()
    col.num_entities = num_entities

    id_field = _make_schema_field("id", is_primary=True)
    content_field = _make_schema_field("content")
    vector_field = _make_schema_field("vector", dim=2)
    embedding_id_field = _make_schema_field("embedding_id")
    word_count_field = _make_schema_field("word_count")
    dimension_field = _make_schema_field("dimension")

    col.schema.fields = [id_field, content_field, vector_field, embedding_id_field, word_count_field, dimension_field]

    from pymilvus import DataType
    if primary_field_type == "INT64":
        id_field.dtype = DataType.INT64
    else:
        id_field.dtype = DataType.VARCHAR

    col.query.return_value = [
        {"id": 1001, "content": "doc1", "vector": [0.1, 0.2], "embedding_id": "emb1", "word_count": 10, "dimension": 2},
        {"id": 1002, "content": "doc2", "vector": [0.3, 0.4], "embedding_id": "emb2", "word_count": 20, "dimension": 2},
    ]

    mock_insert_result = MagicMock()
    mock_insert_result.insert_count = num_entities
    col.insert.return_value = mock_insert_result

    col.delete.return_value = MagicMock(delete_count=1)

    mock_hit1 = MagicMock()
    mock_hit1.distance = 0.9
    mock_entity1 = MagicMock(spec=["id", "content", "vector", "embedding_id", "word_count", "dimension"])
    mock_hit1.entity = mock_entity1
    type(mock_hit1).distance = PropertyMock(return_value=0.9)

    search_result_set = MagicMock()
    search_result_set.__iter__ = lambda self: iter([mock_hit1])
    col.search.return_value = [search_result_set]

    return col


def _make_vectors(n=2, dimension=2):
    return [
        {
            "content": f"content {i}",
            "vector": [0.1 * i, 0.2 * i],
            "metadata": {
                "embedding_id": f"emb{i}",
                "word_count": 10 * i,
                "dimension": dimension,
                "schema": {"fields": []},
            },
        }
        for i in range(1, n + 1)
    ]


class TestMilvusBatchInsertVectors:
    def test_batch_insert_empty_returns_zero(self):
        strategy = _build_strategy()

        with patch("pymilvus.Collection"):
            result = strategy.batch_insert_vectors("test_col", [], dimension=2)

        assert result == 0

    def test_batch_insert_calls_collection_insert(self):
        strategy = _build_strategy()
        mock_col = _make_mock_collection(num_entities=2)

        with patch("pymilvus.Collection", return_value=mock_col):
            result = strategy.batch_insert_vectors("test_col", _make_vectors(2), dimension=2)

        mock_col.insert.assert_called_once()
        assert result == 2

    def test_batch_insert_pymilvus_import_error_raises(self):
        strategy = _build_strategy()

        with patch("builtins.__import__", side_effect=ImportError("no pymilvus")):
            with pytest.raises(RuntimeError, match="pymilvus"):
                strategy.batch_insert_vectors("test_col", _make_vectors(1), dimension=2)

    def test_batch_insert_insert_exception_raises_runtime(self):
        strategy = _build_strategy()
        mock_col = _make_mock_collection()
        mock_col.insert.side_effect = Exception("insert failed")

        with patch("pymilvus.Collection", return_value=mock_col):
            with pytest.raises(RuntimeError):
                strategy.batch_insert_vectors("test_col", _make_vectors(1), dimension=2)

    def test_batch_insert_int8_overflow_error_raises_with_hint(self):
        strategy = _build_strategy()
        mock_col = _make_mock_collection()
        mock_col.insert.side_effect = Exception("out of range: [-128, 127]")

        with patch("pymilvus.Collection", return_value=mock_col):
            with pytest.raises(RuntimeError, match="INT8"):
                strategy.batch_insert_vectors("test_col", _make_vectors(1), dimension=2)

    def test_batch_insert_with_custom_schema_fields(self):
        strategy = _build_strategy()
        mock_col = _make_mock_collection(num_entities=1)

        vectors = [{
            "content": "text",
            "vector": [0.1, 0.2],
            "metadata": {
                "embedding_id": "emb1",
                "word_count": 5,
                "dimension": 2,
                "schema": {"fields": [{"name": "author", "value": "alice"}]},
            },
        }]

        with patch("pymilvus.Collection", return_value=mock_col):
            result = strategy.batch_insert_vectors("test_col", vectors, dimension=2)

        assert result == 1
        insert_data = mock_col.insert.call_args[0][0]
        assert insert_data[0].get("author") == "alice"


class TestMilvusQueryVectors:
    def test_query_vectors_empty_collection_returns_empty(self):
        strategy = _build_strategy()
        mock_col = _make_mock_collection(num_entities=0)

        with patch("pymilvus.Collection", return_value=mock_col):
            result = strategy.query_vectors("test_col")

        assert result.total == 0
        assert result.items == []

    def test_query_vectors_returns_items(self):
        strategy = _build_strategy()
        mock_col = _make_mock_collection(num_entities=2)
        mock_col.query.return_value = [
            {"id": 1001, "content": "doc1", "vector": [0.1, 0.2], "embedding_id": "emb1", "word_count": 10, "dimension": 2},
            {"id": 1002, "content": "doc2", "vector": [0.3, 0.4], "embedding_id": "emb2", "word_count": 20, "dimension": 2},
        ]

        with patch("pymilvus.Collection", return_value=mock_col):
            result = strategy.query_vectors("test_col", page=1, page_size=20)

        assert result.total == 2
        assert len(result.items) == 2

    def test_query_vectors_pagination_calculates_total_pages(self):
        strategy = _build_strategy()
        mock_col = _make_mock_collection(num_entities=10)
        mock_col.query.return_value = [
            {"id": i, "content": f"doc{i}", "vector": [0.1, 0.2], "embedding_id": f"emb{i}", "word_count": 10, "dimension": 2}
            for i in range(1, 4)
        ]

        with patch("pymilvus.Collection", return_value=mock_col):
            result = strategy.query_vectors("test_col", page=1, page_size=3)

        assert result.total_pages == 4

    def test_query_vectors_pymilvus_import_error_raises(self):
        strategy = _build_strategy()

        with patch("builtins.__import__", side_effect=ImportError("no pymilvus")):
            with pytest.raises(RuntimeError, match="pymilvus"):
                strategy.query_vectors("test_col")

    def test_query_vectors_calls_collection_load(self):
        strategy = _build_strategy()
        mock_col = _make_mock_collection(num_entities=1)
        mock_col.query.return_value = [
            {"id": 1, "content": "doc1", "vector": [0.1, 0.2], "embedding_id": "emb1", "word_count": 10, "dimension": 2},
        ]

        with patch("pymilvus.Collection", return_value=mock_col):
            strategy.query_vectors("test_col")

        mock_col.load.assert_called_once()

    def test_query_vectors_exception_raises_runtime(self):
        strategy = _build_strategy()
        mock_col = _make_mock_collection(num_entities=2)
        mock_col.query.side_effect = Exception("query failed")

        with patch("pymilvus.Collection", return_value=mock_col):
            with pytest.raises(RuntimeError):
                strategy.query_vectors("test_col")


class TestMilvusGetVectorById:
    def test_get_vector_by_id_found(self):
        strategy = _build_strategy()
        mock_col = _make_mock_collection()
        mock_col.query.return_value = [
            {"id": 1001, "content": "doc1", "vector": [0.1, 0.2], "embedding_id": "emb1", "word_count": 10, "dimension": 2},
        ]

        with patch("pymilvus.Collection", return_value=mock_col):
            result = strategy.get_vector_by_id("test_col", "1001")

        assert result is not None
        assert result.content == "doc1"

    def test_get_vector_by_id_not_found_returns_none(self):
        strategy = _build_strategy()
        mock_col = _make_mock_collection()
        mock_col.query.return_value = []

        with patch("pymilvus.Collection", return_value=mock_col):
            result = strategy.get_vector_by_id("test_col", "9999")

        assert result is None

    def test_get_vector_by_id_pymilvus_import_error_raises(self):
        strategy = _build_strategy()

        with patch("builtins.__import__", side_effect=ImportError("no pymilvus")):
            with pytest.raises(RuntimeError, match="pymilvus"):
                strategy.get_vector_by_id("test_col", "1001")

    def test_get_vector_by_id_exception_raises_runtime(self):
        strategy = _build_strategy()
        mock_col = _make_mock_collection()
        mock_col.query.side_effect = Exception("query failed")

        with patch("pymilvus.Collection", return_value=mock_col):
            with pytest.raises(RuntimeError):
                strategy.get_vector_by_id("test_col", "1001")

    def test_get_vector_by_id_calls_load(self):
        strategy = _build_strategy()
        mock_col = _make_mock_collection()
        mock_col.query.return_value = []

        with patch("pymilvus.Collection", return_value=mock_col):
            strategy.get_vector_by_id("test_col", "1001")

        mock_col.load.assert_called_once()


class TestMilvusDeleteVectors:
    def test_delete_vectors_empty_list_returns_zero(self):
        strategy = _build_strategy()

        with patch("pymilvus.Collection"):
            result = strategy.delete_vectors("test_col", [])

        assert result == 0

    def test_delete_vectors_calls_collection_delete(self):
        strategy = _build_strategy()
        mock_col = _make_mock_collection()

        with patch("pymilvus.Collection", return_value=mock_col):
            result = strategy.delete_vectors("test_col", ["1001", "1002"])

        assert result == 2
        mock_col.delete.assert_called_once()

    def test_delete_vectors_pymilvus_import_error_raises(self):
        strategy = _build_strategy()

        with patch("builtins.__import__", side_effect=ImportError("no pymilvus")):
            with pytest.raises(RuntimeError, match="pymilvus"):
                strategy.delete_vectors("test_col", ["1001"])

    def test_delete_vectors_exception_raises_runtime(self):
        strategy = _build_strategy()
        mock_col = _make_mock_collection()
        mock_col.delete.side_effect = Exception("delete failed")

        with patch("pymilvus.Collection", return_value=mock_col):
            with pytest.raises(RuntimeError):
                strategy.delete_vectors("test_col", ["1001"])

    def test_delete_vectors_expr_contains_ids(self):
        strategy = _build_strategy()
        mock_col = _make_mock_collection()

        with patch("pymilvus.Collection", return_value=mock_col):
            strategy.delete_vectors("test_col", ["1001", "1002"])

        delete_call_args = mock_col.delete.call_args[0][0]
        assert "1001" in delete_call_args
        assert "1002" in delete_call_args


class TestMilvusSimilaritySearch:
    def test_similarity_search_pymilvus_import_error_raises(self):
        strategy = _build_strategy()

        with patch("builtins.__import__", side_effect=ImportError("no pymilvus")):
            with pytest.raises(RuntimeError, match="pymilvus"):
                strategy.similarity_search("test_col", [0.1, 0.2])

    def test_similarity_search_calls_collection_load(self):
        strategy = _build_strategy()
        mock_col = _make_mock_collection()

        with patch("pymilvus.Collection", return_value=mock_col), \
             patch("pymilvus.MilvusException", Exception):
            strategy.similarity_search("test_col", [0.1, 0.2])

        mock_col.load.assert_called_once()

    def test_similarity_search_calls_search_with_vector(self):
        strategy = _build_strategy()
        mock_col = _make_mock_collection()

        query = [0.1, 0.2]
        with patch("pymilvus.Collection", return_value=mock_col), \
             patch("pymilvus.MilvusException", Exception):
            strategy.similarity_search("test_col", query, top_k=5)

        call_kwargs = mock_col.search.call_args
        assert call_kwargs[1]["limit"] == 5 or call_kwargs[0][2] == 5 or call_kwargs[1].get("limit") == 5

    def test_similarity_search_empty_results_returns_empty_response(self):
        strategy = _build_strategy()
        mock_col = _make_mock_collection()
        mock_col.search.return_value = []

        with patch("pymilvus.Collection", return_value=mock_col), \
             patch("pymilvus.MilvusException", Exception):
            response = strategy.similarity_search("test_col", [0.1, 0.2])

        assert response.total == 0
        assert response.results == []

    def test_similarity_search_dimension_mismatch_raises_runtime(self):
        strategy = _build_strategy()
        mock_col = _make_mock_collection()
        vector_field = next(f for f in mock_col.schema.fields if f.name == "vector")
        vector_field.dim = 4

        with patch("pymilvus.Collection", return_value=mock_col), \
             patch("pymilvus.MilvusException", Exception):
            with pytest.raises(RuntimeError, match="维度"):
                strategy.similarity_search("test_col", [0.1, 0.2])

    def test_similarity_search_exception_raises_runtime(self):
        strategy = _build_strategy()
        mock_col = _make_mock_collection()
        mock_col.search.side_effect = Exception("search failed")

        with patch("pymilvus.Collection", return_value=mock_col), \
             patch("pymilvus.MilvusException", Exception):
            with pytest.raises(RuntimeError):
                strategy.similarity_search("test_col", [0.1, 0.2])

    def test_similarity_search_query_vector_in_response(self):
        strategy = _build_strategy()
        mock_col = _make_mock_collection()
        mock_col.search.return_value = []

        query = [0.1, 0.2]
        with patch("pymilvus.Collection", return_value=mock_col), \
             patch("pymilvus.MilvusException", Exception):
            response = strategy.similarity_search("test_col", query)

        assert response.query_vector == query


class TestMilvusFlush:
    def test_flush_calls_collection_flush(self):
        strategy = _build_strategy()
        mock_col = MagicMock()

        with patch("pymilvus.Collection", return_value=mock_col):
            strategy.flush("test_col")

        mock_col.flush.assert_called_once()

    def test_flush_exception_does_not_raise(self):
        strategy = _build_strategy()
        mock_col = MagicMock()
        mock_col.flush.side_effect = Exception("flush failed")

        with patch("pymilvus.Collection", return_value=mock_col):
            strategy.flush("test_col")


class TestMilvusConnectionAlias:
    def test_ensure_connected_raises_when_no_pymilvus(self):
        from services.pipeline.engine.vector_store.strategies.milvus_standalone import MilvusStandaloneVectorStoreStrategy

        MilvusStandaloneVectorStoreStrategy._alias_cache = {}
        strategy = MilvusStandaloneVectorStoreStrategy.__new__(MilvusStandaloneVectorStoreStrategy)
        strategy.config = {"host": "localhost", "port": 19530}
        strategy._is_connected = False
        strategy._connection_error = None
        strategy._connection_alias = "test_alias"

        with patch("builtins.__import__", side_effect=ImportError("no pymilvus")):
            with pytest.raises(RuntimeError, match="pymilvus"):
                strategy._ensure_connected()
