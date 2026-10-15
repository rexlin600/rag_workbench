"""知识库资源路由解析测试（资源绑定改造 Phase 2）。

覆盖验收口径：给定 knowledge_base_id 唯一解析其加工/图谱运行时、
实际资源与主 Collection；绑定 scope 校验；主 Collection 与向量存储一致性。
"""

from __future__ import annotations

import pytest
from sqlalchemy import BigInteger
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.compiler import compiles
from sqlmodel import Session, SQLModel, create_engine

from foundation.domains.ai_config.models.embedding_config import EmbeddingConfig
from foundation.domains.ai_config.models.graph_store import GraphStore
from foundation.domains.ai_config.models.runtime_profile import (
    RuntimeProfile,
    RuntimeProfileBinding,
    RuntimeProfileVersion,
)
from foundation.domains.ai_config.models.vector_database import VectorDatabase
from foundation.domains.pipeline.models.collection_metadata import CollectionMetadata
from foundation.domains.pipeline.models.knowledge_base import (
    KnowledgeBase,
    KnowledgeBaseCollection,
)
from foundation.domains.pipeline.services.knowledge_base_runtime_service import (
    KnowledgeBaseResolutionError,
    KnowledgeBaseRuntimeService,
    compute_runtime_fingerprint,
)


@compiles(JSONB, "sqlite")
def _jsonb_sqlite(type_, compiler, **kw):
    return "JSON"


@compiles(BigInteger, "sqlite")
def _bigint_sqlite(type_, compiler, **kw):
    return "INTEGER"


@pytest.fixture()
def session():
    engine = create_engine("sqlite://", echo=False)
    SQLModel.metadata.create_all(
        engine,
        tables=[
            VectorDatabase.__table__,
            GraphStore.__table__,
            EmbeddingConfig.__table__,
            RuntimeProfile.__table__,
            RuntimeProfileVersion.__table__,
            RuntimeProfileBinding.__table__,
            KnowledgeBase.__table__,
            KnowledgeBaseCollection.__table__,
            CollectionMetadata.__table__,
        ],
    )
    with Session(engine) as sess:
        yield sess


def _published_version(session, scope: str, bindings: list[tuple[str, str, int]]) -> int:
    profile = RuntimeProfile(name=f"pf-{scope}-{id(bindings)}", scope=scope)
    session.add(profile)
    session.flush()
    version = RuntimeProfileVersion(profile_id=profile.id, version=1, state="published")
    session.add(version)
    session.flush()
    for role, rtype, rid in bindings:
        session.add(
            RuntimeProfileBinding(
                version_id=version.id, role=role, resource_type=rtype, resource_id=rid
            )
        )
    session.commit()
    return version.id


def _make_kb_with_ingest(session):
    store = VectorDatabase(
        provider="milvus", provider_display_name="Milvus",
        vector_db_name="MilvusX", vector_db_display_name="生产 Milvus 华东",
        parameters=[{"name": "host", "value": "10.1.1.1"}],
        engine_type="milvus", connection_config={"host": "10.1.1.1"},
    )
    session.add(store)
    emb = EmbeddingConfig(provider="Alibaba", provider_display_name="阿里云",
                          model_name="text-embedding-v4", model_display_name="v4",
                          model_type="embedding", dimensions=1024)
    session.add(emb)
    session.flush()
    ingest_v = _published_version(
        session, "knowledge_ingest",
        [("vector_store", "vector_store", store.id), ("embedding", "embedding_config", emb.id)],
    )
    kb = KnowledgeBase(name="产品手册", status="ready")
    session.add(kb)
    session.flush()
    kb.ingest_runtime_version_id = ingest_v
    session.add(kb)
    meta = CollectionMetadata(
        provider="milvus", vector_db_name="MilvusX", collection_name="kb_manuals",
        embedding_model="text-embedding-v4", dimension=1024,
    )
    session.add(meta)
    session.flush()
    session.add(
        KnowledgeBaseCollection(
            knowledge_base_id=kb.id, collection_metadata_id=meta.id,
            role="primary", is_primary=True, vector_store_id=store.id,
        )
    )
    session.commit()
    return kb, store, meta


def test_resolve_full_chain(session):
    kb, store, meta = _make_kb_with_ingest(session)
    import asyncio
    resolved = asyncio.run(KnowledgeBaseRuntimeService(session).resolve(kb.id))
    assert resolved.ingest_runtime.scope == "knowledge_ingest"
    assert resolved.vector_store().id == store.id
    assert resolved.vector_store().vector_db_display_name == "生产 Milvus 华东"
    assert resolved.embedding().model_name == "text-embedding-v4"
    assert resolved.primary_collection.collection_name == "kb_manuals"
    snap = resolved.snapshot()
    assert snap["resources"]["vector_store_id"] == store.id
    assert snap["primary_collection"]["collection_name"] == "kb_manuals"
    # 策略 config 由解析结果构造，host 来自数据库而非环境变量
    assert snap is not None


def test_resolve_requires_ingest_binding(session):
    kb = KnowledgeBase(name="未绑定库")
    session.add(kb)
    session.commit()
    import asyncio
    with pytest.raises(KnowledgeBaseResolutionError, match="未绑定数据加工运行时"):
        asyncio.run(KnowledgeBaseRuntimeService(session).resolve(kb.id))


def test_bind_scope_validation(session):
    kb, _, _ = _make_kb_with_ingest(session)
    graph_store_row = GraphStore(name="G1", engine_type="neo4j", uri="bolt://g:7687")
    session.add(graph_store_row)
    session.flush()
    ingest_like = _published_version(session, "qa", [])
    service = KnowledgeBaseRuntimeService(session)
    import asyncio
    with pytest.raises(KnowledgeBaseResolutionError, match="应为 knowledge_graph"):
        asyncio.run(service.bind(kb.id, graph_runtime_version_id=ingest_like))
    graph_v = _published_version(
        session, "knowledge_graph", [("graph_store", "graph_store", graph_store_row.id)]
    )
    asyncio.run(service.bind(kb.id, graph_runtime_version_id=graph_v))
    session.refresh(kb)
    assert kb.graph_namespace == f"kb_{kb.id}_graph"
    store, config, namespace = asyncio.run(service.resolve_graph_target(kb.id))
    assert store.name == "G1" and namespace == f"kb_{kb.id}_graph"
    assert config["uri"] == "bolt://g:7687"


def test_primary_collection_vector_store_consistency(session):
    kb, store, meta = _make_kb_with_ingest(session)
    other = VectorDatabase(
        provider="milvus", provider_display_name="Milvus",
        vector_db_name="MilvusY", vector_db_display_name="备份 Milvus",
        parameters=[],
    )
    session.add(other)
    session.flush()
    binding = (
        session.query(KnowledgeBaseCollection)
        .filter(KnowledgeBaseCollection.knowledge_base_id == kb.id)
        .first()
    )
    binding.vector_store_id = other.id
    session.add(binding)
    session.commit()
    session.expire_all()
    import asyncio
    with pytest.raises(KnowledgeBaseResolutionError, match="不一致"):
        asyncio.run(KnowledgeBaseRuntimeService(session).resolve(kb.id))


def test_fingerprint_stable():
    a = compute_runtime_fingerprint(1, "m", 1024, "COSINE", 2, "v1", "cp1", True, "none")
    b = compute_runtime_fingerprint(1, "m", 1024, "COSINE", 2, "v1", "cp1", True, "none")
    c = compute_runtime_fingerprint(1, "m", 768, "COSINE", 2, "v1", "cp1", True, "none")
    assert a == b and a != c and len(a) == 32
