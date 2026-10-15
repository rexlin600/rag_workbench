"""qa 域路由测试基建：sqlite 内存库 + 只挂 qa router 的 FastAPI app。"""

import pytest
import pytest_asyncio
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import BigInteger
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.ext.compiler import compiles
from sqlalchemy import select as _sa_select
from sqlalchemy.pool import StaticPool
from sqlmodel import SQLModel
from sqlmodel.ext.asyncio.session import AsyncSession


# SQLite 不支持 JSONB/BIGINT 主键自增：注册方言级编译兼容（仅 sqlite 方言，
# 生产 postgres 不受影响；当前测试套没有其他 create_all 用户，不会串味）
@compiles(JSONB, "sqlite")
def _jsonb_sqlite(type_, compiler, **kw):
    return "JSON"


@compiles(BigInteger, "sqlite")
def _bigint_sqlite(type_, compiler, **kw):
    return "INTEGER"

import foundation.domains  # noqa: F401  注册全部领域模型（create_all 建表）
from foundation.domains.ai_config.models.llm_config import LLMConfig
from foundation.domains.pipeline.models.collection_metadata import (
    CollectionMetadata,
)
from foundation.domains.qa.models.chat_session import (  # noqa: F401
    ChatMessage,
    ChatSession,
)
from foundation.domains.qa.models.qa_config_defaults import (
    QAConfigDefaults,
)
from foundation.infra.database import get_session
from foundation.utils import app_context_util
from server.bootstrap.errors import register_exception_handlers
from server.routers.qa import router as qa_router

_REQUIRED_TABLES = (
    "qa_chat_sessions",
    "qa_chat_messages",
    "qa_configs",
    "qa_presets",
    "studio_collection_metadata",
    "ai_llm_configs",
    "ai_prompt_templates",
    "ai_rerank_configs",
    "ai_embedding_configs",
    "ai_web_search_configs",
    "ai_vector_databases",
    "ai_graph_stores",
    "knowledge_bases",
    "knowledge_base_collections",
    "knowledge_index_revisions",
    "knowledge_base_model_bindings",
    "knowledge_base_parser_bindings",
    "knowledge_base_processing_configs",
    "knowledge_base_media_configs",
    "knowledge_base_index_configs",
    "knowledge_base_graph_configs",
)


@pytest_asyncio.fixture
async def db_engine():
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        poolclass=StaticPool,
        connect_args={"check_same_thread": False},
    )
    async with engine.begin() as conn:
        tables = [SQLModel.metadata.tables[name] for name in _REQUIRED_TABLES]
        await conn.run_sync(
            lambda sync_conn: SQLModel.metadata.create_all(sync_conn, tables=tables)
        )
    yield engine
    await engine.dispose()


@pytest_asyncio.fixture
async def session_factory(db_engine):
    return async_sessionmaker(db_engine, class_=AsyncSession, expire_on_commit=False)


@pytest_asyncio.fixture
async def db_session(session_factory):
    """与 app 共用同一内存库的会话（断言用）。"""
    async with session_factory() as session:
        yield session


@pytest_asyncio.fixture
async def app(session_factory):
    """只挂 qa router 的 FastAPI app：契约与行为测试共用。"""
    application = FastAPI()
    application.include_router(qa_router)
    register_exception_handlers(application)

    async def _override_get_session():
        async with session_factory() as session:
            try:
                yield session
                if not session.is_active:
                    return
                await session.commit()
            except Exception:
                if session.is_active:
                    await session.rollback()
                raise

    application.dependency_overrides[get_session] = _override_get_session

    # 问答主链持久化走 app_context 工厂：指向同一测试库
    token = app_context_util.session_local_override.set(session_factory)
    yield application
    app_context_util.session_local_override.reset(token)
    application.dependency_overrides.clear()


@pytest_asyncio.fixture
async def client(app):
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as async_client:
        yield async_client


@pytest.fixture
async def seed_active_config(db_session):
    """写入一份激活问答编排配置（含应答 LLM 配置与默认知识库绑定）。"""
    db_session.add(
        QAConfigDefaults(
            name="默认配置",
            answer_llm_config={"llm_config_id": 1, "prompt_template_id": 1},
            fast_llm_config={
                "intent": {"llm_config_id": 1, "prompt_template_id": 2},
                "eval": {"llm_config_id": 1, "prompt_template_id": 3},
                "graph_extract": {},
            },
            retrieval_config={
                "rewrite_scene": {"enabled": True, "llm_config_id": 1, "prompt_template_id": 4}
            },
            rewrite_scene={
                "enabled": True,
                "llm_config_id": 1,
                "prompt_template_id": 4,
            },
            knowledge_base={
                "provider": "Milvus",
                "vector_db_name": "qa_db",
                "collection_name": "qa_docs",
                "embedding_config_id": 1,
            },
            is_active=True,
        )
    )
    db_session.add(
        LLMConfig(
            id=1,
            provider="zhipuai",
            provider_display_name="智谱",
            model_name="glm-4",
            model_display_name="GLM-4",
            supports_reasoning=True,
            is_enabled=True,
        )
    )
    from foundation.domains.ai_config.models.prompt_template import PromptTemplate

    for tpl_id, tpl_type, tpl_code, tpl_body in (
        (1, 1, "seed_answer", "{{context}}\n{{question}}\n{{history}}"),
        (2, 12, "seed_intent", "{{question}}\n{{knowledge_base}}\n{{allowed_intents}}"),
        (3, 20, "seed_ragas", "{{question}}\n{{context}}\n{{answer}}"),
        (4, 2, "seed_rewrite", "{{question}}\n{{history}}"),
    ):
        db_session.add(
            PromptTemplate(
                id=tpl_id,
                template_code=tpl_code,
                template_name=f"种子模板{tpl_id}",
                template_type=tpl_type,
                user_prompt_template=tpl_body,
                is_enabled=True,
            )
        )
    await db_session.commit()


