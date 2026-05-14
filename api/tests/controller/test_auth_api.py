"""
Tests for the authentication API endpoints defined in src/controller/auth_api.py.

Covers:
    POST /api/v1/auth/register
    POST /api/v1/auth/login
    POST /api/v1/auth/logout
    PUT  /api/v1/auth/profile
"""
import pytest
from unittest.mock import AsyncMock, MagicMock, patch


# ---------------------------------------------------------------------------
# Helper: build a minimal UserInfo-compatible mock so model_validate works
# ---------------------------------------------------------------------------

def _make_user_mock(
    id=1,
    account="testuser",
    role="admin",
    nickname="Test",
    email="test@example.com",
    avatar_url=None,
    created_at=None,
    updated_at=None,
):
    """Return a MagicMock whose attributes satisfy UserInfo.model_validate."""
    user = MagicMock()
    user.id = id
    user.account = account
    user.role = role
    user.nickname = nickname
    user.email = email
    user.avatar_url = avatar_url
    user.created_at = created_at
    user.updated_at = updated_at
    user.deleted_flag = False
    return user


# ===========================================================================
# POST /api/v1/auth/register
# ===========================================================================

class TestRegister:
    def test_register_success(self, client):
        """New email: register creates user, login returns token — 200."""
        user_mock = _make_user_mock()

        with patch("src.controller.auth_api.AuthService") as MockAuthSvc:
            svc = AsyncMock()
            MockAuthSvc.return_value = svc

            svc.get_by_email.return_value = None          # email not taken
            svc.register.return_value = user_mock
            svc.login.return_value = "token123"

            response = client.post(
                "/api/v1/auth/register",
                json={"email": "new@example.com", "password": "secret123"},
            )

        assert response.status_code == 200
        data = response.json()
        assert data["access_token"] == "token123"
        assert data["user"]["id"] == 1
        assert data["user"]["account"] == "testuser"

    def test_register_email_already_exists(self, client):
        """Existing email: service returns existing user — 400."""
        existing_user = _make_user_mock(email="exists@example.com")

        with patch("src.controller.auth_api.AuthService") as MockAuthSvc:
            svc = AsyncMock()
            MockAuthSvc.return_value = svc

            svc.get_by_email.return_value = existing_user  # email taken

            response = client.post(
                "/api/v1/auth/register",
                json={"email": "exists@example.com", "password": "secret123"},
            )

        assert response.status_code == 400
        assert "already exists" in response.json()["detail"].lower()

    def test_register_invalid_payload_missing_email(self, client):
        """Malformed request body — 422 (validation error)."""
        response = client.post(
            "/api/v1/auth/register",
            json={"password": "secret123"},
        )
        assert response.status_code == 422

    def test_register_invalid_payload_short_password(self, client):
        """Password shorter than 6 chars — 422."""
        response = client.post(
            "/api/v1/auth/register",
            json={"email": "a@b.com", "password": "abc"},
        )
        assert response.status_code == 422


# ===========================================================================
# POST /api/v1/auth/login
# ===========================================================================

class TestLogin:
    def test_login_success(self, client):
        """Valid credentials: authenticate returns user, login returns token — 200."""
        user_mock = _make_user_mock()

        with patch("src.controller.auth_api.AuthService") as MockAuthSvc:
            svc = AsyncMock()
            MockAuthSvc.return_value = svc

            svc.authenticate.return_value = user_mock
            svc.login.return_value = "token123"

            response = client.post(
                "/api/v1/auth/login",
                json={"email": "test@example.com", "password": "secret123"},
            )

        assert response.status_code == 200
        data = response.json()
        assert data["access_token"] == "token123"
        assert data["token_type"] == "bearer"
        assert data["user"]["email"] == "test@example.com"

    def test_login_invalid_credentials(self, client):
        """authenticate returns None — 401."""
        with patch("src.controller.auth_api.AuthService") as MockAuthSvc:
            svc = AsyncMock()
            MockAuthSvc.return_value = svc

            svc.authenticate.return_value = None

            response = client.post(
                "/api/v1/auth/login",
                json={"email": "bad@example.com", "password": "wrongpass"},
            )

        assert response.status_code == 401
        assert "invalid" in response.json()["detail"].lower()

    def test_login_missing_email(self, client):
        """No email field — 422."""
        response = client.post(
            "/api/v1/auth/login",
            json={"password": "secret123"},
        )
        assert response.status_code == 422


# ===========================================================================
# POST /api/v1/auth/logout
# ===========================================================================

