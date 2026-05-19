"""
API 接口日志装饰器
用于统一记录接口的请求参数（JSON 格式）

优化特性：
1. 智能识别并脱敏向量数据
2. 大数组自动摘要
3. 可配置的日志级别
"""

import inspect
import json
from functools import wraps
from typing import Any, Callable, List, Set, Union

from src.core.config import API_LOG_MAX_LENGTH
from src.core.logging import setup_logger

logger = setup_logger(__name__)


# ============================================
# 配置项
# ============================================

# 配置项（使用默认值）
VECTOR_FIELD_KEYWORDS: Set[str] = {
    "vector", "vectors", "embedding", "embeddings",
    "embedding_vector", "query_vector", "search_vector"
}
LARGE_ARRAY_THRESHOLD = 10
ENABLE_VERBOSE_VECTOR_LOGGING = False
ENABLE_VERBOSE_ARRAY_LOGGING = False
LOG_JSON_FORMATTED = False

# 完全跳过结果日志的响应字段（用于包含大量数据的接口）
SKIP_RESULT_LOG_FIELDS: Set[str] = {
    "embeddings",  # 文档嵌入接口返回的完整嵌入数组
    "items",       # 分页查询返回的数据项
    "results",     # 搜索结果
    "data",        # 通用数据字段（当包含大量数据时）
}

# 日志字符串最大长度（超过此长度会截断）
MAX_LOG_LENGTH = API_LOG_MAX_LENGTH


def _stringify_exception_payload(payload: Any) -> str:
    """将异常载荷转成稳定可读的字符串。"""
    if payload is None:
        return ""

    if isinstance(payload, str):
        return payload

    try:
        return json.dumps(payload, ensure_ascii=False)
    except (TypeError, ValueError):
        return str(payload)


def _extract_exception_message(exc: Exception) -> str:
    """优先提取框架异常的 detail，再回退到通用异常文本。"""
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
    """
    API 日志装饰器类（支持有参数和无参数两种用法）

    支持：
    - @log_api_call
    - @log_api_call()
    - @log_api_call(exclude_params=["password"])
    - @log_api_call(include_result=False)
    """

    def __init__(self, exclude_params: List[str] = None, include_result: bool = True):
        """
        初始化装饰器

        Args:
            exclude_params: 要排除的参数名列表
            include_result: 是否记录返回结果
        """
        self.exclude_params = exclude_params or ["session", "db"]
        self.include_result = include_result

    def __call__(self, func: Callable = None, **kwargs) -> Union[Callable, "LogApiCall"]:
        """
        支持有参数和无参数的装饰器用法

        Args:
            func: 被装饰的函数
            **kwargs: 额外的配置参数

        Returns:
            装饰后的函数或装饰器实例
        """
        if func is None:
            # 被用作 @log_api_call() 或 @log_api_call(exclude_params=[])
            return self

        # 被用作 @log_api_call（无参数）
        if not kwargs:
            return self._decorate(func)

        # 有额外的配置参数
        return self._decorate(func)

    def _decorate(self, func: Callable) -> Callable:
        """实际的装饰逻辑"""

        @wraps(func)
        async def async_wrapper(*args, **kwargs):
            # 获取函数名和请求路径
            func_name = func.__name__

            # 提取请求路径和方法
            request_path = None
            request_method = None

            # 提取并格式化请求参数
            request_params = {}

            # 优先查找 FastAPI Request 对象
            # 处理 kwargs（FastAPI 依赖注入和请求参数都在这里）
            for key, value in kwargs.items():
                # 跳过排除的参数
                if key in self.exclude_params:
                    continue

                # 处理 FastAPI Request 对象（http_request 或 request）
                if key in ["http_request", "request"]:
                    # 检查是否是 FastAPI Request 对象
                    if hasattr(value, "__class__") and value.__class__.__name__ == "Request":
                        # 提取路径和方法
                        if hasattr(value, "url") and value.url:
                            request_path = str(value.url.path)  # 只获取路径部分
                            request_method = value.method if hasattr(value, "method") else None

                        # 将 request 信息添加到参数中
                        request_params[key] = {
                            "method": value.method if hasattr(value, "method") else None,
                            "url": str(value.url) if hasattr(value, "url") else None,
                            "client": f"{value.client.host}:{value.client.port}"
                            if hasattr(value, "client") and value.client else None,
                        }
                        continue  # 已处理，跳过后续逻辑
                    elif hasattr(value, "model_dump"):
                        # Pydantic 模型 - 提取实际参数
                        request_params.update(value.model_dump())
                        continue
                    else:
                        # 其他类型的 request 参数
                        request_params[key] = sanitize_data(value, key)
                        continue

                # 处理 Pydantic 模型
                if hasattr(value, "model_dump"):
                    # Pydantic 模型 - 提取实际参数
                    request_params.update(value.model_dump())
                else:
                    # 使用 sanitize_data 清理数据
                    request_params[key] = sanitize_data(value, key)

            # 打印请求参数（JSON 格式）
            # 显示请求路径和方法（如果可用）
            api_info = f"{request_method} {request_path}" if request_path and request_method else func_name
            logger.info(f"[接口调用] 路径={api_info}")

            # 使用配置控制 JSON 格式：紧凑或格式化
            json_indent = 2 if LOG_JSON_FORMATTED else None
            request_params_json = json.dumps(request_params, ensure_ascii=False, indent=json_indent)
            # 截断过长的日志
            truncated_params = truncate_log_string(request_params_json)
            logger.info(f"[接口请求] 参数={truncated_params}")

            try:
                # 调用原函数
                result = await func(*args, **kwargs)

                # 记录返回结果
                if self.include_result:
                    try:
                        # 检查结果是否包含需要跳过日志的大数组字段
                        skip_result = False

                        # 检查函数：递归查找大数组字段
                        def check_for_large_array(data, depth=0):
                            """递归检查数据中是否包含大数组字段"""
                            if depth > 3:  # 限制递归深度
                                return None

                            if isinstance(data, dict):
                                # 先检查当前层级的跳过字段（只要有就跳过，不限制数量）
                                for skip_field in SKIP_RESULT_LOG_FIELDS:
                                    value = data.get(skip_field)
                                    if isinstance(value, list) and len(value) > 0:
                                        return skip_field, len(value)

                                # 检查嵌套的 data 字段（常见结构：result["data"]["embeddings"]）
                                if "data" in data and isinstance(data["data"], dict):
                                    return check_for_large_array(data["data"], depth + 1)

                            return None

                        if isinstance(result, dict):
                            check_result = check_for_large_array(result)
                            if check_result:
                                field_name, count = check_result
                                skip_result = True

                        if not skip_result:
                            # 清理返回结果中的向量数据
                            sanitized_result = sanitize_data(result, "result")
                            # 使用配置控制 JSON 格式：紧凑或格式化
                            result_json = json.dumps(sanitized_result, ensure_ascii=False, indent=json_indent)
                            # 截断过长的日志
                            truncated_result = truncate_log_string(result_json)
                            logger.info(f"[接口响应] 返回={truncated_result}")
                    except Exception:
                        # 如果无法序列化，只记录摘要
                        logger.info(f"[接口响应] 返回类型=<{type(result).__name__}>")

                return result

            except Exception as e:
                # 记录异常
                logger.error(f"[接口异常] 方法={func_name}")
                logger.error(f"[接口异常] 类型={type(e).__name__}")
                status_code = getattr(e, "status_code", None)
                if status_code is not None:
                    logger.error(f"[接口异常] 状态码={status_code}")
                logger.error(f"[接口异常] 信息={_extract_exception_message(e)}", exc_info=True)
                raise

        @wraps(func)
        def sync_wrapper(*args, **kwargs):
            # 同步函数的包装
            return func(*args, **kwargs)

        # 根据函数是否是协程返回对应的包装器
        if inspect.iscoroutinefunction(func):
            return async_wrapper
        else:
            return sync_wrapper


