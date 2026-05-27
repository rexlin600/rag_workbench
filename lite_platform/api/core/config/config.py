"""
lite_platform 配置模块
从环境变量读取配置
"""

import os
from pathlib import Path
from typing import List, Optional

import logging as _logging

from dotenv import load_dotenv

# api/core/config.py → ×2 → lite_platform/api/
_THIS_FILE = Path(__file__)
PKG_DIR = _THIS_FILE.parent.parent               # lite_platform/api/  （.env.example 在此）
BASE_DIR = PKG_DIR.parent                        # lite_platform/       （未来独立 repo 根）
WORKSPACE_DIR = BASE_DIR.parent                  # rag_workbench/       （uv workspace 根）

# 加载 .env：优先服务 api/ 目录，其次独立 repo 根，最后 workspace 根
for _env_candidate in [PKG_DIR / ".env", BASE_DIR / ".env", WORKSPACE_DIR / ".env"]:
    if _env_candidate.exists():
        load_dotenv(_env_candidate)
        break
else:
    _logging.warning("未找到环境变量文件，请从 .env.example 复制创建")

from core.config.runtime_paths import (
    CHUNK_DIR,
    COLLECTION_META_DIR,
    DB_DIR,
    DOCS_DIR,
    EMBED_DIR,
    LOAD_DIR,
    LOG_DIR,
    ORIGINAL_DOCUMENT_DIR,
    RUNTIME_CACHE_ROOT,
    RUNTIME_DATA_ROOT,
    RUNTIME_LOG_ROOT,
    SCRIPT_LOG_DIR,
    STORE_LOG_DIR,
    TEMP_DIR,
    TOKENIZER_CACHE_ROOT,
)


def _split_env_list(value: str) -> List[str]:
    return [item.strip() for item in value.split(",") if item.strip()]

# CORS 配置
CORS_ORIGINS: List[str] = _split_env_list(
    os.getenv(
        "CORS_ORIGINS",
        "http://localhost:9999,http://127.0.0.1:9999,http://localhost:8080",
    )
)

# API 配置
API_V1_PREFIX = "/api/v1"

# 鉴权配置
_jwt_secret = os.getenv("JWT_SECRET_KEY")
if not _jwt_secret:
    raise RuntimeError("Missing JWT_SECRET_KEY in .env — refusing to start with an insecure default")
JWT_SECRET_KEY: str = _jwt_secret
JWT_ALGORITHM = os.getenv("JWT_ALGORITHM", "HS256")
JWT_EXPIRE_MINUTES = int(os.getenv("JWT_EXPIRE_MINUTES", "120"))
JWT_REFRESH_THRESHOLD_MINUTES = int(os.getenv("JWT_REFRESH_THRESHOLD_MINUTES", "5"))
JWT_ISSUER = "lite_platform"

# Capability 服务间鉴权（service token 颁发密钥）
CAPABILITY_SERVICE_KEY: Optional[str] = os.getenv("CAPABILITY_SERVICE_KEY") or None
CAPABILITY_TOKEN_EXPIRE_HOURS = int(os.getenv("CAPABILITY_TOKEN_EXPIRE_HOURS", "24"))

# Redis 配置（用于 Token 管理）
REDIS_HOST = os.getenv("REDIS_HOST", "localhost")
REDIS_PORT = int(os.getenv("REDIS_PORT", "6379"))
REDIS_DB = int(os.getenv("REDIS_DB", "0"))
REDIS_PASSWORD = os.getenv("REDIS_PASSWORD") or None
REDIS_MAX_CONNECTIONS = int(os.getenv("REDIS_MAX_CONNECTIONS", "200"))

# 鉴权白名单配置（必须在 .env 中配置）
_auth_exempt_raw = os.getenv("AUTH_EXEMPT_PATHS")
_role_user_whitelist_raw = os.getenv("ROLE_USER_API_WHITELIST")

if not _auth_exempt_raw:
    raise RuntimeError("Missing AUTH_EXEMPT_PATHS in .env")
if not _role_user_whitelist_raw:
    raise RuntimeError("Missing ROLE_USER_API_WHITELIST in .env")

AUTH_EXEMPT_PATHS = _split_env_list(_auth_exempt_raw)
ROLE_USER_API_WHITELIST = _split_env_list(_role_user_whitelist_raw)

# 应用配置
APP_NAME = "RAG Workbench"
APP_VERSION = "1.0.0"
DEBUG = os.getenv("DEBUG", "false").lower() == "true"
API_LOG_MAX_LENGTH = int(os.getenv("API_LOG_MAX_LENGTH", "500"))

# 服务器配置
HOST = os.getenv("HOST", "0.0.0.0")
PORT = int(os.getenv("PORT", "8081"))

# 数据库配置
DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = int(os.getenv("DB_PORT", "5432"))
DB_USER = os.getenv("DB_USER", "root")
DB_PASSWORD = os.getenv("DB_PASSWORD", "")
DB_NAME = os.getenv("DB_NAME", "rag_workbench")

# 构建数据库连接URL（asyncpg）
if DB_PASSWORD:
    DATABASE_URL = (
        f"postgresql+asyncpg://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}"
    )
else:
    DATABASE_URL = (
        f"postgresql+asyncpg://{DB_USER}@{DB_HOST}:{DB_PORT}/{DB_NAME}"
    )

# 数据库连接池配置
DB_POOL_SIZE = int(os.getenv("DB_POOL_SIZE", "5"))
DB_MAX_OVERFLOW = int(os.getenv("DB_MAX_OVERFLOW", "10"))
DB_POOL_TIMEOUT = int(os.getenv("DB_POOL_TIMEOUT", "30"))
DB_POOL_RECYCLE = int(os.getenv("DB_POOL_RECYCLE", "3600"))
DB_ECHO = os.getenv("DB_ECHO", "false").lower() == "true"

# 日志级别
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()

# 运行时目录配置
DATA_DIR = RUNTIME_DATA_ROOT
CACHE_DIR = RUNTIME_CACHE_ROOT
RUNTIME_LOG_DIR = RUNTIME_LOG_ROOT

# Milvus 向量数据库配置
MILVUS_HOST = os.getenv("MILVUS_HOST")
MILVUS_PORT = os.getenv("MILVUS_PORT")
MILVUS_USER = os.getenv("MILVUS_USER")
MILVUS_PASSWORD = os.getenv("MILVUS_PASSWORD")
MILVUS_DB_NAME = os.getenv("MILVUS_DB_NAME")
MILVUS_TIMEOUT = os.getenv("MILVUS_TIMEOUT")
MILVUS_INDEX_TYPE = os.getenv("MILVUS_INDEX_TYPE")

# Chroma 向量数据库配置
CHROMA_MODE = os.getenv("CHROMA_MODE")
CHROMA_DATA_PATH = os.getenv("CHROMA_DATA_PATH")
CHROMA_HOST = os.getenv("CHROMA_HOST")
CHROMA_PORT = os.getenv("CHROMA_PORT")
