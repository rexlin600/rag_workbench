"""Service token manager for authenticating calls to lite_platform capability endpoints."""
import asyncio
import logging
from datetime import datetime, timezone, timedelta
from typing import Optional

import httpx
from jose import JWTError, jwt

from core.config import (
    CAPABILITY_CLIENT_ID,
    CAPABILITY_CLIENT_SECRET,
    JWT_ALGORITHM,
    JWT_SECRET_KEY,
    PLATFORM_BASE_URL,
)

logger = logging.getLogger(__name__)

_REFRESH_AHEAD_SECONDS = 300  # 提前 5 分钟刷新
_FETCH_TIMEOUT = httpx.Timeout(connect=5.0, read=30.0, write=10.0, pool=5.0)


class ServiceTokenManager:
    """懒加载 + 自动续期的 service token 缓存。线程安全（asyncio.Lock）。"""

    def __init__(self) -> None:
        self._token: Optional[str] = None
        self._expire_at: Optional[datetime] = None
        self._lock = asyncio.Lock()

    async def get_token(self) -> str:
        if self._is_valid():
            return self._token  # type: ignore[return-value]
        async with self._lock:
            if self._is_valid():
                return self._token  # type: ignore[return-value]
            self._token = await self._fetch()
            self._expire_at = self._parse_expiry(self._token)
        return self._token  # type: ignore[return-value]

    def _is_valid(self) -> bool:
        if not self._token or not self._expire_at:
            return False
        remaining = (self._expire_at - datetime.now(timezone.utc)).total_seconds()
        return remaining > _REFRESH_AHEAD_SECONDS

    async def _fetch(self) -> str:
        if not CAPABILITY_CLIENT_SECRET:
            raise RuntimeError(
                "CAPABILITY_CLIENT_SECRET 未配置，无法获取 service token，"
                "请在 .env 中设置 CAPABILITY_CLIENT_ID 和 CAPABILITY_CLIENT_SECRET"
            )
        url = f"{PLATFORM_BASE_URL}/api/v1/capability/token"
        payload = {"client_id": CAPABILITY_CLIENT_ID, "client_secret": CAPABILITY_CLIENT_SECRET}
        async with httpx.AsyncClient(timeout=_FETCH_TIMEOUT) as client:
            try:
                resp = await client.post(url, json=payload)
            except httpx.RequestError as exc:
                raise RuntimeError(f"无法连接 lite_platform 获取 service token: {exc}") from exc
        if resp.status_code != 200:
            raise RuntimeError(
                f"lite_platform service token 获取失败 "
                f"status={resp.status_code} body={resp.text[:200]}"
            )
        data = resp.json()
        token = data.get("access_token")
        if not token:
            raise RuntimeError("lite_platform service token 响应缺少 access_token 字段")
        logger.info("[ServiceToken] service token 已刷新 client_id=%s", CAPABILITY_CLIENT_ID)
        return token

    @staticmethod
    def _parse_expiry(token: str) -> datetime:
        try:
            payload = jwt.decode(token, JWT_SECRET_KEY, algorithms=[JWT_ALGORITHM])
            exp = payload.get("exp")
            if exp:
                return datetime.fromtimestamp(int(exp), tz=timezone.utc)
        except (JWTError, Exception):
            pass
        return datetime.now(timezone.utc) + timedelta(hours=24)


service_token_manager = ServiceTokenManager()
