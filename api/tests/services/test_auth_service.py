"""Unit tests for AuthService."""

import hashlib
import pytest
from unittest.mock import AsyncMock, MagicMock, patch, call

from src.services.auth_service import AuthService


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def mock_redis():
    redis = AsyncMock()
    redis.get = AsyncMock(return_value=None)
    redis.setex = AsyncMock()
    redis.delete = AsyncMock()
    return redis


@pytest.fixture
def auth_service(mock_session, mock_redis):
    with patch("src.services.auth_service.get_redis", return_value=mock_redis):
        svc = AuthService(mock_session)
        svc.redis = mock_redis
        return svc


# ---------------------------------------------------------------------------
# get_by_email
# ---------------------------------------------------------------------------

class TestGetByEmail:
    @pytest.mark.asyncio
    async def test_found_returns_user(self, auth_service, mock_session):
        mock_user_obj = MagicMock()
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = mock_user_obj
        mock_session.execute.return_value = mock_result

        result = await auth_service.get_by_email("user@example.com")

        assert result is mock_user_obj
        mock_session.execute.assert_called_once()

    @pytest.mark.asyncio
    async def test_not_found_returns_none(self, auth_service, mock_session):
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        mock_session.execute.return_value = mock_result

        result = await auth_service.get_by_email("nobody@example.com")

        assert result is None


# ---------------------------------------------------------------------------
# get_by_account
# ---------------------------------------------------------------------------

class TestGetByAccount:
    @pytest.mark.asyncio
    async def test_found_returns_user(self, auth_service, mock_session):
        mock_user_obj = MagicMock()
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = mock_user_obj
        mock_session.execute.return_value = mock_result

        result = await auth_service.get_by_account("u_abc12345")

        assert result is mock_user_obj

    @pytest.mark.asyncio
    async def test_not_found_returns_none(self, auth_service, mock_session):
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        mock_session.execute.return_value = mock_result

        result = await auth_service.get_by_account("u_doesnotexist")

        assert result is None


# ---------------------------------------------------------------------------
# register
# ---------------------------------------------------------------------------

class TestRegister:
    @pytest.mark.asyncio
    async def test_success_flushes_and_refreshes(self, auth_service, mock_session):
        """register() must add the user, flush, and refresh."""
        async def _refresh_side_effect(obj):
            obj.id = 42

        mock_session.refresh.side_effect = _refresh_side_effect

        with patch("src.services.auth_service.hash_password", return_value="hashed_pw"):
            user = await auth_service.register("new@example.com", "password123")

        mock_session.add.assert_called_once()
        mock_session.flush.assert_called_once()
        mock_session.refresh.assert_called_once()
        assert user is not None

    @pytest.mark.asyncio
    async def test_generated_user_has_correct_account_prefix(self, auth_service, mock_session):
        """register() must produce an account starting with 'u_'."""
        with patch("src.services.auth_service.hash_password", return_value="hashed"):
            user = await auth_service.register("a@b.com", "pw")

        # The user object passed to session.add is the first positional arg
        added_user = mock_session.add.call_args[0][0]
        assert added_user.account.startswith("u_")

    @pytest.mark.asyncio
    async def test_generated_user_has_nickname_prefix(self, auth_service, mock_session):
        """register() must produce a nickname starting with '用户'."""
        with patch("src.services.auth_service.hash_password", return_value="hashed"):
            await auth_service.register("a@b.com", "pw")

        added_user = mock_session.add.call_args[0][0]
        assert added_user.nickname.startswith("用户")


# ---------------------------------------------------------------------------
# _generate_account / _generate_nickname
# ---------------------------------------------------------------------------

class TestGenerators:
    def test_generate_account_format(self, auth_service):
        account = auth_service._generate_account()
        assert account.startswith("u_")
        assert len(account) == 10  # "u_" + 8 chars

    def test_generate_account_is_lowercase_alnum(self, auth_service):
        for _ in range(20):
            account = auth_service._generate_account()
            suffix = account[2:]
            assert suffix.isalnum()
            assert suffix == suffix.lower()

    def test_generate_nickname_format(self, auth_service):
        nickname = auth_service._generate_nickname()
        assert nickname.startswith("用户")
        digits_part = nickname[2:]  # strip "用户"
        assert digits_part.isdigit()
        assert 1000 <= int(digits_part) <= 9999

    def test_generate_account_uniqueness(self, auth_service):
        accounts = {auth_service._generate_account() for _ in range(50)}
        # Very high probability of getting at least 45 unique values
        assert len(accounts) > 40


