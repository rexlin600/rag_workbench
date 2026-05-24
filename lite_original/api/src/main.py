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

import uuid

import uvicorn
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.background import BackgroundTask as _BackgroundTask

from src.core.auth_middleware import AuthMiddleware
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
from src.core.logging import setup_logger, configure_third_party_loggers, request_id_var

# 导入所有数据库模型，确保 init_db() 能创建所有表
import src.models  # noqa: F401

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


from contextlib import asynccontextmanager
...
@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期管理"""
    import asyncio

    # [Startup logic]
    # 统一 uvicorn 等第三方 logger 为应用日志格式（在 uvicorn 完成自身初始化后执行）
    configure_third_party_loggers()

    # 测试环境下跳过耗时的初始化
    if os.getenv("TESTING") != "true":
        # 等待一小段时间，确保 MySQL 连接完全释放（reload 场景）
        try:
            await asyncio.sleep(0.5)
        except asyncio.CancelledError:
            yield
            return

        # 检查数据库连接
        try:
            db_connected = await check_db_connection(retry=2, timeout=5.0)
            if db_connected:
                await init_db()
                logger.info("[启动] 评估表已校验完成")
                logger.info("[启动] 数据库连接成功")
            else:
                logger.warning("[启动] 数据库连接失败 部分功能可能无法使用")
        except Exception as e:
            logger.error(f"[启动] 启动过程失败 错误={str(e)}")

    try:
        yield
    except asyncio.CancelledError:
        logger.debug("[关闭] 应用被取消（reload/停止），跳过清理")
        return

    # [Shutdown logic]
    # 关闭数据库连接池
    try:
        await close_database()
    except Exception as e:
        logger.error(f"[关闭] 关闭数据库连接池失败 错误={str(e)}")

    # 关闭 Redis 连接池
    try:
        from src.core.cache import get_redis
        await get_redis().aclose()
        logger.info("[关闭] Redis连接已关闭")
    except Exception as e:
        logger.error(f"[关闭] 关闭Redis连接失败 错误={e}")


# 创建 FastAPI 应用
app = FastAPI(
    title=APP_NAME,
    version=APP_VERSION,
    description="RAG Workbench 后端 API 服务",
    default_response_class=CustomJSONResponse,  # 使用自定义响应类
    lifespan=lifespan,
)


# 删除原有的 @app.on_event 装饰器定义的函数
# @app.on_event("startup")
# async def startup_event():
#     ...
# @app.on_event("shutdown")
# async def shutdown_event():
#     ...


# 请求 ID 中间件 — 为每个请求注入唯一 ID，贯穿整条日志链路
@app.middleware("http")
async def _request_id_middleware(request: Request, call_next):
    req_id = str(uuid.uuid4())[:8]
    token = request_id_var.set(req_id)
    try:
        response = await call_next(request)
    except Exception:
        request_id_var.reset(token)
        raise
    response.headers["X-Request-ID"] = req_id
    # Reset the ContextVar token after the full response is sent.
    # BackgroundTask is awaited in the main request task context (not a new
    # context), so reset(token) is valid here — unlike an async generator
    # body wrapper, which runs in its own isolated context and raises
    # ValueError: Token was created in a different Context.
    existing_bg = response.background

    async def _cleanup():
        request_id_var.reset(token)
        if existing_bg is not None:
            await existing_bg()

    response.background = _BackgroundTask(_cleanup)
    return response


# 全局鉴权中间件（先添加，确保 CORS 能包裹鉴权响应）
app.add_middleware(AuthMiddleware)

# 配置 CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Access-Token"],
)

# 注册 API 路由
from src.controller.auth import auth_api
from src.controller.chat import chat_api, document_qa_api
from src.controller.configuration import (
    chunk_strategy_api,
    document_loaders_api,
    embedding_model_api,
    llm_config_api,
    prompt_template_manage_api,
    qa_config_defaults_api,
    rag_graph_api,
    rerank_config_api,
    vector_database_api,
)
from src.controller.evaluation import eval_set_api, evaluation_api
from src.controller.pipeline import (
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

# 鉴权路由
app.include_router(auth_api.router, prefix=API_V1_PREFIX)

# 配置管理路由
app.include_router(chunk_strategy_api.router, prefix=API_V1_PREFIX)
app.include_router(document_loaders_api.router, prefix=API_V1_PREFIX)
app.include_router(embedding_model_api.router, prefix=API_V1_PREFIX)
app.include_router(llm_config_api.router, prefix=API_V1_PREFIX)
app.include_router(prompt_template_manage_api.router, prefix=API_V1_PREFIX)
app.include_router(qa_config_defaults_api.router, prefix=API_V1_PREFIX)
app.include_router(rag_graph_api.router, prefix=API_V1_PREFIX)
app.include_router(rerank_config_api.router, prefix=API_V1_PREFIX)
app.include_router(vector_database_api.router, prefix=API_V1_PREFIX)

# 文档加工路由
app.include_router(load_document_api.router, prefix=API_V1_PREFIX)
app.include_router(chunk_document_api.router, prefix=API_V1_PREFIX)
app.include_router(embedding_document_api.router, prefix=API_V1_PREFIX)
app.include_router(collection_func_api.router, prefix=API_V1_PREFIX)
app.include_router(vector_store_api.router, prefix=API_V1_PREFIX)
app.include_router(similarity_search_api.router, prefix=API_V1_PREFIX)

# 知识问答路由
app.include_router(document_qa_api.router, prefix=API_V1_PREFIX)
app.include_router(chat_api.router, prefix=API_V1_PREFIX)

# 评估分析路由
app.include_router(evaluation_api.router, prefix=API_V1_PREFIX)
app.include_router(eval_set_api.router, prefix=API_V1_PREFIX)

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
