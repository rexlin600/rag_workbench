"""{{APP_NAME}} 服务入口（port 8080）"""

import json
import os
import sys
from contextlib import asynccontextmanager
from pathlib import Path

os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app_template.core.config import APP_NAME, APP_VERSION, CORS_ORIGINS
from app_template.core.database import check_db_connection, close_database, init_db
from app_template.core.logger import configure_third_party_loggers, setup_logger
from app_template.core.auth.middleware import AuthMiddleware, RequestIdMiddleware
from app_template.utils.app_context_util import configure as configure_app_context

import app_template.models  # noqa: F401 — 注册 ORM 表

from app_template.routers import router as app_router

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

    from app_template.core.cache import get_redis as _get_redis
    from app_template.core.database import AsyncSessionLocal as _AsyncSessionLocal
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
        description="{{APP_NAME}} — 独立 RAG 应用服务",
        default_response_class=CustomJSONResponse,
        lifespan=lifespan,
    )

    # 注意：Starlette 中间件执行顺序为后注册先执行，因此 RequestIdMiddleware
    # 必须最后注册，确保它在所有中间件最外层最先执行，使 trace_id 贯穿整个请求链路。
    app.add_middleware(AuthMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.add_middleware(RequestIdMiddleware)

    app.include_router(app_router, prefix="/api/v1")

    @app.get("/api/health", tags=["health"])
    async def health() -> JSONResponse:
        return JSONResponse({"status": "ok", "service": "{{APP_NAME}}"})

    return app


app = create_app()
