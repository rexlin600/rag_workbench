"""
应用配置模块
从环境变量读取配置
"""

import os
from pathlib import Path
from typing import List

# backend 目录（app/config.py 位于 backend/app/config.py）
BASE_DIR = Path(__file__).parent.parent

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
API_V1_PREFIX = "/api"

# 应用配置
APP_NAME = "RAG Workbench"
APP_VERSION = "1.0.0"
DEBUG = os.getenv("DEBUG", "false").lower() == "true"

# 服务器配置
HOST = os.getenv("HOST", "0.0.0.0")
PORT = int(os.getenv("PORT", "4000"))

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
