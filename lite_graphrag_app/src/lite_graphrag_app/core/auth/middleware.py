"""Auth middleware for lite_graphrag_app — delegates to lite_platform implementation."""
from lite_platform.core.auth.middleware import AuthMiddleware  # noqa: F401

__all__ = ["AuthMiddleware"]
