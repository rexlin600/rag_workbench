"""运行时方案模型与解析器测试（资源绑定改造 Phase 1）。

覆盖：VectorStoreRuntimeResolver / GraphStoreRuntimeResolver 的禁用拒绝与 config 构造
（RuntimeProfileResolver 已随三表下线删除）。
"""

from __future__ import annotations

from datetime import datetime

import asyncio

import pytest
from sqlmodel import Session, SQLModel, create_engine

from foundation.domains.ai_config.models.graph_store import GraphStore
from foundation.domains.ai_config.models.vector_database import VectorDatabase
from foundation.domains.ai_config.services.runtime_resolver import (
    GraphStoreRuntimeResolver,
    RuntimeResolutionError,
    VectorStoreRuntimeResolver,
)


@pytest.fixture()
def session():
    # 只建本测试涉及的表；sqlite 编译期降级：JSONB→JSON、BigInteger 主键→INTEGER
    # （保留自增），与 tests/server/model_management/conftest.py 同一口径。
    from sqlalchemy import BigInteger
    from sqlalchemy.dialects.postgresql import JSONB
    from sqlalchemy.ext.compiler import compiles

    @compiles(JSONB, "sqlite")
    def _jsonb_sqlite(type_, compiler, **kw):
        return "JSON"

    @compiles(BigInteger, "sqlite")
    def _bigint_sqlite(type_, compiler, **kw):
        return "INTEGER"

    engine = create_engine("sqlite://", echo=False)
    SQLModel.metadata.create_all(
        engine,
        tables=[
            VectorDatabase.__table__,
            GraphStore.__table__,
        ],
    )
    with Session(engine) as sess:
        yield sess


def _make_profile(session: Session, *, state: str = "published", scope: str = "knowledge_ingest") -> RuntimeProfileVersion:
    profile = RuntimeProfile(name=f"方案-{state}-{scope}", scope=scope)
    session.add(profile)
    session.flush()
    version = RuntimeProfileVersion(
        profile_id=profile.id, version=1, state=state, settings={"top_k": 5}
    )
    session.add(version)
    session.flush()
    profile.current_version_id = version.id
    session.commit()
    return version





def test_vector_store_disabled_rejected(session):
    store = VectorDatabase(
        provider="milvus", provider_display_name="Milvus",
        vector_db_name="MilvusC", vector_db_display_name="MilvusC",
        parameters=[], enabled=False,
    )
    session.add(store)
    session.commit()
    with pytest.raises(RuntimeResolutionError, match="已禁用"):
        asyncio.run(VectorStoreRuntimeResolver.resolve(session, store.id))


def test_vector_store_capability_assert(session):
    store = VectorDatabase(
        provider="milvus", provider_display_name="Milvus",
        vector_db_name="MilvusD", vector_db_display_name="MilvusD",
        parameters=[], hybrid_support="none", capabilities={"filter": True},
    )
    session.add(store)
    session.commit()
    VectorStoreRuntimeResolver.assert_capabilities(store, ["filter"])
    with pytest.raises(RuntimeResolutionError, match="缺少能力"):
        VectorStoreRuntimeResolver.assert_capabilities(store, ["hybrid"])
    store2 = VectorDatabase(
        provider="milvus", provider_display_name="Milvus",
        vector_db_name="MilvusE", vector_db_display_name="MilvusE",
        parameters=[], hybrid_support="native",
    )
    VectorStoreRuntimeResolver.assert_capabilities(store2, ["hybrid"])


def test_graph_store_resolver(session):
    store = GraphStore(
        name="生产 Neo4j 主集群", engine_type="neo4j",
        uri="bolt://g:7687", user="neo4j", database="kb",
        password_cipher="not-a-real-cipher",
        connection_config={"database": "kb"},
    )
    session.add(store)
    session.commit()
    resolved = asyncio.run(GraphStoreRuntimeResolver.resolve(session, store.id))
    assert resolved.name == "生产 Neo4j 主集群"
    cfg = GraphStoreRuntimeResolver.build_config(resolved)
    assert cfg["uri"] == "bolt://g:7687"
    assert cfg["user"] == "neo4j"
    assert "password" not in cfg  # 伪密文解密失败→不注入空密码键，策略层回退空串
    assert GraphStoreRuntimeResolver.engine_type(resolved) == "neo4j"


def test_graph_store_missing_uri_rejected_by_strategy(session):
    store = GraphStore(name="no-uri", engine_type="neo4j", uri="")
    session.add(store)
    session.commit()
    from foundation.engine.provider.graph.factory import GraphStorageFactory

    cfg = GraphStoreRuntimeResolver.build_config(store)
    storage = GraphStorageFactory.get_storage("neo4j", cfg)
    with pytest.raises(ValueError, match="不再回退环境变量"):
        storage._resolve_auth()


def test_vector_factory_no_env_merge():
    from foundation.engine.provider.vector.collection.factory import CollectionStrategyFactory

    CollectionStrategyFactory._strategies = None
    strategy = CollectionStrategyFactory.get_strategy("milvus", {"host": "db-only-host"})
    assert strategy.config["host"] == "db-only-host"
    with pytest.raises(ValueError, match="不支持的向量数据库"):
        CollectionStrategyFactory.get_strategy("Unknown", {})
    CollectionStrategyFactory._strategies = None
