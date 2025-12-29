"""
核心配置模块
包含应用的基础配置和工具，不包含业务逻辑。

模块内容：
- config.py: 应用配置（数据库、服务器、JWT等）
- logger.py: 日志配置工具
- database.py: 数据库连接和会话管理

注意：业务逻辑应放在 services 目录下。
"""

# 导出数据库相关函数，方便使用
from src.core.database import (
    AsyncSessionLocal,
    check_db_connection,
    engine,
    get_session,
    init_db,
)

__all__ = [
    "get_session",
    "init_db",
    "check_db_connection",
    "engine",
    "AsyncSessionLocal",
]
