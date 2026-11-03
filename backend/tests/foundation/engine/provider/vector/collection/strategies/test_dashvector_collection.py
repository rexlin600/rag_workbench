from unittest.mock import MagicMock, patch

import pytest


def _make_data(name="test_col", dimension=768, metric_type="cosine", description="",
               schema_fields=None, enable_hybrid_search=False):
    from foundation.domains.pipeline.schemas.req.collection_req import CollectionCreate
    return CollectionCreate(
        name=name,
        dimension=dimension,
        metric_type=metric_type,
        description=description,
        schema_fields=schema_fields or [],
        enable_hybrid_search=enable_hybrid_search,
    )


def _build_strategy(api_key="test-api-key", endpoint="https://test.dashvector.com"):
    from foundation.engine.provider.vector.collection.strategies.dashvector import (
        DashVectorCollectionStrategy,
    )

    config = {"api_key": api_key, "endpoint": endpoint}
    strategy = DashVectorCollectionStrategy.__new__(DashVectorCollectionStrategy)
    strategy.config = config
    strategy._client = None
    strategy._connection_error = None
    strategy.dashvector = None
    import logging
    strategy.logger = logging.getLogger("test")
    return strategy


def _make_mock_client(list_names=None, describe_meta=None, create_resp=True, delete_resp=True):
    mock_client = MagicMock()

    mock_list_resp = MagicMock()
    mock_list_resp.__bool__ = lambda self: True
    mock_list_resp.output = list_names or []
    mock_client.list.return_value = mock_list_resp

    mock_meta = MagicMock()
    mock_meta.name = "test_col"
    mock_meta.dimension = 768
    mock_meta.metric = "cosine"
    mock_meta.status = "SERVING"
    mock_meta.fields_schema = {}
    if describe_meta:
        for k, v in describe_meta.items():
            setattr(mock_meta, k, v)

    mock_desc_resp = MagicMock()
    mock_desc_resp.__bool__ = lambda self: True
    mock_desc_resp.output = mock_meta
    mock_desc_resp.code = 0
    mock_client.describe.return_value = mock_desc_resp

    mock_stats_output = MagicMock()
    mock_stats_output.total_doc_count = 5

    mock_stats_resp = MagicMock()
    mock_stats_resp.__bool__ = lambda self: True
    mock_stats_resp.output = mock_stats_output

    mock_collection = MagicMock()
    mock_collection.stats.return_value = mock_stats_resp
    mock_client.get.return_value = mock_collection

    mock_create_resp = MagicMock()
    mock_create_resp.__bool__ = lambda self: bool(create_resp)
    mock_create_resp.message = "created"
    mock_client.create.return_value = mock_create_resp

    mock_delete_resp = MagicMock()
    mock_delete_resp.__bool__ = lambda self: bool(delete_resp)
    mock_client.delete.return_value = mock_delete_resp

    return mock_client


class TestDashVectorListCollections:
    def test_list_collections_empty(self):
        strategy = _build_strategy()
        strategy._client = _make_mock_client(list_names=[])

        result = strategy.list_collections()

        assert result.pagination.total == 0
        assert result.items == []

    def test_list_collections_returns_items(self):
        strategy = _build_strategy()
        strategy._client = _make_mock_client(list_names=["col1"])

        result = strategy.list_collections()

        assert result.pagination.total == 1
        assert len(result.items) == 1
        strategy._client.get.assert_not_called()
        assert result.items[0].count is None

    def test_list_collections_include_stats_fetches_count(self):
        strategy = _build_strategy()
        strategy._client = _make_mock_client(list_names=["col1"])

        result = strategy.list_collections(include_stats=True)

        assert len(result.items) == 1
        assert result.items[0].count == 5
        strategy._client.get.assert_called_once_with("col1")

    def test_list_collections_pagination(self):
        strategy = _build_strategy()
        strategy._client = _make_mock_client(list_names=[f"col{i}" for i in range(5)])

        result = strategy.list_collections(page=1, page_size=2)

        assert result.pagination.total == 5
        assert result.pagination.total_pages == 3
        assert len(result.items) == 2

    def test_list_collections_raises_on_timeout(self):
        strategy = _build_strategy()
        mock_client = MagicMock()
        mock_client.list.side_effect = Exception("deadline exceeded")
        strategy._client = mock_client

        with pytest.raises(RuntimeError, match="超时"):
            strategy.list_collections()

    def test_list_collections_raises_on_false_response(self):
        strategy = _build_strategy()
        mock_client = MagicMock()
        mock_resp = MagicMock()
        mock_resp.__bool__ = lambda self: False
        mock_resp.message = "error message"
        mock_client.list.return_value = mock_resp
        strategy._client = mock_client

        with pytest.raises(RuntimeError, match="失败"):
            strategy.list_collections()

    def test_list_collections_skips_failed_item(self):
        strategy = _build_strategy()
        mock_client = _make_mock_client(list_names=["col1", "col2"])

        describe_call_count = [0]

        def mock_describe(name):
            describe_call_count[0] += 1
            if name == "col1":
                raise Exception("describe failed")
            mock_resp = MagicMock()
            mock_resp.__bool__ = lambda self: True
            mock_resp.code = 0
            mock_meta = MagicMock()
            mock_meta.name = name
            mock_meta.dimension = 768
            mock_meta.metric = "cosine"
            mock_meta.status = "SERVING"
            mock_meta.fields_schema = {}
            mock_resp.output = mock_meta
            return mock_resp

        mock_client.describe.side_effect = mock_describe
        mock_stats_output = MagicMock()
        mock_stats_output.total_doc_count = 0
        mock_stats_resp = MagicMock()
        mock_stats_resp.__bool__ = lambda self: True
        mock_stats_resp.output = mock_stats_output
        mock_collection = MagicMock()
        mock_collection.stats.return_value = mock_stats_resp
        mock_client.get.return_value = mock_collection
        strategy._client = mock_client

        result = strategy.list_collections()
        assert len(result.items) == 1


