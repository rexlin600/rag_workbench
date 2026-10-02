"""请求日志基建单测：访问日志中间件 + 队列监听器落盘。"""
import logging
import logging.handlers

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from rag_workbench.core.middleware import RequestIdMiddleware


def _app() -> FastAPI:
    app = FastAPI()
    app.add_middleware(RequestIdMiddleware)

    @app.get("/ok")
    async def ok():
        return {"status": "ok"}

    @app.get("/bad")
    async def bad():
        raise HTTPException(status_code=400, detail="参数错误")

    @app.get("/boom")
    async def boom():
        raise RuntimeError("未捕获异常")

    @app.get("/healthz")  # 与 _QUIET_PATHS 无关的对照路径
    async def healthz():
        return {"status": "ok"}

    @app.get("/api/health")  # 探活路径（_QUIET_PATHS 静默名单成员）
    async def health():
        return {"status": "ok"}

    return app


@pytest.fixture
def client():
    return TestClient(_app(), raise_server_exceptions=False)


def _access_records(caplog):
    return [
        r for r in caplog.records
        if r.name == "rag_workbench.access" and "[访问日志]" in r.getMessage()
    ]


def test_access_log_ok_line_with_rid_and_duration(client, caplog):
    with caplog.at_level(logging.INFO, logger="rag_workbench.access"):
        resp = client.get("/ok", headers={"X-Request-ID": "trace-abc-123"})
    assert resp.status_code == 200
    assert resp.headers["X-Request-ID"] == "trace-abc-123"  # 透传调用方 rid
    recs = _access_records(caplog)
    assert len(recs) == 1
    msg = recs[0].getMessage()
    assert "方法=GET" in msg and "路径=/ok" in msg and "状态=200" in msg
    assert "耗时毫秒=" in msg and "请求ID=trace-abc-123" in msg
    assert recs[0].levelname == "INFO"


def test_access_log_4xx_warns(client, caplog):
    with caplog.at_level(logging.INFO, logger="rag_workbench.access"):
        resp = client.get("/bad")
    assert resp.status_code == 400
    recs = _access_records(caplog)
    assert len(recs) == 1
    assert "状态=400" in recs[0].getMessage()
    assert recs[0].levelname == "WARNING"


def test_access_log_unhandled_exception_errors_with_traceback(client, caplog):
    with caplog.at_level(logging.INFO, logger="rag_workbench.access"):
        resp = client.get("/boom")
    assert resp.status_code == 500
    recs = _access_records(caplog)
    assert len(recs) == 1
    msg = recs[0].getMessage()
    assert "状态=500" in msg and "请求ID=" in msg
    assert recs[0].levelname == "ERROR"
    assert recs[0].exc_info is not None  # 异常必有完整栈回溯


def test_access_log_generates_rid_when_absent(client, caplog):
    with caplog.at_level(logging.INFO, logger="rag_workbench.access"):
        resp = client.get("/healthz")
    assert resp.status_code == 200
    assert len(resp.headers["X-Request-ID"]) == 8  # 8 位短 ID
    assert len(_access_records(caplog)) == 1


def test_quiet_path_skips_access_line_but_keeps_rid_header(client, caplog):
    with caplog.at_level(logging.INFO, logger="rag_workbench.access"):
        resp = client.get("/api/health")
    assert resp.status_code == 200
    assert "X-Request-ID" in resp.headers
    assert _access_records(caplog) == []  # 探活路径不打完成行


