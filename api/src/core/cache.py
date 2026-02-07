"""Redis cache client."""

import os
from functools import lru_cache

import redis.asyncio as redis

from src.core.logging import setup_logger

logger = setup_logger(__name__)


@lru_cache(maxsize=1)
def get_redis() -> redis.Redis:
    host = os.getenv("REDIS_HOST", "localhost")
    port = int(os.getenv("REDIS_PORT", "6379"))
    db = int(os.getenv("REDIS_DB", "0"))
    password = os.getenv("REDIS_PASSWORD") or None
    return redis.Redis(
        host=host,
        port=port,
        db=db,
        password=password,
        decode_responses=True,
    )
