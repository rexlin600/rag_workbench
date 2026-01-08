"""
结构化日志配置
支持开发环境（美化输出）和生产环境（JSON 格式）自动切换
"""

import logging
import sys
from typing import Any

import structlog
from structlog.types import Processor

from src.core.config import DEBUG


def _add_app_context(logger: Any, method_name: str, event_dict: dict) -> dict:
    """添加应用级别上下文信息"""
    event_dict.update({
        "app": "rag_workbench",
        "environment": "development" if DEBUG else "production",
    })
    return event_dict


def _sanitize_sensitive_data(logger: Any, method_name: str, event_dict: dict) -> dict:
    """脱敏敏感字段"""
    SENSITIVE_FIELDS = {
        "password", "token", "api_key", "secret",
        "access_token", "refresh_token", "authorization",
        "api_secret", "private_key", "session_key",
    }

    def sanitize_dict(data: dict) -> dict:
        result = {}
        for key, value in data.items():
            if key.lower() in SENSITIVE_FIELDS:
                result[key] = "***REDACTED***"
            elif isinstance(value, dict):
                result[key] = sanitize_dict(value)
            elif isinstance(value, list):
                result[key] = [sanitize_dict(v) if isinstance(v, dict) else v for v in value]
            else:
                result[key] = value
        return result

    # 递归处理所有字典类型的值
    for key, value in event_dict.items():
        if isinstance(value, dict):
            event_dict[key] = sanitize_dict(value)

    return event_dict


def _truncate_large_values(logger: Any, method_name: str, event_dict: dict) -> dict:
    """截断过大的值，避免日志膨胀"""
    MAX_LENGTH = 1000  # 单个字段最大长度

    def truncate_value(value: Any) -> Any:
        if isinstance(value, str) and len(value) > MAX_LENGTH:
            return value[:MAX_LENGTH] + "...(truncated)"
        elif isinstance(value, dict):
            return {k: truncate_value(v) for k, v in value.items()}
        elif isinstance(value, list):
            return [truncate_value(v) for v in value]
        return value

    return {k: truncate_value(v) for k, v in event_dict.items()}


def configure_structlog() -> None:
    """配置 structlog"""

    # 共享的处理器链
    shared_processors: list[Processor] = [
        # 添加日志级别
        structlog.stdlib.add_log_level,
        # 添加日志名称
        structlog.stdlib.add_logger_name,
        # 添加时间戳（ISO 8601 格式）
        structlog.processors.TimeStamper(fmt="iso"),
        # 添加应用上下文
        _add_app_context,
        # 脱敏敏感数据
        _sanitize_sensitive_data,
        # 截断过大的值
        _truncate_large_values,
        # 异常信息格式化
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
    ]

    if DEBUG:
        # 开发环境：美化输出
        structlog.configure(
            processors=shared_processors + [
                # 开发环境使用彩色、缩进格式
                structlog.dev.ConsoleRenderer(
                    colors=True,
                    exception_formatter=structlog.dev.plain_traceback,
                ),
            ],
            wrapper_class=structlog.stdlib.BoundLogger,
            context_class=dict,
            logger_factory=structlog.stdlib.LoggerFactory(),
            cache_logger_on_first_use=True,
        )
    else:
        # 生产环境：JSON 格式
        structlog.configure(
            processors=shared_processors + [
                # 转换为 JSON
                structlog.processors.JSONRenderer(serializer=_json_serializer),
            ],
            wrapper_class=structlog.stdlib.BoundLogger,
            context_class=dict,
            logger_factory=structlog.stdlib.LoggerFactory(),
            cache_logger_on_first_use=True,
        )


def _json_serializer(obj: Any) -> Any:
    """自定义 JSON 序列化器，处理特殊类型"""
    import orjson
    from decimal import Decimal
    from datetime import datetime, date

    if isinstance(obj, (Decimal, float)):
        return float(obj)
    if isinstance(obj, (datetime, date)):
        return obj.isoformat()
    if isinstance(obj, set):
        return list(obj)
    raise TypeError(f"Type {type(obj)} not serializable")


def get_structured_logger(name: str) -> structlog.stdlib.BoundLogger:
    """
    获取结构化日志记录器

    Args:
        name: 日志名称，通常使用 __name__

    Returns:
        结构化日志记录器实例
    """
    return structlog.get_logger(name)


# 自动配置（模块导入时执行）
configure_structlog()
