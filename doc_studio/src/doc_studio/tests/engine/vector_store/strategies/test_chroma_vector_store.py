import pytest
from unittest.mock import MagicMock, patch


def _build_strategy(mode="local", data_path="/tmp/chroma_test", host="localhost", port=8000):
    from services.pipeline.engine.vector_store.strategies.chroma import ChromaVectorStoreStrategy

    if mode == "local":
        config = {"mode": "local", "data_path": data_path}
    else:
        config = {"mode": "http", "host": host, "port": port}

    strategy = ChromaVectorStoreStrategy.__new__(ChromaVectorStoreStrategy)
    strategy.config = config
    strategy._client = None
    strategy._connection_error = None
    strategy.chromadb = MagicMock()
    return strategy


def _make_mock_collection(count=2, metadata=None):
    col = MagicMock()
    col.count.return_value = count
    col.metadata = metadata or {"hnsw:space": "cosine"}
    col.get.return_value = {
        "ids": ["id1", "id2"],
        "documents": ["doc1", "doc2"],
        "embeddings": [[0.1, 0.2], [0.3, 0.4]],
        "metadatas": [
            {"embedding_id": "emb1", "word_count": 10, "dimension": 2},
            {"embedding_id": "emb2", "word_count": 20, "dimension": 2},
        ],
    }
    col.query.return_value = {
        "ids": [["id1", "id2"]],
        "documents": [["doc1", "doc2"]],
        "embeddings": [[[0.1, 0.2], [0.3, 0.4]]],
        "distances": [[0.1, 0.2]],
        "metadatas": [[
            {"embedding_id": "emb1", "word_count": 10, "dimension": 2},
            {"embedding_id": "emb2", "word_count": 20, "dimension": 2},
        ]],
    }
    col.upsert.return_value = None
    col.delete.return_value = None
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


class TestChromaBatchInsertVectors:
    def test_batch_insert_vectors_returns_count(self):
        strategy = _build_strategy()
        mock_col = _make_mock_collection()
        strategy._client = MagicMock()
        strategy._client.get_collection.return_value = mock_col

        vectors = _make_vectors(2)
        result = strategy.batch_insert_vectors("test_col", vectors, dimension=2)

        assert result == 2
        mock_col.upsert.assert_called_once()

    def test_batch_insert_vectors_empty_returns_zero(self):
        strategy = _build_strategy()
        strategy._client = MagicMock()

        result = strategy.batch_insert_vectors("test_col", [], dimension=2)

        assert result == 0

    def test_batch_insert_vectors_calls_upsert_with_correct_args(self):
        strategy = _build_strategy()
        mock_col = _make_mock_collection()
        strategy._client = MagicMock()
        strategy._client.get_collection.return_value = mock_col

        vectors = _make_vectors(1)
        strategy.batch_insert_vectors("test_col", vectors, dimension=2)

        call_kwargs = mock_col.upsert.call_args[1]
        assert "ids" in call_kwargs
        assert "embeddings" in call_kwargs
        assert "documents" in call_kwargs
        assert "metadatas" in call_kwargs

    def test_batch_insert_vectors_uses_embedding_id_as_doc_id(self):
        strategy = _build_strategy()
        mock_col = _make_mock_collection()
        strategy._client = MagicMock()
        strategy._client.get_collection.return_value = mock_col

        vectors = _make_vectors(1)
        strategy.batch_insert_vectors("test_col", vectors, dimension=2)

        call_kwargs = mock_col.upsert.call_args[1]
        assert call_kwargs["ids"][0] == "emb1"

    def test_batch_insert_vectors_generates_uuid_when_no_embedding_id(self):
        strategy = _build_strategy()
        mock_col = _make_mock_collection()
        strategy._client = MagicMock()
        strategy._client.get_collection.return_value = mock_col

        vectors = [{"content": "text", "vector": [0.1, 0.2], "metadata": {"schema": {"fields": []}}}]
        strategy.batch_insert_vectors("test_col", vectors, dimension=2)

        call_kwargs = mock_col.upsert.call_args[1]
        assert len(call_kwargs["ids"][0]) > 0

    def test_batch_insert_vectors_collection_not_exist_raises(self):
        strategy = _build_strategy()
        strategy._client = MagicMock()
        strategy._client.get_collection.side_effect = Exception("Collection does not exist")

        vectors = _make_vectors(1)
        with pytest.raises(RuntimeError):
            strategy.batch_insert_vectors("nonexistent", vectors, dimension=2)

    def test_batch_insert_vectors_converts_non_scalar_meta_to_string(self):
        strategy = _build_strategy()
        mock_col = _make_mock_collection()
        strategy._client = MagicMock()
        strategy._client.get_collection.return_value = mock_col

        vectors = [{
            "content": "text",
            "vector": [0.1, 0.2],
            "metadata": {
                "embedding_id": "emb1",
                "word_count": 10,
                "dimension": 2,
                "schema": {"fields": [{"name": "tags", "value": ["a", "b"]}]},
            },
        }]
        strategy.batch_insert_vectors("test_col", vectors, dimension=2)

        call_kwargs = mock_col.upsert.call_args[1]
        meta = call_kwargs["metadatas"][0]
        assert isinstance(meta.get("tags"), str)

    def test_batch_insert_vectors_with_custom_schema_fields(self):
        strategy = _build_strategy()
        mock_col = _make_mock_collection()
        strategy._client = MagicMock()
        strategy._client.get_collection.return_value = mock_col

        vectors = [{
            "content": "text",
            "vector": [0.1, 0.2],
            "metadata": {
                "embedding_id": "emb1",
                "word_count": 10,
                "dimension": 2,
                "schema": {"fields": [{"name": "author", "value": "alice"}]},
            },
        }]
        strategy.batch_insert_vectors("test_col", vectors, dimension=2)

        call_kwargs = mock_col.upsert.call_args[1]
        meta = call_kwargs["metadatas"][0]
        assert meta.get("author") == "alice"


