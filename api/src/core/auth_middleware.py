"""Authentication and role-based access middleware."""

import hashlib
from datetime import datetime, timezone, timedelta
from typing import Callable, Optional
import fnmatch

from fastapi import Request
from fastapi.responses import JSONResponse
from jose import JWTError
from starlette.middleware.base import BaseHTTPMiddleware

from src.core.cache import get_redis
from src.core.config import (
    API_V1_PREFIX,
    AUTH_EXEMPT_PATHS,
    ROLE_USER_API_WHITELIST,
    JWT_EXPIRE_MINUTES,
    JWT_REFRESH_THRESHOLD_MINUTES,
)
from src.core.database import AsyncSessionLocal
from src.core.logging import setup_logger
from src.core.security import decode_access_token, create_access_token
from src.models.user import User
from src.services.base_service import SoftDeleteMixin

logger = setup_logger(__name__)


class AuthMiddleware(BaseHTTPMiddleware):
    def __init__(self, app: Callable):
        super().__init__(app)
        self.redis = get_redis()

    async def dispatch(self, request: Request, call_next: Callable):
        path = request.url.path

        if self._is_exempt_path(path):
            return await call_next(request)

        ip = request.client.host if request.client else "-"

        auth_header = request.headers.get("Authorization", "")
        if not auth_header.startswith("Bearer "):
            logger.warning("[Auth] 缺少 Bearer token | path=%s | ip=%s", path, ip)
            return JSONResponse(status_code=401, content={"detail": "Missing token"})

        token = auth_header.split(" ", 1)[1].strip()
        if not token:
            logger.warning("[Auth] Bearer token 为空 | path=%s | ip=%s", path, ip)
            return JSONResponse(status_code=401, content={"detail": "Missing token"})

        try:
            payload = decode_access_token(token)
        except JWTError as e:
            logger.warning("[Auth] JWT 解码失败 | path=%s | ip=%s | error=%s", path, ip, e)
            return JSONResponse(status_code=401, content={"detail": "Invalid token"})

        user_id = payload.get("sub")
        if not user_id:
            logger.warning("[Auth] Token payload 缺少 sub | path=%s | ip=%s", path, ip)
            return JSONResponse(status_code=401, content={"detail": "Invalid token"})

        token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
        redis_user_id = await self.redis.get(f"auth:token:{token_hash}")
        if not redis_user_id or str(redis_user_id) != str(user_id):
            logger.warning("[Auth] Token 已过期或被吊销 | path=%s | user_id=%s | ip=%s", path, user_id, ip)
            return JSONResponse(status_code=401, content={"detail": "Token expired"})

        async with AsyncSessionLocal() as session:
            from sqlalchemy import select

            stmt = select(User).where(User.id == int(user_id))
            stmt = SoftDeleteMixin.filter_not_deleted(stmt, User)
            result = await session.execute(stmt)
            user = result.scalar_one_or_none()

        if not user:
            logger.warning("[Auth] 用户不存在 | path=%s | user_id=%s | ip=%s", path, user_id, ip)
            return JSONResponse(status_code=401, content={"detail": "User not found"})

        if user.role == "user" and not self._is_user_allowed(path):
            logger.warning("[Auth] 权限不足 | path=%s | user_id=%d | role=%s | ip=%s", path, user.id, user.role, ip)
            return JSONResponse(status_code=403, content={"detail": "Forbidden"})

        logger.debug("[Auth] 认证通过 | path=%s | user_id=%d | role=%s", path, user.id, user.role)
        request.state.user = user
        new_token = await self._refresh_token_if_needed(user.id, token, payload)
        response = await call_next(request)
        if new_token:
            response.headers["X-Access-Token"] = new_token
        return response

    async def _refresh_token_if_needed(
        self, user_id: int, token: str, payload: dict
    ) -> Optional[str]:
        exp = payload.get("exp")
        if not exp:
            return None

        try:
            exp_dt = datetime.fromtimestamp(int(exp), tz=timezone.utc)
        except (ValueError, TypeError, OSError):
            return None

        now = datetime.now(tz=timezone.utc)
        remaining = exp_dt - now
        if remaining > timedelta(minutes=JWT_REFRESH_THRESHOLD_MINUTES):
            return None
        if remaining.total_seconds() <= 0:
            return None

        new_token = create_access_token({"sub": str(user_id)})
        ttl_seconds = int(timedelta(minutes=JWT_EXPIRE_MINUTES).total_seconds())

        user_key = f"auth:user:{user_id}"
        token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
        new_token_hash = hashlib.sha256(new_token.encode("utf-8")).hexdigest()
        token_key = f"auth:token:{token_hash}"
        new_token_key = f"auth:token:{new_token_hash}"

        await self.redis.delete(token_key)
        await self.redis.setex(user_key, ttl_seconds, new_token_hash)
        await self.redis.setex(new_token_key, ttl_seconds, str(user_id))
        logger.info("[Auth] Token 已刷新 | user_id=%d", user_id)
        return new_token

    @staticmethod
    def _is_exempt_path(path: str) -> bool:
        for pattern in AUTH_EXEMPT_PATHS:
            if AuthMiddleware._match_path(pattern, path):
                return True
        return False

    @staticmethod
    def _is_user_allowed(path: str) -> bool:
        if not path.startswith(API_V1_PREFIX):
            return False
        for pattern in ROLE_USER_API_WHITELIST:
            if AuthMiddleware._match_path(pattern, path):
                return True
        return False

    @staticmethod
    def _match_path(pattern: str, path: str) -> bool:
        if not pattern:
            return False
        if any(ch in pattern for ch in ("*", "?", "[")):
            return fnmatch.fnmatch(path, pattern)
        return path.startswith(pattern)
