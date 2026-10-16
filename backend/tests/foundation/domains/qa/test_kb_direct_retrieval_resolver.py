"""直配检索解析器测试（QA 主链切换的核心口径；manifest + 单表直配）。"""

from __future__ import annotations

import pytest
from sqlalchemy import BigInteger
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.ext.compiler import compiles
from sqlmodel import SQLModel

from foundation.domains.ai_config.models.embedding_config import EmbeddingConfig
from foundation.domains.ai_config.models.graph_store import GraphStore
from foundation.domains.ai_config.models.llm_config import LLMConfig
from foundation.domains.ai_config.models.vector_database import VectorDatabase
from foundation.domains.pipeline.models.collection_metadata import CollectionMetadata
from foundation.domains.pipeline.models.kb_config import KnowledgeBaseConfig
from foundation.domains.pipeline.models.kb_index import KnowledgeIndexRevision
from foundation.domains.pipeline.models.knowledge_base import KnowledgeBase
from foundation.domains.qa.services.kb_direct_retrieval_resolver import (
    KBDirectResolutionError,
    KBDirectRetrievalResolver,
)

pytestmark = pytest.mark.asyncio


@compiles(JSONB, "sqlite")
def _jsonb_sqlite(type_, compiler, **kw):
    return "JSON"


@compiles(BigInteger, "sqlite")
def _bigint_sqlite(type_, compiler, **kw):
    return "INTEGER"


@pytest.fixture
async def session():
    engine = create_async_engine("sqlite+aiosqlite://")
    async with engine.begin() as conn:
        await conn.run_sync(
            lambda sc: SQLModel.metadata.create_all(
                sc,
                tables=[
                    EmbeddingConfig.__table__,
                    LLMConfig.__table__,
                    GraphStore.__table__,
                    VectorDatabase.__table__,
                    CollectionMetadata.__table__,
                    KnowledgeBase.__table__,
                    KnowledgeBaseConfig.__table__,
                    KnowledgeIndexRevision.__table__,
                ],
            )
        )
    async with AsyncSession(engine, expire_on_commit=False) as sess:
        yield sess
    await engine.dispose()


async def _seed(
    session,
    *,
    with_revision: bool,
    graph_enabled: bool = False,
    hybrid_enabled: bool = True,
    primary_state: str = "ready",
):
    embed = EmbeddingConfig(
        provider="Alibaba", provider_display_name="阿里云", model_name="te-v4",
        model_display_name="t", is_local=False, dimensions=[1024],
        model_key="k", deleted_flag=False,
    )
    vdb = VectorDatabase(
        provider="milvus", provider_display_name="Milvus", vector_db_name="Milvus",
        vector_db_display_name="Milvus", engine_type="milvus", hybrid_support="native",
        is_local=True, enable=True, enabled=True, parameters=[], deleted_flag=False,
    )
    graph_store = GraphStore(
        name="neo4j", uri="bolt://x", user="neo4j", is_default=False,
        engine_type="neo4j", enabled=True, deleted_flag=False,
    )
    llm = LLMConfig(
        provider="dashscope", provider_display_name="阿里云百炼", model_name="qwen-plus",
        model_display_name="qwen-plus", model_type="chat", auth_type="api_key",
        supports_reasoning=False, supports_streaming=True, supports_vision=False,
        supports_function=False, is_enabled=True, deleted_flag=False,
    )
    session.add_all([embed, vdb, graph_store, llm])
    await session.flush()
    kb = KnowledgeBase(name="解析测试库", status="ready", settings={}, config_revision=1)
    session.add(kb)
    await session.flush()
    session.add(
        KnowledgeBaseConfig(
            knowledge_base_id=kb.id, config_revision=1,
            embedding_config_id=embed.id, vector_database_id=vdb.id,
            hybrid_enabled=hybrid_enabled,
            graph_enabled=graph_enabled,
            graph_store_id=graph_store.id if graph_enabled else None,
            graph_extract_llm_config_id=llm.id if graph_enabled else None,
            graph_namespace=f"kb_{kb.id}" if graph_enabled else None,
        )
    )
    if with_revision:
        manifest = [
            {
                "role": "primary", "name": f"kb_{kb.id}_r1_primary",
                "dimension": 1024, "metric": "COSINE",
                "state": primary_state, "schema_fingerprint": "f" * 64,
            },
            {
                "role": "graph_aux", "name": f"kb_{kb.id}_r1_graph_aux",
                "dimension": 1024, "metric": "COSINE",
                "state": "ready", "schema_fingerprint": "f" * 64,
            },
        ]
        revision = KnowledgeIndexRevision(
            knowledge_base_id=kb.id, revision=1, state="active",
            config_revision=1, model_bindings_snapshot={}, processing_config_snapshot={},
            index_config_snapshot={}, collection_manifest=manifest,
            compatibility_fingerprint="f" * 64, activated_at=None,
        )
        session.add(revision)
        await session.flush()
        kb.active_index_revision_id = revision.id
    await session.commit()
    return kb.id


async def test_resolve_direct_unit(session):
    kb_id = await _seed(session, with_revision=True, graph_enabled=True)
    unit = await KBDirectRetrievalResolver(session).resolve(kb_id)
    assert unit.collection_name == f"kb_{kb_id}_r1_primary"
    assert unit.collection_names == [f"kb_{kb_id}_r1_graph_aux"]
    assert unit.vector_db_name == "Milvus" and unit.dimension == 1024
    assert unit.embedding_model == "te-v4"
    assert unit.hybrid_support == "native"
    assert unit.graph_store_id is not None and unit.graph_namespace == f"kb_{kb_id}"


async def test_resolve_hybrid_disabled_by_config(session):
    """配置未开启 hybrid_enabled 时能力位为 none（即便向量库原生支持）。"""
    kb_id = await _seed(session, with_revision=True, graph_enabled=False, hybrid_enabled=False)
    unit = await KBDirectRetrievalResolver(session).resolve(kb_id)
    assert unit.hybrid_support == "none"
    assert unit.graph_store_id is None and unit.graph_namespace == ""


async def test_resolve_requires_active_revision(session):
    kb_id = await _seed(session, with_revision=False)
    with pytest.raises(KBDirectResolutionError, match="索引修订"):
        await KBDirectRetrievalResolver(session).resolve(kb_id)


async def test_resolve_requires_ready_primary_in_manifest(session):
    """修订存在但 manifest 主集合未就绪 → 不可解析。"""
    kb_id = await _seed(session, with_revision=True, primary_state="provisioning")
    with pytest.raises(KBDirectResolutionError, match="主 Collection"):
        await KBDirectRetrievalResolver(session).resolve(kb_id)


async def test_resolve_missing_kb(session):
    with pytest.raises(KBDirectResolutionError, match="不存在"):
        await KBDirectRetrievalResolver(session).resolve(999)