class TestChromaQueryVectors:
    def test_query_vectors_returns_items(self):
        strategy = _build_strategy()
        mock_col = _make_mock_collection(count=2)
        strategy._client = MagicMock()
        strategy._client.get_collection.return_value = mock_col

        result = strategy.query_vectors("test_col", page=1, page_size=20)

        assert result.total == 2
        assert len(result.items) == 2

    def test_query_vectors_empty_collection(self):
        strategy = _build_strategy()
        mock_col = _make_mock_collection(count=0)
        strategy._client = MagicMock()
        strategy._client.get_collection.return_value = mock_col

        result = strategy.query_vectors("test_col")

        assert result.total == 0
        assert result.items == []
        assert result.total_pages == 0

    def test_query_vectors_pagination_calculates_total_pages(self):
        strategy = _build_strategy()
        mock_col = _make_mock_collection(count=10)
        strategy._client = MagicMock()
        strategy._client.get_collection.return_value = mock_col

        result = strategy.query_vectors("test_col", page=1, page_size=3)

        assert result.total_pages == 4

    def test_query_vectors_page_and_page_size_reflected(self):
        strategy = _build_strategy()
        mock_col = _make_mock_collection(count=5)
        strategy._client = MagicMock()
        strategy._client.get_collection.return_value = mock_col

        result = strategy.query_vectors("test_col", page=2, page_size=2)

        assert result.page == 2
        assert result.page_size == 2

    def test_query_vectors_collection_not_found_raises(self):
        strategy = _build_strategy()
        strategy._client = MagicMock()
        strategy._client.get_collection.side_effect = Exception("not found")

        with pytest.raises(RuntimeError):
            strategy.query_vectors("missing_col")

    def test_query_vectors_calls_get_with_correct_include(self):
        strategy = _build_strategy()
        mock_col = _make_mock_collection(count=2)
        strategy._client = MagicMock()
        strategy._client.get_collection.return_value = mock_col

        strategy.query_vectors("test_col", page=1, page_size=10)

        call_kwargs = mock_col.get.call_args[1]
        assert "embeddings" in call_kwargs["include"]
        assert "documents" in call_kwargs["include"]
        assert "metadatas" in call_kwargs["include"]

    def test_query_vectors_item_fields_populated(self):
        strategy = _build_strategy()
        mock_col = _make_mock_collection(count=2)
        strategy._client = MagicMock()
        strategy._client.get_collection.return_value = mock_col

        result = strategy.query_vectors("test_col")

        item = result.items[0]
        assert item.id == "id1"
        assert item.content == "doc1"
        assert item.vector == [0.1, 0.2]


