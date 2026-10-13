"""eval 域路由测试共享基建。

- SQLite 内存库：建本域四张表 + judge 解析依赖的三张配置表（LLM 配置 /
  提示词模板 / 问答编排默认配置）；JSONB 列在 SQLite DDL 中降级为 JSON、
  BigInteger 主键降级为 INTEGER（保留自增），均只影响测试进程的编译期；
- app 只挂 eval 域 router + 全局异常处理器；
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

from foundation.domains.ai_config.models.llm_config import LLMConfig
from foundation.domains.ai_config.models.prompt_template import PromptTemplate
from foundation.domains.eval.models.eval_run import EvalRun, EvalRunItem
from foundation.domains.eval.models.eval_set import EvalSet, EvalSetItem
from foundation.domains.qa.models.qa_config_defaults import QAConfigDefaults
from foundation.infra.database import get_session
from server.routers.eval import router as eval_router
from server.bootstrap.errors import register_exception_handlers


@compiles(JSONB, "sqlite")
def _jsonb_sqlite(type_, compiler, **kw):
    return "JSON"


@compiles(BigInteger, "sqlite")
def _bigint_sqlite(type_, compiler, **kw):
    return "INTEGER"


_DOMAIN_TABLES = [
    EvalSet.__table__,
    EvalSetItem.__table__,
    EvalRun.__table__,
    EvalRunItem.__table__,
    LLMConfig.__table__,
    PromptTemplate.__table__,
    QAConfigDefaults.__table__,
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
    app.include_router(eval_router)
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
    app.include_router(eval_router)
    register_exception_handlers(app)
    return app


async def seed_judge_config(session: AsyncSession) -> tuple[int, int]:
    """配置「问答编排 → 评测 LLM」分区（resolve_judge_config 的唯一事实源）。

    返回 (llm_config_id, prompt_template_id)。
    """
    llm = LLMConfig(
        provider="alibaba",
        provider_display_name="阿里云百炼",
        model_name="qwen-max",
        model_display_name="Qwen Max（评测专用）",
        is_enabled=True,
    )
    template = PromptTemplate(
        template_code="ragas_eval_test_v1",
        template_name="RAGAS评测测试模板",
        template_type=20,
        user_prompt_template="{{question}}\n{{context}}\n{{answer}}",
        variables={},
        is_enabled=True,
    )
    session.add(llm)
    session.add(template)
    await session.commit()
    await session.refresh(llm)
    await session.refresh(template)
    session.add(
        QAConfigDefaults(
            name="默认配置",
            fast_llm_config={
                "eval": {
                    "llm_config_id": llm.id,
                    "llm_parameters": {"temperature": 0.1},
                    "prompt_template_id": template.id,
                }
            },
            is_active=True,
        )
    )
    await session.commit()
    return llm.id, template.id
