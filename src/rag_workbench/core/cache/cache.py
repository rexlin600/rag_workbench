import asyncio
import weakref
from functools import lru_cache

import redis.asyncio as redis

from rag_workbench.core.config import (
    REDIS_DB,
    REDIS_HOST,
    REDIS_MAX_CONNECTIONS,
    REDIS_PASSWORD,
    REDIS_PORT,
)
from rag_workbench.core.logger import setup_logger

logger = setup_logger(__name__)

_loop_redis_clients = weakref.WeakKeyDictionary()
_none_loop_redis = None


def _create_redis_client() -> redis.Redis:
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


def get_redis() -> redis.Redis:
    global _none_loop_redis
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = None

    if loop is None:
        if _none_loop_redis is None:
            _none_loop_redis = _create_redis_client()
        return _none_loop_redis

    if loop not in _loop_redis_clients:
        _loop_redis_clients[loop] = _create_redis_client()
    return _loop_redis_clients[loop]