def test_queue_listener_delivers_records_with_request_id():
    """业务日志经 QueueHandler 入队 → 监听线程落到真实 handler（零丢）。"""
    from rag_workbench.core.logger import logging as rw_logging
    from rag_workbench.utils.logging_ctx_util import request_id_var

    received: list[logging.LogRecord] = []

    class _Collect(logging.Handler):
        def emit(self, record):
            received.append(record)

    listener = QueueListenerCollector(_Collect())
    logger = logging.getLogger("test.queue.access")
    logger.setLevel(logging.INFO)
    logger.propagate = False
    qh = logging.handlers.QueueHandler(listener.queue)
    qh.setLevel(logging.INFO)
    qh.addFilter(rw_logging._RequestIdFilter())  # 过滤器必须在生产侧
    logger.handlers = [qh]

    token = request_id_var.set("rid42")
    try:
        logger.info("[队列验证] 消息=hello")
    finally:
        request_id_var.reset(token)
    listener.stop()  # 停止即排空队列（atexit 同款语义）

    assert len(received) == 1
    assert received[0].getMessage() == "[队列验证] 消息=hello"
    assert received[0].request_id == "rid42"  # contextvar 在入队前已注入


class QueueListenerCollector(logging.handlers.QueueListener):
    """测试用监听器：与生产 _shared_listener 同构（queue + respect level）。"""

    def __init__(self, *handlers):
        import queue as _q

        super().__init__(_q.Queue(-1), *handlers, respect_handler_level=True)
        self.start()


def test_shared_listener_handlers_have_no_request_filter():
    """监听器内部 handler 不得挂 rid 过滤器——消费线程无请求上下文，
    会把生产侧注入的请求 ID 覆写回 "-"（rid 列全空缺陷的根因）。"""
    from rag_workbench.core.logger import logging as rw_logging

    for handler_factory in (
        rw_logging._build_stream_handler,
        rw_logging._build_file_handler,
    ):
        h = handler_factory(with_request_filter=False)
        assert not any(
            isinstance(f, rw_logging._RequestIdFilter) for f in h.filters
        )
        # 默认（直连 uvicorn 场景）仍应带过滤器
        h2 = handler_factory()
        assert any(isinstance(f, rw_logging._RequestIdFilter) for f in h2.filters)


def test_queue_end_to_end_request_id_reaches_file(tmp_path, monkeypatch):
    """端到端：contextvar → 生产侧过滤器 → 队列 → 监听线程 → 文件列注入。"""
    import queue as _q

    from rag_workbench.core.logger import logging as rw_logging
    from rag_workbench.utils.logging_ctx_util import request_id_var
    from rag_workbench.utils.runtime_paths_util import LOG_DIR

    fname = "test_queue_e2e.log"
    monkeypatch.setenv("RAGWB_LOG_FILENAME", fname)
    listener = logging.handlers.QueueListener(
        _q.Queue(-1),
        rw_logging._build_file_handler(with_request_filter=False),
        respect_handler_level=True,
    )
    listener.start()
    qh = logging.handlers.QueueHandler(listener.queue)
    qh.setLevel(logging.INFO)
    qh.addFilter(rw_logging._RequestIdFilter())

    lg = logging.getLogger("test.queue.e2e")
    lg.setLevel(logging.INFO)
    lg.propagate = False
    lg.handlers = [qh]

    token = request_id_var.set("rid7777")
    try:
        lg.info("[端到端] 消息=队列链路")
    finally:
        request_id_var.reset(token)
    listener.stop()  # 停止即排空队列

    content = (LOG_DIR / fname).read_text(encoding="utf-8")
    assert "rid7777" in content  # 请求 ID 列已注入，未被消费侧覆写
    assert "[端到端] 消息=队列链路" in content


def _make_access_record(status: int) -> logging.LogRecord:
    # uvicorn.access 的 args 形状：(%s - "%s %s HTTP/%%s" %s, client, method,
    # full_path, http_version, status_code)
    return logging.LogRecord(
        "uvicorn.access", logging.INFO, __file__, 0,
        '%s - "%s %s HTTP/%%s" %s',
        ("127.0.0.1:1", "GET", "/x", "1.1", status), None,
    )


def test_uvicorn_access_filter_demotes_by_default(monkeypatch):
    """默认整体降 DEBUG：INFO 级 handler 丢弃——与 [访问日志] 不再双行。"""
    from rag_workbench.core.logger.logging import _UvicornAccessFilter

    monkeypatch.delenv("LOG_UVICORN_ACCESS", raising=False)
    f = _UvicornAccessFilter()
    rec = _make_access_record(200)
    assert f.filter(rec) is True
    assert rec.levelno == logging.DEBUG and rec.levelname == "DEBUG"


