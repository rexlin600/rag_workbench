from unittest.mock import MagicMock, patch

import pytest


def _make_data(name="test_col", dimension=768, metric_type="cosine", description="", schema_fields=None):
    from rag_workbench.schemas.configuration.req.collection_req import CollectionCreate
    return CollectionCreate(
        name=name,
        dimension=dimension,
        metric_type=metric_type,
        description=description,
        schema_fields=schema_fields or [],
    )


def _build_strategy(mode="local", host=None, port=8000, data_path="/tmp/chroma_test"):
    from rag_workbench.engine.vector.collection.strategies.chroma import ChromaCollectionStrategy

    config = {}
    if mode == "local":
        config = {"mode": "local", "data_path": data_path}
    elif mode == "http":
        config = {"mode": "http", "host": host or "localhost", "port": port}
    elif mode == "legacy_http":
        config = {"host": host or "localhost", "port": port}

    strategy = ChromaCollectionStrategy.__new__(ChromaCollectionStrategy)
    strategy.config = config
    strategy._client = None
    strategy._connection_error = None
    strategy.chromadb = None
    import logging
    strategy.logger = logging.getLogger("test")
    return strategy


def _make_mock_collection(name="test_col", count=5, metadata=None):
    mock_col = MagicMock()
    mock_col.name = name
    mock_col.count.return_value = count
    mock_col.metadata = metadata or {"hnsw:space": "cosine", "description": "test desc"}
    return mock_col


class TestChromaCollectionStrategyListCollections:
    def test_list_collections_empty(self):
        strategy = _build_strategy()
        mock_client = MagicMock()
        mock_client.list_collections.return_value = []
        strategy._client = mock_client

        result = strategy.list_collections()

        assert result.pagination.total == 0
        assert result.items == []

    def test_list_collections_returns_items(self):
        strategy = _build_strategy()
        mock_client = MagicMock()

        mock_chroma_col = MagicMock()
        mock_chroma_col.name = "col1"
        mock_client.list_collections.return_value = [mock_chroma_col]

        mock_chroma_inner = _make_mock_collection("col1", 3, {"hnsw:space": "cosine"})
        mock_client.get_collection.return_value = mock_chroma_inner
        strategy._client = mock_client

        result = strategy.list_collections()

        assert result.pagination.total == 1
        assert len(result.items) == 1
        assert result.items[0].name == "col1"

    def test_list_collections_pagination(self):
        strategy = _build_strategy()
        mock_client = MagicMock()

        mock_cols = [MagicMock(name=f"col{i}") for i in range(5)]
        for i, col in enumerate(mock_cols):
            col.name = f"col{i}"
        mock_client.list_collections.return_value = mock_cols

        def get_col(name):
            col = _make_mock_collection(name, 1, {"hnsw:space": "cosine"})
            return col

        mock_client.get_collection.side_effect = get_col
        strategy._client = mock_client

        result = strategy.list_collections(page=1, page_size=2)

        assert result.pagination.total == 5
        assert result.pagination.total_pages == 3
        assert len(result.items) == 2

    def test_list_collections_raises_runtime_error_on_client_failure(self):
        strategy = _build_strategy()
        mock_client = MagicMock()
        mock_client.list_collections.side_effect = Exception("connect failed")
        strategy._client = mock_client

        with pytest.raises(RuntimeError, match="列出集合失败"):
            strategy.list_collections()


