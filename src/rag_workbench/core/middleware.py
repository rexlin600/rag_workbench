"""Application-wide middleware that has no identity semantics."""

import logging
import time
import uuid
from typing import Callable

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request

from rag_workbench.utils.logging_ctx_util import request_id_var

logger = logging.getLogger("rag_workbench.access")

# 不打访问完成日志的路径（探活/文档等高频无信息端点；文件日志仍由
# uvicorn.access DEBUG 层兜底）——业务接口一律记录，保证零丢日志
_QUIET_PATHS = {"/api/health", "/", "/favicon.ico"}


class RequestIdMiddleware(BaseHTTPMiddleware):
    """请求 ID 注入 + 全量访问日志（每个请求一条完成日志，零丢日志保障）。

    - 请求 ID：透传调用方 ``X-Request-ID``（截断 32 位）或生成 8 位短 ID，
      经 contextvar 注入全部业务日志行，响应头回传供端侧关联；
    - 访问日志：请求完成时记录 方法/路径/状态/耗时/请求ID/客户端 一行；
      2xx→INFO、4xx→WARNING、5xx/异常→ERROR（异常附完整栈回溯后原样抛出，
      由上层生成 500 响应）。异常路径同时保证「必有日志」。
    """

    async def dispatch(self, request: Request, call_next: Callable):
        raw = request.headers.get("X-Request-ID", "").strip()
        trace_id = raw[:32] if raw else uuid.uuid4().hex[:8]
        token = request_id_var.set(trace_id)

        method = request.method
        path = request.url.path
        client = (
            f"{request.client.host}:{request.client.port}"
            if request.client else "-"
        )
        start = time.perf_counter()
        try:
            response = await call_next(request)
            # 访问完成日志必须在 contextvar reset 之前发出——日志行的
            # 请求 ID 列由 request_id_var 注入，reset 后只剩消息内字段
            elapsed_ms = round((time.perf_counter() - start) * 1000, 1)
            if path not in _QUIET_PATHS:
                status = response.status_code
                line = (
                    "[访问日志] 方法=%s 路径=%s 状态=%d 耗时毫秒=%s 请求ID=%s 客户端=%s"
                )
                if status >= 500:
                    logger.error(line, method, path, status, elapsed_ms, trace_id, client)
                elif status >= 400:
                    logger.warning(line, method, path, status, elapsed_ms, trace_id, client)
                else:
                    logger.info(line, method, path, status, elapsed_ms, trace_id, client)
            response.headers["X-Request-ID"] = trace_id
            return response
        except Exception:
            elapsed_ms = round((time.perf_counter() - start) * 1000, 1)
            logger.error(
                "[访问日志] 方法=%s 路径=%s 状态=500 耗时毫秒=%s 请求ID=%s 客户端=%s",
                method, path, elapsed_ms, trace_id, client,
                exc_info=True,
            )
            raise
        finally:
            request_id_var.reset(token)


# 语义别名：类职责已扩展为「请求 ID + 访问日志」，保留旧名兼容既有引用
RequestLoggingMiddleware = RequestIdMiddleware
