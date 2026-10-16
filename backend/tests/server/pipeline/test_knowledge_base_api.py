"""知识库路由行为测试（Weknora 直配口径：轻量创建 + 摘要 + 业务编辑）。

运行时端点（GET /{kb_id}/runtime、POST /{kb_id}/graph-runtime）与
/runtime-profiles 全组已随 RuntimeProfile 三表下线删除；正式创建与配置
读写由 /knowledge-bases/direct、/{kb_id}/config 承担（见
test_kb_config_api.py）。摘要主 Collection 取 active 修订
collection_manifest；chunk_count 扫 document_versions.index_states。
"""

from __future__ import annotations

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
from foundation.domains.ai_config.models.file_storage import FileStorage
from foundation.domains.ai_config.models.vector_database import VectorDatabase
from foundation.domains.pipeline.models.collection_metadata import CollectionMetadata
from foundation.domains.pipeline.models.kb_config import KnowledgeBaseConfig
from foundation.domains.pipeline.models.kb_index import KnowledgeIndexRevision
from foundation.domains.pipeline.models.knowledge_base import KnowledgeBase
from foundation.domains.pipeline.models.knowledge_document import (
    DocumentVersion,
    KnowledgeDocument,
)
from foundation.domains.pipeline.models.pipeline_artifact import PipelineArtifact
from foundation.infra.database import get_session
from server.bootstrap.errors import register_exception_handlers
from server.routers.pipeline.knowledge_base_router import router as kb_router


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
                    VectorDatabase.__table__,
                    EmbeddingConfig.__table__,
                    FileStorage.__table__,
                    CollectionMetadata.__table__,
                    KnowledgeBase.__table__,
                    KnowledgeBaseConfig.__table__,
                    KnowledgeIndexRevision.__table__,
                    KnowledgeDocument.__table__,
                    DocumentVersion.__table__,
                    PipelineArtifact.__table__,
                ],
            )
        )
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    app = FastAPI()
    app.include_router(kb_router)
    register_exception_handlers(app)

    async def _override():
        async with factory() as session:
            yield session

    app.dependency_overrides[get_session] = _override
    app.state.session_factory = factory
    yield app
    await engine.dispose()


@pytest_asyncio.fixture
async def client(app):
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


@pytest_asyncio.fixture
async def seeded(app):
    """直配口径种子：KB + 单表配置 + active 修订 manifest 主集合 + 文档版本索引态。"""
    async with app.state.session_factory() as session:
        return await _seed_direct(session)


async def _seed_direct(session) -> dict:
    embed = EmbeddingConfig(
        provider="Alibaba", provider_display_name="阿里云", model_name="te-v4",
        model_display_name="te-v4", is_local=False, dimensions=[1024],
        model_key="k", deleted_flag=False,
    )
    store = VectorDatabase(
        provider="Milvus", provider_display_name="Milvus", vector_db_name="qa_db",
        vector_db_display_name="qa_db", engine_type="milvus", hybrid_support="native",
        is_local=True, enable=True, enabled=True, parameters=[], deleted_flag=False,
    )
    session.add_all([embed, store])
    await session.flush()
    kb = KnowledgeBase(name="种子库", status="ready")
    session.add(kb)
    await session.flush()
    session.add(
        KnowledgeBaseConfig(
            knowledge_base_id=kb.id, config_revision=1,
            embedding_config_id=embed.id, vector_database_id=store.id,
            distance_metric="COSINE",
        )
    )
    revision = KnowledgeIndexRevision(
        knowledge_base_id=kb.id, revision=1, state="active", config_revision=1,
        model_bindings_snapshot={}, processing_config_snapshot={},
        index_config_snapshot={},
        collection_manifest=[
            {
                "role": "primary", "name": "seed_docs", "dimension": 1024,
                "metric": "COSINE", "state": "ready",
                "schema_fingerprint": "f" * 64,
            }
        ],
        compatibility_fingerprint="f" * 64,
    )
    session.add(revision)
    await session.flush()
    kb.active_index_revision_id = revision.id

    # 文档 + 版本索引态：chunk_count 聚合按 index_states[str(rev_id)] 求和
    doc = KnowledgeDocument(knowledge_base_id=kb.id, title="种子文档")
    session.add(doc)
    await session.flush()
    version = DocumentVersion(
        document_id=doc.id, version_no=1, content_hash="a" * 64,
        mime_type="text/plain", bytes=16,
        index_states={
            str(revision.id): {"query_state": "queryable", "chunk_count": 7}
        },
    )
    session.add(version)
    await session.flush()
    doc.current_version_id = version.id
    await session.commit()
    return {"kb_id": kb.id}


async def test_light_create_returns_draft(client, seeded):
    resp = await client.post(
        "/knowledge-bases", json={"name": "轻量库", "description": "d", "kb_type": "rag"}
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["status"] == "draft"
    assert body["kb_type"] == "rag"
    assert body["active_index_revision_id"] is None


async def test_list_and_get_with_direct_summary(client, seeded):
    resp = await client.get("/knowledge-bases")
    assert resp.status_code == 200
    body = resp.json()
    assert body["page"] == 1 and body["size"] == 12
    items = body["items"]
    target = next(i for i in items if i["id"] == seeded["kb_id"])
    assert target["primary_collection"]["collection_name"] == "seed_docs"
    assert target["primary_collection"]["dimension"] == 1024
    assert target["vector_store_name"] == "qa_db"
    assert target["embedding_model"] == "te-v4"
    assert target["document_count"] == 1
    assert target["chunk_count"] == 7

    detail = await client.get(f"/knowledge-bases/{seeded['kb_id']}")
    assert detail.status_code == 200
    assert detail.json()["active_index_revision_id"] is not None


async def test_list_knowledge_bases_filters_and_pages(client, seeded):
    await client.post("/knowledge-bases", json={"name": "待配置资料", "kb_type": "rag"})
    resp = await client.get("/knowledge-bases", params={"page": 1, "size": 1, "status": "draft"})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["total"] == 1 and body["items"][0]["name"] == "待配置资料"


async def test_patch_business_fields(client, seeded):
    resp = await client.patch(
        f"/knowledge-bases/{seeded['kb_id']}", json={"name": "改名库", "description": "新描述"}
    )
    assert resp.status_code == 200
    assert resp.json()["name"] == "改名库"


async def test_get_missing_kb_404(client, seeded):
    assert (await client.get("/knowledge-bases/999")).status_code == 404


async def test_runtime_endpoints_removed(client, seeded):
    """旧运行时端点已下线：404（路由不存在）。"""
    assert (await client.get(f"/knowledge-bases/{seeded['kb_id']}/runtime")).status_code == 404
    assert (
        await client.post(
            f"/knowledge-bases/{seeded['kb_id']}/graph-runtime", json={"graph_runtime_version_id": 1}
        )
    ).status_code == 404
