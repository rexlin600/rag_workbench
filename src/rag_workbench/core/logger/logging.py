"""
日志配置
"""
import logging
import os
import re
import sys
import warnings
from logging.handlers import RotatingFileHandler

from rag_workbench.utils.logging_ctx_util import request_id_var  # noqa: F401
from rag_workbench.utils.runtime_paths_util import LOG_DIR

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

_level_name = os.getenv('LOG_LEVEL', 'INFO').upper()
LOG_LEVEL = getattr(logging, _level_name, logging.INFO)


def _env_truthy(name: str) -> bool:
    raw = os.getenv(name)
    return raw is not None and raw.strip().lower() in ("1", "true", "yes", "on")


def _should_use_color(stream) -> bool:
    """TTY 或 FORCE_COLOR/LOG_COLOR 时着色；NO_COLOR 优先禁用。"""
    no_color = os.getenv("NO_COLOR")
    if no_color is not None and no_color != "":
        return False
    if _env_truthy("FORCE_COLOR") or _env_truthy("LOG_COLOR"):
        return True
    return _is_tty_stream(stream)


class _RequestIdFilter(logging.Filter):
    """将当前请求 ID 注入每条日志记录。"""
    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = request_id_var.get()
        return True


class _UvicornAccessFilter(logging.Filter):
    """根据 HTTP 状态码动态调整 uvicorn.access 的日志级别。"""
    def filter(self, record: logging.LogRecord) -> bool:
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
    return value[:width].ljust(width)


def _format_level(level_name: str) -> str:
    level_aliases = {
        "WARNING": "WARN",
        "CRITICAL": "CRIT",
    }
    return _fit_width(level_aliases.get(level_name, level_name), LEVEL_WIDTH)


def _shorten_logger_name(logger_name: str, max_length: int) -> str:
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
        if not _should_use_color(sys.stdout):
            return super().format(record)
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
    # 颜色在 format() 时判定，避免 dotenv 尚未加载时把无色 handler 钉死
    handler.setFormatter(_ColorFormatter(datefmt=DATE_FORMAT))
    handler.addFilter(_RequestIdFilter())
    return handler


def _build_file_handler() -> logging.Handler:
    # 独立进程（如 eval worker）通过 RAGWB_LOG_FILENAME 使用各自的日志文件，
    # 避免多个进程的 RotatingFileHandler 争抢同一文件的轮转
    log_file = LOG_DIR / os.getenv("RAGWB_LOG_FILENAME", "rag_workbench.log")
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


def _filter_third_party_warnings() -> None:
    """静默第三方库的良性 UserWarning，避免污染业务日志。

    langchain-openai 合并多次响应的 token_usage 时（RAGAS 评分的 n>1 拆分请求
    会触发），遇到 provider 返回的嵌套明细为 null（如 cached_tokens/reasoning_tokens）
    会发出 "Unexpected type for token usage: <class 'NoneType'>" 告警。该告警仅
    影响合并后 llm_output 里 usage 明细的展示值，不影响评分与 token 统计；真正
    的类型冲突（int/dict 混用）在源头单独抛 ValueError，不会被本过滤掩盖。
    filterwarnings 每次调用都在过滤列表头部插入一条，重复安装无害且可自愈。
    """
    warnings.filterwarnings("ignore", message="Unexpected type for token usage")


def configure_third_party_loggers() -> None:
    _filter_third_party_warnings()

    # 配置根 logger：使所有通过 logging.getLogger(__name__) 创建、
    # 未显式调用 setup_logger 的业务模块日志能正常输出（propagate 到 root）。
    # setup_logger 创建的 logger 设置了 propagate=False，不受影响，不会重复输出。
    root = logging.getLogger()
    root.setLevel(LOG_LEVEL)
    if not root.handlers:
        root.addHandler(_build_stream_handler())
        root.addHandler(_build_file_handler())

    for name in ("httpx", "httpcore"):
        logging.getLogger(name).setLevel(logging.WARNING)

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
    logger = logging.getLogger(name)
    logger.setLevel(LOG_LEVEL)
    logger.propagate = False

    if logger.handlers:
        return logger

    logger.addHandler(_build_stream_handler())
    logger.addHandler(_build_file_handler())

    return logger
