"""
应用配置模块
从环境变量读取配置
"""

import os
from pathlib import Path
from typing import List

from dotenv import load_dotenv
from loguru import logger

# api 目录（src/core/config.py 位于 api/src/core/config.py）
API_DIR = Path(__file__).parent.parent.parent
# 项目根目录（api 的上一级）
BASE_DIR = API_DIR.parent

# 加载 .env 文件（从 api 目录加载）
env_file = API_DIR / ".env"
if env_file.exists():
    load_dotenv(env_file)
else:
    logger.warning(f"未找到环境变量文件: {env_file}，请从 .env.example 复制创建")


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

# Redis 配置（用于 Token 管理）
REDIS_HOST = os.getenv("REDIS_HOST", "localhost")
REDIS_PORT = int(os.getenv("REDIS_PORT", "6379"))
REDIS_DB = int(os.getenv("REDIS_DB", "0"))
REDIS_PASSWORD = os.getenv("REDIS_PASSWORD") or None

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

# 服务器配置
HOST = os.getenv("HOST", "0.0.0.0")
PORT = int(os.getenv("PORT", "8080"))

# 数据库配置
DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = int(os.getenv("DB_PORT", "5432"))
DB_USER = os.getenv("DB_USER", "root")
DB_PASSWORD = os.getenv("DB_PASSWORD", "")
DB_NAME = os.getenv("DB_NAME", "rag_workbench")
DB_CHARSET = os.getenv("DB_CHARSET", "utf8mb4")

# 构建数据库连接URL（用于 SQLModel）
# SQLModel 使用 asyncpg 需要 postgresql+asyncpg:// 协议
# PostgreSQL 默认使用 UTF-8，无需 charset 参数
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
DB_POOL_RECYCLE = int(os.getenv("DB_POOL_RECYCLE", "3600"))  # 1小时
DB_ECHO = os.getenv("DB_ECHO", "false").lower() == "true"  # 是否打印SQL语句

# 数据目录配置（数据库、临时文件、日志等）
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

# 临时文件目录配置
TEMP_DIR = DATA_DIR / "temp"
TEMP_DIR.mkdir(parents=True, exist_ok=True)

# 文件加载目录配置
LOAD_DIR = TEMP_DIR / "loaded_document"
LOAD_DIR.mkdir(parents=True, exist_ok=True)

# 原始文档目录配置（上传的文件保存目录，不删除）
ORIGINAL_DOCUMENT_DIR = TEMP_DIR / "original_document"
ORIGINAL_DOCUMENT_DIR.mkdir(parents=True, exist_ok=True)

# 日志目录配置
LOG_DIR = DATA_DIR / "logs"
LOG_DIR.mkdir(parents=True, exist_ok=True)

# 数据库目录配置
DB_DIR = DATA_DIR / "db"
DB_DIR.mkdir(parents=True, exist_ok=True)

# 文档目录配置
DOCS_DIR = DATA_DIR / "docs"
DOCS_DIR.mkdir(parents=True, exist_ok=True)
