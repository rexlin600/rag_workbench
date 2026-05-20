"""
日志配置
"""
import logging
import os
import re
import sys
from contextvars import ContextVar
from logging.handlers import RotatingFileHandler

from src.core.config import LOG_DIR

# 请求级别追踪 ID — 在每个请求入口处通过 request_id_var.set() 注入
request_id_var: ContextVar[str] = ContextVar('request_id', default='-')

# 日志格式：包含 request_id 以便按请求过滤日志
LOG_FORMAT = "%(asctime)s | %(levelname)-8s | %(request_id)s | %(name)s | %(message)s"
DATE_FORMAT = '%Y-%m-%d %H:%M:%S'
TIMESTAMP_WIDTH = 19
LEVEL_WIDTH = 5
REQUEST_ID_WIDTH = 8
LOGGER_WIDTH = 50

_MESSAGE_KEY_TRANSLATIONS = (
    ("provider_code=", "提供方代码="),
    ("embedding_provider=", "嵌入提供方="),
    ("embedding_model=", "嵌入模型="),
    ("input_tokens=", "输入tokens="),
    ("output_tokens=", "输出tokens="),
    ("total_tokens=", "总tokens="),
    ("latency_ms=", "耗时毫秒="),
    ("latency_s=", "耗时秒="),
    ("generation_time_s=", "生成耗时秒="),
    ("recall_top_k=", "召回上限="),
    ("recall_count=", "召回数量="),
    ("candidate_docs=", "候选文档数="),
    ("used_docs=", "使用文档数="),
    ("current_tokens=", "当前tokens="),
    ("available=", "可用tokens="),
    ("max_input=", "最大输入tokens="),
    ("original_chars=", "原始字数="),
    ("rewritten_chars=", "重写字数="),
    ("summary_preview=", "摘要预览="),
    ("q_preview=", "问题预览="),
    ("a_preview=", "回答预览="),
    ("provider=", "提供方="),
    ("model=", "模型="),
    ("status=", "状态="),
    ("reason=", "原因="),
    ("source=", "来源="),
    ("enabled=", "启用="),
    ("accepted=", "采用="),
    ("skipped=", "跳过="),
    ("状态=stream_completed", "状态=流式完成"),
    ("状态=completed", "状态=完成"),
    ("状态=start", "状态=开始"),
    ("状态=failed", "状态=失败"),
    ("状态=running", "状态=运行中"),
    ("状态=queued", "状态=排队中"),
    ("状态=generating", "状态=生成中"),
)

# 从环境变量读取日志级别（LOG_LEVEL=DEBUG 可在开发/排障时开启详细日志）
_level_name = os.getenv('LOG_LEVEL', 'INFO').upper()
LOG_LEVEL = getattr(logging, _level_name, logging.INFO)


class _RequestIdFilter(logging.Filter):
    """将当前请求 ID 注入每条日志记录。"""
    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = request_id_var.get()
        return True


class _UvicornAccessFilter(logging.Filter):
    """根据 HTTP 状态码动态调整 uvicorn.access 的日志级别。

    默认情况下 uvicorn 访问日志全部是 INFO。
    我们将 4xx 映射为 WARNING，5xx 映射为 ERROR。
    """
    def filter(self, record: logging.LogRecord) -> bool:
        # uvicorn.access 的 record.args 通常包含 (client_addr, method, path, http_version, status_code)
        if record.name == "uvicorn.access" and len(record.args or []) >= 5:
            try:
                status_code = int(record.args[4])  # type: ignore
                if 400 <= status_code < 500:
                    record.levelno = logging.WARNING
                    record.levelname = "WARNING"
                elif status_code >= 500:
                    record.levelno = logging.ERROR
                    record.levelname = "ERROR"
            except (ValueError, TypeError, IndexError):
                pass
        return True


def _fit_width(value: str, width: int) -> str:
    """将字符串裁剪或补齐到固定宽度。"""
    return value[:width].ljust(width)


def _format_level(level_name: str) -> str:
    level_aliases = {
        "WARNING": "WARN",
        "CRITICAL": "CRIT",
    }
    return _fit_width(level_aliases.get(level_name, level_name), LEVEL_WIDTH)


