"""model_management 域路由测试共享基建。

- SQLite 内存库：仅建本域五张配置表；JSONB 列在 SQLite DDL 中降级为 JSON、
  BigInteger 主键降级为 INTEGER（保留自增），均只影响测试进程的编译期；
- app 只挂 model_management 域 router + 全局异常处理器；
- ``get_session`` 依赖覆盖到测试会话（服务层自带 commit）。
"""

from __future__ import annotations

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import BigInteger
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.ext.compiler import compiles
from sqlmodel import SQLModel
from sqlmodel.ext.asyncio.session import AsyncSession

import foundation.domains.ai_config.models  # noqa: F401  触发模型包聚合注册
from foundation.domains.ai_config.models.credential import Credential
from foundation.domains.ai_config.models.embedding_config import EmbeddingConfig
from foundation.domains.ai_config.models.file_storage import FileStorage
from foundation.domains.ai_config.models.graph_store import GraphStore
from foundation.domains.ai_config.models.llm_config import LLMConfig
from foundation.domains.ai_config.models.llm_task import LLMTask
from foundation.domains.ai_config.models.media_model import MediaModelConfig
from foundation.domains.ai_config.models.model_catalog import ModelCatalog
from foundation.domains.ai_config.models.parsing_engine import ParsingEngine
from foundation.domains.ai_config.models.prompt_template import PromptTemplate
from foundation.domains.ai_config.models.provider_profile import ProviderProfile
from foundation.domains.ai_config.models.rerank_config import RerankConfig
from foundation.domains.ai_config.models.vector_database import VectorDatabase
from foundation.domains.ai_config.models.web_search_config import WebSearchConfig
from foundation.domains.qa.models.qa_config_defaults import QAConfigDefaults
from foundation.domains.qa.models.qa_preset import QaPreset
from foundation.infra.database import get_session
from server.bootstrap.errors import register_exception_handlers
from server.routers.model_management import router as model_management_router


@compiles(JSONB, "sqlite")
def _jsonb_sqlite(type_, compiler, **kw):
    return "JSON"


@compiles(BigInteger, "sqlite")
def _bigint_sqlite(type_, compiler, **kw):
    return "INTEGER"


_DOMAIN_TABLES = [
    LLMConfig.__table__,
    EmbeddingConfig.__table__,
    GraphStore.__table__,
    RerankConfig.__table__,
    VectorDatabase.__table__,
    WebSearchConfig.__table__,
    FileStorage.__table__,
    MediaModelConfig.__table__,
    ParsingEngine.__table__,
    Credential.__table__,
    ModelCatalog.__table__,
    ProviderProfile.__table__,
    PromptTemplate.__table__,
    # 任务模型（/llm-tasks，阶段 6a）
    LLMTask.__table__,
    # 模型禁用引用扫描（model_reference_service）查这两张业务表
    QAConfigDefaults.__table__,
    QaPreset.__table__,
]


@pytest.fixture
async def db_session():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(
            lambda sync_conn: SQLModel.metadata.create_all(
                sync_conn, tables=_DOMAIN_TABLES
            )
        )
    session_local = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with session_local() as session:
        yield session
    await engine.dispose()


@pytest.fixture
async def client(db_session):
    app = FastAPI()
    app.include_router(model_management_router)
    register_exception_handlers(app)

    async def _override_session():
        yield db_session

    app.dependency_overrides[get_session] = _override_session
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as http:
        yield http


@pytest.fixture
def contract_app() -> FastAPI:
    """契约测试专用 app：只挂域 router + 异常处理器（不接数据库）。"""
    app = FastAPI()
    app.include_router(model_management_router)
    register_exception_handlers(app)
    return app
