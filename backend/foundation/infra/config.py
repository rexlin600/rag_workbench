"""foundation 配置模块（聚合 re-export；新代码请从 settings 子模块导入）。

历史入口：全仓大量 ``from foundation.infra.config import X``。R2 已把配置按域
拆分到 ``foundation/infra/settings/{core,gateway,parsing,jobs}.py``，本模块保留
为聚合 re-export 以兼容既有 import（一个迁移周期后删除）。
"""

# 路径常量与 .env 加载副作用在 settings.core 导入时完成
from foundation.infra.settings.core import (  # noqa: F401
    API_LOG_MAX_LENGTH,
    API_V1_PREFIX,
    APP_NAME,
    APP_VERSION,
    AUTH_EXEMPT_PATHS,
    BACKEND_DIR,
    BASE_DIR,
    CORS_ORIGINS,
    DATABASE_URL,
    DB_ECHO,
    DB_HOST,
    DB_MAX_OVERFLOW,
    DB_NAME,
    DB_PASSWORD,
    DB_POOL_RECYCLE,
    DB_POOL_SIZE,
    DB_POOL_TIMEOUT,
    DB_PORT,
    DB_USER,
    DEBUG,
    DASHTEXT_BM25_MODEL_URL,
    FRONTEND_PORT,
    HOST,
    JWT_ALGORITHM,
    JWT_EXPIRE_MINUTES,
    JWT_ISSUER,
    JWT_REFRESH_THRESHOLD_MINUTES,
    JWT_SECRET_KEY,
    LOG_LEVEL,
    PARENT_CACHE_NEGATIVE_TTL_SECONDS,
    PARENT_CACHE_TTL_SECONDS,
    PKG_DIR,
    PORT,
    REDIS_DB,
    REDIS_HOST,
    REDIS_MAX_CONNECTIONS,
    REDIS_PASSWORD,
    REDIS_PORT,
    ROLE_USER_API_WHITELIST,
    WORKSPACE_DIR,
    _split_env_list,
)
from foundation.infra.settings.jobs import (  # noqa: F401
    GRAPH_EXTRACT_CONCURRENCY,
    GRAPH_EXTRACT_RATE_RETRIES,
)

__all__ = [
    "BACKEND_DIR", "BASE_DIR", "WORKSPACE_DIR", "PKG_DIR",
    "HOST", "PORT", "FRONTEND_PORT", "CORS_ORIGINS", "API_V1_PREFIX",
    "JWT_SECRET_KEY", "JWT_ALGORITHM", "JWT_EXPIRE_MINUTES",
    "JWT_REFRESH_THRESHOLD_MINUTES", "JWT_ISSUER",
    "AUTH_EXEMPT_PATHS", "ROLE_USER_API_WHITELIST",
    "REDIS_HOST", "REDIS_PORT", "REDIS_DB", "REDIS_PASSWORD",
    "REDIS_MAX_CONNECTIONS", "PARENT_CACHE_TTL_SECONDS",
    "PARENT_CACHE_NEGATIVE_TTL_SECONDS",
    "APP_NAME", "APP_VERSION", "DEBUG", "API_LOG_MAX_LENGTH",
    "DB_HOST", "DB_PORT", "DB_USER", "DB_PASSWORD", "DB_NAME",
    "DATABASE_URL", "DB_POOL_SIZE", "DB_MAX_OVERFLOW", "DB_POOL_TIMEOUT",
    "DB_POOL_RECYCLE", "DB_ECHO", "LOG_LEVEL", "DASHTEXT_BM25_MODEL_URL",
    "GRAPH_EXTRACT_CONCURRENCY", "GRAPH_EXTRACT_RATE_RETRIES",
    "_split_env_list",
]
