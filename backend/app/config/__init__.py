"""
配置模块
"""

from app.config.config import *
from app.config.database import Base, get_db, init_db, check_db_connection

__all__ = [
    # 从 config.py 导出的所有配置
    "BASE_DIR",
    "DATA_DIR",
    "LOAD_DIR",
    "CHUNK_DIR",
    "EMBED_DIR",
    "VECTOR_COLLECTION_DIR",
    "TEMP_DIR",
    "CONFIG_DIR",
    "CORS_ORIGINS",
    "API_V1_PREFIX",
    "APP_NAME",
    "APP_VERSION",
    "DEBUG",
    "HOST",
    "PORT",
    "DB_HOST",
    "DB_PORT",
    "DB_USER",
    "DB_PASSWORD",
    "DB_NAME",
    "DB_CHARSET",
    "DATABASE_URL",
    "DB_POOL_SIZE",
    "DB_MAX_OVERFLOW",
    "DB_POOL_RECYCLE",
    "DB_ECHO",
    # 从 database.py 导出的函数和类
    "Base",
    "get_db",
    "init_db",
    "check_db_connection",
]
