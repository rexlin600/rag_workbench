"""基础设置：应用 / 存储 / 日志（config.py 按域拆分的 core 部分）。

从环境变量读取；.env 只在 backend/ 一份，四个服务共享，§分节与
settings 子模块镜像。新代码一律从 ``foundation.infra.settings`` 导入；
``foundation.infra.config`` 保留为聚合 re-export（一个迁移周期后删除）。
"""

import logging as _logging
import os
from pathlib import Path

from dotenv import load_dotenv

# backend/foundation/infra/settings/core.py -> settings/ -> infra/ -> foundation/ -> backend/ -> 仓库根
_THIS_FILE = Path(__file__).resolve()
PKG_DIR = _THIS_FILE.parents[2]           # foundation/
BACKEND_DIR = _THIS_FILE.parents[3]       # backend/（后端 workspace 根，.env 所在）
WORKSPACE_DIR = _THIS_FILE.parents[5]     # 上级 git 仓库（若有）
BASE_DIR = BACKEND_DIR                    # backward-compatible export

# 加载 .env：backend/（四个服务共享一份；§分节与 settings 子模块镜像）
if (BACKEND_DIR / ".env").exists():
    load_dotenv(BACKEND_DIR / ".env")
else:
    _logging.warning("未找到 backend/.env，请从 backend/.env.example 复制创建")


def _split_env_list(value: str) -> list[str]:
    return [item.strip() for item in value.split(",") if item.strip()]


# 服务器配置（PORT / FRONTEND_PORT 以 .env 为准；下方为未配置时的默认值）
HOST = os.getenv("HOST", "0.0.0.0")
PORT = int(os.getenv("PORT", "8080"))
FRONTEND_PORT = os.getenv("FRONTEND_PORT", "9999")

CORS_ORIGINS: list[str] = _split_env_list(
    os.getenv(
        "CORS_ORIGINS",
        f"http://localhost:{FRONTEND_PORT},http://127.0.0.1:{FRONTEND_PORT},"
        f"http://localhost:{PORT},http://127.0.0.1:{PORT}",
    )
)

API_V1_PREFIX = "/api/v1"

# JWT 与路径白名单：本期鉴权边界为受信网络/前置网关（J1 未定稿），服务端未
# 装配鉴权中间件——三项保留变量缺失时告警并用内置默认，不再阻断启动。
# 鉴权契约定稿后恢复硬校验。
_jwt_secret = os.getenv("JWT_SECRET_KEY")
if not _jwt_secret:
    import warnings as _warnings

    _warnings.warn(
        "JWT_SECRET_KEY 未设置：本期鉴权未启用（受信网络口径），使用内置默认值；"
        "鉴权契约定稿后该项恢复必填",
        stacklevel=2,
    )
    _jwt_secret = "insecure-default-jwt-secret-key"
JWT_SECRET_KEY: str = _jwt_secret
JWT_ALGORITHM = os.getenv("JWT_ALGORITHM", "HS256")
JWT_EXPIRE_MINUTES = int(os.getenv("JWT_EXPIRE_MINUTES", "120"))
JWT_REFRESH_THRESHOLD_MINUTES = int(os.getenv("JWT_REFRESH_THRESHOLD_MINUTES", "5"))
JWT_ISSUER = "foundation"

_auth_exempt_raw = os.getenv("AUTH_EXEMPT_PATHS")
_role_user_whitelist_raw = os.getenv("ROLE_USER_API_WHITELIST")

if not _auth_exempt_raw or not _role_user_whitelist_raw:
    import warnings as _warnings

    _warnings.warn(
        "AUTH_EXEMPT_PATHS / ROLE_USER_API_WHITELIST 未设置：本期鉴权未启用"
        "（受信网络口径），使用内置默认白名单；鉴权契约定稿后恢复必填",
        stacklevel=2,
    )
    _auth_exempt_raw = _auth_exempt_raw or (
        "/health,/docs,/openapi.json,/api/health"
    )
    _role_user_whitelist_raw = _role_user_whitelist_raw or "/api/v1"

