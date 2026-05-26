"""
RAG Workbench 主入口（Phase A）

共享基础设施已就绪：auth / user / core。
子包 Router 在各自 Phase 完成后逐步取消注释。
"""

import json
import os
from contextlib import asynccontextmanager

os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.core.config import APP_NAME, APP_VERSION, CORS_ORIGINS
from app.core.database import check_db_connection, close_database, init_db
from app.core.logging import configure_third_party_loggers, setup_logger
from app.core.auth_middleware import AuthMiddleware
from lite_model_layer.utils.app_context import configure as configure_app_context

# 导入所有数据库模型，确保 init_db() 能创建所有表
import app.models  # noqa: F401

from app.router.auth_api import router as auth_router
from app.router.llm_studio import router as studio_router
from app.router.data_hub import router as hub_router
from app.router.graph_rag import router as rag_router

logger = setup_logger(__name__)


class CustomJSONResponse(JSONResponse):
    """自定义 JSON 响应，支持 NaN/Infinity 序列化"""

    def render(self, content) -> bytes:
        return json.dumps(
            content,
            ensure_ascii=False,
            allow_nan=True,
            indent=None,
            separators=(",", ":"),
        ).encode("utf-8")


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_third_party_loggers()

    if os.getenv("TESTING") != "true":
        try:
            db_ok = await check_db_connection(retry=2, timeout=5.0)
            if db_ok:
                from app.core.init_data import run_init_data
                await init_db()
                await run_init_data()
                logger.info("[启动] 数据库初始化完成")
            else:
                logger.warning("[启动] 数据库连接失败，部分功能不可用")
        except Exception as e:
            logger.error("[启动] 启动初始化失败 错误=%s", e)

    from app.core.cache import get_redis as _get_redis
    from app.core.database import AsyncSessionLocal as _AsyncSessionLocal
    configure_app_context(
        async_session_local=_AsyncSessionLocal,
        redis_factory=_get_redis,
    )
    logger.info("[启动] app_context 注入完成")

    yield

    await close_database()
    logger.info("[关闭] 数据库连接池已关闭")


def create_app() -> FastAPI:
    app = FastAPI(
        title=APP_NAME,
        version=APP_VERSION,
        description="Modular monolith — assembles lite_model_layer, lite_knowledge_layer, lite_graph_rag_app",
        default_response_class=CustomJSONResponse,
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.add_middleware(AuthMiddleware)

    app.include_router(auth_router, prefix="/api/v1")

    # Phase B
    app.include_router(studio_router, prefix="/api/v1", tags=["llm-studio"])
    # Phase C
    app.include_router(hub_router, prefix="/api/v1", tags=["data-hub"])
    # Phase D
    app.include_router(rag_router, prefix="/api/v1", tags=["graph-rag"])

    @app.get("/api/health", tags=["health"])
    async def health() -> JSONResponse:
        return JSONResponse({"status": "ok"})

    return app


app = create_app()