@pytest_asyncio.fixture
async def seed_knowledge_base(db_session, seed_library):
    """资源绑定改造：为 qa_docs Collection 建立完整 KB 绑定链（运行时→KB→主集合）。

    返回 knowledge_base_id；knowledge_base_ids 问答路径按此解析资源单元。
    """
    from foundation.domains.ai_config.models.embedding_config import EmbeddingConfig
    from foundation.domains.ai_config.models.graph_store import GraphStore
    from foundation.domains.ai_config.models.llm_config import LLMConfig
    from foundation.domains.ai_config.models.vector_database import VectorDatabase
    from foundation.domains.pipeline.models.kb_config import KnowledgeBaseModelBinding
    from foundation.domains.pipeline.models.kb_config import KnowledgeBaseGraphConfig
    from foundation.domains.pipeline.models.kb_index import KnowledgeIndexRevision
    from foundation.domains.pipeline.models.knowledge_base import (
        KnowledgeBase,
        KnowledgeBaseCollection,
    )

    store = VectorDatabase(
        provider="Milvus", provider_display_name="Milvus",
        vector_db_name="qa_db", vector_db_display_name="qa_db",
        parameters=[], connection_config={"host": "localhost"}, hybrid_support="native",
    )
    graph_row = GraphStore(name="qa-graph", engine_type="neo4j", uri="bolt://localhost:7687",
                           is_default=False, enabled=True, deleted_flag=False)
    llm = LLMConfig(
        provider="dashscope", provider_display_name="阿里云百炼", model_name="qwen-plus",
        model_display_name="qwen-plus", model_type="chat", auth_type="api_key",
        supports_reasoning=False, supports_streaming=True, supports_vision=False,
        supports_function=False, is_enabled=True, deleted_flag=False,
    )
    embed = EmbeddingConfig(
        provider="ZhipuAI", provider_display_name="智谱", model_name="embedding-2",
        model_display_name="embedding-2", is_local=False, dimensions=[1024],
        model_key="ZhipuAI/embedding-2", deleted_flag=False,
    )
    db_session.add(store)
    db_session.add(graph_row)
    db_session.add(llm)
    db_session.add(embed)
    await db_session.flush()
    meta = (await db_session.execute(
        _sa_select(CollectionMetadata).where(CollectionMetadata.collection_name == "qa_docs")
    )).scalars().first()
    kb = KnowledgeBase(name="问答测试库", status="ready")
    db_session.add(kb)
    await db_session.flush()
    revision = KnowledgeIndexRevision(
        knowledge_base_id=kb.id, revision=1, state="active", config_revision=1,
        model_bindings_snapshot={}, processing_config_snapshot={},
        index_config_snapshot={}, compatibility_fingerprint="f" * 64,
    )
    db_session.add(revision)
    await db_session.flush()
    kb.active_index_revision_id = revision.id
    db_session.add(
        KnowledgeBaseModelBinding(
            knowledge_base_id=kb.id, role="embedding", embedding_config_id=embed.id
        )
    )
    db_session.add(
        KnowledgeBaseGraphConfig(
            knowledge_base_id=kb.id, enabled=True, graph_store_id=graph_row.id,
            graph_extract_llm_config_id=llm.id, namespace=f"kb_{kb.id}",
        )
    )
    db_session.add(
        KnowledgeBaseCollection(
            knowledge_base_id=kb.id, collection_metadata_id=meta.id,
            index_revision_id=revision.id,
            physical_collection_name="qa_docs",
            vector_store_id=store.id, dimension=1024, distance_metric="COSINE",
            schema_snapshot={}, schema_fingerprint="f" * 64,
            state="ready", role="primary", is_primary=True,
        )
    )
    await db_session.commit()
    return kb.id


@pytest.fixture
async def seed_library(db_session):
    """写入一条知识库元数据（studio_collection_metadata），返回可用 library_id=1。"""
    db_session.add(
        CollectionMetadata(
            provider="Milvus",
            vector_db_name="qa_db",
            collection_name="qa_docs",
            embedding_provider="ZhipuAI",
            embedding_model="embedding-2",
            dimension=1024,
        )
    )
    await db_session.commit()
