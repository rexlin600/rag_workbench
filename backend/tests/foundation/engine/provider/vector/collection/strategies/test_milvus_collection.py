from unittest.mock import MagicMock, patch

import pytest


def _make_data(name="test_col", dimension=768, metric_type="COSINE", description="",
               schema_fields=None, enable_hybrid_search=False, parameters=None):
    from foundation.domains.pipeline.schemas.req.collection_req import CollectionCreate
    return CollectionCreate(
        name=name,
        dimension=dimension,
        metric_type=metric_type,
        description=description,
        schema_fields=schema_fields or [],
        enable_hybrid_search=enable_hybrid_search,
        parameters=parameters or {},
    )


def _build_strategy(host="localhost", port=19530):
    from foundation.engine.provider.vector.collection.strategies.milvus_standalone import (
        MilvusStandaloneCollectionStrategy,
    )

    MilvusStandaloneCollectionStrategy._client_cache = {}
    config = {"host": host, "port": port}
    strategy = MilvusStandaloneCollectionStrategy.__new__(MilvusStandaloneCollectionStrategy)
    strategy.config = config
    strategy._client = None
    strategy._connection_error = None
    strategy._is_connected = False
    import logging
    strategy.logger = logging.getLogger("test")
    return strategy


def _make_describe_result(name="test_col", fields=None, description=""):
    return {
        "collection_name": name,
        "description": description,
        "fields": fields or [
            {"name": "id", "type": 5},
            {"name": "vector", "type": 100, "params": {"dim": 768}},
            {"name": "content", "type": 21},
            {"name": "embedding_id", "type": 21},
            {"name": "word_count", "type": 5},
            {"name": "dimension", "type": 5},
        ],
        "consistency_level": 2,
        "enable_dynamic_field": True,
        "auto_id": True,
        "num_shards": 1,
        "num_partitions": 1,
        "collection_id": "123",
        "aliases": [],
        "properties": {},
    }


def _make_mock_client(collections=None, describe=None):
    mock_client = MagicMock()
    mock_client.list_collections.return_value = collections or []
    mock_client.describe_collection.return_value = describe or _make_describe_result()
    mock_client.get_collection_stats.return_value = {"row_count": 5}
    mock_client.drop_collection.return_value = None
    mock_client._using = "default"
    return mock_client


def _patch_pymilvus_collection():
    mock_col_inst = MagicMock()
    mock_col_inst.indexes = []
    mock_col_inst.load = MagicMock()
    return patch("pymilvus.Collection", return_value=mock_col_inst)


class TestMilvusListCollections:
    def test_list_collections_empty(self):
        strategy = _build_strategy()
        strategy._client = _make_mock_client(collections=[])

        with _patch_pymilvus_collection():
            result = strategy.list_collections()

        assert result.pagination.total == 0
        assert result.items == []

    def test_list_collections_returns_items(self):
        strategy = _build_strategy()
        strategy._client = _make_mock_client(collections=["col1"])

        with _patch_pymilvus_collection():
            result = strategy.list_collections()

        assert result.pagination.total == 1
        assert len(result.items) == 1

    def test_list_collections_pagination(self):
        strategy = _build_strategy()
        strategy._client = _make_mock_client(collections=[f"col{i}" for i in range(5)])

        def make_describe(collection_name):
            return _make_describe_result(name=collection_name)

        strategy._client.describe_collection.side_effect = make_describe

        with _patch_pymilvus_collection():
            result = strategy.list_collections(page=1, page_size=2)

        assert result.pagination.total == 5
        assert result.pagination.total_pages == 3
        assert len(result.items) == 2

    def test_list_collections_returns_empty_on_exception(self):
        strategy = _build_strategy()
        mock_client = MagicMock()
        mock_client.list_collections.side_effect = Exception("connection error")
        strategy._client = mock_client

        result = strategy.list_collections()

        assert result.pagination.total == 0
        assert result.items == []


