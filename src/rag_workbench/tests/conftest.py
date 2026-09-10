from rag_workbench.models.embedding_config import EmbeddingConfig  # noqa: F401
from rag_workbench.models.llm_config import LLMConfig  # noqa: F401
from rag_workbench.models.user import User  # noqa: F401
from rag_workbench.models.vector_database import VectorDatabase  # noqa: F401
from rag_workbench.models.web_search_config import WebSearchConfig  # noqa: F401
import pytest
import fakeredis.aioredis
from unittest.mock import AsyncMock, MagicMock
from sqlmodel import SQLModel
from sqlmodel.ext.asyncio.session import AsyncSession
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.orm import sessionmaker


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
