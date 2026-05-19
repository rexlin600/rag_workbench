import logging

import pytest
from fastapi import HTTPException

import src.core.api_logger.api_logger as api_logger_module
from src.core.api_logger.api_logger import LogApiCall


def _build_capture_logger(name: str) -> logging.Logger:
    logger = logging.getLogger(name)
    logger.handlers.clear()
    logger.propagate = True
    logger.setLevel(logging.ERROR)
    return logger


@pytest.mark.asyncio
async def test_log_api_call_logs_http_exception_detail(caplog, monkeypatch) -> None:
    capture_logger = _build_capture_logger("tests.api_logger.http_exception")
    monkeypatch.setattr(api_logger_module, "logger", capture_logger)

    @LogApiCall()
    async def failing_api() -> None:
        raise HTTPException(status_code=409, detail="该评估集正在运行，请等待完成后重试")

    with caplog.at_level(logging.ERROR, logger=capture_logger.name):
        with pytest.raises(HTTPException):
            await failing_api()

    text = caplog.text
    assert "[接口异常] 类型=HTTPException" in text
    assert "[接口异常] 状态码=409" in text
    assert "[接口异常] 信息=该评估集正在运行，请等待完成后重试" in text


@pytest.mark.asyncio
async def test_log_api_call_logs_traceback_for_generic_exception(caplog, monkeypatch) -> None:
    capture_logger = _build_capture_logger("tests.api_logger.generic_exception")
    monkeypatch.setattr(api_logger_module, "logger", capture_logger)

    @LogApiCall()
    async def failing_api() -> None:
        raise RuntimeError("boom")

    with caplog.at_level(logging.ERROR, logger=capture_logger.name):
        with pytest.raises(RuntimeError):
            await failing_api()

    text = caplog.text
    assert "[接口异常] 信息=boom" in text
    assert "Traceback" in text