def test_uvicorn_access_filter_restores_native_when_env_info(monkeypatch):
    from rag_workbench.core.logger.logging import _UvicornAccessFilter

    monkeypatch.setenv("LOG_UVICORN_ACCESS", "INFO")
    f = _UvicornAccessFilter()
    r200 = _make_access_record(200)
    r404 = _make_access_record(404)
    r500 = _make_access_record(500)
    for r in (r200, r404, r500):
        assert f.filter(r) is True
    assert r200.levelno == logging.INFO
    assert r404.levelno == logging.WARNING
    assert r500.levelno == logging.ERROR


def test_uvicorn_access_filter_ignores_other_loggers(monkeypatch):
    from rag_workbench.core.logger.logging import _UvicornAccessFilter

    monkeypatch.delenv("LOG_UVICORN_ACCESS", raising=False)
    rec = logging.LogRecord(
        "rag_workbench.access", logging.INFO, __file__, 0, "msg", (), None,
    )
    assert _UvicornAccessFilter().filter(rec) is True
    assert rec.levelno == logging.INFO  # 非 uvicorn.access 不动级别


def test_uvicorn_access_demotion_suppressed_by_info_gate(monkeypatch):
    """回归：过滤器必须挂 LOGGER 级——挂 handler 时 callHandlers 先门控
    （INFO>=INFO 放行）后过滤，DEBUG 标签的行仍穿透 LOG_LEVEL=INFO 打印。
    """
    import logging as _l

    from rag_workbench.core.logger.logging import _UvicornAccessFilter

    collected: list[_l.LogRecord] = []

    class Collect(_l.Handler):
        def __init__(self):
            super().__init__(level=_l.INFO)  # 生产 handler 同款 INFO 门控

        def emit(self, record):
            collected.append(record)

    lg = _l.getLogger("uvicorn.access")          # 精确名（过滤器判定依据）
    saved_handlers, saved_filters = lg.handlers[:], lg.filters[:]
    lg.setLevel(_l.DEBUG)
    lg.propagate = False
    lg.handlers = [Collect()]
    lg.filters = []
    lg.addFilter(_UvicornAccessFilter())          # 修正后的挂载位置：logger 级
    try:
        # 与 uvicorn 同款：五个独立位置参数（整体传元组会被 logging
        # 包成 1 元组，args[4] 越界——真实 uvicorn 不会这样调用）
        monkeypatch.delenv("LOG_UVICORN_ACCESS", raising=False)
        lg.info('%s - "%s %s HTTP/%%s" %s',
                "127.0.0.1:1", "GET", "/x", "1.1", 200)
        assert collected == []  # 降为 DEBUG 后被 INFO 门控真正丢弃

        monkeypatch.setenv("LOG_UVICORN_ACCESS", "INFO")
        lg.info('%s - "%s %s HTTP/%%s" %s',
                "127.0.0.1:1", "GET", "/x", "1.1", 404)
        assert len(collected) == 1                # env=info 恢复并分级
        assert collected[0].levelname == "WARNING"
    finally:
        lg.handlers = saved_handlers
        lg.filters = saved_filters


def test_configure_attaches_access_filter_to_logger():
    """装配断言：uvicorn.access 的过滤器在 logger 上，handler 上没有。"""
    from rag_workbench.core.logger import logging as rw_logging
    from rag_workbench.core.logger.logging import (
        _UvicornAccessFilter,
        configure_third_party_loggers,
    )

    configure_third_party_loggers()
    lg = logging.getLogger("uvicorn.access")
    assert any(isinstance(f, _UvicornAccessFilter) for f in lg.filters)
    for h in lg.handlers:
        assert not any(isinstance(f, _UvicornAccessFilter) for f in h.filters)
