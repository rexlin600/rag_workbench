"""加工任务资源快照测试（资源绑定改造 Phase 5）。"""

from __future__ import annotations

import pytest
from sqlalchemy import BigInteger
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.compiler import compiles
from sqlmodel import Session, SQLModel, create_engine

from foundation.domains.ai_config.models.embedding_config import EmbeddingConfig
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
from foundation.domains.pipeline.services.pipeline_resource_snapshot import (
    build_runtime_snapshot,
    find_kb_id_by_collection_name_sync,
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


def _seed(session):
    store = VectorDatabase(
        provider="milvus", provider_display_name="Milvus",
        vector_db_name="MilvusS", vector_db_display_name="MilvusS",
        parameters=[{"name": "host", "value": "h1"}],
        connection_config={"host": "h1"},
    )
    session.add(store)
    emb = EmbeddingConfig(provider="Alibaba", provider_display_name="阿里云",
                          model_name="emb-1", model_display_name="emb-1",
                          model_type="embedding", dimensions=1024)
    session.add(emb)
    session.flush()
    profile = RuntimeProfile(name="ingest-seed", scope="knowledge_ingest")
    session.add(profile)
    session.flush()
    version = RuntimeProfileVersion(profile_id=profile.id, version=1, state="published")
    session.add(version)
    session.flush()
    session.add(RuntimeProfileBinding(version_id=version.id, role="vector_store",
                                      resource_type="vector_store", resource_id=store.id))
    session.add(RuntimeProfileBinding(version_id=version.id, role="embedding",
                                      resource_type="embedding_config", resource_id=emb.id))
    kb = KnowledgeBase(name="S-KB", status="ready", ingest_runtime_version_id=version.id)
    session.add(kb)
    session.flush()
    meta = CollectionMetadata(provider="milvus", vector_db_name="MilvusS",
                              collection_name="snap_col", dimension=1024)
    session.add(meta)
    session.flush()
    session.add(KnowledgeBaseCollection(knowledge_base_id=kb.id,
                                        collection_metadata_id=meta.id,
                                        role="primary", is_primary=True,
                                        vector_store_id=store.id))
    session.commit()
    return kb, store, meta


async def test_snapshot_contains_resources(session):
    kb, store, meta = _seed(session)
    snapshot = await build_runtime_snapshot(session, kb.id)
    assert snapshot["resources"]["vector_store_id"] == store.id
    assert snapshot["resources"]["embedding_config_id"] is not None
    assert snapshot["primary_collection"]["collection_name"] == "snap_col"


async def test_snapshot_none_without_kb(session):
    assert await build_runtime_snapshot(session, None) is None


async def test_graph_required_raises(session):
    kb, _, _ = _seed(session)
    from foundation.domains.pipeline.services.knowledge_base_runtime_service import (
        KnowledgeBaseResolutionError,
    )

    with pytest.raises(KnowledgeBaseResolutionError, match="未绑定图谱运行时"):
        await build_runtime_snapshot(session, kb.id, require_graph=True)
