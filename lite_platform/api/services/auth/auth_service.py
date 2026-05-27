"""Authentication service."""

import hashlib
from datetime import timedelta, UTC, datetime
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.cache import get_redis
from core.config import CAPABILITY_TOKEN_EXPIRE_HOURS, JWT_EXPIRE_MINUTES, JWT_SECRET_KEY, JWT_ALGORITHM
from core.logger import setup_logger
from core.auth.jwt import create_access_token, hash_password, verify_password
from jose import jwt as jose_jwt
from models.user import User
from services.base_service import BaseService

logger = setup_logger(__name__)


class AuthService(BaseService):
    def __init__(self, session: AsyncSession):
        super().__init__(session)
        self.redis = get_redis()

    async def get_by_email(self, email: str) -> Optional[User]:
        stmt = select(User).where(User.email == email)
        stmt = self.filter_not_deleted(stmt, User)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_account(self, account: str) -> Optional[User]:
        stmt = select(User).where(User.account == account)
        stmt = self.filter_not_deleted(stmt, User)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def register(self, email: str, password: str) -> User:
        account = self._generate_account()
        nickname = self._generate_nickname()
        user = User(
            account=account,
            password_hash=hash_password(password),
            nickname=nickname,
            email=email,
            role="user",
        )
        self.session.add(user)
        await self.session.flush()
        await self.session.refresh(user)
        logger.info("[认证] 用户注册成功 用户ID=%d 账号=%s", user.id, account)
        return user

    async def authenticate(self, email: str, password: str) -> Optional[User]:
        user = await self.get_by_email(email)
        if not user:
            logger.warning("[认证] 登录失败 原因=账号不存在 邮箱=%s", email)
            return None
        if not verify_password(password, user.password_hash):
            logger.warning("[认证] 登录失败 原因=密码错误 用户ID=%d", user.id)
            return None
        return user

    async def login(self, user: User) -> str:
        access_token = create_access_token({"sub": str(user.id)})
        await self._store_token(user.id, access_token)
        logger.info("[认证] 登录成功 Token已签发 用户ID=%d", user.id)
        return access_token

    async def logout(self, user_id: int, token: str) -> None:
        await self._revoke_token(user_id, token)
        logger.info("[认证] 用户登出 用户ID=%d", user_id)

    async def _store_token(self, user_id: int, token: str) -> None:
        ttl_seconds = int(timedelta(minutes=JWT_EXPIRE_MINUTES).total_seconds())
        user_key = f"auth:user:{user_id}"
        token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
        token_key = f"auth:token:{token_hash}"

        old_token = await self.redis.get(user_key)
        if old_token:
            await self.redis.delete(f"auth:token:{old_token}")

        await self.redis.setex(user_key, ttl_seconds, token_hash)
        await self.redis.setex(token_key, ttl_seconds, str(user_id))

    async def _revoke_token(self, user_id: int, token: str) -> None:
        user_key = f"auth:user:{user_id}"
        token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
        token_key = f"auth:token:{token_hash}"
        await self.redis.delete(user_key)
        await self.redis.delete(token_key)

    def _generate_account(self) -> str:
        import random
        import string
        suffix = "".join(random.choices(string.ascii_lowercase + string.digits, k=8))
        return f"u_{suffix}"

    def _generate_nickname(self) -> str:
        import random
        return f"用户{random.randint(1000, 9999)}"

    @staticmethod
    def create_service_token(client_id: str) -> str:
        expire = datetime.now(UTC) + timedelta(hours=CAPABILITY_TOKEN_EXPIRE_HOURS)
        payload = {
            "sub": client_id,
            "type": "service",
            "iss": "lite_platform",
            "exp": expire,
        }
        return jose_jwt.encode(payload, JWT_SECRET_KEY, algorithm=JWT_ALGORITHM)
