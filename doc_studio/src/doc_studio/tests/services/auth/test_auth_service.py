"""doc_studio AuthService 单元测试"""
import hashlib
from typing import Optional
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import fakeredis.aioredis

from models.user import User
from services.auth.auth_service import AuthService


def _make_mock_session():
    session = AsyncMock()
    session.add = MagicMock()
    session.flush = AsyncMock()
    session.refresh = AsyncMock()
    session.commit = AsyncMock()
    session.rollback = AsyncMock()
    return session


def _make_user(user_id: int = 1, email: str = "test@example.com", password_hash: str = "hashed") -> User:
    user = User(
        id=user_id,
        account="u_testacct",
        password_hash=password_hash,
        nickname="用户1234",
        email=email,
        role="user",
        deleted_flag=False,
    )
    return user


@pytest.fixture
def fake_redis():
    return fakeredis.aioredis.FakeRedis()


@pytest.fixture
def mock_session():
    return _make_mock_session()


@pytest.fixture
def auth_service(mock_session, fake_redis):
    with patch("services.auth.auth_service.get_redis", return_value=fake_redis):
        svc = AuthService(mock_session)
    return svc


class TestGetByEmail:
    async def test_get_by_email_found(self, auth_service, mock_session):
        """get_by_email 找到用户时返回 User 对象"""
        user = _make_user()
        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = user
        mock_session.execute = AsyncMock(return_value=result_mock)

        result = await auth_service.get_by_email("test@example.com")

        assert result is user

    async def test_get_by_email_not_found(self, auth_service, mock_session):
        """get_by_email 用户不存在时返回 None"""
        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = None
        mock_session.execute = AsyncMock(return_value=result_mock)

        result = await auth_service.get_by_email("notexist@example.com")

        assert result is None


class TestGetByAccount:
    async def test_get_by_account_found(self, auth_service, mock_session):
        """get_by_account 找到用户时返回 User 对象"""
        user = _make_user()
        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = user
        mock_session.execute = AsyncMock(return_value=result_mock)

        result = await auth_service.get_by_account("u_testacct")

        assert result is user

    async def test_get_by_account_not_found(self, auth_service, mock_session):
        """get_by_account 账号不存在时返回 None"""
        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = None
        mock_session.execute = AsyncMock(return_value=result_mock)

        result = await auth_service.get_by_account("nonexistent")

        assert result is None


class TestRegister:
    async def test_register_hashes_password(self, auth_service, mock_session):
        """register 成功创建用户，password_hash 与明文不同"""
        raw_password = "plain_password_123"

        async def _fake_refresh(obj):
            obj.id = 10

        mock_session.refresh = AsyncMock(side_effect=_fake_refresh)

        await auth_service.register("newuser@example.com", raw_password)

        added_user = mock_session.add.call_args[0][0]
        assert isinstance(added_user, User)
        assert added_user.password_hash != raw_password
        assert added_user.password_hash.startswith("$2b$")

    async def test_register_generates_account_with_prefix(self, auth_service, mock_session):
        """register 生成账号格式以 u_ 开头"""
        mock_session.refresh = AsyncMock()

        await auth_service.register("a@b.com", "pwd123")

        added_user = mock_session.add.call_args[0][0]
        assert added_user.account.startswith("u_")

    async def test_register_sets_correct_email_and_role(self, auth_service, mock_session):
        """register 正确设置 email 和 role=user"""
        mock_session.refresh = AsyncMock()

        await auth_service.register("role_test@example.com", "pwd123")

        added_user = mock_session.add.call_args[0][0]
        assert added_user.email == "role_test@example.com"
        assert added_user.role == "user"

    async def test_register_calls_flush_and_refresh(self, auth_service, mock_session):
        """register 调用 flush 和 refresh"""
        mock_session.refresh = AsyncMock()

        await auth_service.register("flush_test@example.com", "pwd")

        mock_session.flush.assert_called_once()
        mock_session.refresh.assert_called_once()