class TestChromaCollectionStrategyCreateCollection:
    def test_create_collection_basic(self):
        strategy = _build_strategy()
        mock_client = MagicMock()
        mock_inner = _make_mock_collection("new_col", 0, {"hnsw:space": "cosine"})
        mock_client.get_collection.return_value = mock_inner
        strategy._client = mock_client

        data = _make_data(name="new_col", metric_type="cosine")
        result = strategy.create_collection(data)

        mock_client.create_collection.assert_called_once()
        assert result.name == "new_col"

    def test_create_collection_metric_mapping_dotproduct(self):
        strategy = _build_strategy()
        mock_client = MagicMock()
        mock_inner = _make_mock_collection("vec_col", 0, {"hnsw:space": "ip"})
        mock_client.get_collection.return_value = mock_inner
        strategy._client = mock_client

        data = _make_data(name="vec_col", metric_type="dotproduct")
        strategy.create_collection(data)

        call_kwargs = mock_client.create_collection.call_args
        metadata_passed = call_kwargs[1]["metadata"] if "metadata" in call_kwargs[1] else call_kwargs[0][1]
        assert metadata_passed.get("hnsw:space") == "ip"

    def test_create_collection_metric_mapping_euclidean(self):
        strategy = _build_strategy()
        mock_client = MagicMock()
        mock_inner = _make_mock_collection("l2_col", 0, {"hnsw:space": "l2"})
        mock_client.get_collection.return_value = mock_inner
        strategy._client = mock_client

        data = _make_data(name="l2_col", metric_type="euclidean")
        strategy.create_collection(data)

        call_kwargs = mock_client.create_collection.call_args
        metadata_passed = call_kwargs[1]["metadata"] if "metadata" in call_kwargs[1] else call_kwargs[0][1]
        assert metadata_passed.get("hnsw:space") == "l2"

    def test_create_collection_with_description(self):
        strategy = _build_strategy()
        mock_client = MagicMock()
        mock_inner = _make_mock_collection("desc_col", 0, {"hnsw:space": "cosine", "description": "my desc"})
        mock_client.get_collection.return_value = mock_inner
        strategy._client = mock_client

        data = _make_data(name="desc_col", description="my desc")
        strategy.create_collection(data)

        call_kwargs = mock_client.create_collection.call_args
        metadata_passed = call_kwargs[1]["metadata"] if "metadata" in call_kwargs[1] else call_kwargs[0][1]
        assert metadata_passed.get("description") == "my desc"

    def test_create_collection_with_schema_fields(self):
        strategy = _build_strategy()
        mock_client = MagicMock()
        mock_inner = _make_mock_collection(
            "schema_col", 0,
            {"hnsw:space": "cosine", "schema_fields": [{"name": "author", "type": "STRING"}]}
        )
        mock_client.get_collection.return_value = mock_inner
        strategy._client = mock_client

        data = _make_data(name="schema_col", schema_fields=[{"name": "author", "type": "STRING"}])
        strategy.create_collection(data)

        call_kwargs = mock_client.create_collection.call_args
        metadata_passed = call_kwargs[1]["metadata"] if "metadata" in call_kwargs[1] else call_kwargs[0][1]
        assert "schema_fields" in metadata_passed

    def test_create_collection_raises_on_error(self):
        strategy = _build_strategy()
        mock_client = MagicMock()
        mock_client.create_collection.side_effect = Exception("already exists")
        strategy._client = mock_client

        data = _make_data(name="fail_col")
        with pytest.raises(RuntimeError, match="创建集合失败"):
            strategy.create_collection(data)


class TestChromaCollectionStrategyDeleteCollection:
    def test_delete_collection_success(self):
        strategy = _build_strategy()
        mock_client = MagicMock()
        strategy._client = mock_client

        result = strategy.delete_collection("test_col")

        assert result is True
        mock_client.delete_collection.assert_called_once_with(name="test_col")

    def test_delete_collection_returns_false_on_error(self):
        strategy = _build_strategy()
        mock_client = MagicMock()
        mock_client.delete_collection.side_effect = Exception("not found")
        strategy._client = mock_client

        result = strategy.delete_collection("nonexistent")

        assert result is False


class TestChromaCollectionStrategyGetCollection:
    def test_get_collection_success(self):
        strategy = _build_strategy()
        mock_client = MagicMock()
        mock_inner = _make_mock_collection("target_col", 10, {"hnsw:space": "cosine", "description": "test"})
        mock_client.get_collection.return_value = mock_inner
        strategy._client = mock_client

        result = strategy.get_collection("target_col")

        assert result is not None
        assert result.name == "target_col"
        assert result.count == 10
        assert result.metric_type == "Cosine"

    def test_get_collection_metric_ip_maps_to_dotproduct(self):
        strategy = _build_strategy()
        mock_client = MagicMock()
        mock_inner = _make_mock_collection("ip_col", 0, {"hnsw:space": "ip"})
        mock_client.get_collection.return_value = mock_inner
        strategy._client = mock_client

        result = strategy.get_collection("ip_col")

        assert result.metric_type == "DotProduct"

    def test_get_collection_metric_l2_maps_to_euclidean(self):
        strategy = _build_strategy()
        mock_client = MagicMock()
        mock_inner = _make_mock_collection("l2_col", 0, {"hnsw:space": "l2"})
        mock_client.get_collection.return_value = mock_inner
        strategy._client = mock_client

        result = strategy.get_collection("l2_col")

        assert result.metric_type == "Euclidean"

    def test_get_collection_with_dimension_in_metadata(self):
        strategy = _build_strategy()
        mock_client = MagicMock()
        mock_inner = _make_mock_collection("dim_col", 0, {"hnsw:space": "cosine", "dimension": 768})
        mock_client.get_collection.return_value = mock_inner
        strategy._client = mock_client

        result = strategy.get_collection("dim_col")

        assert result.dimension == 768

    def test_get_collection_with_schema_fields(self):
        strategy = _build_strategy()
        mock_client = MagicMock()
        mock_inner = _make_mock_collection(
            "fields_col", 0,
            {"hnsw:space": "cosine", "schema_fields": [{"name": "category", "type": "STRING"}]}
        )
        mock_client.get_collection.return_value = mock_inner
        strategy._client = mock_client

        result = strategy.get_collection("fields_col")

        assert "category" in result.fields_schema

    def test_get_collection_returns_none_on_error(self):
        strategy = _build_strategy()
        mock_client = MagicMock()
        mock_client.get_collection.side_effect = Exception("not found")
        strategy._client = mock_client

        result = strategy.get_collection("missing")

        assert result is None

    def test_get_collection_index_type_is_hnsw(self):
        strategy = _build_strategy()
        mock_client = MagicMock()
        mock_inner = _make_mock_collection("hnsw_col", 0, {"hnsw:space": "cosine"})
        mock_client.get_collection.return_value = mock_inner
        strategy._client = mock_client

        result = strategy.get_collection("hnsw_col")

        assert result.index_type == "HNSW"


