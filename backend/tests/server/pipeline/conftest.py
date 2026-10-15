"""pipeline 域行为测试基建：双引擎 sqlite（异步路由会话 + 同步登记表/任务表会话）。"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import pytest_asyncio
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import create_engine
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.orm import sessionmaker
from sqlmodel import SQLModel
from sqlmodel.ext.asyncio.session import AsyncSession

from foundation.domains.ai_config.models.vector_database import VectorDatabase
from foundation.domains.pipeline.models.chunking_strategy import ChunkingStrategy
from foundation.domains.pipeline.models.collection_metadata import CollectionMetadata
from foundation.domains.pipeline.models.document_loader import DocumentLoader
from foundation.domains.pipeline.models.pipeline_artifact import PipelineArtifact
from foundation.domains.pipeline.models.pipeline_job import PipelineJob as JobRow
from foundation.infra.database import get_session
from server.bootstrap.errors import register_exception_handlers
from server.routers.pipeline import router as pipeline_router

# sqlite 编译期降级（与 tests/server/model_management/conftest.py 同口径）：
# JSONB→JSON、BigInteger 主键→INTEGER（保留自增）。模块级注册，保证任何
# 建表顺序下都生效。
from sqlalchemy import BigInteger as _BigInteger  # noqa: E402
from sqlalchemy.dialects.postgresql import JSONB as _JSONB  # noqa: E402
from sqlalchemy.ext.compiler import compiles as _compiles  # noqa: E402


@_compiles(_JSONB, "sqlite")
def _jsonb_sqlite(type_, compiler, **kw):
    return "JSON"


@_compiles(_BigInteger, "sqlite")
def _bigint_sqlite(type_, compiler, **kw):
    return "INTEGER"


_TABLES = [
    JobRow.__table__,
    PipelineArtifact.__table__,
    DocumentLoader.__table__,
    ChunkingStrategy.__table__,
    VectorDatabase.__table__,
    CollectionMetadata.__table__,
]


@pytest.fixture
def bound_kb(sync_db):
    """资源绑定改造：为 jobs 测试准备「collection_name=lib1 → 知识库」的合法绑定链。

    返回 knowledge_base_id；graph/store 类任务提交按此反查资源快照，
    反查失败报错（不再回退默认资源）。
    """
    from foundation.domains.ai_config.models.embedding_config import EmbeddingConfig
    from foundation.domains.ai_config.models.graph_store import GraphStore
    from foundation.domains.ai_config.models.llm_config import LLMConfig
    from foundation.domains.pipeline.models.kb_config import (
        KnowledgeBaseGraphConfig,
        KnowledgeBaseIndexConfig,
        KnowledgeBaseModelBinding,
    )
    from foundation.domains.pipeline.models.kb_index import KnowledgeIndexRevision
    from foundation.domains.pipeline.models.knowledge_base import (
        KnowledgeBase,
        KnowledgeBaseCollection,
    )

    engine = sync_db.get_bind()
    SQLModel.metadata.create_all(engine, tables=[GraphStore.__table__])

    engine = sync_db.get_bind()
    SQLModel.metadata.create_all(
        engine,
        tables=[
            LLMConfig.__table__,
            VectorDatabase.__table__,
            EmbeddingConfig.__table__,
            KnowledgeBase.__table__,
            KnowledgeBaseCollection.__table__,
            KnowledgeIndexRevision.__table__,
            KnowledgeBaseModelBinding.__table__,
            KnowledgeBaseIndexConfig.__table__,
            KnowledgeBaseGraphConfig.__table__,
        ],
    )
    store = VectorDatabase(
        provider="milvus", provider_display_name="Milvus",
        vector_db_name="Milvus", vector_db_display_name="Milvus",
        parameters=[], connection_config={"host": "localhost"},
    )
    emb = EmbeddingConfig(provider="Alibaba", provider_display_name="阿里云",
                          model_name="emb-test", model_display_name="emb-test",
                          is_local=False, dimensions=1024, model_key="k",
                          deleted_flag=False)
    llm = LLMConfig(
        provider="dashscope", provider_display_name="阿里云百炼", model_name="qwen-plus",
        model_display_name="qwen-plus", model_type="chat", auth_type="api_key",
        supports_reasoning=False, supports_streaming=True, supports_vision=False,
        supports_function=False, is_enabled=True, deleted_flag=False,
    )
    graph_row = GraphStore(name="G-test", engine_type="neo4j", uri="bolt://localhost:7687",
                           is_default=False, enabled=True, deleted_flag=False)
    sync_db.add_all([store, emb, llm, graph_row])
    sync_db.flush()
    kb = KnowledgeBase(name="测试库", status="ready")
    sync_db.add(kb)
    sync_db.flush()
    revision = KnowledgeIndexRevision(
        knowledge_base_id=kb.id, revision=1, state="active", config_revision=1,
        model_bindings_snapshot={}, processing_config_snapshot={},
        index_config_snapshot={}, compatibility_fingerprint="f" * 64,
    )
    sync_db.add(revision)
    sync_db.flush()
    kb.active_index_revision_id = revision.id
    sync_db.add(
        KnowledgeBaseModelBinding(
            knowledge_base_id=kb.id, role="embedding", embedding_config_id=emb.id
        )
    )
    sync_db.add(
        KnowledgeBaseIndexConfig(
            knowledge_base_id=kb.id, vector_database_id=store.id
        )
    )
    sync_db.add(
        KnowledgeBaseGraphConfig(
            knowledge_base_id=kb.id, enabled=True, graph_store_id=graph_row.id,
            graph_extract_llm_config_id=llm.id, namespace=f"kb_{kb.id}",
        )
    )
    meta = CollectionMetadata(provider="milvus", vector_db_name="Milvus",
                              collection_name="lib1", dimension=1024)
    sync_db.add(meta)
    sync_db.flush()
    sync_db.add(KnowledgeBaseCollection(knowledge_base_id=kb.id,
                                        collection_metadata_id=meta.id,
                                        index_revision_id=revision.id,
                                        physical_collection_name="lib1",
                                        role="primary", is_primary=True,
                                        vector_store_id=store.id,
                                        dimension=1024, distance_metric="COSINE",
                                        schema_snapshot={}, schema_fingerprint="f" * 64,
                                        state="ready"))
    sync_db.commit()
    return kb.id


@pytest.fixture
def sync_db(monkeypatch, tmp_path):
    """同步 sqlite（任务表 + 登记表 + 配置表）；get_sync_db 替换为会话工厂"""
    engine = create_engine(
        f"sqlite:///{tmp_path / 'pipeline.db'}",
        connect_args={"check_same_thread": False},
    )
    SQLModel.metadata.create_all(engine, tables=_TABLES)
    factory = sessionmaker(bind=engine)
    monkeypatch.setattr("foundation.infra.database.get_sync_db", factory)
    session = factory()
    yield session
    session.close()
    engine.dispose()


@pytest.fixture
async def async_engine_url(sync_db, tmp_path):
    """异步 sqlite 与同步同一文件（路由 get_session 用）"""
    url = f"sqlite+aiosqlite:///{tmp_path / 'pipeline.db'}"
    engine = create_async_engine(url)
    yield engine
    await engine.dispose()


@pytest_asyncio.fixture
async def app(sync_db, async_engine_url, monkeypatch):
    """只挂 pipeline 域路由 + 统一异常处理器的测试 app"""
    from sqlalchemy.ext.asyncio import async_sessionmaker

    async_session_local = async_sessionmaker(
        async_engine_url, class_=AsyncSession, expire_on_commit=False
    )

    async def _get_session():
        async with async_session_local() as session:
            yield session

    app = FastAPI()
    app.include_router(pipeline_router, prefix="/api/v1")
    register_exception_handlers(app)
    app.dependency_overrides[get_session] = _get_session

    # 后台 runner 替换为可控假实现（不发真实加载/嵌入请求）
    def _fake_runner(manager, job):
        manager.publish(job.id, {"type": "done", "summary": "ok"})

    monkeypatch.setattr(
        "foundation.domains.pipeline.services.pipeline_job_runners.run_pipeline_job",
        _fake_runner,
    )
    yield app


@pytest_asyncio.fixture
async def client(app):
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


@pytest.fixture
def manager(sync_db, monkeypatch):
    """本地 PipelineJobManager 实例（不走全局单例）"""
    from foundation.domains.pipeline.services.pipeline_job_manager import (
        PipelineJobManager,
    )

    mgr = PipelineJobManager(max_workers=2)
    # 注意：包 __init__ 的 `router as pipeline_job_router` 会遮蔽同名子模块属性，
    # 必须从 sys.modules 取真实模块对象
    import sys

    job_router_module = sys.modules["server.routers.pipeline.pipeline_job_router"]
    monkeypatch.setattr(job_router_module, "get_pipeline_job_manager", lambda: mgr)
    yield mgr
    mgr.shutdown()


def write_artifact_file(
    directory: Path, file_stem: str, rows: list[dict], metadata: dict
) -> Path:
    """写一个产物 JSONL（首行 metadata，其后数据行），返回文件路径"""
    path = directory / f"{file_stem}.jsonl"
    with open(path, "w", encoding="utf-8") as f:
        f.write(json.dumps({"type": "metadata", **metadata}, ensure_ascii=False) + "\n")
        f.writelines(json.dumps({"type": "document", **row}, ensure_ascii=False) + "\n" for row in rows)
    return path
