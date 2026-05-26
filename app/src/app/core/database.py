"""
数据库连接和会话管理模块
使用 SQLModel 和 asyncpg 管理 PostgreSQL 数据库连接
search_path 设为 studio,hub,rag,public 支持多 schema 隔离
"""

import asyncio
from typing import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine
from sqlmodel import SQLModel

from app.core.config import (
    DATABASE_URL,
    DB_ECHO,
    DB_MAX_OVERFLOW,
    DB_POOL_RECYCLE,
    DB_POOL_SIZE,
    DB_POOL_TIMEOUT,
)
from app.core.logging import setup_logger

logger = setup_logger(__name__)

engine: AsyncEngine = create_async_engine(
    DATABASE_URL,
    pool_size=DB_POOL_SIZE,
    max_overflow=DB_MAX_OVERFLOW,
    pool_recycle=DB_POOL_RECYCLE,
    pool_timeout=DB_POOL_TIMEOUT,
    echo=DB_ECHO,
    connect_args={
        "timeout": 10,
        "server_settings": {"search_path": "studio,hub,rag,public"},
    },
    pool_pre_ping=True,
)

AsyncSessionLocal = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autocommit=False,
    autoflush=False,
)


async def close_database():
    try:
        await engine.dispose()
    except Exception as e:
        logger.error("[数据库] 关闭连接池失败 错误=%s", e)


async def get_session() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionLocal() as session:
        try:
            yield session
            if not session.is_active:
                return
            await session.commit()
        except Exception:
            if session.is_active:
                await session.rollback()
            raise
        finally:
            if session.is_active:
                await session.close()


async def init_db() -> None:
    try:
        async with engine.begin() as conn:
            await conn.run_sync(SQLModel.metadata.create_all)
    except Exception as e:
        logger.error("[数据库] 初始化失败 错误=%s", e)
        raise


async def check_db_connection(retry: int = 1, timeout: float = 5.0) -> bool:
    from sqlalchemy import text

    for attempt in range(retry + 1):
        try:
            async def _check():
                async with engine.begin() as conn:
                    await conn.execute(text("SELECT 1"))

            await asyncio.wait_for(_check(), timeout=timeout)
            return True

        except asyncio.TimeoutError:
            if attempt < retry:
                logger.warning("[数据库连接检查] 已超时 超时秒=%s 即将重试", timeout)
                await asyncio.sleep(0.5)
            else:
                logger.error("[数据库连接检查] 最终超时 超时秒=%s", timeout)
                return False

        except asyncio.CancelledError:
            logger.debug("[数据库连接检查] 已取消")
            return False

        except Exception as e:
            if attempt < retry:
                logger.warning("[数据库连接检查] 失败后重试 错误=%s", e)
                await asyncio.sleep(0.5)
            else:
                logger.error("[数据库连接检查] 最终失败 错误=%s", e)
                return False

    return False
