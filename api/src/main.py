"""
RAG Workbench 后端服务
基于 FastAPI + SQLModel + Uvicorn + aiomysql 实现
"""

import os

# 禁用 tokenizers 并行化警告（避免多进程环境中的警告）
os.environ["TOKENIZERS_PARALLELISM"] = "false"

import json
import warnings

# 过滤 NumPy 版本警告和其他不重要的警告
warnings.filterwarnings("ignore", category=UserWarning)
warnings.filterwarnings("ignore", message=".*NumPy.*")

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from src.core.config import (
    API_V1_PREFIX,
    APP_NAME,
    APP_VERSION,
    CORS_ORIGINS,
    DEBUG,
    HOST,
    PORT,
)
from src.core.database import check_db_connection, close_database, init_db, get_session
from src.core.init_data import init_all_default_data
from src.core.logging import setup_logger

# 导入所有数据库模型，确保 init_db() 能创建所有表

# 设置日志
logger = setup_logger(__name__)


class CustomJSONResponse(JSONResponse):
    """自定义 JSON 响应类，确保浮点数保留足够精度"""

    def render(self, content) -> bytes:
        """重写 render 方法，自定义 JSON 序列化"""
        # 使用 ensure_ascii=False 保留中文，indent=None 压缩输出
        # separators=(', ', ': ') 是默认分隔符
        return json.dumps(
            content,
            ensure_ascii=False,
            allow_nan=True,  # 允许 NaN 和 Infinity
            indent=None,
            separators=(',', ':'),
        ).encode('utf-8')


# 创建 FastAPI 应用
app = FastAPI(
    title=APP_NAME,
    version=APP_VERSION,
    description="RAG Workbench 后端 API 服务",
    default_response_class=CustomJSONResponse,  # 使用自定义响应类
)


@app.on_event("startup")
async def startup_event():
    """应用启动时的事件处理"""
    logger.info("应用启动中...")

    # 等待一小段时间，确保 MySQL 连接完全释放（reload 场景）
    import asyncio
    await asyncio.sleep(0.5)

    # 检查数据库连接（reload 场景增加重试）
    try:
        # reload 场景使用更长的超时和重试
        db_connected = await check_db_connection(retry=2, timeout=5.0)

        if db_connected:
            # 初始化数据库表
            try:
                await init_db()
                logger.info("数据库表初始化完成")

                # 初始化默认数据
                async for session in get_session():
                    try:
                        await init_all_default_data(session)
                        logger.info("默认数据初始化完成")
                    except Exception as e:
                        logger.error(f"默认数据初始化失败: {str(e)}")
                    break  # 只需要执行一次
            except Exception as e:
                logger.error(f"数据库初始化失败: {str(e)}")
        else:
            logger.warning("数据库连接失败，部分功能可能无法使用")
    except Exception as e:
        logger.error(f"启动过程中发生错误: {str(e)}")
        # 即使数据库初始化失败，也允许应用继续启动
        logger.info("应用将继续启动，但部分功能可能不可用")


@app.on_event("shutdown")
async def shutdown_event():
    """应用关闭时的事件处理"""
    logger.info("应用关闭中...")

    # 关闭数据库连接池
    try:
        await close_database()
    except Exception as e:
        logger.error(f"关闭数据库连接池时发生错误: {str(e)}")

    logger.info("应用已关闭")


# 配置 CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 注册 API 路由
from src.controller.config import (
    chunk_strategy_api,
    document_loaders_api,
    embedding_model_api,
    llm_config_api,
    prompt_template_manage_api,
    rerank_config_api,
    vector_database_api,
)
from src.controller.workflow import (
    chunk_document_api,
    collection_func_api,
    embedding_document_api,
    load_document_api,
    similarity_search_api,
    vector_store_api,
)
from src.controller.resource import (
    chunked_document_api,
    embedded_document_api,
    loaded_document_api,
    collection_manage_api as resource_collection_manage_api,
    vector_data_manage_api,
)

# 配置管理路由
app.include_router(chunk_strategy_api.router, prefix=API_V1_PREFIX)
app.include_router(document_loaders_api.router, prefix=API_V1_PREFIX)
app.include_router(embedding_model_api.router, prefix=API_V1_PREFIX)
app.include_router(llm_config_api.router, prefix=API_V1_PREFIX)
app.include_router(prompt_template_manage_api.router, prefix=API_V1_PREFIX)
app.include_router(rerank_config_api.router, prefix=API_V1_PREFIX)
app.include_router(vector_database_api.router, prefix=API_V1_PREFIX)

# 功能调试路由
app.include_router(load_document_api.router, prefix=API_V1_PREFIX)
app.include_router(chunk_document_api.router, prefix=API_V1_PREFIX)
app.include_router(embedding_document_api.router, prefix=API_V1_PREFIX)
app.include_router(collection_func_api.router, prefix=API_V1_PREFIX)
app.include_router(vector_store_api.router, prefix=API_V1_PREFIX)
app.include_router(similarity_search_api.router, prefix=API_V1_PREFIX)

# 资源管理路由
app.include_router(loaded_document_api.router, prefix=API_V1_PREFIX)
app.include_router(chunked_document_api.router, prefix=API_V1_PREFIX)
app.include_router(embedded_document_api.router, prefix=API_V1_PREFIX)
app.include_router(resource_collection_manage_api.router, prefix=API_V1_PREFIX)
app.include_router(vector_data_manage_api.router, prefix=API_V1_PREFIX)


@app.get("/")
async def root():
    """根路径"""
    return {
        "message": f"{APP_NAME} API",
        "version": APP_VERSION,
        "docs": "/docs",
        "api_prefix": API_V1_PREFIX,
    }


@app.get("/health")
async def health_check():
    """健康检查接口"""
    db_status = await check_db_connection()
    return {
        "status": "healthy" if db_status else "unhealthy",
        "database": "connected" if db_status else "disconnected",
    }


if __name__ == "__main__":
    uvicorn.run(
        app,
        host=HOST,
        port=PORT,
        reload=DEBUG  # DEBUG=True 时启用自动重载，代码修改后自动重启服务器
    )
