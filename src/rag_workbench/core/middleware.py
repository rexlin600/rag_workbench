"""Application-wide middleware that has no identity semantics."""

import uuid
from typing import Callable

from starlette.middleware.base import BaseHTTPMiddleware

from rag_workbench.utils.logging_ctx_util import request_id_var


class RequestIdMiddleware(BaseHTTPMiddleware):
    """Propagate a bounded request ID for caller and server-side tracing."""

    async def dispatch(self, request, call_next: Callable):
        raw = request.headers.get("X-Request-ID", "").strip()
        trace_id = raw[:32] if raw else uuid.uuid4().hex[:8]
        token = request_id_var.set(trace_id)
        try:
            response = await call_next(request)
        finally:
            request_id_var.reset(token)
        response.headers["X-Request-ID"] = trace_id
        return response