class TestDashVectorCreateCollection:
    def test_create_collection_basic(self):
        strategy = _build_strategy()
        strategy._client = _make_mock_client()

        data = _make_data(name="new_col")
        result = strategy.create_collection(data)

        strategy._client.create.assert_called_once()
        assert result is not None

    def test_create_collection_too_many_fields_raises(self):
        strategy = _build_strategy()
        strategy._client = _make_mock_client()

        fields = [{"name": f"f{i}", "type": "str"} for i in range(65)]
        data = _make_data(name="too_many", schema_fields=fields)

        with pytest.raises(ValueError, match="最多支持 64 个"):
            strategy.create_collection(data)

    def test_create_collection_with_schema_fields(self):
        strategy = _build_strategy()
        strategy._client = _make_mock_client()

        data = _make_data(name="schema_col", schema_fields=[{"name": "author", "type": "str"}])
        strategy.create_collection(data)

        call_kwargs = strategy._client.create.call_args[1]
        assert "fields_schema" in call_kwargs
        assert "author" in call_kwargs["fields_schema"]

    def test_create_collection_skip_unknown_field_type(self):
        strategy = _build_strategy()
        strategy._client = _make_mock_client()

        data = _make_data(name="skip_col", schema_fields=[{"name": "x", "type": "unknown_type"}])
        strategy.create_collection(data)

        call_kwargs = strategy._client.create.call_args[1]
        assert "fields_schema" not in call_kwargs or "x" not in call_kwargs.get("fields_schema", {})

    def test_create_collection_hybrid_forces_dotproduct(self):
        strategy = _build_strategy()
        strategy._client = _make_mock_client()

        data = _make_data(name="hybrid_col", metric_type="cosine", enable_hybrid_search=True)
        strategy.create_collection(data)

        call_kwargs = strategy._client.create.call_args[1]
        assert call_kwargs.get("metric") == "dotproduct"

    def test_create_collection_metric_code_mapping(self):
        """系统统一度量码映射：COSINE→cosine、IP→dotproduct（唯一稀疏检索度量）、L2→euclidean。

        缺失映射时 IP/L2 会被静默回落 cosine——度量与检索语义不一致。
        """
        strategy = _build_strategy()
        for metric_code, sdk_metric in (("COSINE", "cosine"), ("IP", "dotproduct"), ("L2", "euclidean")):
            strategy._client = _make_mock_client()
            strategy._client.list.return_value = None  # 每轮重置 mock
            data = _make_data(name=f"map_{metric_code.lower()}", metric_type=metric_code)
            strategy.create_collection(data)
            call_kwargs = strategy._client.create.call_args[1]
            assert call_kwargs.get("metric") == sdk_metric, f"{metric_code} → {sdk_metric}"

    def test_create_collection_config_level_defaults(self):
        """向量库注册参数（config 的 index 键）作第三级默认：请求未给 dtype/quantize/timeout 时生效。"""
        strategy = _build_strategy()
        strategy.config = {
            "api_key": "k",
            "endpoint": "https://e",
            "dtype": "int",
            "quantize_type": "FLOAT16",
            "timeout": 60,
        }
        strategy._client = _make_mock_client()

        strategy.create_collection(_make_data(name="cfg_defaults"))

        call_kwargs = strategy._client.create.call_args[1]
        assert call_kwargs.get("dtype") is int
        assert call_kwargs.get("extra_params", {}).get("quantize_type") == "FLOAT16"
        assert call_kwargs.get("timeout") == 60

    def test_create_collection_raises_on_failed_response(self):
        strategy = _build_strategy()
        mock_client = _make_mock_client(create_resp=False)
        mock_resp = MagicMock()
        mock_resp.__bool__ = lambda self: False
        mock_resp.message = "quota exceeded"
        mock_client.create.return_value = mock_resp
        strategy._client = mock_client

        data = _make_data(name="fail_col")
        with pytest.raises(RuntimeError, match="失败"):
            strategy.create_collection(data)

    def test_create_collection_list_type_field(self):
        strategy = _build_strategy()
        strategy._client = _make_mock_client()

        data = _make_data(
            name="list_col",
            schema_fields=[{"name": "tags", "type": "list[str]"}]
        )
        strategy.create_collection(data)

        call_kwargs = strategy._client.create.call_args[1]
        assert "fields_schema" in call_kwargs
        assert "tags" in call_kwargs["fields_schema"]

    def test_create_collection_with_timeout(self):
        strategy = _build_strategy()
        strategy._client = _make_mock_client()

        from foundation.domains.pipeline.schemas.req.collection_req import CollectionCreate
        data = CollectionCreate(name="timeout_col", dimension=768, timeout=10.0)
        strategy.create_collection(data)

        call_kwargs = strategy._client.create.call_args[1]
        assert call_kwargs.get("timeout") == 10.0


