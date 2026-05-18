"""
日志配置
"""
import logging
import os
import sys
from contextvars import ContextVar
from logging.handlers import RotatingFileHandler

from src.core.config import LOG_DIR

# 请求级别追踪 ID — 在每个请求入口处通过 request_id_var.set() 注入
request_id_var: ContextVar[str] = ContextVar('request_id', default='-')

# 日志格式：包含 request_id 以便按请求过滤日志
LOG_FORMAT = "%(asctime)s | %(levelname)-8s | %(request_id)s | %(name)s | %(message)s"
DATE_FORMAT = '%Y-%m-%d %H:%M:%S'

# 从环境变量读取日志级别（LOG_LEVEL=DEBUG 可在开发/排障时开启详细日志）
_level_name = os.getenv('LOG_LEVEL', 'INFO').upper()
LOG_LEVEL = getattr(logging, _level_name, logging.INFO)


class _RequestIdFilter(logging.Filter):
    """将当前请求 ID 注入每条日志记录。"""
    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = request_id_var.get()
        return True


class _ColorFormatter(logging.Formatter):
    """为控制台日志增加 ANSI 颜色，同时保持统一字段顺序。"""

    RESET = "\033[0m"
    DIM = "\033[2m"
    LEVEL_COLORS = {
        logging.DEBUG: "\033[36m",
        logging.INFO: "\033[32m",
        logging.WARNING: "\033[33m",
        logging.ERROR: "\033[31m",
        logging.CRITICAL: "\033[35m",
    }

    def format(self, record: logging.LogRecord) -> str:
        level_color = self.LEVEL_COLORS.get(record.levelno, "")
        timestamp = self.formatTime(record, self.datefmt)
        logger_name = record.name
        request_id = getattr(record, "request_id", "-")
        message = record.getMessage()

        if record.exc_info:
            message = f"{message}\n{self.formatException(record.exc_info)}"
        elif record.stack_info:
            message = f"{message}\n{self.formatStack(record.stack_info)}"

        return (
            f"{self.DIM}{timestamp}{self.RESET} | "
            f"{level_color}{record.levelname:<8}{self.RESET} | "
            f"{request_id} | "
            f"{logger_name} | "
            f"{message}"
        )


def _is_tty_stream(stream) -> bool:
    return hasattr(stream, "isatty") and stream.isatty()


def _build_formatter(use_color: bool) -> logging.Formatter:
    if use_color:
        return _ColorFormatter(datefmt=DATE_FORMAT)
    return logging.Formatter(LOG_FORMAT, datefmt=DATE_FORMAT)


def _build_stream_handler() -> logging.Handler:
    handler = logging.StreamHandler(sys.stdout)
    handler.setLevel(LOG_LEVEL)
    handler.setFormatter(_build_formatter(use_color=_is_tty_stream(sys.stdout)))
    handler.addFilter(_RequestIdFilter())
    return handler


def _build_file_handler() -> logging.Handler:
    log_file = LOG_DIR / "rag_workbench.log"
    handler = RotatingFileHandler(
        log_file,
        maxBytes=10 * 1024 * 1024,
        backupCount=5,
        encoding="utf-8",
    )
    handler.setLevel(LOG_LEVEL)
    handler.setFormatter(_build_formatter(use_color=False))
    handler.addFilter(_RequestIdFilter())
    return handler


def configure_third_party_loggers() -> None:
    """将 uvicorn 等第三方 logger 的 handler 替换为应用统一格式。"""
    for name in ("uvicorn", "uvicorn.access", "uvicorn.error"):
        lg = logging.getLogger(name)
        lg.setLevel(LOG_LEVEL)
        for h in lg.handlers[:]:
            lg.removeHandler(h)
        lg.addHandler(_build_stream_handler())
        lg.propagate = False


def setup_logger(name: str = __name__) -> logging.Logger:
    """设置日志记录器"""
    logger = logging.getLogger(name)
    logger.setLevel(LOG_LEVEL)
    logger.propagate = False  # 防止日志传播到 root logger 产生重复输出

    # 避免重复添加处理器
    if logger.handlers:
        return logger

    logger.addHandler(_build_stream_handler())
    logger.addHandler(_build_file_handler())

    return logger