def _shorten_logger_name(logger_name: str, max_length: int) -> str:
    """将超长 logger 名称压缩到固定长度，优先保留尾部关键信息。"""
    if len(logger_name) <= max_length:
        return logger_name.ljust(max_length)

    parts = logger_name.split(".")
    if len(parts) == 1:
        return f"{logger_name[:max_length - 1]}~"

    shortened = parts[:]
    for index in range(len(shortened) - 1):
        if len(".".join(shortened)) <= max_length:
            break
        if len(shortened[index]) > 1:
            shortened[index] = shortened[index][0]

    compact = ".".join(shortened)
    if len(compact) <= max_length:
        return compact.ljust(max_length)

    tail = compact[-(max_length - 1):]
    return f"~{tail}"


def _normalize_message_text(message: str) -> str:
    """对日志正文做轻量统一：补主题方括号、翻译常见英文键名。"""
    normalized = message
    for src, target in _MESSAGE_KEY_TRANSLATIONS:
        normalized = normalized.replace(src, target)

    if normalized.startswith("["):
        return normalized

    first_line, sep, rest = normalized.partition("\n")

    colon_match = re.match(r"^\s*([^:：]{1,30})[:：]\s*(.+)\s*$", first_line)
    comma_match = re.match(r"^\s*([^，,]{1,24})[，,]\s*(.+)\s*$", first_line)

    if colon_match:
        topic, body = colon_match.groups()
        first_line = f"[{topic.strip()}] {body.strip()}"
    elif comma_match and " " not in comma_match.group(1):
        topic, body = comma_match.groups()
        first_line = f"[{topic.strip()}] {body.strip()}"

    if sep:
        return f"{first_line}{sep}{rest}"
    return first_line


class _AlignedFormatter(logging.Formatter):
    """输出固定列宽日志，保证消息区起始列一致。"""

    def _render_prefix(self, record: logging.LogRecord) -> tuple[str, str, str, str]:
        timestamp = _fit_width(self.formatTime(record, self.datefmt), TIMESTAMP_WIDTH)
        level = _format_level(record.levelname)
        request_id = _fit_width(str(getattr(record, "request_id", "-")), REQUEST_ID_WIDTH)
        logger_name = _shorten_logger_name(record.name, LOGGER_WIDTH)
        return timestamp, level, request_id, logger_name

    def _render_message(self, record: logging.LogRecord) -> str:
        message = _normalize_message_text(record.getMessage())
        if record.exc_info:
            message = f"{message}\n{self.formatException(record.exc_info)}"
        elif record.stack_info:
            message = f"{message}\n{self.formatStack(record.stack_info)}"
        return message

    def format(self, record: logging.LogRecord) -> str:
        timestamp, level, request_id, logger_name = self._render_prefix(record)
        return f"{timestamp} | {level} | {request_id} | {logger_name} | {self._render_message(record)}"


class _ColorFormatter(_AlignedFormatter):
    """为控制台日志增加 ANSI 颜色，同时保持固定列宽。"""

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
        timestamp, level, request_id, logger_name = self._render_prefix(record)
        message = self._render_message(record)
        level_color = self.LEVEL_COLORS.get(record.levelno, "")
        return (
            f"{self.DIM}{timestamp}{self.RESET} | "
            f"{level_color}{level}{self.RESET} | "
            f"{request_id} | "
            f"{logger_name} | "
            f"{message}"
        )


def _is_tty_stream(stream) -> bool:
    return hasattr(stream, "isatty") and stream.isatty()


def _build_formatter(use_color: bool) -> logging.Formatter:
    if use_color:
        return _ColorFormatter(datefmt=DATE_FORMAT)
    return _AlignedFormatter(datefmt=DATE_FORMAT)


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

        handler = _build_stream_handler()
        if name == "uvicorn.access":
            handler.addFilter(_UvicornAccessFilter())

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

    logger.addHandler(_build_stream_handler())
    logger.addHandler(_build_file_handler())

    return logger