# ---------------------------------------------------------------------------
# authenticate
# ---------------------------------------------------------------------------

class TestAuthenticate:
    @pytest.mark.asyncio
    async def test_success_returns_user(self, auth_service, mock_session):
        mock_user_obj = MagicMock()
        mock_user_obj.password_hash = "some_hash"
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = mock_user_obj
        mock_session.execute.return_value = mock_result

        with patch("src.services.auth_service.verify_password", return_value=True):
            result = await auth_service.authenticate("user@example.com", "correct_pw")

        assert result is mock_user_obj

    @pytest.mark.asyncio
    async def test_wrong_password_returns_none(self, auth_service, mock_session):
        mock_user_obj = MagicMock()
        mock_user_obj.password_hash = "some_hash"
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = mock_user_obj
        mock_session.execute.return_value = mock_result

        with patch("src.services.auth_service.verify_password", return_value=False):
            result = await auth_service.authenticate("user@example.com", "wrong_pw")

        assert result is None

    @pytest.mark.asyncio
    async def test_user_not_found_returns_none(self, auth_service, mock_session):
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        mock_session.execute.return_value = mock_result

        with patch("src.services.auth_service.verify_password") as mock_verify:
            result = await auth_service.authenticate("ghost@example.com", "any_pw")

        assert result is None
        mock_verify.assert_not_called()


# ---------------------------------------------------------------------------
# login
# ---------------------------------------------------------------------------

class TestLogin:
    @pytest.mark.asyncio
    async def test_success_returns_token(self, auth_service, mock_redis):
        mock_user_obj = MagicMock()
        mock_user_obj.id = 7

        token = await auth_service.login(mock_user_obj)

        assert isinstance(token, str)
        assert len(token) > 0

    @pytest.mark.asyncio
    async def test_stores_token_in_redis_with_correct_keys(self, auth_service, mock_redis):
        mock_user_obj = MagicMock()
        mock_user_obj.id = 7

        token = await auth_service.login(mock_user_obj)

        # setex must be called twice: user_key and token_key
        assert mock_redis.setex.call_count == 2

        # Collect the key names used in setex calls
        setex_keys = [c[0][0] for c in mock_redis.setex.call_args_list]
        assert any(k.startswith("auth:user:") for k in setex_keys)
        assert any(k.startswith("auth:token:") for k in setex_keys)

    @pytest.mark.asyncio
    async def test_stores_sha256_token_hash_as_redis_key(self, auth_service, mock_redis):
        mock_user_obj = MagicMock()
        mock_user_obj.id = 5

        token = await auth_service.login(mock_user_obj)

        expected_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
        expected_token_key = f"auth:token:{expected_hash}"

        setex_keys = [c[0][0] for c in mock_redis.setex.call_args_list]
        assert expected_token_key in setex_keys

    @pytest.mark.asyncio
    async def test_old_token_deleted_before_storing_new_one(self, auth_service, mock_redis):
        """If a previous token exists for the user, it must be revoked first."""
        old_hash = "oldhash123"
        mock_redis.get.return_value = old_hash

        mock_user_obj = MagicMock()
        mock_user_obj.id = 3

        await auth_service.login(mock_user_obj)

        mock_redis.delete.assert_called_with(f"auth:token:{old_hash}")


# ---------------------------------------------------------------------------
# logout
# ---------------------------------------------------------------------------

class TestLogout:
    @pytest.mark.asyncio
    async def test_success_deletes_both_keys(self, auth_service, mock_redis):
        user_id = 9
        token = "some.jwt.token"
        expected_token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()

        await auth_service.logout(user_id, token)

        assert mock_redis.delete.call_count == 2
        delete_keys = [c[0][0] for c in mock_redis.delete.call_args_list]
        assert f"auth:user:{user_id}" in delete_keys
        assert f"auth:token:{expected_token_hash}" in delete_keys

    @pytest.mark.asyncio
    async def test_uses_sha256_hash_of_token_for_token_key(self, auth_service, mock_redis):
        user_id = 11
        token = "another.test.token"
        expected_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()

        await auth_service.logout(user_id, token)

        delete_keys = [c[0][0] for c in mock_redis.delete.call_args_list]
        assert f"auth:token:{expected_hash}" in delete_keys

    @pytest.mark.asyncio
    async def test_logout_does_not_call_setex(self, auth_service, mock_redis):
        await auth_service.logout(1, "token")
        mock_redis.setex.assert_not_called()
