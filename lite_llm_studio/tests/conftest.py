"""
测试公共 fixtures
"""

import pytest
from unittest.mock import AsyncMock, MagicMock


@pytest.fixture
def mock_session():
    """模拟数据库会话（异步）"""
    session = AsyncMock()
    return session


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
