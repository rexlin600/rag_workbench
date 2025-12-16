"""
RAG Workbench 后端服务
基于 FastAPI 实现
"""

import warnings

# 过滤 NumPy 版本警告和其他不重要的警告
warnings.filterwarnings("ignore", category=UserWarning)
warnings.filterwarnings("ignore", message=".*NumPy.*")

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import (
    APP_NAME,
    APP_VERSION,
    CORS_ORIGINS,
    HOST,
    PORT,
)
from app.api.v1 import (
    config as config_router,
    parse as parse_router,
    load as load_router,
    chunk as chunk_router,
    embed as embed_router,
    vector as vector_router,
    search as search_router,
)
from app.utils.logger import setup_logger

# 设置日志
logger = setup_logger(__name__)

# 创建 FastAPI 应用
app = FastAPI(title=APP_NAME, version=APP_VERSION)

# 配置 CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 注册路由
app.include_router(config_router.router, prefix="/api", tags=["config"])
app.include_router(parse_router.router, prefix="/api", tags=["parse"])
app.include_router(load_router.router, prefix="/api", tags=["load"])
app.include_router(chunk_router.router, prefix="/api", tags=["chunk"])
app.include_router(embed_router.router, prefix="/api", tags=["embed"])
app.include_router(vector_router.router, prefix="/api", tags=["vector"])
app.include_router(search_router.router, prefix="/api", tags=["search"])


@app.get("/")
async def root():
    """根路径"""
    return {
        "message": f"{APP_NAME} API",
        "version": APP_VERSION,
        "docs": "/docs",
    }


if __name__ == "__main__":
    uvicorn.run(app, host=HOST, port=PORT)
