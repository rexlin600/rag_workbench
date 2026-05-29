"""graphrag_app 服务入口（port 8080）"""

import json
import os
from contextlib import asynccontextmanager

os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from graphrag_app.core.config import APP_NAME, APP_VERSION, CORS_ORIGINS
from graphrag_app.core.database import check_db_connection, close_database, init_db
from graphrag_app.core.logger import configure_third_party_loggers, setup_logger
from graphrag_app.core.auth.middleware import AuthMiddleware
from graphrag_app.utils.app_context_util import configure as configure_app_context

import graphrag_app.models  # noqa: F401 — 注册 ORM 表

from graphrag_app.routers import router as rag_router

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
        description="graphrag_app — 独立 RAG 应用服务，提供多轮对话、检索增强生成、评估能力",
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

    app.include_router(rag_router, prefix="/api/v1", tags=["graph-rag"])

    @app.get("/api/health", tags=["health"])
    async def health() -> JSONResponse:
        return JSONResponse({"status": "ok", "service": "graphrag_app"})

    return app


app = create_app()
