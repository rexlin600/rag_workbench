"""
API 接口日志装饰器
"""

import inspect
import json
import time
from collections.abc import Callable
from functools import wraps
from typing import Any, Union

from foundation.infra.config import API_LOG_MAX_LENGTH
from foundation.infra.logger.logging import setup_logger

logger = setup_logger(__name__)

VECTOR_FIELD_KEYWORDS: set[str] = {
    "vector", "vectors", "embedding", "embeddings",
    "embedding_vector", "query_vector", "search_vector"
}
LARGE_ARRAY_THRESHOLD = 10
ENABLE_VERBOSE_VECTOR_LOGGING = False
ENABLE_VERBOSE_ARRAY_LOGGING = False
LOG_JSON_FORMATTED = False

SKIP_RESULT_LOG_FIELDS: set[str] = {
    "embeddings",
    "items",
    "results",
    "data",
}

MAX_LOG_LENGTH = API_LOG_MAX_LENGTH


def _stringify_exception_payload(payload: Any) -> str:
    if payload is None:
        return ""
    if isinstance(payload, str):
        return payload
    try:
        return json.dumps(payload, ensure_ascii=False)
    except (TypeError, ValueError):
        return str(payload)


def _extract_exception_message(exc: Exception) -> str:
    detail = getattr(exc, "detail", None)
    detail_text = _stringify_exception_payload(detail)
    if detail_text:
        return detail_text
    args = getattr(exc, "args", ())
    if args:
        args_text = _stringify_exception_payload(args[0] if len(args) == 1 else args)
        if args_text:
            return args_text
    exc_text = str(exc)
    if exc_text:
        return exc_text
    return "<empty>"


class LogApiCall:
    def __init__(self, exclude_params: list[str] = None, include_result: bool = True):
        self.exclude_params = exclude_params or ["session", "db"]
        self.include_result = include_result

    def __call__(self, func: Callable = None, **kwargs) -> Union[Callable, "LogApiCall"]:
        if func is None:
            return self
        if not kwargs:
            return self._decorate(func)
        return self._decorate(func)

    def _decorate(self, func: Callable) -> Callable:
        @wraps(func)
        async def async_wrapper(*args, **kwargs):
            func_name = func.__name__
            request_path = None
            request_method = None
            request_params = {}

            for key, value in kwargs.items():
                if key in self.exclude_params:
                    continue
                if key in ["http_request", "request"]:
                    if hasattr(value, "__class__") and value.__class__.__name__ == "Request":
                        if hasattr(value, "url") and value.url:
                            request_path = str(value.url.path)
                            request_method = value.method if hasattr(value, "method") else None
                        request_params[key] = {
                            "method": value.method if hasattr(value, "method") else None,
                            "url": str(value.url) if hasattr(value, "url") else None,
                            "client": f"{value.client.host}:{value.client.port}"
                            if hasattr(value, "client") and value.client else None,
                        }
                        continue
                    elif hasattr(value, "model_dump"):
                        request_params.update(value.model_dump())
                        continue
                    else:
                        request_params[key] = sanitize_data(value, key)
                        continue
                if hasattr(value, "model_dump"):
                    request_params.update(value.model_dump())
                else:
                    request_params[key] = sanitize_data(value, key)

            api_info = f"{request_method} {request_path}" if request_path and request_method else func_name
            logger.info("[接口调用] 路径=%s", api_info)
            call_started = time.perf_counter()

            json_indent = 2 if LOG_JSON_FORMATTED else None
            request_params_json = json.dumps(request_params, ensure_ascii=False, indent=json_indent)
            logger.info("[接口请求] 参数=%s", truncate_log_string(request_params_json))

            try:
                result = await func(*args, **kwargs)
                logger.info(
                    "[接口完成] 路径=%s 耗时毫秒=%s",
                    api_info,
                    round((time.perf_counter() - call_started) * 1000, 1),
                )
                if self.include_result:
                    try:
                        skip_result = False

                        def check_for_large_array(data, depth=0):
                            if depth > 3:
                                return None
                            if isinstance(data, dict):
                                for skip_field in SKIP_RESULT_LOG_FIELDS:
                                    value = data.get(skip_field)
                                    if isinstance(value, list) and len(value) > 0:
                                        return skip_field, len(value)
                                if "data" in data and isinstance(data["data"], dict):
                                    return check_for_large_array(data["data"], depth + 1)
                            return None

                        if isinstance(result, dict):
                            check_result = check_for_large_array(result)
                            if check_result:
                                skip_result = True

                        if not skip_result:
                            sanitized_result = sanitize_data(result, "result")
                            result_json = json.dumps(sanitized_result, ensure_ascii=False, indent=json_indent)
                            logger.info("[接口响应] 返回=%s", truncate_log_string(result_json))
                    except Exception:
                        logger.info("[接口响应] 返回类型=<%s>", type(result).__name__)
                return result
            except Exception as e:
                logger.error(
                    "[接口异常] 方法=%s 耗时毫秒=%s",
                    func_name,
                    round((time.perf_counter() - call_started) * 1000, 1),
                )
                logger.error("[接口异常] 类型=%s", type(e).__name__)
                status_code = getattr(e, "status_code", None)
                if status_code is not None:
                    logger.error("[接口异常] 状态码=%s", status_code)
                logger.error("[接口异常] 信息=%s", _extract_exception_message(e), exc_info=True)
                raise

        @wraps(func)
        def sync_wrapper(*args, **kwargs):
            return func(*args, **kwargs)

        if inspect.iscoroutinefunction(func):
            return async_wrapper
        else:
            return sync_wrapper


