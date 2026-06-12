"""doc_studio 服务入口（port 8080）"""

import json
import os
import sys
from contextlib import asynccontextmanager
from pathlib import Path

os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")

_SERVICE_DIR = Path(__file__).resolve().parent
_SRC_DIR = _SERVICE_DIR.parent
for _path in (str(_SERVICE_DIR), str(_SRC_DIR)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

# 将 HuggingFace 相关库的缓存目录重定向到 RUNTIME_CACHE_ROOT，避免下载到工程 CWD
from utils.runtime_paths_util import RUNTIME_CACHE_ROOT as _RUNTIME_CACHE_ROOT  # noqa: E402

_HF_CACHE_ROOT = _RUNTIME_CACHE_ROOT / "huggingface"
_HF_CACHE_ROOT.mkdir(parents=True, exist_ok=True)
os.environ.setdefault("HF_HOME", str(_HF_CACHE_ROOT))
os.environ.setdefault("HF_HUB_CACHE", str(_HF_CACHE_ROOT / "hub"))
os.environ.setdefault("SENTENCE_TRANSFORMERS_HOME", str(_HF_CACHE_ROOT / "sentence-transformers"))

from fastapi import FastAPI  # noqa: E402
from fastapi.middleware.cors import CORSMiddleware  # noqa: E402
from fastapi.responses import JSONResponse  # noqa: E402

import models  # noqa: F401, E402
from core.auth.middleware import AuthMiddleware  # noqa: E402
from core.config import APP_NAME, APP_VERSION, CORS_ORIGINS  # noqa: E402
from core.database import check_db_connection, close_database, init_db  # noqa: E402
from core.logger import configure_third_party_loggers, setup_logger  # noqa: E402
from routers.auth import router as auth_router  # noqa: E402
from routers.configuration import router as configuration_router  # noqa: E402
from routers.pipeline import router as pipeline_router  # noqa: E402
from routers.resource import router as resource_router  # noqa: E402
from utils.app_context_util import configure as configure_app_context  # noqa: E402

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


def _prewarm_jieba_sync() -> None:
    """同步预热 jieba，在线程中执行避免阻塞事件循环。

    与 graphrag_app/main.py 保持一致；DashVector 路径的入库稀疏向量编码依赖 jieba，
    冷启动首次调用约 1s，移到启动阶段避免影响首个入库请求。
    """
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
            else:
                logger.warning("[启动] 数据库连接失败，部分功能不可用")
        except Exception as e:
            logger.error("[启动] 启动初始化失败 错误=%s", e)

    import asyncio as _asyncio
    await _asyncio.to_thread(_prewarm_jieba_sync)
    logger.info("[启动] jieba 分词器预热完成")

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
        description="DocStudio — 文档工作室，提供文档加载/切块/嵌入/入库的数据加工能力",
        default_response_class=CustomJSONResponse,
        lifespan=lifespan,
    )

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

    app.include_router(auth_router, prefix="/api/v1")
    app.include_router(configuration_router, prefix="/api/v1")
    app.include_router(pipeline_router, prefix="/api/v1")
    app.include_router(resource_router, prefix="/api/v1")

    @app.get("/api/health", tags=["health"])
    async def health() -> JSONResponse:
        return JSONResponse({"status": "ok", "service": "doc_studio"})

    return app


app = create_app()
