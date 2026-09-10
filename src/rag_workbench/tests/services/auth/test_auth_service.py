"""AuthService 单元测试"""
import hashlib
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import fakeredis.aioredis

from rag_workbench.models.user import User
from rag_workbench.services.auth.auth_service import AuthService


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
    with patch("rag_workbench.services.auth.auth_service.get_redis", return_value=fake_redis):
        svc = AuthService(mock_session)
    return svc


class TestGetByEmail:
    async def test_get_by_email_found(self, auth_service, mock_session):
        """get_by_email 在数据库存在对应用户时返回 User 对象"""
        user = _make_user()
        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = user
        mock_session.execute = AsyncMock(return_value=result_mock)

        result = await auth_service.get_by_email("test@example.com")

        assert result is user

    async def test_get_by_email_not_found(self, auth_service, mock_session):
        """get_by_email 在数据库不存在对应用户时返回 None"""
        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = None
        mock_session.execute = AsyncMock(return_value=result_mock)

        result = await auth_service.get_by_email("notexist@example.com")

        assert result is None


class TestRegister:
    async def test_register_creates_user_with_hashed_password(self, auth_service, mock_session):
        """register 成功创建用户，且 password_hash 与明文密码不同"""
        raw_password = "my_plain_password"
        created_user = None

        def _fake_refresh(obj):
            nonlocal created_user
            obj.id = 99
            created_user = obj

        mock_session.refresh = AsyncMock(side_effect=_fake_refresh)

        await auth_service.register("new@example.com", raw_password)

        mock_session.add.assert_called_once()
        mock_session.flush.assert_called_once()
        added_user = mock_session.add.call_args[0][0]
        assert isinstance(added_user, User)
        assert added_user.email == "new@example.com"
        assert added_user.password_hash != raw_password
        assert added_user.password_hash.startswith("$2b$")
        assert added_user.role == "user"

    async def test_register_generates_unique_account(self, auth_service, mock_session):
        """register 自动生成账号，格式为 u_xxx"""
        mock_session.refresh = AsyncMock()

        await auth_service.register("a@example.com", "pass123")

        added_user = mock_session.add.call_args[0][0]
        assert added_user.account.startswith("u_")
        assert len(added_user.account) > 2


class TestAuthenticate:
    async def test_authenticate_correct_password_returns_user(self, auth_service, mock_session):
        """authenticate 密码正确时返回 User 对象"""
        from rag_workbench.core.auth.jwt import hash_password
        hashed = hash_password("correct_pass")
        user = _make_user(password_hash=hashed)

        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = user
        mock_session.execute = AsyncMock(return_value=result_mock)

        result = await auth_service.authenticate("test@example.com", "correct_pass")

        assert result is user

    async def test_authenticate_wrong_password_returns_none(self, auth_service, mock_session):
        """authenticate 密码错误时返回 None"""
        from rag_workbench.core.auth.jwt import hash_password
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
    async def test_login_returns_token_and_stores_in_redis(self, auth_service, fake_redis):
        """login 返回 JWT 字符串，并将 token hash 写入 Redis"""
        user = _make_user(user_id=42)

        with patch("rag_workbench.services.auth.auth_service.create_access_token", return_value="mock.jwt.token"):
            token = await auth_service.login(user)

        assert token == "mock.jwt.token"
        token_hash = hashlib.sha256("mock.jwt.token".encode("utf-8")).hexdigest()
        stored = await fake_redis.get(f"ragwb:auth:token:{token_hash}")
        assert stored is not None
        assert stored.decode() == "42"

    async def test_login_replaces_old_token_in_redis(self, auth_service, fake_redis):
        """login 第二次调用时，user_key 更新为新 token hash"""
        user = _make_user(user_id=10)

        with patch("rag_workbench.services.auth.auth_service.create_access_token", return_value="first.token"):
            await auth_service.login(user)

        first_hash = hashlib.sha256("first.token".encode("utf-8")).hexdigest()
        stored_after_first = await fake_redis.get(f"ragwb:auth:user:{user.id}")
        assert stored_after_first.decode() == first_hash

        with patch("rag_workbench.services.auth.auth_service.create_access_token", return_value="second.token"):
            await auth_service.login(user)

        second_hash = hashlib.sha256("second.token".encode("utf-8")).hexdigest()
        stored_after_second = await fake_redis.get(f"ragwb:auth:user:{user.id}")
        assert stored_after_second.decode() == second_hash


class TestGetByAccount:
    async def test_get_by_account_found(self, auth_service, mock_session):
        user = _make_user()
        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = user
        mock_session.execute = AsyncMock(return_value=result_mock)

        result = await auth_service.get_by_account("u_testacct")
        assert result is user

    async def test_get_by_account_not_found(self, auth_service, mock_session):
        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = None
        mock_session.execute = AsyncMock(return_value=result_mock)

        result = await auth_service.get_by_account("nonexistent")
        assert result is None


class TestLogout:
    async def test_logout_removes_token_from_redis(self, auth_service, fake_redis):
        """logout 成功从 Redis 中删除 user_key 和 token_key"""
        user_id = 5
        token = "some.valid.token"
        token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()

        await fake_redis.set(f"ragwb:auth:user:{user_id}", token_hash)
        await fake_redis.set(f"ragwb:auth:token:{token_hash}", str(user_id))

        await auth_service.logout(user_id, token)

        user_exists = await fake_redis.exists(f"ragwb:auth:user:{user_id}")
        token_exists = await fake_redis.exists(f"ragwb:auth:token:{token_hash}")
        assert user_exists == 0
        assert token_exists == 0