class TestAuthenticate:
    async def test_authenticate_correct_password_returns_user(self, auth_service, mock_session):
        """authenticate 密码正确时返回 User 对象"""
        from core.auth.jwt import hash_password
        hashed = hash_password("correct_pass")
        user = _make_user(password_hash=hashed)

        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = user
        mock_session.execute = AsyncMock(return_value=result_mock)

        result = await auth_service.authenticate("test@example.com", "correct_pass")

        assert result is user

    async def test_authenticate_wrong_password_returns_none(self, auth_service, mock_session):
        """authenticate 密码错误时返回 None"""
        from core.auth.jwt import hash_password
        hashed = hash_password("correct_pass")
        user = _make_user(password_hash=hashed)

        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = user
        mock_session.execute = AsyncMock(return_value=result_mock)

        result = await auth_service.authenticate("test@example.com", "wrong_pass")

        assert result is None

    async def test_authenticate_user_not_found_returns_none(self, auth_service, mock_session):
        """authenticate 用户不存在时返回 None"""
        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = None
        mock_session.execute = AsyncMock(return_value=result_mock)

        result = await auth_service.authenticate("ghost@example.com", "any_pass")

        assert result is None


class TestLogin:
    async def test_login_returns_token(self, auth_service, fake_redis):
        """login 返回 JWT 字符串"""
        user = _make_user(user_id=7)

        with patch("services.auth.auth_service.create_access_token", return_value="mock.jwt.token"):
            token = await auth_service.login(user)

        assert token == "mock.jwt.token"

    async def test_login_stores_token_in_redis(self, auth_service, fake_redis):
        """login 将 token 信息写入 Redis"""
        user = _make_user(user_id=8)

        with patch("services.auth.auth_service.create_access_token", return_value="test.token.value"):
            await auth_service.login(user)

        token_hash = hashlib.sha256("test.token.value".encode("utf-8")).hexdigest()
        stored = await fake_redis.get(f"auth:token:{token_hash}")
        assert stored is not None
        assert stored.decode() == "8"

    async def test_login_user_key_stores_token_hash(self, auth_service, fake_redis):
        """login 在 auth:user:{user_id} 存储 token hash"""
        user = _make_user(user_id=9)

        with patch("services.auth.auth_service.create_access_token", return_value="jwt.abc"):
            await auth_service.login(user)

        token_hash = hashlib.sha256("jwt.abc".encode("utf-8")).hexdigest()
        stored = await fake_redis.get(f"auth:user:9")
        assert stored is not None
        assert stored.decode() == token_hash


class TestLogout:
    async def test_logout_removes_user_key_from_redis(self, auth_service, fake_redis):
        """logout 删除 auth:user:{user_id} key"""
        user_id = 3
        token = "logout.test.token"
        token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()

        await fake_redis.set(f"auth:user:{user_id}", token_hash)
        await fake_redis.set(f"auth:token:{token_hash}", str(user_id))

        await auth_service.logout(user_id, token)

        user_exists = await fake_redis.exists(f"auth:user:{user_id}")
        assert user_exists == 0

    async def test_logout_removes_token_key_from_redis(self, auth_service, fake_redis):
        """logout 删除 auth:token:{token_hash} key"""
        user_id = 4
        token = "another.test.token"
        token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()

        await fake_redis.set(f"auth:user:{user_id}", token_hash)
        await fake_redis.set(f"auth:token:{token_hash}", str(user_id))

        await auth_service.logout(user_id, token)

        token_exists = await fake_redis.exists(f"auth:token:{token_hash}")
        assert token_exists == 0

    async def test_logout_on_nonexistent_token_does_not_raise(self, auth_service, fake_redis):
        """logout 对不存在的 token 不抛出异常"""
        await auth_service.logout(user_id=99, token="nonexistent.token")


class TestStoreToken:
    async def test_store_token_sets_ttl(self, auth_service, fake_redis):
        """_store_token 写入的 key 有 TTL"""
        token = "ttl.test.token"
        token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()

        await auth_service._store_token(user_id=1, token=token)

        user_ttl = await fake_redis.ttl("auth:user:1")
        token_ttl = await fake_redis.ttl(f"auth:token:{token_hash}")
        assert user_ttl > 0
        assert token_ttl > 0
