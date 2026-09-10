"""Authentication and role-based access middleware."""

import hashlib
import uuid
from datetime import datetime, timezone, timedelta
from typing import Callable, Optional
import fnmatch

from fastapi import Request
from fastapi.responses import JSONResponse
from jose import JWTError
from starlette.middleware.base import BaseHTTPMiddleware

from rag_workbench.core.cache import get_redis
from rag_workbench.core.config import (
    API_V1_PREFIX,
    AUTH_EXEMPT_PATHS,
    JWT_EXPIRE_MINUTES,
    JWT_REFRESH_THRESHOLD_MINUTES,
    JWT_ISSUER,
    ROLE_USER_API_WHITELIST,
)
from rag_workbench.core.database import AsyncSessionLocal
from rag_workbench.core.logger import setup_logger
from rag_workbench.core.auth.jwt import decode_access_token, create_access_token
from rag_workbench.services.base_service import SoftDeleteMixin
from rag_workbench.utils.logging_ctx_util import request_id_var

logger = setup_logger(__name__)


class RequestIdMiddleware(BaseHTTPMiddleware):
    """为每个请求生成唯一 trace_id 并注入 ContextVar，使日志自动携带追踪标识。

    优先使用客户端传入的 X-Request-ID 头（如 nginx / 网关透传），
    否则生成一个 8 位十六进制短 ID。
    同时将 trace_id 写回响应头 X-Request-ID 方便前端/排查关联。
    """

    async def dispatch(self, request: Request, call_next: Callable):
        raw = request.headers.get("X-Request-ID", "").strip()
        # 客户端传入的 ID 截取前 32 位防止过长；否则生成 8 位短 ID
        trace_id = raw[:32] if raw else uuid.uuid4().hex[:8]
        token = request_id_var.set(trace_id)
        try:
            response = await call_next(request)
        finally:
            request_id_var.reset(token)
        response.headers["X-Request-ID"] = trace_id
        return response


class AuthMiddleware(BaseHTTPMiddleware):
    def __init__(self, app: Callable):
        super().__init__(app)
        self.redis = get_redis()

    async def dispatch(self, request: Request, call_next: Callable):
        path = request.url.path

        # 跳过 CORS 预检请求（OPTIONS）
        if request.method == "OPTIONS":
            return await call_next(request)

        if self._is_exempt_path(path):
            return await call_next(request)

        ip = request.client.host if request.client else "-"

        auth_header = request.headers.get("Authorization", "")
        if not auth_header.startswith("Bearer "):
            logger.warning("[鉴权] 结果=失败 原因=缺少BearerToken 路径=%s IP=%s", path, ip)
            return JSONResponse(status_code=401, content={"detail": "Missing token"})

        token = auth_header.split(" ", 1)[1].strip()
        if not token:
            logger.warning("[鉴权] 结果=失败 原因=BearerToken为空 路径=%s IP=%s", path, ip)
            return JSONResponse(status_code=401, content={"detail": "Missing token"})

        try:
            payload = decode_access_token(token)
        except JWTError as e:
            logger.warning("[鉴权] 结果=失败 原因=JWT解码失败 路径=%s IP=%s 错误=%s", path, ip, e)
            return JSONResponse(status_code=401, content={"detail": "Invalid token"})

        if payload.get("iss") != JWT_ISSUER:
            logger.warning("[鉴权] 结果=失败 原因=Token来源不合法 路径=%s IP=%s", path, ip)
            return JSONResponse(status_code=401, content={"detail": "Invalid token"})

        user_id = payload.get("sub")
        if not user_id:
            logger.warning("[鉴权] 结果=失败 原因=Token缺少sub 路径=%s IP=%s", path, ip)
            return JSONResponse(status_code=401, content={"detail": "Invalid token"})

        token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
        redis_user_id = await self.redis.get(f"ragwb:auth:token:{token_hash}")
        if not redis_user_id or str(redis_user_id) != str(user_id):
            logger.warning("[鉴权] 结果=失败 原因=Token已过期或吊销 路径=%s 用户ID=%s IP=%s", path, user_id, ip)
            return JSONResponse(status_code=401, content={"detail": "Token expired"})

        async with AsyncSessionLocal() as session:
            from sqlalchemy import select
            from rag_workbench.models.user import User

            stmt = select(User).where(User.id == int(user_id))
            stmt = SoftDeleteMixin.filter_not_deleted(stmt, User)
            result = await session.execute(stmt)
            user = result.scalar_one_or_none()

        if not user:
            logger.warning("[鉴权] 结果=失败 原因=用户不存在 路径=%s 用户ID=%s IP=%s", path, user_id, ip)
            return JSONResponse(status_code=401, content={"detail": "User not found"})

        if user.role == "user" and not self._is_user_allowed(path):
            logger.warning("[鉴权] 结果=失败 原因=权限不足 路径=%s 用户ID=%d 角色=%s IP=%s", path, user.id, user.role, ip)
            return JSONResponse(status_code=403, content={"detail": "Forbidden"})

        logger.debug("[鉴权] 结果=通过 路径=%s 用户ID=%d 角色=%s", path, user.id, user.role)
        request.state.user = user
        new_token = await self._refresh_token_if_needed(user.id, token, payload)
        response = await call_next(request)
        if new_token:
            response.headers["X-Access-Token"] = new_token
        return response

    # 旧 Token 在续期后保留的宽限期（秒），避免并发请求 race
    _OLD_TOKEN_GRACE_SECONDS = 30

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
        remaining = (exp_dt - now).total_seconds()
        if remaining <= 0:
            return None

        # 仅在剩余时间小于阈值（默认5分钟）时续期，避免频繁置换 Token 导致并发请求失效
        if remaining > JWT_REFRESH_THRESHOLD_MINUTES * 60:
            return None

        new_token = create_access_token({"sub": str(user_id)})
        ttl_seconds = int(timedelta(minutes=JWT_EXPIRE_MINUTES).total_seconds())

        user_key = f"ragwb:auth:user:{user_id}"
        token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
        new_token_hash = hashlib.sha256(new_token.encode("utf-8")).hexdigest()
        token_key = f"ragwb:auth:token:{token_hash}"
        new_token_key = f"ragwb:auth:token:{new_token_hash}"

        await self.redis.expire(token_key, self._OLD_TOKEN_GRACE_SECONDS)
        await self.redis.setex(user_key, ttl_seconds, new_token_hash)
        await self.redis.setex(new_token_key, ttl_seconds, str(user_id))
        logger.debug("[鉴权] Token滑动续期 用户ID=%d", user_id)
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
