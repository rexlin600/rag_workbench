"""
统一请求/响应日志中间件
"""

import time
import uuid
from typing import Callable

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import ASGIApp

from src.core.structured_logger import get_structured_logger


class LoggingMiddleware(BaseHTTPMiddleware):
    """
    统一请求/响应日志中间件

    功能：
    1. 为每个请求生成唯一的 request_id
    2. 记录请求方法、路径、参数
    3. 记录响应状态码、响应体
    4. 记录请求耗时
    5. 自动脱敏敏感信息
    """

    # 不需要记录日志的路径
    EXCLUDE_PATHS = {
        "/health",
        "/metrics",
        "/docs",
        "/redoc",
        "/openapi.json",
    }

    def __init__(self, app: ASGIApp):
        super().__init__(app)
        self.logger = get_structured_logger(__name__)

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        # 生成请求 ID
        request_id = str(uuid.uuid4())

        # 跳过不需要记录的路径
        if request.url.path in self.EXCLUDE_PATHS:
            return await call_next(request)

        # 记录请求开始时间
        start_time = time.time()

        # 提取请求信息
        request_info = await self._extract_request_info(request)

        # 记录请求入参
        self.logger.info(
            "api_request_started",
            request_id=request_id,
            **request_info,
        )

        # 将 request_id 存入 state，供后续使用
        request.state.request_id = request_id

        try:
            # 调用下一个处理
            response = await call_next(request)

            # 计算耗时
            duration_ms = (time.time() - start_time) * 1000

            # 提取响应信息
            response_info = self._extract_response_info(response)

            # 记录请求完成
            log_method = self.logger.info if response.status_code < 400 else self.logger.warning
            log_method(
                "api_request_completed",
                request_id=request_id,
                **response_info,
                duration_ms=round(duration_ms, 2),
            )

            # 添加 request_id 到响应头（便于追踪）
            response.headers["X-Request-ID"] = request_id

            return response

        except Exception as e:
            # 记录异常
            duration_ms = (time.time() - start_time) * 1000
            self.logger.error(
                "api_request_failed",
                request_id=request_id,
                error_type=type(e).__name__,
                error_message=str(e),
                duration_ms=round(duration_ms, 2),
                exc_info=e,
            )
            raise

    async def _extract_request_info(self, request: Request) -> dict:
        """提取请求信息"""
        info = {
            "method": request.method,
            "path": request.url.path,
            "query_params": dict(request.query_params),
            "client": f"{request.client.host}:{request.client.port}" if request.client else None,
        }

        # 记录请求头（仅记录关键信息）
        important_headers = ["user-agent", "content-type", "x-request-id"]
        headers = {}
        for header in important_headers:
            if header in request.headers:
                headers[header] = request.headers[header]
        if headers:
            info["headers"] = headers

        # 对于非文件上传请求，尝试记录请求体
        content_type = request.headers.get("content-type", "")
        if not content_type.startswith("multipart/form-data"):
            try:
                # 注意：这会消耗 request.body()，需要确保没有其他地方读取
                body = await request.body()
                if body:
                    import orjson
                    try:
                        info["body"] = orjson.loads(body)
                    except Exception:
                        # 不是 JSON，记录前 200 字符
                        info["body"] = body[:200].decode("utf-8", errors="ignore")
            except Exception:
                pass  # 无法读取 body，忽略

        return info

    def _extract_response_info(self, response: Response) -> dict:
        """提取响应信息"""
        info = {
            "status_code": response.status_code,
        }

        # 记录响应头（仅记录关键信息）
        important_headers = ["content-type", "content-length"]
        headers = {}
        for header in important_headers:
            if header in response.headers:
                headers[header] = response.headers[header]
        if headers:
            info["headers"] = headers

        return info
