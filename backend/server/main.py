"""RAG Workbench 服务入口（监听端口见 .env 的 PORT，默认 8080）"""

import json
import os
import sys
from contextlib import asynccontextmanager
from pathlib import Path

os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")

_SERVICE_DIR = Path(__file__).resolve().parent
_REPO_DIR = _SERVICE_DIR.parent
for _path in (str(_REPO_DIR),):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from foundation.utils.runtime_paths_util import (
    RUNTIME_CACHE_ROOT as _RUNTIME_CACHE_ROOT,  # noqa: E402
)

_HF_CACHE_ROOT = _RUNTIME_CACHE_ROOT / "huggingface"
_HF_CACHE_ROOT.mkdir(parents=True, exist_ok=True)
os.environ.setdefault("HF_HOME", str(_HF_CACHE_ROOT))
os.environ.setdefault("HF_HUB_CACHE", str(_HF_CACHE_ROOT / "hub"))
os.environ.setdefault("SENTENCE_TRANSFORMERS_HOME", str(_HF_CACHE_ROOT / "sentence-transformers"))

from fastapi import FastAPI, Request  # noqa: E402
from fastapi.encoders import jsonable_encoder  # noqa: E402
from fastapi.exceptions import RequestValidationError  # noqa: E402
from fastapi.middleware.cors import CORSMiddleware  # noqa: E402
from fastapi.responses import JSONResponse  # noqa: E402

import foundation.domains  # noqa: F401, E402
from foundation.infra.config import APP_NAME, APP_VERSION, CORS_ORIGINS  # noqa: E402
from foundation.infra.database import check_db_connection, close_database, engine, init_db  # noqa: E402
from foundation.infra.logger import configure_third_party_loggers, setup_logger  # noqa: E402
from server.middleware import RequestIdMiddleware  # noqa: E402
from server.openapi import (  # noqa: E402
    OPENAPI_DESCRIPTION,
    OPENAPI_TAGS,
    OPENAPI_URL,
    docs_router,
)
from server.routers import router as api_router  # noqa: E402
from foundation.utils.app_context_util import configure as configure_app_context  # noqa: E402

logger = setup_logger(__name__)
configure_third_party_loggers()


class CustomJSONResponse(JSONResponse):
    def render(self, content) -> bytes:
        return json.dumps(
            content,
            ensure_ascii=False,
            allow_nan=True,
            indent=None,
            separators=(",", ":"),
        ).encode("utf-8")


def _prewarm_jieba_sync() -> None:
    """同步预热 jieba，避免 DashVector 稀疏编码首次请求卡住。"""
    try:
        import logging as _logging

        import jieba

        jieba.setLogLevel(_logging.WARNING)
        list(jieba.cut("预热"))
    except ImportError:
        pass
    except Exception:
        pass


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_third_party_loggers()

    if os.getenv("TESTING") != "true":
        try:
            db_ok = await check_db_connection(retry=2, timeout=5.0)
            if db_ok:
                await init_db()
                logger.info("[启动] 数据库初始化完成")

                # 内置默认向量库（PostgreSQL/pgvector）：启动期探测 + 配置行保障（幂等）
                try:
                    from foundation.infra.database import AsyncSessionLocal as _session_local
                    from server.services.configuration.vector_store_registry.bootstrap import (
                        ensure_builtin_vector_database,
                        probe_and_ensure_pgvector,
                    )

                    async with _session_local() as _session:
                        pg_ready, pg_detail = True, ""
                        try:
                            pg_ready, pg_detail = await probe_and_ensure_pgvector(_session)
                        except Exception as e:  # noqa: BLE001
                            pg_ready, pg_detail = False, str(e)
                        if not pg_ready:
                            logger.warning(
                                "[启动] pgvector 不可用，PostgreSQL 向量库暂无法建集合/读写；"
                                "如需启用请检查目标库已安装 pgvector 扩展且账号具备权限 原因=%s",
                                pg_detail,
                            )
                        await ensure_builtin_vector_database(_session, pgvector_available=pg_ready)
                except Exception as e:
                    logger.warning("[启动] 内置默认向量库保障失败 错误=%s", e)

                # 产物登记表存量回填：为升级前已产生的产物文件补登记（幂等）。
                # 多 worker 下用 PG 咨询锁保证只回填一次（sqlite 测试库跳过锁）
                try:
                    import asyncio as _backfill_asyncio

                    from sqlalchemy import text as _text

                    from foundation.domains.pipeline.services.artifact_registry_service import (
                        backfill_artifacts_from_dirs,
                    )

                    async def _backfill_locked():
                        if engine.dialect.name == "postgresql":
                            async with engine.connect() as _conn:
                                await _conn.execute(_text("SELECT pg_advisory_lock(94001)"))
                                try:
                                    return await _backfill_asyncio.to_thread(backfill_artifacts_from_dirs)
                                finally:
                                    await _conn.execute(_text("SELECT pg_advisory_unlock(94001)"))
                        return await _backfill_asyncio.to_thread(backfill_artifacts_from_dirs)

                    registered = await _backfill_locked()
                    if registered:
                        logger.info("[启动] 产物登记存量回填完成 数量=%d", registered)
                except Exception as e:
                    logger.warning("[启动] 产物登记存量回填失败 错误=%s", e)
            else:
                logger.warning("[启动] 数据库连接失败，部分功能不可用")
        except Exception as e:
            logger.error("[启动] 启动初始化失败 错误=%s", e)

    import asyncio as _asyncio

    await _asyncio.to_thread(_prewarm_jieba_sync)
    logger.info("[启动] jieba 分词器预热完成")

    from foundation.infra.cache import get_redis as _get_redis
    from foundation.infra.database import AsyncSessionLocal as _AsyncSessionLocal

    configure_app_context(
        async_session_local=_AsyncSessionLocal,
        redis_factory=_get_redis,
    )
    logger.info("[启动] app_context 注入完成")

    # 评测执行已拆至独立 eval worker 进程：中断评测的回收改由 worker
    # 启动时按心跳判定（eval_worker_claim.fail_stale_runs），API 侧不再
    # "启动即回收"——多 worker 下那会误杀其他进程正在执行的 run。

    yield

    await close_database()
    logger.info("[关闭] 数据库连接池已关闭")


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

    @app.exception_handler(RequestValidationError)
    async def request_validation_exception_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        logger.warning(
            "[请求校验失败] 方法=%s 路径=%s 错误=%s",
            request.method,
            request.url.path,
            json.dumps(jsonable_encoder(exc.errors()), ensure_ascii=False),
        )
        return JSONResponse(status_code=422, content={"detail": jsonable_encoder(exc.errors())})

    @app.get("/api/health", tags=["health"])
    async def health() -> JSONResponse:
        return JSONResponse({"status": "ok", "service": "server"})

    return app


app = create_app()