# 创建默认实例，支持无参数调用
log_api_call = LogApiCall()


def truncate_log_string(log_str: str, max_length: int = MAX_LOG_LENGTH) -> str:
    """
    截断过长的日志字符串

    Args:
        log_str: 原始日志字符串
        max_length: 最大长度

    Returns:
        截断后的字符串，如果超过长度则添加省略标记
    """
    if not log_str:
        return log_str

    if len(log_str) <= max_length:
        return log_str

    # 截断并添加省略标记
    total_chars = len(log_str)
    truncated = log_str[:max_length]
    return f"{truncated}\n\n... (日志过长，仅显示前 {max_length:,} 字符，共 {total_chars:,} 字符) ..."


def is_vector_field(field_name: str) -> bool:
    """
    判断字段名是否为向量字段

    注意：字段名必须完全匹配关键字才认为是向量字段
    例如：'vector' 是向量字段，但 'vector_id' 或 'my_vector' 不是
    """
    # 完全匹配，而不是包含匹配
    return field_name in VECTOR_FIELD_KEYWORDS


def sanitize_data(data: Any, path: str = "", max_depth: int = 10) -> Any:
    """
    递归清理数据，脱敏向量和大数组

    Args:
        data: 要清理的数据
        path: 当前字段路径（用于日志）
        max_depth: 最大递归深度

    Returns:
        清理后的数据
    """
    if max_depth <= 0:
        return "<Max depth exceeded>"

    # 处理 None
    if data is None:
        return None

    # 处理基本类型
    if isinstance(data, (str, int, float, bool)):
        return data

    # 处理列表/数组
    if isinstance(data, list):
        if len(data) == 0:
            return []

        # 判断是否是向量字段
        if path and is_vector_field(path):
            return _summarize_vector(data, path)

        # 判断是否是大数组
        if len(data) > LARGE_ARRAY_THRESHOLD:
            if not ENABLE_VERBOSE_ARRAY_LOGGING:
                return _summarize_large_array(data, path)

        # 递归处理列表元素
        return [sanitize_data(item, f"{path}[{i}]", max_depth - 1) for i, item in enumerate(data)]

    # 处理字典
    if isinstance(data, dict):
        result = {}
        for key, value in data.items():
            current_path = f"{path}.{key}" if path else key

            # 检查是否是向量字段（字段名包含向量关键字 AND 值是列表）
            if is_vector_field(key) and isinstance(value, list):
                result[key] = _summarize_vector(value, current_path)
            else:
                result[key] = sanitize_data(value, current_path, max_depth - 1)
        return result

    # 处理其他对象
    try:
        # 尝试转换为字典
        if hasattr(data, "__dict__"):
            return sanitize_data(data.__dict__, path, max_depth - 1)
        elif hasattr(data, "model_dump"):  # Pydantic 模型
            return sanitize_data(data.model_dump(), path, max_depth - 1)
        else:
            return str(data)
    except Exception:
        return f"<Object: {type(data).__name__}>"


