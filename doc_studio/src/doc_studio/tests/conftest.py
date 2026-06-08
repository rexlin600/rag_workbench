"""
测试公共 fixtures
"""

import pytest
import fakeredis.aioredis
from unittest.mock import AsyncMock, MagicMock
from sqlmodel import SQLModel
from sqlmodel.ext.asyncio.session import AsyncSession
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.orm import sessionmaker


@pytest.fixture
def mock_session():
    """模拟数据库会话（异步）"""
    session = AsyncMock()
    return session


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
def mock_embedding():
    m = AsyncMock()
    m.embed = AsyncMock(return_value=[0.1] * 1536)
    m.embed_batch = AsyncMock(return_value=[[0.1] * 1536])
    return m


@pytest.fixture
def sample_llm_config_dict():
    """示例 LLM 配置字典"""
    return {
        "provider": "alibaba",
        "model_name": "qwen-max",
        "display_name": "Qwen Max",
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "api_key": "test-api-key",
        "is_enabled": True,
        "parameters": [],
    }


@pytest.fixture
def sample_embedding_model_dict():
    """示例嵌入模型配置字典"""
    return {
        "provider": "alibaba_cloud",
        "model_name": "text-embedding-v2",
        "display_name": "Text Embedding V2",
        "dimensions": [1536],
        "max_input_length": 2048,
        "is_local": False,
        "is_enabled": True,
    }


@pytest.fixture
def sample_rerank_config_dict():
    """示例 Rerank 配置字典"""
    return {
        "provider": "Alibaba",
        "model_name": "gte-rerank",
        "display_name": "GTE Rerank",
        "is_local": False,
        "is_enabled": True,
    }
