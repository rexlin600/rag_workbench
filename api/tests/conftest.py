"""
pytest configuration: set required environment variables BEFORE any src.* import
to prevent src.core.config from raising RuntimeError due to missing .env.
"""
import asyncio
import os
import sys
import warnings
from pathlib import Path
from types import SimpleNamespace

# Set env vars BEFORE any src.* import
os.environ.setdefault("TESTING", "true")
os.environ.setdefault("JWT_SECRET_KEY", "test-only-not-real")
os.environ.setdefault("AUTH_EXEMPT_PATHS", "/health,/docs")
os.environ.setdefault("ROLE_USER_API_WHITELIST", "/api/v1/document-qa/*")

project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from unittest.mock import AsyncMock, MagicMock

import pytest

warnings.filterwarnings(
    "ignore",
    message=r"coroutine 'Connection\._cancel' was never awaited",
    category=RuntimeWarning,
)
warnings.filterwarnings(
    "ignore",
    message=r"Exception ignored in: <coroutine object Connection\._cancel.*",
    category=pytest.PytestUnraisableExceptionWarning,
)

_original_warn_unawaited_coroutine = getattr(warnings, "_warn_unawaited_coroutine", None)


def _suppress_asyncpg_cancel_warning(coro):
    qualname = getattr(coro, "__qualname__", "")
    if qualname == "Connection._cancel":
        return
    if _original_warn_unawaited_coroutine is not None:
        return _original_warn_unawaited_coroutine(coro)


if _original_warn_unawaited_coroutine is not None:
    warnings._warn_unawaited_coroutine = _suppress_asyncpg_cancel_warning


@pytest.fixture
def mock_session():
    """AsyncSession mock with all relevant async/sync methods."""
    session = MagicMock()
    session.execute = AsyncMock()
    session.commit = AsyncMock()
    session.rollback = AsyncMock()
    session.flush = AsyncMock()
    session.close = AsyncMock()
    session.refresh = AsyncMock()
    session.add = MagicMock()
    session.delete = AsyncMock()
    # Convenience: default scalar result
    session.execute.return_value.scalar_one_or_none.return_value = None
    return session


_SHARED_TEST_USER = SimpleNamespace()


@pytest.fixture
def mock_user():
    """A mock user object that looks like an admin User model."""
    _SHARED_TEST_USER.id = 1
    _SHARED_TEST_USER.email = "test@example.com"
    _SHARED_TEST_USER.account = "testuser"
    _SHARED_TEST_USER.nickname = "Test"
    _SHARED_TEST_USER.role = "admin"
    _SHARED_TEST_USER.avatar_url = None
    _SHARED_TEST_USER.created_at = None
    _SHARED_TEST_USER.updated_at = None
    _SHARED_TEST_USER.deleted_flag = False
    _SHARED_TEST_USER.password_hash = None
    return _SHARED_TEST_USER


@pytest.fixture(scope="session", autouse=True)
def cleanup_database_engines():
    yield

    from src.core.database import close_database, close_sync_database

    asyncio.run(close_database())
    close_sync_database()
