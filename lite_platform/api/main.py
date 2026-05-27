"""lite_platform 服务入口（port 8081）"""

import json
import os
from contextlib import asynccontextmanager

os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from core.config import APP_NAME, APP_VERSION, CORS_ORIGINS
from core.database import check_db_connection, close_database, init_db
from core.logger import configure_third_party_loggers, setup_logger
from core.auth.middleware import AuthMiddleware
from utils.app_context_util import configure as configure_app_context

import models  # noqa: F401

from routers.auth import router as auth_router
from routers.llm import router as llm_router
from routers.configuration import router as configuration_router
from routers.pipeline import router as pipeline_router
from routers.resource import router as resource_router
from routers.internal import router as internal_router

logger = setup_logger(__name__)


class CustomJSONResponse(JSONResponse):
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
                await init_db()
                logger.info("[启动] 数据库初始化完成")
            else:
                logger.warning("[启动] 数据库连接失败，部分功能不可用")
        except Exception as e:
            logger.error("[启动] 启动初始化失败 错误=%s", e)

    from core.cache import get_redis as _get_redis
    from core.database import AsyncSessionLocal as _AsyncSessionLocal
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
        description="lite_platform — 平台服务，提供 LLM/Embedding/Rerank 配置管理与数据处理能力",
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
    app.include_router(llm_router, prefix="/api/v1", tags=["llm-studio"])
    app.include_router(configuration_router, prefix="/api/v1", tags=["data-hub"])
    app.include_router(pipeline_router, prefix="/api/v1", tags=["data-hub"])
    app.include_router(resource_router, prefix="/api/v1", tags=["data-hub"])
    app.include_router(internal_router, prefix="/api/v1")

    @app.get("/api/health", tags=["health"])
    async def health() -> JSONResponse:
        return JSONResponse({"status": "ok", "service": "lite_platform"})

    return app


app = create_app()
