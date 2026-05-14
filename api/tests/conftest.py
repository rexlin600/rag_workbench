"""
pytest configuration: set required environment variables BEFORE any src.* import
to prevent src.core.config from raising RuntimeError due to missing .env.
"""
import os
import sys
from pathlib import Path
from types import SimpleNamespace

# Set env vars BEFORE any src.* import
os.environ.setdefault("JWT_SECRET_KEY", "test-only-not-real")
os.environ.setdefault("AUTH_EXEMPT_PATHS", "/health,/docs")
os.environ.setdefault("ROLE_USER_API_WHITELIST", "/api/v1/document-qa/*")

project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient


class CompatTestClient(TestClient):
    """Compatibility shim for older tests that pass JSON to DELETE requests."""

    def delete(self, url, **kwargs):
        if "json" in kwargs:
            return self.request("DELETE", url, **kwargs)
        return super().delete(url, **kwargs)


_SHARED_TEST_USER = SimpleNamespace()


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
    # Convenience: default scalar result
    session.execute.return_value.scalar_one_or_none.return_value = None
    return session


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


@pytest.fixture
def client(mock_session, mock_user):
    """
    Synchronous TestClient with:
      - DB session dependency overridden to yield mock_session
      - AuthMiddleware.dispatch patched to inject mock_user into request.state
    """
    from src.main import app
    from src.core.database import get_session

    async def _override_get_session():
        yield mock_session

    app.dependency_overrides[get_session] = _override_get_session

    async def _mock_dispatch(self, request, call_next):
        request.state.user = mock_user
        return await call_next(request)

    with patch(
        "src.core.auth_middleware.AuthMiddleware.dispatch",
        new=_mock_dispatch,
    ):
        with CompatTestClient(app, raise_server_exceptions=False) as c:
            yield c

    app.dependency_overrides.clear()


@pytest.fixture
def client_user_role(mock_session, mock_user):
    """
    Same as ``client`` but mock_user.role is set to "user".
    """
    mock_user.role = "user"

    from src.main import app
    from src.core.database import get_session

    async def _override_get_session():
        yield mock_session

    app.dependency_overrides[get_session] = _override_get_session

    async def _mock_dispatch(self, request, call_next):
        request.state.user = mock_user
        return await call_next(request)

    with patch(
        "src.core.auth_middleware.AuthMiddleware.dispatch",
        new=_mock_dispatch,
    ):
        with CompatTestClient(app, raise_server_exceptions=False) as c:
            yield c

    app.dependency_overrides.clear()
