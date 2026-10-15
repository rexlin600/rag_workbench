"""foundation 基础设置（按域拆分）。

- core：应用（端口/CORS/JWT/白名单）+ 存储（PostgreSQL/Redis）+ 日志 + 模型资产
- gateway：模型网关形态 / LLM 超时重试 / 全局限流 / 嵌入参数 / 供应商限流 / MASTER_KEY
- retrieval：QA 编排 / 上下文 / 重排 / 图检索预算
- parsing：doc_parsing gRPC 承载与对象存储（PARSING__*）
- jobs：worker 并发 / 轮询 / 评测预算

导入方式::

    from foundation.infra.settings import APP_NAME, GATEWAY_MODE

``foundation.infra.config`` 是本包的聚合 re-export（历史 import 路径，
一个迁移周期后删除）。
"""

from foundation.infra.settings import core, gateway, jobs, parsing, retrieval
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
    log_filename,
    uvicorn_access_level,
)
from foundation.infra.settings.gateway import (  # noqa: F401
    EMBED_MAX_RETRIES_ZHIPUAI,
    EMBED_QUERY_EXECUTOR_WORKERS,
    EMBED_REQUEST_TIMEOUT_ZHIPUAI,
    GATEWAY_GRPC_PORT,
    GATEWAY_GRPC_TARGET,
    GATEWAY_MODE,
    gateway_mode,
    LLM_CONNECT_TIMEOUT_SECONDS,
    LLM_GLOBAL_RATE_LIMIT_ENABLED,
    LLM_MAX_RETRIES,
    LLM_REQUEST_TIMEOUT_SECONDS,
    MASTER_KEY_ENV,
    PROVIDER_CONCURRENCY_ENV_TEMPLATE,
    PROVIDER_CONCURRENCY_FALLBACK,
    concurrency_env_key,
    embed_query_max_retries_alibaba,
    embed_query_max_retries_zhipuai,
    embed_query_request_timeout_alibaba,
    embed_query_request_timeout_zhipuai,
)
from foundation.infra.settings.jobs import (  # noqa: F401
    EVAL_DB_MAX_OVERFLOW,
    EVAL_DB_POOL_SIZE,
    EVAL_DB_POOL_TIMEOUT,
    EVAL_QA_ATTEMPT_TIMEOUT,
    EVAL_QA_ERROR_RATE_THRESHOLD,
    EVAL_QA_HTTP_TIMEOUT,
    EVAL_QA_ITEM_TIMEOUT,
    EVAL_QA_MAX_ATTEMPTS,
    EVAL_QA_RETRY_DELAY,
    EVAL_RAGAS_PRECISION_CONTEXTS,
    EVAL_SCORE_ITEM_TIMEOUT,
    EVAL_WORKER_POLL_INTERVAL,
    EVAL_EXECUTION_MODE,
    EVAL_CORE_BASE_URL,
    GRAPH_EXTRACT_CONCURRENCY,
    GRAPH_EXTRACT_RATE_RETRIES,
    GRAPH_WORKER_POLL_INTERVAL,
    RAGAS_MAX_CONTEXTS,
    RAGAS_MAX_RETRIES,
    RAGAS_MAX_TOKENS,
    RAGAS_TIMEOUT,
    eval_qa_concurrency,
    eval_ragas_context_precision_concurrency,
    eval_score_concurrency,
    ragas_timeout,
)
from foundation.infra.settings.parsing import (  # noqa: F401
    PARSING_GRPC_BATCH_SIZE,
    PARSING_GRPC_PORT,
    PARSING_GRPC_TARGET,
    PARSING_MODE,
    PARSING_STORAGE_ACCESS_KEY,
    PARSING_STORAGE_BUCKET,
    PARSING_STORAGE_ENDPOINT,
    PARSING_STORAGE_SECRET_KEY,
    PARSING_STREAM_TIMEOUT_SECONDS,
)
from foundation.infra.settings.retrieval import (  # noqa: F401
    MAX_CONTEXT_DOCS,
    QA_CONFIG_CACHE_TTL,
    RERANK_TIMEOUT_SECONDS,
    REWRITE_SKIP_NO_HISTORY,
    graph_global_total_timeout_seconds,
    graph_local_total_timeout_seconds,
)

