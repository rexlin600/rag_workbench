"""
日志工具函数
"""

from typing import Any

from src.core.structured_logger import get_structured_logger


def log_business_event(
    event_name: str,
    level: str = "info",
    **context: Any,
) -> None:
    """
    记录业务事件

    Args:
        event_name: 事件名称，如 "document_loaded", "chunk_created"
        level: 日志级别，info/warning/error
        **context: 事件上下文信息
    """
    logger = get_structured_logger("business_event")

    log_method = getattr(logger, level, logger.info)
    log_method(event_name, **context)


def log_service_call(
    service_name: str,
    method_name: str,
    level: str = "info",
    **context: Any,
) -> None:
    """
    记录服务调用

    Args:
        service_name: 服务名称，如 "LoadingService", "ChunkingService"
        method_name: 方法名称
        level: 日志级别
        **context: 调用上下文
    """
    logger = get_structured_logger("service_call")

    log_method = getattr(logger, level, logger.info)
    log_method(
        "service_method_called",
        service=service_name,
        method=method_name,
        **context,
    )


def log_db_query(
    table_name: str,
    operation: str,
    level: str = "debug",
    **context: Any,
) -> None:
    """
    记录数据库查询

    Args:
        table_name: 表名
        operation: 操作类型，如 "select", "insert", "update", "delete"
        level: 日志级别
        **context: 查询上下文
    """
    logger = get_structured_logger("db_query")

    log_method = getattr(logger, level, logger.debug)
    log_method(
        "database_query",
        table=table_name,
        operation=operation,
        **context,
    )