log_api_call = LogApiCall()


def truncate_log_string(log_str: str, max_length: int = MAX_LOG_LENGTH) -> str:
    if not log_str:
        return log_str
    if len(log_str) <= max_length:
        return log_str
    total_chars = len(log_str)
    truncated = log_str[:max_length]
    return f"{truncated}\n\n... (日志过长，仅显示前 {max_length:,} 字符，共 {total_chars:,} 字符) ..."


def is_vector_field(field_name: str) -> bool:
    return field_name in VECTOR_FIELD_KEYWORDS


def sanitize_data(data: Any, path: str = "", max_depth: int = 10) -> Any:
    if max_depth <= 0:
        return "<Max depth exceeded>"
    if data is None:
        return None
    if isinstance(data, (str, int, float, bool)):
        return data
    if isinstance(data, list):
        if len(data) == 0:
            return []
        if path and is_vector_field(path):
            return _summarize_vector(data, path)
        if len(data) > LARGE_ARRAY_THRESHOLD:
            if not ENABLE_VERBOSE_ARRAY_LOGGING:
                return _summarize_large_array(data, path)
        return [sanitize_data(item, f"{path}[{i}]", max_depth - 1) for i, item in enumerate(data)]
    if isinstance(data, dict):
        result = {}
        for key, value in data.items():
            current_path = f"{path}.{key}" if path else key
            if is_vector_field(key) and isinstance(value, list):
                result[key] = _summarize_vector(value, current_path)
            else:
                result[key] = sanitize_data(value, current_path, max_depth - 1)
        return result
    try:
        if hasattr(data, "__dict__"):
            return sanitize_data(data.__dict__, path, max_depth - 1)
        elif hasattr(data, "model_dump"):
            return sanitize_data(data.model_dump(), path, max_depth - 1)
        else:
            return str(data)
    except Exception:
        return f"<Object: {type(data).__name__}>"


def _summarize_vector(vector: list[float], path: str) -> str:
    if not isinstance(vector, list):
        return f"<非列表向量: {vector!s}>"
    dimension = len(vector)
    if dimension == 0:
        return "[] (空向量)"
    if dimension == 1:
        return f"[{vector[0]}] (1维)"
    if dimension <= 5:
        elements_str = ", ".join(f"{v:.4f}" if isinstance(v, float) else str(v) for v in vector)
        return f"[{elements_str}] ({dimension}维)"
    try:
        sample = ", ".join(f"{v:.4f}" if isinstance(v, float) else str(v) for v in vector[:3])
        last = vector[-1]
        last_str = f"{last:.4f}" if isinstance(last, float) else str(last)
        return f"[{sample}, ..., {last_str}] ({dimension}维)"
    except Exception:
        return f"[{dimension}个元素的向量]"


def _summarize_large_array(array: list[Any], path: str) -> str:
    length = len(array)
    if length == 0:
        return "[] (空数组)"
    if length == 1:
        return f"[{_format_array_item(array[0])}] (1个元素)"
    if length <= 5:
        items_str = ", ".join(_format_array_item(item) for item in array)
        return f"[{items_str}] ({length}个元素)"
    first_items = ", ".join(_format_array_item(item) for item in array[:2])
    last_item = _format_array_item(array[-1])
    return f"[{first_items}, ..., {last_item}] ({length}个元素)"


def _format_array_item(item: Any) -> str:
    if isinstance(item, (str, int, float, bool)):
        if isinstance(item, float):
            return f"{item:.4f}"
        return str(item)
    elif isinstance(item, list):
        if len(item) > 5:
            return f"[{len(item)}个元素的数组]"
        return str(item)
    elif isinstance(item, dict):
        if any(is_vector_field(k) for k in item.keys()):
            sanitized = {}
            for k, v in item.items():
                if is_vector_field(k) and isinstance(v, list):
                    sanitized[k] = _summarize_vector(v, k)
                else:
                    sanitized[k] = v
            keys_str = ", ".join(f"{k}={type(v).__name__}" for k, v in list(sanitized.items())[:3])
            return "{" + keys_str + ", ...}"
        else:
            keys_str = ", ".join(f"{k}={type(v).__name__}" for k, v in list(item.items())[:3])
            return "{" + keys_str + ", ...}"
    else:
        return f"<{type(item).__name__}>"