class TestMilvusGetCollection:
    def test_get_collection_success(self):
        strategy = _build_strategy()
        strategy._client = _make_mock_client()

        with _patch_pymilvus_collection():
            result = strategy.get_collection("test_col")

        assert result is not None
        assert result.name == "test_col"

    def test_get_collection_extracts_dimension(self):
        strategy = _build_strategy()
        fields = [
            {"name": "id", "type": 5},
            {"name": "vector", "type": 100, "params": {"dim": 512}},
            {"name": "content", "type": 21},
            {"name": "embedding_id", "type": 21},
            {"name": "word_count", "type": 5},
            {"name": "dimension", "type": 5},
        ]
        strategy._client = _make_mock_client(describe=_make_describe_result(fields=fields))

        with _patch_pymilvus_collection():
            result = strategy.get_collection("test_col")

        assert result.dimension == 512

    def test_get_collection_float16_vector_type(self):
        strategy = _build_strategy()
        fields = [
            {"name": "id", "type": 5},
            {"name": "vector", "type": 101, "params": {"dim": 768}},
            {"name": "content", "type": 21},
            {"name": "embedding_id", "type": 21},
            {"name": "word_count", "type": 5},
            {"name": "dimension", "type": 5},
        ]
        strategy._client = _make_mock_client(describe=_make_describe_result(fields=fields))

        with _patch_pymilvus_collection():
            result = strategy.get_collection("test_col")

        assert result.vector_type == "FLOAT16"

    def test_get_collection_custom_fields_in_schema(self):
        strategy = _build_strategy()
        fields = [
            {"name": "id", "type": 5},
            {"name": "vector", "type": 100, "params": {"dim": 768}},
            {"name": "content", "type": 21},
            {"name": "embedding_id", "type": 21},
            {"name": "word_count", "type": 5},
            {"name": "dimension", "type": 5},
            {"name": "category", "type": 21},
        ]
        strategy._client = _make_mock_client(describe=_make_describe_result(fields=fields))

        with _patch_pymilvus_collection():
            result = strategy.get_collection("test_col")

        assert "category" in result.fields_schema

    def test_get_collection_returns_none_on_not_found(self):
        strategy = _build_strategy()
        mock_client = MagicMock()
        mock_client.describe_collection.side_effect = Exception("collection not found")
        strategy._client = mock_client

        result = strategy.get_collection("missing")

        assert result is None

    def test_get_collection_stats_failure_returns_count_zero(self):
        strategy = _build_strategy()
        mock_client = _make_mock_client()
        mock_client.get_collection_stats.side_effect = Exception("stats failed")
        strategy._client = mock_client

        with _patch_pymilvus_collection():
            result = strategy.get_collection("test_col")

        assert result.count == 0

    def test_get_collection_consistency_level_mapping(self):
        strategy = _build_strategy()
        desc = _make_describe_result()
        desc["consistency_level"] = 0
        strategy._client = _make_mock_client(describe=desc)

        with _patch_pymilvus_collection():
            result = strategy.get_collection("test_col")

        assert result.parameters["consistency_level"] == "Strong"


class TestMilvusDeleteCollection:
    def test_delete_collection_success(self):
        strategy = _build_strategy()
        mock_client = _make_mock_client()
        strategy._client = mock_client

        result = strategy.delete_collection("test_col")

        assert result is True
        mock_client.drop_collection.assert_called_once_with(collection_name="test_col")

    def test_delete_collection_returns_false_on_error(self):
        strategy = _build_strategy()
        mock_client = MagicMock()
        mock_client.drop_collection.side_effect = Exception("permission denied")
        strategy._client = mock_client

        result = strategy.delete_collection("test_col")

        assert result is False


class TestMilvusCheckConnection:
    def test_check_connection_returns_existing_error(self):
        strategy = _build_strategy()
        strategy._connection_error = "previous error"
        strategy._is_connected = False

        ok, msg = strategy.check_connection()

        assert ok is False
        assert "previous error" in msg

    def test_check_connection_success(self):
        strategy = _build_strategy()
        mock_client = _make_mock_client()
        strategy._client = mock_client

        ok, msg = strategy.check_connection()

        assert ok is True
        assert "localhost" in msg

    def test_check_connection_exception_returns_false(self):
        strategy = _build_strategy()
        mock_client = MagicMock()
        mock_client.list_collections.side_effect = Exception("refused")
        strategy._client = mock_client

        ok, msg = strategy.check_connection()

        assert ok is False
        assert "失败" in msg or "refused" in msg


