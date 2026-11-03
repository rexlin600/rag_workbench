"""应用工厂：FastAPI 实例装配（中间件栈 / 路由 / 异常处理 / 探活）。

main.py 薄壳化后，这里是唯一组装点：
- CORS + RequestId 中间件（Starlette 后注册先执行，RequestId 必须最后注册）；
- Scalar 文档路由 + /api/v1 业务路由；
- 全局异常处理器（统一错误体）；
- 存活 / 就绪探针（server.web.health）与领域事件订阅（五域 events）。
"""

from __future__ import annotations

import json

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

import foundation.domains  # noqa: F401  — 聚合导入全部领域模型（create_all 依赖）
from foundation.infra.config import APP_NAME, APP_VERSION, CORS_ORIGINS
from server.bootstrap.errors import register_exception_handlers
from server.bootstrap.lifespan import lifespan, register_domain_events
from server.bootstrap.middleware import RequestIdMiddleware
from server.bootstrap.openapi import (
    OPENAPI_DESCRIPTION,
    OPENAPI_TAGS,
    OPENAPI_URL,
    docs_router,
)
from server.routers import router as api_router
from server.web.features import router as features_router
from server.web.health import router as health_router


class CustomJSONResponse(JSONResponse):
    def render(self, content) -> bytes:
        return json.dumps(
            content,
            ensure_ascii=False,
            allow_nan=True,
            indent=None,
            separators=(",", ":"),
        ).encode("utf-8")


def create_app() -> FastAPI:
    app = FastAPI(
        title=APP_NAME,
        version=APP_VERSION,
        description=OPENAPI_DESCRIPTION,
        openapi_url=OPENAPI_URL,
        openapi_tags=OPENAPI_TAGS,
        docs_url=None,
        redoc_url=None,
        default_response_class=CustomJSONResponse,
        lifespan=lifespan,
    )

    # Starlette 后注册先执行：RequestId 必须最后注册，保证 trace_id 贯穿整条链路
    app.add_middleware(
        CORSMiddleware,
        allow_origins=CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["X-Request-ID"],
    )
    app.add_middleware(RequestIdMiddleware)

    app.include_router(docs_router)
    app.include_router(api_router, prefix="/api/v1")
    app.include_router(health_router)
    app.include_router(features_router)
    register_exception_handlers(app)

    @app.get("/api/health", tags=["health"])
    async def health() -> JSONResponse:
        return JSONResponse({"status": "ok", "service": "server"})

    register_domain_events()
    return app


app = create_app()
