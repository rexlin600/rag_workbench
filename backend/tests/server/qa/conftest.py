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
    "ai_llm_configs",
    "ai_prompt_templates",
    "ai_rerank_configs",
    "ai_embedding_configs",
    "ai_web_search_configs",
    "ai_vector_databases",
    "ai_graph_stores",
    "knowledge_bases",
    "knowledge_index_revisions",
    "knowledge_base_configs",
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


@pytest.fixture(autouse=True)
def _clear_qa_config_cache():
    """resolve_active 的模块级 TTL 缓存跨测试共享（进程级单例），逐测清空防串味：
    前测缓存的激活配置会让后测「无配置 → 503 预检」类用例假通过。"""
    from foundation.domains.qa.services.qa_config_resolver import (
        invalidate_qa_config_cache,
    )

    invalidate_qa_config_cache()
    yield
    invalidate_qa_config_cache()


@pytest.fixture
async def seed_active_config(db_session):
    """写入一份激活问答编排配置（含应答 LLM 配置与默认知识库绑定）。"""
    db_session.add(
        QAConfigDefaults(
            name="默认配置",
            answer_llm_config={"llm_config_id": 1, "prompt_template_id": 1},
            fast_llm_config={
                # 阶段 6a：eval / graph_extract / prompt_optimize 已迁 ai_llm_tasks
                "intent": {"llm_config_id": 1, "prompt_template_id": 2},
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


async def _seed_kb_for_collection(
    db_session,
    *,
    collection_name: str,
    provider: str = "Milvus",
    vector_db_name: str = "qa_db",
    dimension: int = 1024,
) -> int:
    """为物理集合建立完整 KB 归属链（vdb → KB → active 修订 manifest → 直配 cfg）。

    阶段 4（kb_collection_metadata 退役）：libraries 解析按 manifest 归属
    取维度/嵌入/能力位，种子不再写登记行。同一 (provider, db) 的向量库
    实例与嵌入配置复用已有行（唯一约束）。返回 knowledge_base_id。
    """
    from foundation.domains.ai_config.models.embedding_config import EmbeddingConfig
    from foundation.domains.ai_config.models.vector_database import VectorDatabase
    from foundation.domains.pipeline.models.kb_config import KnowledgeBaseConfig
    from foundation.domains.pipeline.models.kb_index import KnowledgeIndexRevision
    from foundation.domains.pipeline.models.knowledge_base import KnowledgeBase

    store = (
        await db_session.execute(
            _sa_select(VectorDatabase).where(
                VectorDatabase.provider == provider,
                VectorDatabase.vector_db_name == vector_db_name,
            )
        )
    ).scalars().first()
    if store is None:
        store = VectorDatabase(
            provider=provider, provider_display_name=provider,
            vector_db_name=vector_db_name, vector_db_display_name=vector_db_name,
            parameters=[], connection_config={"host": "localhost"},
            hybrid_support="native",
        )
        db_session.add(store)
        await db_session.flush()
    embed = (
        await db_session.execute(
            _sa_select(EmbeddingConfig).where(
                EmbeddingConfig.provider == "ZhipuAI",
                EmbeddingConfig.model_name == "embedding-2",
            )
        )
    ).scalars().first()
    if embed is None:
        embed = EmbeddingConfig(
            provider="ZhipuAI", provider_display_name="智谱", model_name="embedding-2",
            model_display_name="embedding-2", is_local=False, dimensions=[dimension],
            model_key="ZhipuAI/embedding-2", deleted_flag=False,
        )
        db_session.add(embed)
        await db_session.flush()
    kb = KnowledgeBase(name=f"问答测试库-{collection_name}", status="ready")
    db_session.add(kb)
    await db_session.flush()
    revision = KnowledgeIndexRevision(
        knowledge_base_id=kb.id, revision=1, state="active", config_revision=1,
        model_bindings_snapshot={}, processing_config_snapshot={},
        index_config_snapshot={}, compatibility_fingerprint="f" * 64,
        collection_manifest=[{
            "role": "primary", "name": collection_name, "dimension": dimension,
            "metric": "COSINE", "state": "ready", "schema_fingerprint": "f" * 64,
        }],
    )
    db_session.add(revision)
    await db_session.flush()
    kb.active_index_revision_id = revision.id
    db_session.add(
        KnowledgeBaseConfig(
            knowledge_base_id=kb.id,
            embedding_config_id=embed.id,
            vector_database_id=store.id,
        )
    )
    await db_session.commit()
    return kb.id


@pytest_asyncio.fixture
async def seed_knowledge_base(db_session, seed_library):
    """资源绑定改造：在 seed_library 建立的 KB 上补图谱绑定链。

    返回 knowledge_base_id；knowledge_base_ids 问答路径按此解析资源单元。
    """
    from foundation.domains.ai_config.models.graph_store import GraphStore
    from foundation.domains.ai_config.models.llm_config import LLMConfig
    from foundation.domains.pipeline.models.kb_config import KnowledgeBaseConfig

    kb_id = seed_library
    graph_row = GraphStore(name="qa-graph", engine_type="neo4j", uri="bolt://localhost:7687",
                           is_default=False, enabled=True, deleted_flag=False)
    llm = LLMConfig(
        provider="dashscope", provider_display_name="阿里云百炼", model_name="qwen-plus",
        model_display_name="qwen-plus", model_type="chat", auth_type="api_key",
        supports_reasoning=False, supports_streaming=True, supports_vision=False,
        supports_function=False, is_enabled=True, deleted_flag=False,
    )
    db_session.add_all([graph_row, llm])
    await db_session.flush()
    cfg = await KnowledgeBaseConfig.get_for_kb(db_session, kb_id)
    cfg.graph_enabled = True
    cfg.graph_store_id = graph_row.id
    cfg.graph_extract_llm_config_id = llm.id
    cfg.graph_namespace = f"kb_{kb_id}"
    await db_session.commit()
    return kb_id


@pytest.fixture
async def seed_library(db_session):
    """为 qa_docs Collection 建立 KB 归属链（阶段 4 起替代 kb_collection_metadata 种子行）。

    返回 knowledge_base_id；libraries 组合标识 Milvus::qa_db::qa_docs 按此解析。
    """
    return await _seed_kb_for_collection(db_session, collection_name="qa_docs")