class TestChromaGetVectorById:
    def test_get_vector_by_id_found(self):
        strategy = _build_strategy()
        mock_col = MagicMock()
        mock_col.get.return_value = {
            "ids": ["id1"],
            "documents": ["doc1"],
            "embeddings": [[0.1, 0.2]],
            "metadatas": [{"embedding_id": "emb1", "word_count": 10, "dimension": 2}],
        }
        strategy._client = MagicMock()
        strategy._client.get_collection.return_value = mock_col

        result = strategy.get_vector_by_id("test_col", "id1")

        assert result is not None
        assert result.id == "id1"
        assert result.content == "doc1"

    def test_get_vector_by_id_not_found_returns_none(self):
        strategy = _build_strategy()
        mock_col = MagicMock()
        mock_col.get.return_value = {"ids": [], "documents": [], "embeddings": [], "metadatas": []}
        strategy._client = MagicMock()
        strategy._client.get_collection.return_value = mock_col

        result = strategy.get_vector_by_id("test_col", "nonexistent")

        assert result is None

    def test_get_vector_by_id_collection_not_found_raises(self):
        strategy = _build_strategy()
        strategy._client = MagicMock()
        strategy._client.get_collection.side_effect = Exception("not found")

        with pytest.raises(RuntimeError):
            strategy.get_vector_by_id("missing_col", "id1")

    def test_get_vector_by_id_custom_fields_extracted(self):
        strategy = _build_strategy()
        mock_col = MagicMock()
        mock_col.get.return_value = {
            "ids": ["id1"],
            "documents": ["doc1"],
            "embeddings": [[0.1, 0.2]],
            "metadatas": [{"embedding_id": "emb1", "word_count": 5, "dimension": 2, "author": "bob"}],
        }
        strategy._client = MagicMock()
        strategy._client.get_collection.return_value = mock_col

        result = strategy.get_vector_by_id("test_col", "id1")

        assert result.custom_fields.get("author") == "bob"

    def test_get_vector_by_id_calls_get_with_id_and_include(self):
        strategy = _build_strategy()
        mock_col = MagicMock()
        mock_col.get.return_value = {
            "ids": ["id1"],
            "documents": ["doc1"],
            "embeddings": [[0.1, 0.2]],
            "metadatas": [{"embedding_id": "emb1", "word_count": 5, "dimension": 2}],
        }
        strategy._client = MagicMock()
        strategy._client.get_collection.return_value = mock_col

        strategy.get_vector_by_id("test_col", "id1")

        call_kwargs = mock_col.get.call_args[1]
        assert call_kwargs.get("ids") == ["id1"]


class TestChromaDeleteVectors:
    def test_delete_vectors_returns_count(self):
        strategy = _build_strategy()
        mock_col = MagicMock()
        strategy._client = MagicMock()
        strategy._client.get_collection.return_value = mock_col

        result = strategy.delete_vectors("test_col", ["id1", "id2"])

        assert result == 2
        mock_col.delete.assert_called_once_with(ids=["id1", "id2"])

    def test_delete_vectors_empty_list_returns_zero(self):
        strategy = _build_strategy()
        strategy._client = MagicMock()

        result = strategy.delete_vectors("test_col", [])

        assert result == 0

    def test_delete_vectors_collection_not_found_raises(self):
        strategy = _build_strategy()
        strategy._client = MagicMock()
        strategy._client.get_collection.side_effect = Exception("not found")

        with pytest.raises(RuntimeError):
            strategy.delete_vectors("missing_col", ["id1"])

    def test_delete_vectors_single_id(self):
        strategy = _build_strategy()
        mock_col = MagicMock()
        strategy._client = MagicMock()
        strategy._client.get_collection.return_value = mock_col

        result = strategy.delete_vectors("test_col", ["id1"])

        assert result == 1