class TestDashVectorDeleteCollection:
    def test_delete_collection_success(self):
        strategy = _build_strategy()
        mock_client = _make_mock_client(delete_resp=True)
        strategy._client = mock_client

        result = strategy.delete_collection("test_col")

        assert result is True
        mock_client.delete.assert_called_once_with("test_col")

    def test_delete_collection_returns_false_on_failed(self):
        strategy = _build_strategy()
        mock_client = MagicMock()
        mock_resp = MagicMock()
        mock_resp.__bool__ = lambda self: False
        mock_client.delete.return_value = mock_resp
        strategy._client = mock_client

        result = strategy.delete_collection("test_col")

        assert result is False


class TestDashVectorGetCollection:
    def test_get_collection_success(self):
        strategy = _build_strategy()
        strategy._client = _make_mock_client(describe_meta={"name": "target", "dimension": 512})

        result = strategy.get_collection("target")

        assert result is not None
        assert result.dimension == 512

    def test_get_collection_returns_none_on_false_resp(self):
        strategy = _build_strategy()
        mock_client = MagicMock()
        mock_resp = MagicMock()
        mock_resp.__bool__ = lambda self: False
        mock_client.describe.return_value = mock_resp
        strategy._client = mock_client

        result = strategy.get_collection("missing")

        assert result is None

    def test_get_collection_returns_none_on_empty_output(self):
        strategy = _build_strategy()
        mock_client = MagicMock()
        mock_resp = MagicMock()
        mock_resp.__bool__ = lambda self: True
        mock_resp.output = None
        mock_resp.code = 0
        mock_client.describe.return_value = mock_resp
        strategy._client = mock_client

        result = strategy.get_collection("empty_output")

        assert result is None

    def test_get_collection_returns_none_on_not_found_exception(self):
        strategy = _build_strategy()
        mock_client = MagicMock()
        mock_client.describe.side_effect = Exception("collection not found")
        strategy._client = mock_client

        result = strategy.get_collection("notexist")

        assert result is None

    def test_get_collection_raises_on_other_exception(self):
        strategy = _build_strategy()
        mock_client = MagicMock()
        mock_client.describe.side_effect = RuntimeError("server error")
        strategy._client = mock_client

        with pytest.raises(RuntimeError):
            strategy.get_collection("fail_col")

    def test_get_collection_with_fields_schema(self):
        strategy = _build_strategy()
        mock_client = _make_mock_client()
        mock_meta = MagicMock()
        mock_meta.name = "schema_col"
        mock_meta.dimension = 768
        mock_meta.metric = "cosine"
        mock_meta.status = "SERVING"
        mock_meta.fields_schema = {"author": "str", "year": "int"}
        mock_resp = MagicMock()
        mock_resp.__bool__ = lambda self: True
        mock_resp.output = mock_meta
        mock_resp.code = 0
        mock_client.describe.return_value = mock_resp
        strategy._client = mock_client

        result = strategy.get_collection("schema_col")

        assert "author" in result.fields_schema
        assert "year" in result.fields_schema


