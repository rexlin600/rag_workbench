"""
Controller-level fixtures: TestClient with mocked DB and auth.
"""
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient


class CompatTestClient(TestClient):
    """Compatibility shim for older tests that pass JSON to DELETE requests."""

    def delete(self, url, **kwargs):
        if "json" in kwargs:
            return self.request("DELETE", url, **kwargs)
        return super().delete(url, **kwargs)


@pytest.fixture
def client(mock_session, mock_user):
    """
    Synchronous TestClient with:
      - DB session dependency overridden to yield mock_session
      - AuthMiddleware.dispatch patched to inject mock_user into request.state
    """
    from src.core.database import get_session
    from src.main import app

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

    from src.core.database import get_session
    from src.main import app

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