def _summarize_vector(vector: List[float], path: str) -> str:
    """
    生成向量数据的摘要字符串

    Args:
        vector: 向量数据
        path: 字段路径

    Returns:
        向量摘要字符串，例如：[0.123, 0.456, ..., 0.321] (1536维)
    """
    if not isinstance(vector, list):
        return f"<非列表向量: {str(vector)}>"

    dimension = len(vector)

    # 空向量
    if dimension == 0:
        return "[] (空向量)"

    # 单元素向量
    if dimension == 1:
        return f"[{vector[0]}] (1维)"

    # 小向量（5个元素以内），全部显示
    if dimension <= 5:
        elements_str = ", ".join(f"{v:.4f}" if isinstance(v, float) else str(v) for v in vector)
        return f"[{elements_str}] ({dimension}维)"

    # 大向量，显示前3个和后1个
    try:
        if ENABLE_VERBOSE_VECTOR_LOGGING:
            # 详细模式：显示统计信息
            stats = []
            try:
                stats.append(f"min={float(min(vector)):.4f}")
                stats.append(f"max={float(max(vector)):.4f}")
                stats.append(f"mean={sum(vector)/len(vector):.4f}")
            except Exception:
                pass

            sample = ", ".join(f"{v:.4f}" for v in vector[:3])
            return f"[{sample}, ...] ({dimension}维, {', '.join(stats)})"
        else:
            # 简洁模式：只显示样本
            sample = ", ".join(f"{v:.4f}" if isinstance(v, float) else str(v) for v in vector[:3])
            last = vector[-1]
            last_str = f"{last:.4f}" if isinstance(last, float) else str(last)
            return f"[{sample}, ..., {last_str}] ({dimension}维)"
    except Exception:
        return f"[{dimension}个元素的向量]"


def _summarize_large_array(array: List[Any], path: str) -> str:
    """
    生成大数组的摘要字符串

    Args:
        array: 数组数据
        path: 字段路径

    Returns:
        数组摘要字符串，例如：[{...}, {...}, ..., {...}] (100个元素)
    """
    length = len(array)

    # 空数组
    if length == 0:
        return "[] (空数组)"

    # 单元素数组
    if length == 1:
        item_str = _format_array_item(array[0])
        return f"[{item_str}] (1个元素)"

    # 小数组（5个元素以内），全部显示
    if length <= 5:
        items_str = ", ".join(_format_array_item(item) for item in array)
        return f"[{items_str}] ({length}个元素)"

    # 大数组，显示前2个和后1个
    first_items = ", ".join(_format_array_item(item) for item in array[:2])
    last_item = _format_array_item(array[-1])
    return f"[{first_items}, ..., {last_item}] ({length}个元素)"


def _format_array_item(item: Any) -> str:
    """
    格式化数组元素为字符串

    Args:
        item: 数组元素

    Returns:
        格式化后的字符串
    """
    if isinstance(item, (str, int, float, bool)):
        if isinstance(item, float):
            return f"{item:.4f}"
        return str(item)
    elif isinstance(item, list):
        if len(item) > 5:
            return f"[{len(item)}个元素的数组]"
        return str(item)
    elif isinstance(item, dict):
        # 如果是包含向量字段的字典，先处理向量
        if any(is_vector_field(k) for k in item.keys()):
            sanitized = {}
            for k, v in item.items():
                if is_vector_field(k) and isinstance(v, list):
                    sanitized[k] = _summarize_vector(v, k)
                else:
                    sanitized[k] = v
            # 只显示部分键值
            keys_str = ", ".join(f"{k}={type(v).__name__}" for k, v in list(sanitized.items())[:3])
            return "{" + keys_str + ", ...}"
        else:
            keys_str = ", ".join(f"{k}={type(v).__name__}" for k, v in list(item.items())[:3])
            return "{" + keys_str + ", ...}"
    else:
        return f"<{type(item).__name__}>"