class TestChromaSimilaritySearch:
    def test_similarity_search_returns_results(self):
        strategy = _build_strategy()
        mock_col = _make_mock_collection()
        strategy._client = MagicMock()
        strategy._client.get_collection.return_value = mock_col

        response = strategy.similarity_search("test_col", [0.1, 0.2], top_k=2)

        assert response.total == 2
        assert len(response.results) == 2

    def test_similarity_search_result_rank_starts_from_one(self):
        strategy = _build_strategy()
        mock_col = _make_mock_collection()
        strategy._client = MagicMock()
        strategy._client.get_collection.return_value = mock_col

        response = strategy.similarity_search("test_col", [0.1, 0.2], top_k=2)

        assert response.results[0].rank == 1
        assert response.results[1].rank == 2

    def test_similarity_search_query_vector_in_response(self):
        strategy = _build_strategy()
        mock_col = _make_mock_collection()
        strategy._client = MagicMock()
        strategy._client.get_collection.return_value = mock_col

        query = [0.1, 0.2]
        response = strategy.similarity_search("test_col", query, top_k=2)

        assert response.query_vector == query

    def test_similarity_search_vector_db_name_is_chroma(self):
        strategy = _build_strategy()
        mock_col = _make_mock_collection()
        strategy._client = MagicMock()
        strategy._client.get_collection.return_value = mock_col

        response = strategy.similarity_search("test_col", [0.1, 0.2])

        assert response.vector_db_name == "Chroma"

    def test_similarity_search_metric_type_from_metadata(self):
        strategy = _build_strategy()
        mock_col = _make_mock_collection(metadata={"hnsw:space": "ip"})
        strategy._client = MagicMock()
        strategy._client.get_collection.return_value = mock_col

        response = strategy.similarity_search("test_col", [0.1, 0.2])

        assert response.metric_type == "DotProduct"

    def test_similarity_search_metric_type_l2_maps_to_euclidean(self):
        strategy = _build_strategy()
        mock_col = _make_mock_collection(metadata={"hnsw:space": "l2"})
        strategy._client = MagicMock()
        strategy._client.get_collection.return_value = mock_col

        response = strategy.similarity_search("test_col", [0.1, 0.2])

        assert response.metric_type == "Euclidean"

    def test_similarity_search_empty_result(self):
        strategy = _build_strategy()
        mock_col = MagicMock()
        mock_col.metadata = {"hnsw:space": "cosine"}
        mock_col.query.return_value = {
            "ids": [[]],
            "documents": [[]],
            "embeddings": [[]],
            "distances": [[]],
            "metadatas": [[]],
        }
        strategy._client = MagicMock()
        strategy._client.get_collection.return_value = mock_col

        response = strategy.similarity_search("test_col", [0.1, 0.2])

        assert response.total == 0
        assert response.results == []

    def test_similarity_search_collection_not_found_raises(self):
        strategy = _build_strategy()
        strategy._client = MagicMock()
        strategy._client.get_collection.side_effect = Exception("not found")

        with pytest.raises(RuntimeError):
            strategy.similarity_search("missing_col", [0.1, 0.2])

    def test_similarity_search_calls_query_with_n_results(self):
        strategy = _build_strategy()
        mock_col = _make_mock_collection()
        strategy._client = MagicMock()
        strategy._client.get_collection.return_value = mock_col

        strategy.similarity_search("test_col", [0.1, 0.2], top_k=5)

        call_kwargs = mock_col.query.call_args[1]
        assert call_kwargs["n_results"] == 5

    def test_similarity_search_result_score_is_distance(self):
        strategy = _build_strategy()
        mock_col = _make_mock_collection()
        strategy._client = MagicMock()
        strategy._client.get_collection.return_value = mock_col

        response = strategy.similarity_search("test_col", [0.1, 0.2])

        assert response.results[0].score == 0.1
        assert response.results[1].score == 0.2


class TestChromaGetCollection:
    def test_get_collection_not_exist_raises_runtime(self):
        strategy = _build_strategy()
        strategy._client = MagicMock()
        strategy._client.get_collection.side_effect = Exception("Collection does not exist")

        with pytest.raises(RuntimeError, match="不存在"):
            strategy._get_collection("nonexistent")

    def test_get_collection_other_error_raises_runtime(self):
        strategy = _build_strategy()
        strategy._client = MagicMock()
        strategy._client.get_collection.side_effect = Exception("connection refused")

        with pytest.raises(RuntimeError):
            strategy._get_collection("some_col")


class TestChromaFlush:
    def test_flush_does_nothing(self):
        strategy = _build_strategy()
        strategy.flush("any_col")


