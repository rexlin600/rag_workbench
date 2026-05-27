"""Redis cache client."""

from functools import lru_cache

import redis.asyncio as redis

from lite_graphrag_app.core.config import (
    REDIS_DB,
    REDIS_HOST,
    REDIS_MAX_CONNECTIONS,
    REDIS_PASSWORD,
    REDIS_PORT,
)
from lite_graphrag_app.core.logging import setup_logger

logger = setup_logger(__name__)


@lru_cache(maxsize=1)
def get_redis() -> redis.Redis:
    pool = redis.ConnectionPool(
        host=REDIS_HOST,
        port=REDIS_PORT,
        db=REDIS_DB,
        password=REDIS_PASSWORD,
        max_connections=REDIS_MAX_CONNECTIONS,
        socket_connect_timeout=5,
        socket_keepalive=True,
        decode_responses=True,
    )
    return redis.Redis(connection_pool=pool)
