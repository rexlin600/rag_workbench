"""向量数据库类型目录与连接探针单测。"""

import pytest

from foundation.domains.ai_config.vector_store_registry import (
    get_vector_store_catalog_service,
)
from foundation.domains.ai_config.vector_store_registry.catalog import (
    BUILTIN_KEY,
    REMOVED_TYPES,
)
from foundation.domains.ai_config.vector_store_registry.probes import (
    test_vector_store_connection as run_connection_probe,
)


@pytest.fixture(scope="module")
def svc():
    return get_vector_store_catalog_service()


def test_types_cover_builtin_list(svc):
    types = {t["type"] for t in svc.list_types()}
    # 基础类型清单 + 本仓库已有的 DashVector
    assert {"elasticsearch", "qdrant", "milvus", "tencent_vectordb", "weaviate", "doris", "opensearch", "dashvector"} <= types
    # PostgreSQL 内置默认在目录中；Chroma 已剔除
    assert "postgresql" in types
    assert "chroma" not in types


def test_every_type_has_sensitive_rule(svc):
    """每个目录类型都有敏感字段集合（保存拦截/迁移切分的切分轴不能缺）。"""
    for t in svc.list_types():
        assert svc.sensitive_field_names(t["type"]), f"{t['type']} 缺敏感字段声明"


def test_every_type_backed_by_vector_capable_provider(svc):
    """目录类型 ↔ 厂商注册表完备性：每个向量类型都能按别名组在 providers.json
    找到带 vector 能力的厂商——否则凭据建档下拉选不到该厂商、配置绑定无候选。"""
    import json

    from foundation.engine.provider.catalog_service import get_model_catalog_service
    from foundation.engine.provider.credentials import provider_lookup_candidates

    data_path = get_model_catalog_service().data_dir / "providers.json"
    definitions = json.loads(data_path.read_text(encoding="utf-8"))["providers"]

    for t in svc.list_types():
        candidates = provider_lookup_candidates(t["type"])
        backed = next(
            (
                pid
                for pid in candidates
                if pid in definitions and "vector" in (definitions[pid].get("capabilities") or [])
            ),
            None,
        )
        assert backed, (
            f"向量类型 {t['type']} 在 providers.json 中无 vector 能力厂商"
            f"（候选：{candidates}）——请补注册条目，否则凭据库无法为该类型建档"
        )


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
    """字段 schema：name/type/required/sensitive/default + 数值 min/max。"""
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