class TestChromaCollectionStrategyCheckConnection:
    def test_check_connection_returns_error_if_connection_error_set(self):
        strategy = _build_strategy()
        strategy._connection_error = "previous error"

        ok, msg = strategy.check_connection()

        assert ok is False
        assert "previous error" in msg

    def test_check_connection_import_error_returns_false(self):
        strategy = _build_strategy()
        strategy.chromadb = None

        with patch("builtins.__import__", side_effect=ImportError("no chromadb")):
            ok, msg = strategy.check_connection()

        assert ok is False

    def test_check_connection_local_success(self):
        strategy = _build_strategy(mode="local")
        mock_chromadb = MagicMock()
        strategy.chromadb = mock_chromadb
        mock_client = MagicMock()
        strategy._client = mock_client

        ok, msg = strategy.check_connection()

        assert ok is True
        assert "本地" in msg or "path" in msg

    def test_check_connection_http_success(self):
        strategy = _build_strategy(mode="http", host="myhost", port=8001)
        mock_chromadb = MagicMock()
        strategy.chromadb = mock_chromadb
        mock_client = MagicMock()
        strategy._client = mock_client

        ok, msg = strategy.check_connection()

        assert ok is True
        assert "myhost" in msg or "HTTP" in msg

    def test_check_connection_exception_returns_false(self):
        strategy = _build_strategy(mode="http")
        mock_chromadb = MagicMock()
        strategy.chromadb = mock_chromadb
        mock_client = MagicMock()
        mock_client.heartbeat.side_effect = Exception("connection refused")
        strategy._client = mock_client

        ok, msg = strategy.check_connection()

        assert ok is False
        assert "失败" in msg or "connection" in msg.lower()


class TestChromaInitClient:
    def test_init_client_raises_on_invalid_mode(self):
        from rag_workbench.engine.vector.collection.strategies.chroma import (
            ChromaCollectionStrategy,
        )

        mock_chromadb = MagicMock()
        strategy = ChromaCollectionStrategy.__new__(ChromaCollectionStrategy)
        strategy.config = {"mode": "invalid_mode"}
        strategy._client = None
        strategy._connection_error = None
        strategy.chromadb = mock_chromadb
        import logging
        strategy.logger = logging.getLogger("test")

        with pytest.raises(ValueError, match="无效的 Chroma 模式"):
            strategy._init_client()

    def test_init_client_legacy_host_uses_http(self):
        from rag_workbench.engine.vector.collection.strategies.chroma import (
            ChromaCollectionStrategy,
        )

        mock_chromadb = MagicMock()
        mock_client = MagicMock()
        mock_chromadb.HttpClient.return_value = mock_client

        strategy = ChromaCollectionStrategy.__new__(ChromaCollectionStrategy)
        strategy.config = {"host": "remotehost", "port": 9000}
        strategy._client = None
        strategy._connection_error = None
        strategy.chromadb = mock_chromadb
        import logging
        strategy.logger = logging.getLogger("test")

        result = strategy._init_client()

        mock_chromadb.HttpClient.assert_called_once_with(host="remotehost", port=9000)
        assert result is mock_client

    def test_init_client_no_chromadb_raises_runtime(self):
        from rag_workbench.engine.vector.collection.strategies.chroma import (
            ChromaCollectionStrategy,
        )

        strategy = ChromaCollectionStrategy.__new__(ChromaCollectionStrategy)
        strategy.config = {"mode": "local", "data_path": "/tmp/x"}
        strategy._client = None
        strategy._connection_error = None
        strategy.chromadb = None
        import logging
        strategy.logger = logging.getLogger("test")

        with patch("builtins.__import__", side_effect=ImportError("no chromadb")):
            with pytest.raises(RuntimeError, match="chromadb"):
                strategy._init_client()