class TestLogout:
    def test_logout_success(self, client, mock_user):
        """Valid Bearer token in header and user set by middleware — 200."""
        with patch("src.controller.auth_api.AuthService") as MockAuthSvc:
            svc = AsyncMock()
            MockAuthSvc.return_value = svc

            svc.logout.return_value = None

            response = client.post(
                "/api/v1/auth/logout",
                headers={"Authorization": "Bearer validtoken"},
            )

        assert response.status_code == 200
        assert response.json() == {"success": True}

    def test_logout_missing_bearer_token(self, client):
        """No Authorization header — endpoint raises 401 before reaching service."""
        with patch("src.controller.auth_api.AuthService") as MockAuthSvc:
            svc = AsyncMock()
            MockAuthSvc.return_value = svc

            response = client.post(
                "/api/v1/auth/logout",
                headers={},
            )

        assert response.status_code == 401

    def test_logout_malformed_token(self, client):
        """Authorization header present but not starting with 'Bearer ' — 401."""
        with patch("src.controller.auth_api.AuthService") as MockAuthSvc:
            svc = AsyncMock()
            MockAuthSvc.return_value = svc

            response = client.post(
                "/api/v1/auth/logout",
                headers={"Authorization": "Token somevalue"},
            )

        assert response.status_code == 401


# ===========================================================================
# PUT /api/v1/auth/profile
# ===========================================================================

class TestUpdateProfile:
    def test_update_profile_nickname_success(self, client, mock_user, mock_session):
        """Update nickname only — no account conflict check needed — 200."""
        # mock_user.account stays "testuser"; payload.account matches existing
        mock_user.account = "testuser"
        mock_user.nickname = "Test"

        with patch("src.controller.auth_api.AuthService") as MockAuthSvc:
            svc = AsyncMock()
            MockAuthSvc.return_value = svc

            response = client.put(
                "/api/v1/auth/profile",
                json={"nickname": "NewNickname"},
                headers={"Authorization": "Bearer validtoken"},
            )

        assert response.status_code == 200
        # session.flush and session.refresh should have been called
        mock_session.flush.assert_called_once()
        mock_session.refresh.assert_called_once_with(mock_user)

    def test_update_profile_same_account_no_conflict_check(self, client, mock_user, mock_session):
        """Account field is same as existing — no get_by_account call — 200."""
        mock_user.account = "testuser"

        with patch("src.controller.auth_api.AuthService") as MockAuthSvc:
            svc = AsyncMock()
            MockAuthSvc.return_value = svc
            # get_by_account should NOT be called when account is unchanged
            svc.get_by_account.return_value = None

            response = client.put(
                "/api/v1/auth/profile",
                json={"account": "testuser"},
                headers={"Authorization": "Bearer validtoken"},
            )

        assert response.status_code == 200
        svc.get_by_account.assert_not_called()

    def test_update_profile_account_conflict(self, client, mock_user):
        """New account already taken by a different user — 400."""
        mock_user.account = "testuser"
        mock_user.id = 1

        conflicting_user = _make_user_mock(id=99, account="taken")

        with patch("src.controller.auth_api.AuthService") as MockAuthSvc:
            svc = AsyncMock()
            MockAuthSvc.return_value = svc

            svc.get_by_account.return_value = conflicting_user  # id=99 != user.id=1

            response = client.put(
                "/api/v1/auth/profile",
                json={"account": "taken"},
                headers={"Authorization": "Bearer validtoken"},
            )

        assert response.status_code == 400
        assert "already exists" in response.json()["detail"].lower()

    def test_update_profile_new_account_available(self, client, mock_user, mock_session):
        """New account not taken — profile updated — 200."""
        mock_user.account = "testuser"
        mock_user.id = 1

        with patch("src.controller.auth_api.AuthService") as MockAuthSvc:
            svc = AsyncMock()
            MockAuthSvc.return_value = svc

            svc.get_by_account.return_value = None  # no conflict

            response = client.put(
                "/api/v1/auth/profile",
                json={"account": "newaccount"},
                headers={"Authorization": "Bearer validtoken"},
            )

        assert response.status_code == 200
        svc.get_by_account.assert_called_once_with("newaccount")

    def test_update_profile_with_password(self, client, mock_user, mock_session):
        """Password update: hash_password called, flush/refresh invoked — 200."""
        with patch("src.controller.auth_api.AuthService") as MockAuthSvc:
            svc = AsyncMock()
            MockAuthSvc.return_value = svc

            with patch("src.controller.auth_api.hash_password", return_value="hashed!") as mock_hash:
                response = client.put(
                    "/api/v1/auth/profile",
                    json={"password": "newpassword123"},
                    headers={"Authorization": "Bearer validtoken"},
                )

        assert response.status_code == 200
        mock_hash.assert_called_once_with("newpassword123")
        assert mock_user.password_hash == "hashed!"

    def test_update_profile_empty_nickname_becomes_none(self, client, mock_user, mock_session):
        """Whitespace-only nickname stripped to empty string becomes None."""
        with patch("src.controller.auth_api.AuthService") as MockAuthSvc:
            svc = AsyncMock()
            MockAuthSvc.return_value = svc

            response = client.put(
                "/api/v1/auth/profile",
                json={"nickname": "   "},
                headers={"Authorization": "Bearer validtoken"},
            )

        assert response.status_code == 200
        assert mock_user.nickname is None
