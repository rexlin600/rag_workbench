"""知识库 / 运行时方案路由行为测试（资源绑定改造 Phase 4）。"""

from __future__ import annotations

import pytest
import pytest_asyncio
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import BigInteger
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.pool import StaticPool
from sqlmodel import SQLModel
from sqlmodel.ext.asyncio.session import AsyncSession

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
from foundation.domains.pipeline.models.pipeline_artifact import PipelineArtifact
from foundation.infra.database import get_session
from server.bootstrap.errors import register_exception_handlers
from server.routers.pipeline.knowledge_base_router import router as kb_router
from server.routers.pipeline.runtime_profile_router import router as rp_router


@compiles(JSONB, "sqlite")
def _jsonb_sqlite(type_, compiler, **kw):
    return "JSON"


@compiles(BigInteger, "sqlite")
def _bigint_sqlite(type_, compiler, **kw):
    return "INTEGER"


@pytest_asyncio.fixture
async def app():
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:", poolclass=StaticPool,
        connect_args={"check_same_thread": False},
    )
    async with engine.begin() as conn:
        await conn.run_sync(
            lambda sync: SQLModel.metadata.create_all(
                sync,
                tables=[
                    VectorDatabase.__table__, EmbeddingConfig.__table__,
                    RuntimeProfile.__table__, RuntimeProfileVersion.__table__,
                    RuntimeProfileBinding.__table__,
                    KnowledgeBase.__table__, KnowledgeBaseCollection.__table__,
                    CollectionMetadata.__table__,
                    PipelineArtifact.__table__,
                ],
            )
        )
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async def _get_session():
        async with factory() as session:
            yield session

    app = FastAPI()
    app.include_router(kb_router, prefix="/api/v1")
    app.include_router(rp_router, prefix="/api/v1")
    register_exception_handlers(app)
    app.dependency_overrides[get_session] = _get_session
    yield app
    await engine.dispose()


@pytest_asyncio.fixture
async def client(app):
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


@pytest_asyncio.fixture
async def seeded(app):
    """直接经 session 写入：向量实例、嵌入配置、已发布 ingest 版本、一个 Collection。"""
    from foundation.infra.database import get_session as _gs

    # 取 app 覆盖的会话工厂：dependency_overrides 存的是 async generator 函数
    agen = app.dependency_overrides[get_session]
    session = None
    aiter = agen()
    try:
        session = await aiter.__anext__()
        store = VectorDatabase(
            provider="milvus", provider_display_name="Milvus",
            vector_db_name="Milvus", vector_db_display_name="生产 Milvus",
            parameters=[], connection_config={"host": "h"}, hybrid_support="native",
        )
        session.add(store)
        emb = EmbeddingConfig(provider="Alibaba", provider_display_name="阿里云",
                              model_name="emb-1", model_display_name="Emb1",
                              model_type="embedding", dimensions=1024)
        session.add(emb)
        await session.flush()
        profile = RuntimeProfile(name="P-ingest", scope="knowledge_ingest")
        session.add(profile)
        await session.flush()
        version = RuntimeProfileVersion(profile_id=profile.id, version=1, state="draft")
        session.add(version)
        await session.flush()
        session.add(RuntimeProfileBinding(version_id=version.id, role="vector_store",
                                          resource_type="vector_store", resource_id=store.id))
        session.add(RuntimeProfileBinding(version_id=version.id, role="embedding",
                                          resource_type="embedding_config", resource_id=emb.id))
        meta = CollectionMetadata(provider="milvus", vector_db_name="Milvus",
                                  collection_name="col-a", dimension=1024)
        session.add(meta)
        await session.commit()
        await session.refresh(version)
        await session.refresh(profile)
        return {"version_id": version.id, "profile_id": profile.id}
    finally:
        await aiter.aclose()


@pytest.mark.asyncio
async def test_publish_then_create_kb_with_recommendation(client, seeded):
    # 发布草稿
    resp = await client.post(f"/api/v1/runtime-profiles/versions/{seeded['version_id']}/publish", json={})
    assert resp.status_code == 200, resp.text
    assert resp.json()["state"] == "published"

    # 工作区推荐创建（不带 ingest_runtime_version_id）
    resp = await client.post("/api/v1/knowledge-bases", json={"name": "手册库"})
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["ingest_runtime_version_id"] == seeded["version_id"]
    assert body["ingest_vector_store_name"] == "生产 Milvus"
    assert body["ingest_embedding_model"] == "Emb1"
    assert body["runtime_fingerprint"]

    # 列表
    resp = await client.get("/api/v1/knowledge-bases")
    assert resp.status_code == 200
    assert any(kb["name"] == "手册库" for kb in resp.json())