class TestMilvusCreateCollectionSimple:
    def test_create_collection_simple_autoindex(self):
        strategy = _build_strategy()
        mock_client = _make_mock_client()
        strategy._client = mock_client

        data = _make_data(name="simple_col")

        with patch.object(strategy, "_create_collection_simple") as mock_simple:
            from foundation.domains.pipeline.schemas.resp.collection_resp import CollectionInfo
            mock_info = CollectionInfo(
                name="simple_col",
                dimension=768,
                vector_type="FLOAT",
                metric_type="COSINE",
                index_type="AUTOINDEX",
                status="loaded",
                count=0,
            )
            mock_simple.return_value = mock_info
            result = strategy.create_collection(data)

        assert result.name == "simple_col"

    def test_create_collection_with_schema_fields_calls_schema_path(self):
        strategy = _build_strategy()
        mock_client = _make_mock_client()
        strategy._client = mock_client

        data = _make_data(name="custom_col", schema_fields=[{"name": "author", "type": "varchar"}])

        with patch.object(strategy, "_create_collection_with_schema") as mock_schema_path:
            mock_info = MagicMock()
            mock_info.name = "custom_col"
            mock_schema_path.return_value = mock_info
            strategy.create_collection(data)

        mock_schema_path.assert_called_once()

    def test_create_collection_without_schema_fields_calls_simple_path(self):
        strategy = _build_strategy()
        mock_client = _make_mock_client()
        strategy._client = mock_client

        data = _make_data(name="plain_col")

        with patch.object(strategy, "_create_collection_simple") as mock_simple_path:
            mock_info = MagicMock()
            mock_info.name = "plain_col"
            mock_simple_path.return_value = mock_info
            strategy.create_collection(data)

        mock_simple_path.assert_called_once()


class TestMilvusInitClient:
    def test_init_client_no_pymilvus_raises(self):
        from foundation.engine.provider.vector.collection.strategies.milvus_standalone import (
            MilvusStandaloneCollectionStrategy,
        )

        MilvusStandaloneCollectionStrategy._client_cache = {}
        strategy = MilvusStandaloneCollectionStrategy.__new__(MilvusStandaloneCollectionStrategy)
        strategy.config = {"host": "localhost", "port": 19530}
        strategy._client = None
        strategy._connection_error = None
        strategy._is_connected = False
        import logging
        strategy.logger = logging.getLogger("test")

        with patch("builtins.__import__", side_effect=ImportError("no pymilvus")):
            with pytest.raises(RuntimeError, match="pymilvus"):
                strategy._init_client()

    def test_init_client_uses_cache(self):
        from foundation.engine.provider.vector.collection.strategies.milvus_standalone import (
            MilvusStandaloneCollectionStrategy,
        )

        MilvusStandaloneCollectionStrategy._client_cache = {}
        strategy = _build_strategy()

        mock_cached = MagicMock()
        # 缓存键尾部为凭据维度（无 credential_id 时为 "-"）：
        # 不同凭据不共用客户端
        cache_key = "http://localhost:19530::default:30.0:-"
        MilvusStandaloneCollectionStrategy._client_cache[cache_key] = mock_cached

        with patch("pymilvus.MilvusClient"):
            result = strategy._init_client()

        assert result is mock_cached

    def test_init_client_distinct_credential_not_shared(self):
        """同 uri/user 但不同 credential_id：不命中彼此的客户端缓存。"""
        from foundation.engine.provider.vector.collection.strategies.milvus_standalone import (
            MilvusStandaloneCollectionStrategy,
        )

        MilvusStandaloneCollectionStrategy._client_cache = {}
        strategy_a = _build_strategy()
        strategy_b = _build_strategy()
        strategy_a.config["credential_id"] = 1
        strategy_b.config["credential_id"] = 2

        with patch("pymilvus.MilvusClient") as client_cls:
            client_cls.side_effect = [MagicMock(), MagicMock()]
            client_a = strategy_a._init_client()
            client_b = strategy_b._init_client()

        assert client_a is not client_b
        assert client_cls.call_count == 2
