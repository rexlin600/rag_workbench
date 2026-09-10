from rag_workbench.utils import app_context_util


def test_session_local_override_takes_precedence():
    original = app_context_util._async_session_local
    app_context_util._async_session_local = object()
    override = object()
    token = app_context_util.session_local_override.set(override)
    try:
        assert app_context_util.get_async_session_local() is override
    finally:
        app_context_util.session_local_override.reset(token)
        app_context_util._async_session_local = original


def test_get_async_session_local_falls_back_to_configured_factory():
    original = app_context_util._async_session_local
    configured = object()
    app_context_util._async_session_local = configured
    token = app_context_util.session_local_override.set(None)
    try:
        assert app_context_util.get_async_session_local() is configured
    finally:
        app_context_util.session_local_override.reset(token)
        app_context_util._async_session_local = original