@pytest.mark.asyncio
async def test_create_kb_without_any_published_version_422(client, seeded):
    resp = await client.post("/api/v1/knowledge-bases", json={"name": "孤儿库"})
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_published_version_immutable_and_republish_deprecates(client, seeded):
    resp = await client.post(f"/api/v1/runtime-profiles/versions/{seeded['version_id']}/publish", json={})
    assert resp.status_code == 200
    # 重复发布 → 409
    resp = await client.post(f"/api/v1/runtime-profiles/versions/{seeded['version_id']}/publish", json={})
    assert resp.status_code == 409

    # 复制为草稿 → 修改绑定 → 再发布：旧版本转 deprecated
    resp = await client.post(
        f"/api/v1/runtime-profiles/{seeded['profile_id']}/versions",
        json={"copy_from_version_id": seeded["version_id"]},
    )
    assert resp.status_code == 201, resp.text
    draft = resp.json()
    assert draft["state"] == "draft"
    assert {b["role"] for b in draft["bindings"]} == {"vector_store", "embedding"}

    resp = await client.post(f"/api/v1/runtime-profiles/versions/{draft['id']}/publish", json={})
    assert resp.status_code == 200
    resp = await client.get(f"/api/v1/runtime-profiles/versions/{seeded['version_id']}")
    assert resp.json()["state"] == "deprecated"


@pytest.mark.asyncio
async def test_invalid_role_rejected_on_publish(client, seeded):
    resp = await client.post(
        f"/api/v1/runtime-profiles/{seeded['profile_id']}/versions",
        json={"bindings": [{"role": "graph_store", "resource_type": "graph_store", "resource_id": 1}]},
    )
    assert resp.status_code == 422


def _artifact(session, stage, artifact_id, doc_id, *, kb_id=None, item_count=0, status="completed"):
    row = PipelineArtifact(
        stage=stage, artifact_id=artifact_id, doc_id=doc_id, doc_name=f"{doc_id}.txt",
        kb_id=kb_id, item_count=item_count, status=status,
    )
    session.add(row)
    return row


@pytest.mark.asyncio
async def test_kb_document_and_chunk_counts_are_kb_scoped(app, client, seeded):
    """精确口径：文档/分块计数按 kb_id 归属过滤，其他 KB 与无归属产物不计入；
    分块数取每文档最新完成切块产物的 item_count 汇总（重切块不重复累计）。"""
    # 取覆盖会话工厂直接写入 KB 与产物
    agen = app.dependency_overrides[get_session]
    aiter = agen()
    try:
        session = await aiter.__anext__()
        kb1 = KnowledgeBase(name="库一")
        kb2 = KnowledgeBase(name="库二")
        session.add(kb1)
        session.add(kb2)
        await session.flush()

        # doc-a（kb1）：load + 两次 chunk（重切块，旧 5 块 / 新 12 块）+ embed
        _artifact(session, "load", "a-load", "doc-a", kb_id=kb1.id)
        _artifact(session, "chunk", "a-chunk-old", "doc-a", kb_id=kb1.id, item_count=5)
        _artifact(session, "chunk", "a-chunk-new", "doc-a", kb_id=kb1.id, item_count=12)
        _artifact(session, "embed", "a-embed", "doc-a", kb_id=kb1.id, item_count=12)
        # doc-b（kb1）：仅 load（未切块）
        _artifact(session, "load", "b-load", "doc-b", kb_id=kb1.id)
        # doc-c（kb2）：完整链路
        _artifact(session, "load", "c-load", "doc-c", kb_id=kb2.id)
        _artifact(session, "chunk", "c-chunk", "doc-c", kb_id=kb2.id, item_count=7)
        # doc-d：无归属（历史产物）
        _artifact(session, "load", "d-load", "doc-d", item_count=0)
        # graph_index 伪 doc 行：即使带 kb_id 也不计入文档数
        _artifact(session, "graph_index", "g-idx", "g1_graphrag_index", kb_id=kb1.id, item_count=99)
        await session.commit()
        kb1_id, kb2_id = kb1.id, kb2.id
    finally:
        await aiter.aclose()

    resp = await client.get(f"/api/v1/knowledge-bases/{kb1_id}")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["document_count"] == 2  # doc-a + doc-b（伪 doc 行、其他库、无归属均不计）
    assert body["chunk_count"] == 12  # doc-a 最新切块 12（旧 5 块不累计），doc-b 未切块

    resp = await client.get(f"/api/v1/knowledge-bases/{kb2_id}")
    body = resp.json()
    assert body["document_count"] == 1
    assert body["chunk_count"] == 7

    # 列表页同一口径
    resp = await client.get("/api/v1/knowledge-bases")
    by_name = {kb["name"]: kb for kb in resp.json()}
    assert by_name["库一"]["chunk_count"] == 12
    assert by_name["库二"]["chunk_count"] == 7
