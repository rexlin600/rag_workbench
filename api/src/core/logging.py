"""
日志配置
"""
import logging
import os
import sys
import uuid
from contextvars import ContextVar
from logging.handlers import RotatingFileHandler

from src.core.config import LOG_DIR

# 请求级别追踪 ID — 在每个请求入口处通过 request_id_var.set() 注入
request_id_var: ContextVar[str] = ContextVar('request_id', default='-')

# 日志格式：包含 request_id 以便按请求过滤日志
LOG_FORMAT = '%(asctime)s [%(request_id)s] %(name)s %(levelname)s %(message)s'
DATE_FORMAT = '%Y-%m-%d %H:%M:%S'

# 从环境变量读取日志级别（LOG_LEVEL=DEBUG 可在开发/排障时开启详细日志）
_level_name = os.getenv('LOG_LEVEL', 'INFO').upper()
LOG_LEVEL = getattr(logging, _level_name, logging.INFO)


class _RequestIdFilter(logging.Filter):
    """将当前请求 ID 注入每条日志记录。"""
    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = request_id_var.get()
        return True


def configure_third_party_loggers() -> None:
    """将 uvicorn 等第三方 logger 的 handler 替换为应用统一格式。"""
    formatter = logging.Formatter(LOG_FORMAT, datefmt=DATE_FORMAT)
    req_filter = _RequestIdFilter()
    for name in ("uvicorn", "uvicorn.access", "uvicorn.error"):
        lg = logging.getLogger(name)
        for h in lg.handlers[:]:
            lg.removeHandler(h)
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(formatter)
        handler.addFilter(req_filter)
        lg.addHandler(handler)
        lg.propagate = False


def setup_logger(name: str = __name__) -> logging.Logger:
    """设置日志记录器"""
    logger = logging.getLogger(name)
    logger.setLevel(LOG_LEVEL)
    logger.propagate = False  # 防止日志传播到 root logger 产生重复输出

    # 避免重复添加处理器
    if logger.handlers:
        return logger

    req_filter = _RequestIdFilter()
    formatter = logging.Formatter(LOG_FORMAT, datefmt=DATE_FORMAT)

    # 控制台处理器（输出到标准输出）
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(LOG_LEVEL)
    console_handler.setFormatter(formatter)
    console_handler.addFilter(req_filter)
    logger.addHandler(console_handler)

    # 文件处理器（输出到 log 目录）
    # 使用 RotatingFileHandler 实现日志轮转，单个文件最大 10MB，保留 5 个备份文件
    log_file = LOG_DIR / "rag_workbench.log"
    file_handler = RotatingFileHandler(
        log_file,
        maxBytes=10 * 1024 * 1024,  # 10MB
        backupCount=5,
        encoding='utf-8'
    )
    file_handler.setLevel(LOG_LEVEL)
    file_handler.setFormatter(formatter)
    file_handler.addFilter(req_filter)
    logger.addHandler(file_handler)

    return logger

