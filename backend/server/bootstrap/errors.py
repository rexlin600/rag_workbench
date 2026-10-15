"""统一错误体（方案 B O4 / 总览 §5.3）。

全局唯一结构::

    { "code": "provider_error", "message": "上游超时", "detail": {...}, "trace_id": "a1b2c3" }

映射口径：
- ApiError(kind=...) 显式抛出，router 不再手拼错误响应
- ProviderError → 503/502；EndpointNotSupported → 501；ConfigLoadStrictError → 409
- 参数校验 → 422；凭据/资源被引用删除 → 409；未找到 → 404
"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from foundation.utils.logging_ctx_util import request_id_var

logger = logging.getLogger(__name__)


class ApiError(Exception):
    """业务错误：携带机器可读 code 与 HTTP 状态码，由全局处理器渲染为统一错误体。"""

    def __init__(
        self,
        *,
        code: str,
        message: str,
        http_status: int = 400,
        detail: Any = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.http_status = http_status
        self.detail = detail


def not_found(resource: str, ident: Any) -> ApiError:
    return ApiError(code="not_found", message=f"{resource} 不存在: {ident}", http_status=404)


def conflict(message: str, *, detail: Any = None) -> ApiError:
    """被引用删除 / 状态冲突等 409 语义。"""
    return ApiError(code="conflict", message=message, http_status=409, detail=detail)


def invalid_request(message: str, *, detail: Any = None) -> ApiError:
    return ApiError(code="invalid_request", message=message, http_status=422, detail=detail)


def _error_body(code: str, message: str, detail: Any = None) -> dict[str, Any]:
    return {
        "code": code,
        "message": message,
        "detail": detail if detail is not None else None,
        "trace_id": request_id_var.get() or None,
    }


def _json(status: int, code: str, message: str, detail: Any = None) -> JSONResponse:
    return JSONResponse(status_code=status, content=_error_body(code, message, detail))


def register_exception_handlers(app: FastAPI) -> None:
    """注册全局异常处理器；映射关系见模块 docstring。"""

    from foundation.domains.ai_config.services.credential_binding import (
        CredentialInUseError,
        IncompatibleCredentialError,
    )
    from foundation.domains.ai_config.services.vector_database_crud_service import (
        ParameterSchemaError,
        SensitiveParameterError,
    )

    # 具体异常类型注册专用 handler（Starlette 对注册类型不重抛，与 Exception
    # 兜底不同）——绑定校验错误由 5 个配置 CRUD 服务抛出，统一在此映射 4xx。
    @app.exception_handler(IncompatibleCredentialError)
    async def credential_incompatible_handler(
        request: Request, exc: IncompatibleCredentialError
    ) -> JSONResponse:
        logger.warning("[绑定校验失败] %s", str(exc))
        return _json(422, "credential_incompatible", str(exc))

    @app.exception_handler(SensitiveParameterError)
    async def sensitive_parameter_handler(
        request: Request, exc: SensitiveParameterError
    ) -> JSONResponse:
        logger.warning("[敏感参数拦截] %s", str(exc))
        return _json(422, "sensitive_parameter", str(exc))

    @app.exception_handler(ParameterSchemaError)
    async def parameter_schema_handler(
        request: Request, exc: ParameterSchemaError
    ) -> JSONResponse:
        logger.warning("[参数 schema 校验失败] %s", str(exc))
        return _json(422, "parameter_schema", str(exc))

    @app.exception_handler(CredentialInUseError)
    async def credential_in_use_handler(
        request: Request, exc: CredentialInUseError
    ) -> JSONResponse:
        logger.warning("[凭据被引用] %s", str(exc))
        return _json(409, "credential_in_use", str(exc))

    @app.exception_handler(ApiError)
    async def api_error_handler(request: Request, exc: ApiError) -> JSONResponse:
        if exc.http_status >= 500:
            logger.error("[业务错误] %s", exc.message, exc_info=True)
        else:
            logger.warning("[业务错误] code=%s message=%s", exc.code, exc.message)
        return _json(exc.http_status, exc.code, exc.message, exc.detail)

    @app.exception_handler(RequestValidationError)
    async def validation_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
        logger.warning(
            "[请求校验失败] 方法=%s 路径=%s 错误=%s",
            request.method,
            request.url.path,
            repr(exc.errors()),
        )
        # 保持与统一错误体同构：422 + code=validation_error，detail 保留 pydantic 原始错误列表。
        # jsonable_encoder 清洗 ctx（可能内嵌原始 ValueError 等不可 JSON 序列化对象）。
        detail = jsonable_encoder(exc.errors(), custom_encoder={
            ValueError: lambda v: str(v),
        })
        return _json(422, "validation_error", "请求参数校验失败", detail)

    @app.exception_handler(Exception)
    async def unhandled_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.error("[未处理异常] 方法=%s 路径=%s", request.method, request.url.path, exc_info=True)
        # 领域已知错误按语义映射，其余一律 500（经域门面取错误类型）
        from foundation.domains.qa.api import ConfigLoadStrictError

        if isinstance(exc, ConfigLoadStrictError):
            return _json(409, "config_load_failed", str(exc))
        return _json(500, "internal_error", "服务内部错误")
