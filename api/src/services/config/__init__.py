"""
配置管理服务模块
"""

import sys
from pathlib import Path

# 由于存在 src/core/config.py 文件和 src/core/config/ 目录的命名冲突
# 需要直接从 config.py 文件导入配置项
# 使用 importlib 来导入父目录的 config.py 模块
import importlib.util

# 获取 config.py 文件的路径（现在在 core 目录下）
config_file_path = Path(__file__).parent.parent.parent / "core" / "config.py"
spec = importlib.util.spec_from_file_location(
    "src.core.config_module", config_file_path
)
config_module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(config_module)

# 从 config.py 模块导入所有配置项
APP_NAME = config_module.APP_NAME
APP_VERSION = config_module.APP_VERSION
CORS_ORIGINS = config_module.CORS_ORIGINS
HOST = config_module.HOST
PORT = config_module.PORT
API_V1_PREFIX = config_module.API_V1_PREFIX
DATABASE_URL = config_module.DATABASE_URL
DB_POOL_SIZE = config_module.DB_POOL_SIZE
DB_MAX_OVERFLOW = config_module.DB_MAX_OVERFLOW
DB_POOL_RECYCLE = config_module.DB_POOL_RECYCLE
DB_ECHO = config_module.DB_ECHO
SECRET_KEY = config_module.SECRET_KEY
ALGORITHM = config_module.ALGORITHM
ACCESS_TOKEN_EXPIRE_MINUTES = config_module.ACCESS_TOKEN_EXPIRE_MINUTES
LOAD_DIR = config_module.LOAD_DIR
ORIGINAL_DOCUMENT_DIR = config_module.ORIGINAL_DOCUMENT_DIR

# 导入服务类
from .file_type_service import FileTypeService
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
    "SECRET_KEY",
    "ALGORITHM",
    "ACCESS_TOKEN_EXPIRE_MINUTES",
    "LOAD_DIR",
    "ORIGINAL_DOCUMENT_DIR",
    # 服务类
    "FileTypeService",
    "ChunkStrategyService",
    "DocumentLoaderService",
    "EmbeddingModelService",
    "VectorDatabaseService",
]
