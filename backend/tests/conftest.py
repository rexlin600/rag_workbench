# 测试运行目录默认落到临时目录，避免写入用户目录（CI/沙箱不可写）：
# 必须在 import foundation（进而 import runtime_paths_util）之前设置。
import os as _os
import tempfile as _tempfile
from pathlib import Path as _Path

_rt_root = _Path(_tempfile.mkdtemp(prefix="ragwb-test-"))
_os.environ.setdefault("RAGWB_DATA_DIR", str(_rt_root / "data"))
_os.environ.setdefault("RAGWB_CACHE_DIR", str(_rt_root / "cache"))
_os.environ.setdefault("RAGWB_LOG_DIR", str(_rt_root / "logs"))

from unittest.mock import AsyncMock, MagicMock

import fakeredis.aioredis
import pytest
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.orm import sessionmaker
from sqlmodel import SQLModel
from sqlmodel.ext.asyncio.session import AsyncSession

from foundation.domains.ai_config.models.embedding_config import EmbeddingConfig  # noqa: F401
from foundation.domains.ai_config.models.llm_config import LLMConfig  # noqa: F401
from foundation.domains.ai_config.models.vector_database import VectorDatabase  # noqa: F401
from foundation.domains.ai_config.models.web_search_config import WebSearchConfig  # noqa: F401

# sqlite 测试库类型降级：包级 __init__ 会注册全部模型（含 JSONB 列），
# create_all 需把 PG 专属类型映射为 sqlite 可编译形态（同 server/pipeline/conftest）
from sqlalchemy import BigInteger as _BigInteger
from sqlalchemy.dialects.postgresql import JSONB as _JSONB
from sqlalchemy.ext.compiler import compiles as _compiles


@_compiles(_JSONB, "sqlite")
def _jsonb_sqlite(type_, compiler, **kw):  # noqa: ARG001
    return "JSON"


@_compiles(_BigInteger, "sqlite")
def _bigint_sqlite(type_, compiler, **kw):  # noqa: ARG001
    return "INTEGER"


@pytest.fixture
async def async_session():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(SQLModel.metadata.create_all)
    async_session_local = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with async_session_local() as session:
        yield session
    await engine.dispose()


@pytest.fixture
def fake_redis():
    return fakeredis.aioredis.FakeRedis()


@pytest.fixture
def mock_llm():
    m = AsyncMock()
    m.ainvoke = AsyncMock(return_value=MagicMock(content="mock response"))
    return m


@pytest.fixture
def mock_embedding():
    m = AsyncMock()
    m.embed = AsyncMock(return_value=[0.1] * 1536)
    m.embed_batch = AsyncMock(return_value=[[0.1] * 1536])
    return m
