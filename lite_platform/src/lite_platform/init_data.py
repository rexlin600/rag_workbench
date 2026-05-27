"""
启动初始化
1. 创建 PostgreSQL schema（studio / hub / rag）
2. 创建默认管理员账号（仅当 users 表为空时）
"""

import os

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from lite_platform.core.database import AsyncSessionLocal, engine
from lite_platform.core.logging import setup_logger
from lite_platform.core.auth.jwt import hash_password

logger = setup_logger(__name__)

_SCHEMAS = ("studio", "hub", "rag")
_DEFAULT_ADMIN_EMAIL = os.getenv("DEFAULT_ADMIN_EMAIL", "admin@ragworkbench.local")
_DEFAULT_ADMIN_PASSWORD = os.getenv("DEFAULT_ADMIN_PASSWORD", "admin123456")


async def create_schemas() -> None:
    """确保所有 PostgreSQL schema 存在。"""
    async with engine.begin() as conn:
        for schema in _SCHEMAS:
            await conn.execute(text(f'CREATE SCHEMA IF NOT EXISTS "{schema}"'))
    logger.info("[初始化] PostgreSQL schemas 已就绪: %s", ", ".join(_SCHEMAS))


async def create_default_admin() -> None:
    """当 users 表为空时创建默认管理员账号。"""
    from sqlalchemy import select, func
    from lite_platform.models.user import User

    async with AsyncSessionLocal() as session:
        count_result = await session.execute(
            select(func.count()).select_from(User).where(User.deleted_flag == False)
        )
        count = count_result.scalar() or 0
        if count > 0:
            return

        admin = User(
            account="admin",
            password_hash=hash_password(_DEFAULT_ADMIN_PASSWORD),
            nickname="管理员",
            email=_DEFAULT_ADMIN_EMAIL,
            role="admin",
        )
        session.add(admin)
        await session.commit()
        logger.info("[初始化] 默认管理员已创建 邮箱=%s", _DEFAULT_ADMIN_EMAIL)


async def run_init_data() -> None:
    """执行全部启动初始化步骤。"""
    try:
        await create_schemas()
        await create_default_admin()
    except Exception as e:
        logger.error("[初始化] 启动初始化失败 错误=%s", e)
        raise
