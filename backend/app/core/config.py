"""
应用配置模块
从环境变量读取配置
"""

import os
from pathlib import Path
from typing import List
from dotenv import load_dotenv

# backend 目录（app/core/config.py 位于 backend/app/core/config.py）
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

# 数据目录
DATA_DIR = BASE_DIR / "data"
LOAD_DIR = DATA_DIR / "01_load_documents"
CHUNK_DIR = DATA_DIR / "02_chunk_documents"
EMBED_DIR = DATA_DIR / "03_embedding_documents"
VECTOR_COLLECTION_DIR = DATA_DIR / "04_vector_collections"
TEMP_DIR = DATA_DIR / "temp"

# 配置目录
CONFIG_DIR = BASE_DIR / "config"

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
        f"mysql+aiomysql://{DB_USER}@{DB_HOST}:{DB_PORT}/{DB_NAME}"
        f"?charset={DB_CHARSET}"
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

# 确保数据目录存在
for dir_path in [
    DATA_DIR,
    LOAD_DIR,
    CHUNK_DIR,
    EMBED_DIR,
    VECTOR_COLLECTION_DIR,
    TEMP_DIR,
]:
    dir_path.mkdir(parents=True, exist_ok=True)
