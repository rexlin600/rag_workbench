"""qa 域路由共用设施：领域错误 → 统一错误体映射。"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from pydantic import ValidationError

from foundation.domains.qa.api import (
    QaConfigMissingError,
    QaInvalidRequestError,
    QaNotFoundError,
    QaSystemPresetReadonlyError,
)
from server.bootstrap.errors import ApiError, invalid_request, not_found

_404 = "not_found"
_422 = "invalid_request"


@contextmanager
def translate_qa_errors() -> Iterator[None]:
    """把 qa 领域异常映射为统一错误体的 ApiError（错误一律抛异常，不手拼 JSON）。"""
    try:
        yield
    except QaSystemPresetReadonlyError as exc:
        raise ApiError(
            code="system_preset_readonly",
            message=str(exc),
            http_status=409,
            detail={"preset_id": exc.preset_id},
        ) from exc
    except QaNotFoundError as exc:
        raise not_found(exc.resource, exc.ident) from exc
    except QaInvalidRequestError as exc:
        raise invalid_request(exc.message, detail=exc.detail) from exc
    except QaConfigMissingError as exc:
        raise ApiError(
            code="config_missing", message=exc.message, http_status=503
        ) from exc
    except ValidationError as exc:
        raise invalid_request(
            "问答配置校验失败", detail=exc.errors(include_url=False)
        ) from exc
    except ValueError as exc:
        # 旧编排链路以 ValueError 表达配置/参数问题（如未找到激活的 QA 默认配置）
        raise invalid_request(str(exc)) from exc
    except RuntimeError as exc:
        raise ApiError(
            code="provider_error", message=f"服务不可用: {exc}", http_status=503
        ) from exc
