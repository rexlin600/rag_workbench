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
from app.api.config import (
    load_config_manage as manage_load_config_router,
    chunk_config_manage as manage_chunk_config_router,
)
from app.api.function import load_document as function_load_router
from app.utils.logger import setup_logger
from app.config import init_db, check_db_connection

# 导入所有数据库模型，确保 init_db() 能创建所有表
from app.db import FileType, DocumentLoader, ChunkingStrategy  # noqa: F401

# 设置日志
logger = setup_logger(__name__)

# 创建 FastAPI 应用
app = FastAPI(title=APP_NAME, version=APP_VERSION)


@app.on_event("startup")
async def startup_event():
    """应用启动时的事件处理"""
    logger.info("应用启动中...")

    # 检查数据库连接
    if check_db_connection():
        # 初始化数据库表
        try:
            init_db()
            logger.info("数据库初始化完成")
        except Exception as e:
            logger.error(f"数据库初始化失败: {str(e)}")
    else:
        logger.warning("数据库连接失败，部分功能可能无法使用")


@app.on_event("shutdown")
async def shutdown_event():
    """应用关闭时的事件处理"""
    logger.info("应用关闭中...")


# 配置 CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 注册路由
app.include_router(manage_load_config_router.router, prefix="/api", tags=["manage"])
app.include_router(manage_chunk_config_router.router, prefix="/api", tags=["manage"])
app.include_router(function_load_router.router, prefix="/api", tags=["function"])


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
