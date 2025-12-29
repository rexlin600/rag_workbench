"""
应用配置模块
从环境变量读取配置
"""

import os
from pathlib import Path
from typing import List

from dotenv import load_dotenv

# api 目录（src/core/config.py 位于 api/src/core/config.py）
BASE_DIR = Path(__file__).parent.parent.parent

# 加载 .env 文件
# 优先加载项目根目录下的 .env 文件
env_file = BASE_DIR / ".env"
if env_file.exists():
    load_dotenv(env_file)
    print(f"已加载环境变量文件: {env_file}")
else:
    # 如果项目根目录没有，尝试加载当前目录的 .env
    load_dotenv()

# CORS 配置
CORS_ORIGINS: List[str] = [
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "http://localhost:4000",
]

# API 配置
API_V1_PREFIX = "/api/v1"

# 应用配置
APP_NAME = "RAG Workbench"
APP_VERSION = "1.0.0"
DEBUG = os.getenv("DEBUG", "false").lower() == "true"

# 服务器配置
HOST = os.getenv("HOST", "0.0.0.0")
PORT = int(os.getenv("PORT", "4000"))

# 数据库配置
DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = int(os.getenv("DB_PORT", "3306"))
DB_USER = os.getenv("DB_USER", "root")
DB_PASSWORD = os.getenv("DB_PASSWORD", "")
DB_NAME = os.getenv("DB_NAME", "rag_workbench")
DB_CHARSET = os.getenv("DB_CHARSET", "utf8mb4")

# 构建数据库连接URL（用于 SQLModel）
# SQLModel 使用 aiomysql 需要 mysql+aiomysql:// 协议
if DB_PASSWORD:
    DATABASE_URL = (
        f"mysql+aiomysql://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}"
        f"?charset={DB_CHARSET}"
    )
else:
    DATABASE_URL = (
        f"mysql+aiomysql://{DB_USER}@{DB_HOST}:{DB_PORT}/{DB_NAME}" f"?charset={DB_CHARSET}"
    )

# 数据库连接池配置
DB_POOL_SIZE = int(os.getenv("DB_POOL_SIZE", "5"))
DB_MAX_OVERFLOW = int(os.getenv("DB_MAX_OVERFLOW", "10"))
DB_POOL_RECYCLE = int(os.getenv("DB_POOL_RECYCLE", "3600"))  # 1小时
DB_ECHO = os.getenv("DB_ECHO", "false").lower() == "true"  # 是否打印SQL语句

# JWT 配置（用于 security.py）
SECRET_KEY = os.getenv("SECRET_KEY", "your-secret-key-change-in-production")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "30"))

# 文件加载目录配置（与 src 平级的 temp 目录）
LOAD_DIR = BASE_DIR / "temp" / "loaded_document"
LOAD_DIR.mkdir(parents=True, exist_ok=True)

# 原始文档目录配置（上传的文件保存目录，不删除，与 src 平级的 temp 目录）
ORIGINAL_DOCUMENT_DIR = BASE_DIR / "temp" / "original_document"
ORIGINAL_DOCUMENT_DIR.mkdir(parents=True, exist_ok=True)

# 日志目录配置（与 src 平级的 log 目录）
LOG_DIR = BASE_DIR / "log"
LOG_DIR.mkdir(parents=True, exist_ok=True)