class TestDashVectorCheckConnection:
    def test_check_connection_returns_error_if_set(self):
        strategy = _build_strategy()
        strategy._connection_error = "previous error"

        ok, msg = strategy.check_connection()

        assert ok is False
        assert "previous error" in msg

    def test_check_connection_import_error_returns_false(self):
        strategy = _build_strategy()
        strategy.dashvector = None

        with patch("builtins.__import__", side_effect=ImportError("no dashvector")):
            ok, msg = strategy.check_connection()

        assert ok is False
        assert "dashvector" in msg.lower()

    def test_check_connection_success(self):
        strategy = _build_strategy()
        mock_dashvector = MagicMock()
        strategy.dashvector = mock_dashvector
        mock_client = _make_mock_client(list_names=["col1"])
        strategy._client = mock_client

        ok, msg = strategy.check_connection()

        assert ok is True

    def test_check_connection_exception_returns_false(self):
        strategy = _build_strategy()
        mock_dashvector = MagicMock()
        strategy.dashvector = mock_dashvector
        mock_client = MagicMock()
        mock_client.list.side_effect = Exception("network error")
        strategy._client = mock_client

        ok, msg = strategy.check_connection()

        assert ok is False
        assert "失败" in msg


_CLEAN_ENV = {
    "DASHVECTOR_API_KEY": "",
    "DASHSCOPE_API_KEY": "",
    "DASHVECTOR_ENDPOINT": "",
}


class TestDashVectorInitClient:
    def test_init_client_raises_when_missing_api_key(self):
        from foundation.engine.provider.vector.collection.strategies.dashvector import (
            DashVectorCollectionStrategy,
        )

        mock_dashvector = MagicMock()
        strategy = DashVectorCollectionStrategy.__new__(DashVectorCollectionStrategy)
        strategy.config = {"endpoint": "https://test.dashvector.com"}
        strategy._client = None
        strategy._connection_error = None
        strategy.dashvector = mock_dashvector
        import logging
        strategy.logger = logging.getLogger("test")

        import os
        with patch.dict(os.environ, _CLEAN_ENV):
            for k in _CLEAN_ENV:
                os.environ.pop(k, None)
            # R3 起 _init_client 走凭据库（绑定优先/厂商兜底）；单测隔离：凭据库无凭据
            with patch(
                "foundation.engine.provider.credentials.resolve_runtime_credential",
                return_value=None,
            ):
                with pytest.raises(ValueError, match="Api-Key"):
                    strategy._init_client()

    def test_init_client_raises_when_missing_endpoint(self):
        from foundation.engine.provider.vector.collection.strategies.dashvector import (
            DashVectorCollectionStrategy,
        )

        mock_dashvector = MagicMock()
        strategy = DashVectorCollectionStrategy.__new__(DashVectorCollectionStrategy)
        strategy.config = {"api_key": "some-key"}
        strategy._client = None
        strategy._connection_error = None
        strategy.dashvector = mock_dashvector
        import logging
        strategy.logger = logging.getLogger("test")

        import os
        with patch.dict(os.environ, _CLEAN_ENV):
            for k in _CLEAN_ENV:
                os.environ.pop(k, None)
            # R3 起 _init_client 走凭据库（绑定优先/厂商兜底）；单测隔离：凭据库无凭据
            with patch(
                "foundation.engine.provider.credentials.resolve_runtime_credential",
                return_value=None,
            ):
                with pytest.raises(ValueError, match="Endpoint"):
                    strategy._init_client()

    def test_init_client_no_dashvector_raises_runtime(self):
        from foundation.engine.provider.vector.collection.strategies.dashvector import (
            DashVectorCollectionStrategy,
        )

        strategy = DashVectorCollectionStrategy.__new__(DashVectorCollectionStrategy)
        strategy.config = {"api_key": "key", "endpoint": "https://x.com"}
        strategy._client = None
        strategy._connection_error = None
        strategy.dashvector = None
        import logging
        strategy.logger = logging.getLogger("test")

        with patch("builtins.__import__", side_effect=ImportError("no dashvector")):
            with pytest.raises(RuntimeError, match="dashvector"):
                strategy._init_client()
