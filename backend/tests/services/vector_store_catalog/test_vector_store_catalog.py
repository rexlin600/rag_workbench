"""向量数据库类型目录与连接探针单测。"""

import pytest

from server.services.configuration.vector_store_registry import (
    get_vector_store_catalog_service,
)
from server.services.configuration.vector_store_registry.catalog import (
    BUILTIN_KEY,
    REMOVED_TYPES,
)
from server.services.configuration.vector_store_registry.probes import (
    test_vector_store_connection as run_connection_probe,
)


@pytest.fixture(scope="module")
def svc():
    return get_vector_store_catalog_service()


def test_types_cover_weknora_list(svc):
    types = {t["type"] for t in svc.list_types()}
    # WeKnora 清单（对齐其 GetVectorStoreTypes）+ 本仓库已有的 DashVector
    assert {"elasticsearch", "qdrant", "milvus", "tencent_vectordb", "weaviate", "doris", "opensearch", "dashvector"} <= types
    # PostgreSQL 内置默认在目录中；Chroma 已剔除
    assert "postgresql" in types
    assert "chroma" not in types


def test_dashvector_ready_with_credential_fields(svc):
    dv = svc.get_type("dashvector")
    assert dv["runtime_ready"] is True
    names = {f["name"] for f in dv["connection_fields"]}
    assert {"endpoint", "api_key"} <= names
    api_key = next(f for f in dv["connection_fields"] if f["name"] == "api_key")
    assert api_key["sensitive"] is True
    assert not svc.is_removed_type("dashvector")


def test_builtin_postgres_flags(svc):
    pg = svc.get_type("postgresql")
    assert pg["builtin"] is True
    assert pg["use_default_connection"] is True
    assert pg["runtime_ready"] is True


def test_field_schema_contract(svc):
    """字段 schema 对齐 WeKnora 契约：name/type/required/sensitive/default + 数值 min/max。"""
    es = svc.get_type("elasticsearch")
    assert es["display_name"] == "Elasticsearch"
    addr = next(f for f in es["connection_fields"] if f["name"] == "addr")
    assert addr["required"] is True
    assert addr["default"] == "http://localhost:9200"
    password = next(f for f in es["connection_fields"] if f["name"] == "password")
    assert password["sensitive"] is True

    os_type = svc.get_type("opensearch")
    shards = next(f for f in os_type["index_fields"] if f["name"] == "number_of_shards")
    assert shards["min"] == 1 and shards["max"] == 64
    engine = next(f for f in os_type["index_fields"] if f["name"] == "knn_engine")
    assert engine["enum"] == ["lucene", "faiss"]
    assert engine.get("immutable") is True


def test_builtin_identity_and_removed(svc):
    assert svc.is_builtin_identity(*BUILTIN_KEY)
    assert not svc.is_builtin_identity("Milvus", "Milvus")
    assert svc.is_removed_type("chroma")
    assert "chroma" in REMOVED_TYPES


def test_unknown_type_returns_none(svc):
    assert svc.get_type("nope") is None
    assert svc.get_type(None) is None


def test_probe_unsupported_type():
    ok, message = run_connection_probe("chroma", {})
    assert ok is False
    assert "不支持" in message


def test_probe_tcp_unreachable():
    ok, message = run_connection_probe("doris", {"addr": "127.0.0.1:1", "http_port": 2})
    assert ok is False
    assert "不可达" in message