__all__ = [
    # core
    "core", "gateway", "jobs", "parsing", "retrieval",
    "API_LOG_MAX_LENGTH", "API_V1_PREFIX", "APP_NAME", "APP_VERSION",
    "AUTH_EXEMPT_PATHS", "BACKEND_DIR", "BASE_DIR", "CORS_ORIGINS",
    "DATABASE_URL", "DB_ECHO", "DB_HOST", "DB_MAX_OVERFLOW", "DB_NAME",
    "DB_PASSWORD", "DB_POOL_RECYCLE", "DB_POOL_SIZE", "DB_POOL_TIMEOUT",
    "DB_PORT", "DB_USER", "DEBUG", "DASHTEXT_BM25_MODEL_URL", "FRONTEND_PORT",
    "HOST", "JWT_ALGORITHM", "JWT_EXPIRE_MINUTES", "JWT_ISSUER",
    "JWT_REFRESH_THRESHOLD_MINUTES", "JWT_SECRET_KEY", "LOG_LEVEL",
    "PARENT_CACHE_NEGATIVE_TTL_SECONDS", "PARENT_CACHE_TTL_SECONDS",
    "PKG_DIR", "PORT", "REDIS_DB", "REDIS_HOST", "REDIS_MAX_CONNECTIONS",
    "REDIS_PASSWORD", "REDIS_PORT", "ROLE_USER_API_WHITELIST", "WORKSPACE_DIR",
    "log_filename", "uvicorn_access_level",
    # gateway
    "EMBED_MAX_RETRIES_ZHIPUAI", "EMBED_QUERY_EXECUTOR_WORKERS",
    "EMBED_REQUEST_TIMEOUT_ZHIPUAI",
    "GATEWAY_GRPC_PORT", "GATEWAY_GRPC_TARGET", "GATEWAY_MODE", "gateway_mode",
    "LLM_CONNECT_TIMEOUT_SECONDS",
    "LLM_GLOBAL_RATE_LIMIT_ENABLED", "LLM_MAX_RETRIES",
    "LLM_REQUEST_TIMEOUT_SECONDS", "MASTER_KEY_ENV",
    "PROVIDER_CONCURRENCY_ENV_TEMPLATE", "PROVIDER_CONCURRENCY_FALLBACK",
    "concurrency_env_key", "embed_query_max_retries_alibaba",
    "embed_query_max_retries_zhipuai", "embed_query_request_timeout_alibaba",
    "embed_query_request_timeout_zhipuai",
    # jobs
    "EVAL_CORE_BASE_URL", "EVAL_DB_MAX_OVERFLOW", "EVAL_DB_POOL_SIZE",
    "EVAL_DB_POOL_TIMEOUT", "EVAL_EXECUTION_MODE", "EVAL_QA_ATTEMPT_TIMEOUT",
    "EVAL_QA_ERROR_RATE_THRESHOLD", "EVAL_QA_HTTP_TIMEOUT",
    "EVAL_QA_ITEM_TIMEOUT", "EVAL_QA_MAX_ATTEMPTS", "EVAL_QA_RETRY_DELAY",
    "EVAL_RAGAS_PRECISION_CONTEXTS", "EVAL_SCORE_ITEM_TIMEOUT",
    "EVAL_WORKER_POLL_INTERVAL", "GRAPH_EXTRACT_CONCURRENCY",
    "GRAPH_EXTRACT_RATE_RETRIES", "GRAPH_WORKER_POLL_INTERVAL",
    "RAGAS_MAX_CONTEXTS", "RAGAS_MAX_RETRIES", "RAGAS_MAX_TOKENS",
    "RAGAS_TIMEOUT", "eval_qa_concurrency",
    "eval_ragas_context_precision_concurrency", "eval_score_concurrency",
    "ragas_timeout",
    # parsing
    "PARSING_GRPC_BATCH_SIZE", "PARSING_GRPC_PORT", "PARSING_GRPC_TARGET",
    "PARSING_MODE", "PARSING_STORAGE_ACCESS_KEY", "PARSING_STORAGE_BUCKET",
    "PARSING_STORAGE_ENDPOINT", "PARSING_STORAGE_SECRET_KEY",
    "PARSING_STREAM_TIMEOUT_SECONDS",
    # retrieval
    "MAX_CONTEXT_DOCS", "QA_CONFIG_CACHE_TTL", "RERANK_TIMEOUT_SECONDS",
    "REWRITE_SKIP_NO_HISTORY", "graph_global_total_timeout_seconds",
    "graph_local_total_timeout_seconds",
]