AUTH_EXEMPT_PATHS = _split_env_list(_auth_exempt_raw)
ROLE_USER_API_WHITELIST = _split_env_list(_role_user_whitelist_raw)

APP_NAME = "RAG Workbench"
APP_VERSION = "1.0.0"
DEBUG = os.getenv("DEBUG", "false").lower() == "true"
API_LOG_MAX_LENGTH = int(os.getenv("API_LOG_MAX_LENGTH", "500"))

# ─── 存储：PostgreSQL ────────────────────────────────────────────────────────

DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = int(os.getenv("DB_PORT", "5432"))
DB_USER = os.getenv("DB_USER", "root")
DB_PASSWORD = os.getenv("DB_PASSWORD", "")
DB_NAME = os.getenv("DB_NAME", "foundation")

if DB_PASSWORD:
    DATABASE_URL = f"postgresql+asyncpg://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}"
else:
    DATABASE_URL = f"postgresql+asyncpg://{DB_USER}@{DB_HOST}:{DB_PORT}/{DB_NAME}"

DB_POOL_SIZE = int(os.getenv("DB_POOL_SIZE", "5"))
DB_MAX_OVERFLOW = int(os.getenv("DB_MAX_OVERFLOW", "10"))
DB_POOL_TIMEOUT = int(os.getenv("DB_POOL_TIMEOUT", "30"))
DB_POOL_RECYCLE = int(os.getenv("DB_POOL_RECYCLE", "3600"))
DB_ECHO = os.getenv("DB_ECHO", "false").lower() == "true"

# ─── 存储：Redis ─────────────────────────────────────────────────────────────

REDIS_HOST = os.getenv("REDIS_HOST", "localhost")
REDIS_PORT = int(os.getenv("REDIS_PORT", "6379"))
REDIS_DB = int(os.getenv("REDIS_DB", "0"))
REDIS_PASSWORD = os.getenv("REDIS_PASSWORD") or None
REDIS_MAX_CONNECTIONS = int(os.getenv("REDIS_MAX_CONNECTIONS", "200"))

# 父子切块（Small-to-Big）父块 Redis 读穿缓存
# embedding_id 含每次 embed 运行的新 UUID，集合重灌后旧 key 永不被命中，TTL 负责回收
PARENT_CACHE_TTL_SECONDS = int(os.getenv("PARENT_CACHE_TTL_SECONDS", "86400"))
PARENT_CACHE_NEGATIVE_TTL_SECONDS = int(os.getenv("PARENT_CACHE_NEGATIVE_TTL_SECONDS", "60"))

# ─── 日志与模型资产 ──────────────────────────────────────────────────────────

LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()


def uvicorn_access_level() -> str:
    """uvicorn access log 的输出级别（DEBUG=不输出 / INFO=输出），运行时读 env。"""
    return os.getenv("LOG_UVICORN_ACCESS", "DEBUG").upper()


def log_filename() -> str:
    """运行日志文件名（位于 RAGWB_LOG_DIR），运行时读 env。"""
    return os.getenv("RAGWB_LOG_FILENAME", "foundation.log")


def pg_application_name(suffix: str = "") -> str:
    """pg_stat_activity 归属标识：默认按进程日志名推导（foundation/ingest/eval_runner）。

    PG_APPLICATION_NAME 可整体覆盖；suffix 区分同进程内的任务级临时引擎
    （如 ingest 的 NullPool 构建引擎）。
    """
    base = os.getenv("PG_APPLICATION_NAME") or os.path.basename(
        os.getenv("RAGWB_LOG_FILENAME", "foundation.log")
    ).removesuffix(".log")
    return f"ragwb-{base}-{suffix}" if suffix else f"ragwb-{base}"


# DashText BM25 稀疏模型（~81MB）；首次从该地址下载后缓存到 RAGWB_DATA_DIR/sparse_encoders/
DASHTEXT_BM25_MODEL_URL = os.getenv(
    "DASHTEXT_BM25_MODEL_URL",
    "https://dashvector-data.oss-cn-beijing.aliyuncs.com/public/sparsevector/bm25_zh_default.json",
).strip()
