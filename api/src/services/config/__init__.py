"""
配置管理服务模块
"""

# 直接从 src.core.config 导入配置项，避免重复加载
# 原来使用 importlib 动态导入会导致 config.py 被执行两次
from src.core.config import (
    APP_NAME,
    APP_VERSION,
    API_V1_PREFIX,
    CORS_ORIGINS,
    DATABASE_URL,
    DB_ECHO,
    DB_MAX_OVERFLOW,
    DB_POOL_RECYCLE,
    DB_POOL_SIZE,
    HOST,
    LOAD_DIR,
    ORIGINAL_DOCUMENT_DIR,
    PORT,
)

# 导入服务类
from .chunk_strategy_service import ChunkStrategyService
from .document_loaders_service import DocumentLoaderService
from .embedding_model_service import EmbeddingModelService
from .vector_database_service import VectorDatabaseService

__all__ = [
    # 配置项
    "APP_NAME",
    "APP_VERSION",
    "CORS_ORIGINS",
    "HOST",
    "PORT",
    "API_V1_PREFIX",
    "DATABASE_URL",
    "DB_POOL_SIZE",
    "DB_MAX_OVERFLOW",
    "DB_POOL_RECYCLE",
    "DB_ECHO",
    "LOAD_DIR",
    "ORIGINAL_DOCUMENT_DIR",
    # 服务类
    "ChunkStrategyService",
    "DocumentLoaderService",
    "EmbeddingModelService",
    "VectorDatabaseService",
]
