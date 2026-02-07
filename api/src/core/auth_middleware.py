"""Authentication and role-based access middleware."""

from typing import Callable

from fastapi import Request
from fastapi.responses import JSONResponse
from jose import JWTError
from starlette.middleware.base import BaseHTTPMiddleware

from src.core.cache import get_redis
from src.core.config import (
    API_V1_PREFIX,
    AUTH_EXEMPT_PATHS,
    ROLE_USER_API_WHITELIST,
)
from src.core.database import AsyncSessionLocal
from src.core.security import decode_access_token
from src.models.user import User
from src.services.base_service import SoftDeleteMixin


class AuthMiddleware(BaseHTTPMiddleware):
    def __init__(self, app: Callable):
        super().__init__(app)
        self.redis = get_redis()

    async def dispatch(self, request: Request, call_next: Callable):
        path = request.url.path

        if self._is_exempt_path(path):
            return await call_next(request)

        auth_header = request.headers.get("Authorization", "")
        if not auth_header.startswith("Bearer "):
            return JSONResponse(status_code=401, content={"detail": "Missing token"})

        token = auth_header.split(" ", 1)[1].strip()
        if not token:
            return JSONResponse(status_code=401, content={"detail": "Missing token"})

        try:
            payload = decode_access_token(token)
        except JWTError:
            return JSONResponse(status_code=401, content={"detail": "Invalid token"})

        user_id = payload.get("sub")
        if not user_id:
            return JSONResponse(status_code=401, content={"detail": "Invalid token"})

        redis_user_id = await self.redis.get(f"auth:token:{token}")
        if not redis_user_id or str(redis_user_id) != str(user_id):
            return JSONResponse(status_code=401, content={"detail": "Token expired"})

        async with AsyncSessionLocal() as session:
            from sqlalchemy import select

            stmt = select(User).where(User.id == int(user_id))
            stmt = SoftDeleteMixin.filter_not_deleted(stmt, User)
            result = await session.execute(stmt)
            user = result.scalar_one_or_none()

        if not user:
            return JSONResponse(status_code=401, content={"detail": "User not found"})

        if user.role == "user" and not self._is_user_allowed(path):
            return JSONResponse(status_code=403, content={"detail": "Forbidden"})

        request.state.user = user
        return await call_next(request)

    @staticmethod
    def _is_exempt_path(path: str) -> bool:
        for exempt in AUTH_EXEMPT_PATHS:
            if path.startswith(exempt):
                return True
        # allow docs by default
        if path.startswith("/docs") or path.startswith("/openapi.json"):
            return True
        return False

    @staticmethod
    def _is_user_allowed(path: str) -> bool:
        if not path.startswith(API_V1_PREFIX):
            return False
        for prefix in ROLE_USER_API_WHITELIST:
            if path.startswith(prefix):
                return True
        return False