class TestChromaInitClient:
    def test_init_client_local_calls_persistent_client(self):
        strategy = _build_strategy(mode="local", data_path="/tmp/chroma_vs_test")
        mock_chromadb = MagicMock()
        mock_persistent = MagicMock()
        mock_chromadb.PersistentClient.return_value = mock_persistent
        strategy.chromadb = mock_chromadb

        with patch("os.makedirs"):
            result = strategy._init_client()

        mock_chromadb.PersistentClient.assert_called_once_with(path="/tmp/chroma_vs_test")
        assert result is mock_persistent

    def test_init_client_http_calls_http_client(self):
        strategy = _build_strategy(mode="http", host="remotehost", port=9001)
        mock_chromadb = MagicMock()
        mock_http = MagicMock()
        mock_chromadb.HttpClient.return_value = mock_http
        strategy.chromadb = mock_chromadb

        result = strategy._init_client()

        mock_chromadb.HttpClient.assert_called_once_with(host="remotehost", port=9001)
        assert result is mock_http

    def test_init_client_invalid_mode_raises_value_error(self):
        from services.pipeline.engine.vector_store.strategies.chroma import ChromaVectorStoreStrategy

        strategy = ChromaVectorStoreStrategy.__new__(ChromaVectorStoreStrategy)
        strategy.config = {"mode": "invalid_mode"}
        strategy._client = None
        strategy._connection_error = None
        strategy.chromadb = MagicMock()

        with pytest.raises(ValueError, match="无效的 Chroma 模式"):
            strategy._init_client()

    def test_init_client_legacy_host_config_uses_http(self):
        from services.pipeline.engine.vector_store.strategies.chroma import ChromaVectorStoreStrategy

        strategy = ChromaVectorStoreStrategy.__new__(ChromaVectorStoreStrategy)
        strategy.config = {"host": "legacyhost", "port": 8800}
        strategy._client = None
        strategy._connection_error = None
        mock_chromadb = MagicMock()
        strategy.chromadb = mock_chromadb

        strategy._init_client()

        mock_chromadb.HttpClient.assert_called_once_with(host="legacyhost", port=8800)

    def test_init_client_local_no_data_path_uses_tempdir(self):
        from services.pipeline.engine.vector_store.strategies.chroma import ChromaVectorStoreStrategy

        strategy = ChromaVectorStoreStrategy.__new__(ChromaVectorStoreStrategy)
        strategy.config = {"mode": "local"}
        strategy._client = None
        strategy._connection_error = None
        mock_chromadb = MagicMock()
        strategy.chromadb = mock_chromadb

        with patch("os.makedirs"), patch("tempfile.gettempdir", return_value="/tmp"):
            strategy._init_client()

        call_args = mock_chromadb.PersistentClient.call_args[1]
        assert "rag_workbench_chroma" in call_args["path"]

    def test_init_client_local_error_raises_runtime(self):
        from services.pipeline.engine.vector_store.strategies.chroma import ChromaVectorStoreStrategy

        strategy = ChromaVectorStoreStrategy.__new__(ChromaVectorStoreStrategy)
        strategy.config = {"mode": "local", "data_path": "/tmp/fail_vs"}
        strategy._client = None
        strategy._connection_error = None
        mock_chromadb = MagicMock()
        mock_chromadb.PersistentClient.side_effect = Exception("disk full")
        strategy.chromadb = mock_chromadb

        with patch("os.makedirs"):
            with pytest.raises(RuntimeError, match="无法创建 Chroma 本地客户端"):
                strategy._init_client()

    def test_init_client_http_error_raises_runtime(self):
        from services.pipeline.engine.vector_store.strategies.chroma import ChromaVectorStoreStrategy

        strategy = ChromaVectorStoreStrategy.__new__(ChromaVectorStoreStrategy)
        strategy.config = {"mode": "http", "host": "badhost", "port": 9999}
        strategy._client = None
        strategy._connection_error = None
        mock_chromadb = MagicMock()
        mock_http = MagicMock()
        mock_http.heartbeat.side_effect = Exception("connection refused")
        mock_chromadb.HttpClient.return_value = mock_http
        strategy.chromadb = mock_chromadb

        with pytest.raises(RuntimeError, match="无法连接到 Chroma"):
            strategy._init_client()


class TestChromaClientProperty:
    def test_client_property_calls_init_when_none(self):
        strategy = _build_strategy(mode="local")
        mock_chromadb = MagicMock()
        mock_persistent = MagicMock()
        mock_chromadb.PersistentClient.return_value = mock_persistent
        strategy.chromadb = mock_chromadb

        with patch("os.makedirs"):
            client = strategy.client

        assert client is mock_persistent
        assert strategy._client is mock_persistent

    def test_client_property_returns_cached(self):
        strategy = _build_strategy()
        mock_existing = MagicMock()
        strategy._client = mock_existing

        result = strategy.client

        assert result is mock_existing
