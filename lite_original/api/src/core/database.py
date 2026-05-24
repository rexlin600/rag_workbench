"""
数据库连接和会话管理模块
使用 SQLModel 和 asyncpg 管理 PostgreSQL 数据库连接
"""

import asyncio
from typing import AsyncGenerator

from sqlalchemy import create_engine
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlmodel import SQLModel

from src.core.config import (
    DATABASE_URL,
    DB_ECHO,
    DB_MAX_OVERFLOW,
    DB_POOL_RECYCLE,
    DB_POOL_SIZE,
    DB_POOL_TIMEOUT,
)
from src.core.logging import setup_logger

logger = setup_logger(__name__)

# 创建异步数据库引擎（用于 SQLModel）
engine: AsyncEngine = create_async_engine(
    DATABASE_URL,
    pool_size=DB_POOL_SIZE,
    max_overflow=DB_MAX_OVERFLOW,
    pool_recycle=DB_POOL_RECYCLE,
    pool_timeout=DB_POOL_TIMEOUT,
    echo=DB_ECHO,
    # PostgreSQL asyncpg 配置
    connect_args={
        "timeout": 10,  # 连接超时时间（秒）
    },
    pool_pre_ping=True,  # 连接前检查连接是否有效
)

# 创建异步会话工厂
AsyncSessionLocal = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autocommit=False,
    autoflush=False,
)


async def close_database():
    """关闭数据库连接池"""
    try:
        await engine.dispose()
    except Exception as e:
        logger.error(f"[数据库] 关闭异步连接池失败 错误={str(e)}")


async def get_session() -> AsyncGenerator[AsyncSession, None]:
    """
    获取数据库会话的依赖注入函数
    用于 FastAPI 路由中获取数据库会话

    Usage:
        @router.get("/items")
        async def get_items(session: AsyncSession = Depends(get_session)):
            result = await session.execute(select(Item))
            items = result.scalars().all()
            return items
    """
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
    """
    初始化数据库
    创建所有表（如果不存在）

    注意：需要在导入具体模型后调用此函数
    """
    try:
        async with engine.begin() as conn:
            # 创建所有表
            await conn.run_sync(SQLModel.metadata.create_all)
    except Exception as e:
        logger.error(f"[数据库] 初始化失败 错误={str(e)}")
        raise


async def check_db_connection(retry: int = 1, timeout: float = 5.0) -> bool:
    """
    检查数据库连接是否正常
    添加了超时控制和重试机制，避免长时间等待

    Args:
        retry: 重试次数，默认 1 次
        timeout: 超时时间（秒），默认 5 秒（生产环境可适当增加）

    Returns:
        bool: 连接是否正常
    """
    from sqlalchemy import text

    for attempt in range(retry + 1):
        try:
            # 使用 wait_for 添加超时控制
            async def _check():
                async with engine.begin() as conn:
                    await conn.execute(text("SELECT 1"))

            await asyncio.wait_for(_check(), timeout=timeout)

            return True

        except asyncio.TimeoutError:
            if attempt < retry:
                logger.warning(f"[数据库连接检查] 已超时 超时秒={timeout} 即将进行第{attempt + 2}次尝试")
                await asyncio.sleep(0.5)  # 重试前等待 0.5 秒
            else:
                logger.error(f"[数据库连接检查] 最终超时 超时秒={timeout} 请检查数据库服务")
                return False

        except asyncio.CancelledError:
            # 取消错误不重试，直接返回失败
            logger.debug("[数据库连接检查] 已取消 可能原因=服务重启或用户中断")
            return False

        except Exception as e:
            if attempt < retry:
                logger.warning(f"[数据库连接检查] 失败后重试 错误={str(e)} 即将进行第{attempt + 2}次尝试")
                await asyncio.sleep(0.5)
            else:
                logger.error(f"[数据库连接检查] 最终失败 错误={str(e)}")
                return False

    return False


# ========== 同步数据库支持 ==========
# 用于调用同步服务（如 EmbeddingDocumentService、ChunkDocumentService 等）
# 这些服务使用同步 SQLAlchemy，因此需要同步 Session

_sync_engine = None
_SyncSessionLocal = None


def get_sync_db() -> Session:
    """
    获取同步数据库会话（用于调用同步服务）

    将异步数据库 URL 转换为同步 URL，并创建同步引擎和会话。

    Returns:
        Session: 同步数据库会话

    Usage:
        sync_db = get_sync_db()
        try:
            # 使用同步会话进行数据库操作
            result = sync_db.query(Model).all()
        finally:
            sync_db.close()
    """
    global _sync_engine, _SyncSessionLocal

    if _sync_engine is None:
        # 将异步数据库URL转换为同步URL
        sync_db_url = DATABASE_URL.replace("postgresql+asyncpg://", "postgresql+psycopg2://")
        _sync_engine = create_engine(
            sync_db_url,
            pool_pre_ping=True,
            pool_size=5,
            max_overflow=10,
            pool_recycle=3600,
        )
        _SyncSessionLocal = sessionmaker(bind=_sync_engine, autocommit=False, autoflush=False)

    return _SyncSessionLocal()


def close_sync_database():
    """
    关闭同步数据库连接池

    通常在应用关闭时调用
    """
    global _sync_engine
    if _sync_engine is not None:
        try:
            _sync_engine.dispose()
        except Exception as e:
            logger.error(f"[数据库] 关闭同步连接池失败 错误={str(e)}")

