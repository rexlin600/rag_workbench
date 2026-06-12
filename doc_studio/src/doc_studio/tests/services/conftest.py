"""
services 测试公共 fixtures
不依赖 fakeredis，所有外部依赖均 Mock
"""

from unittest.mock import AsyncMock, MagicMock

import pytest


@pytest.fixture
def mock_session():
    """模拟异步数据库会话"""
    return AsyncMock()


@pytest.fixture
def mock_sync_session():
    """模拟同步数据库会话"""
    return MagicMock()
