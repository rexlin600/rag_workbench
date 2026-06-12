"""graphrag_app 服务入口（port 8080）"""

import json
import os
import sys
from contextlib import asynccontextmanager
from pathlib import Path

os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

# 将 HuggingFace 相关库的缓存目录重定向到 RUNTIME_CACHE_ROOT，避免下载到工程 CWD
from graphrag_app.utils.runtime_paths_util import RUNTIME_CACHE_ROOT as _RUNTIME_CACHE_ROOT
_HF_CACHE_ROOT = _RUNTIME_CACHE_ROOT / "huggingface"
_HF_CACHE_ROOT.mkdir(parents=True, exist_ok=True)
os.environ.setdefault("HF_HOME", str(_HF_CACHE_ROOT))
os.environ.setdefault("HF_HUB_CACHE", str(_HF_CACHE_ROOT / "hub"))
os.environ.setdefault("SENTENCE_TRANSFORMERS_HOME", str(_HF_CACHE_ROOT / "sentence-transformers"))

from fastapi import FastAPI  # noqa: E402
from fastapi.middleware.cors import CORSMiddleware  # noqa: E402
from fastapi.responses import JSONResponse  # noqa: E402

from graphrag_app.core.config import APP_NAME, APP_VERSION, CORS_ORIGINS  # noqa: E402
from graphrag_app.core.database import check_db_connection, close_database, init_db  # noqa: E402
from graphrag_app.core.logger import configure_third_party_loggers, setup_logger  # noqa: E402
from graphrag_app.core.auth.middleware import AuthMiddleware, RequestIdMiddleware  # noqa: E402
from graphrag_app.utils.app_context_util import configure as configure_app_context  # noqa: E402

import graphrag_app.models  # noqa: F401, E402 — 注册 ORM 表

from graphrag_app.routers import router as rag_router  # noqa: E402

logger = setup_logger(__name__)

_VECTOR_DB_SEEDS = [
    {
        "provider": "Alibaba",
        "provider_display_name": "阿里云",
        "vector_db_name": "DashVector",
        "vector_db_display_name": "DashVector",
        "description": "阿里云向量检索服务，支持高性能向量检索，适合中大规模生产环境",
        "is_local": False,
        "parameters": [],
        "enable": True,
    },
    {
        "provider": "Milvus",
        "provider_display_name": "Milvus",
        "vector_db_name": "Milvus",
        "vector_db_display_name": "Milvus",
        "description": "开源向量数据库，支持本地部署和云托管，灵活度高",
        "is_local": True,
        "parameters": [],
        "enable": True,
    },
    {
        "provider": "Chroma",
        "provider_display_name": "Chroma",
        "vector_db_name": "Chroma",
        "vector_db_display_name": "Chroma",
        "description": "轻量级开源向量数据库，适合小规模本地开发和测试",
        "is_local": True,
        "parameters": [],
        "enable": True,
    },
]


async def _seed_vector_databases() -> None:
    from sqlalchemy import select
    from graphrag_app.core.database import AsyncSessionLocal
    from graphrag_app.models.vector_database import VectorDatabase

    try:
        async with AsyncSessionLocal() as session:
            result = await session.execute(
                select(VectorDatabase).where(VectorDatabase.deleted_flag.is_(False)).limit(1)
            )
            if result.scalar_one_or_none() is not None:
                return

            for seed in _VECTOR_DB_SEEDS:
                db = VectorDatabase(**seed)
                session.add(db)
            await session.commit()
            logger.info("[启动] 已写入 %d 条向量数据库种子数据", len(_VECTOR_DB_SEEDS))
    except Exception as e:
        logger.warning("[启动] 向量数据库种子数据写入失败 错误=%s", e)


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
    """同步预热 jieba，在线程中执行避免阻塞事件循环。"""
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
                await _seed_vector_databases()
                logger.info("[启动] 数据库初始化完成")
            else:
                logger.warning("[启动] 数据库连接失败，部分功能不可用")
        except Exception as e:
            logger.error("[启动] 启动初始化失败 错误=%s", e)

    # jieba 冷启动预热（首次加载约 1s，放到启动阶段避免影响首个请求）
    import asyncio as _asyncio
    await _asyncio.to_thread(_prewarm_jieba_sync)
    logger.info("[启动] jieba 分词器预热完成")

    from graphrag_app.core.cache import get_redis as _get_redis
    from graphrag_app.core.database import AsyncSessionLocal as _AsyncSessionLocal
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

    # 注意：Starlette 中间件执行顺序为后注册先执行，因此 RequestIdMiddleware
    # 必须最后注册，确保它在所有中间件最外层最先执行，使 trace_id 贯穿整个请求链路。
    app.add_middleware(AuthMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        # 必须显式 expose，浏览器才允许 JS 读取自定义响应头
        # X-Access-Token: 鉴权中间件滑动续期下发的新 Token，前端拦截器需读取并刷新 localStorage
        # X-Request-ID:   请求追踪 ID，便于前端日志关联后端 trace
        expose_headers=["X-Access-Token", "X-Request-ID"],
    )
    app.add_middleware(RequestIdMiddleware)

    app.include_router(rag_router, prefix="/api/v1", tags=["graph-rag"])

    @app.get("/api/health", tags=["health"])
    async def health() -> JSONResponse:
        return JSONResponse({"status": "ok", "service": "graphrag_app"})

    return app


app = create_app()
