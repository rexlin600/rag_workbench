"""
数据库连接和会话管理模块
使用 SQLModel 和 asyncpg 管理 PostgreSQL 数据库连接
"""

import asyncio
from typing import AsyncGenerator

from sqlalchemy import create_engine
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.schema import CreateSchema
from sqlmodel import SQLModel

from rag_workbench.core.config import (
    DATABASE_URL,
    DB_ECHO,
    DB_MAX_OVERFLOW,
    DB_POOL_RECYCLE,
    DB_POOL_SIZE,
    DB_POOL_TIMEOUT,
)
from rag_workbench.core.logger import setup_logger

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
            # 确保 public schema 存在（mem0 pgvector 强依赖 public schema 进行元数据查询与建表）
            from sqlalchemy import text
            try:
                await conn.execute(text("CREATE SCHEMA IF NOT EXISTS public;"))
            except Exception as e:
                logger.warning("[数据库] 尝试创建 public 模式失败，错误=%s", e)

            # 确保启用 pgvector 扩展并定位在 public schema 下
            try:
                await conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector SCHEMA public;"))
            except Exception as e:
                try:
                    await conn.execute(text("ALTER EXTENSION vector SET SCHEMA public;"))
                except Exception as alter_e:
                    logger.warning("[数据库] 尝试启用或调整 pgvector 扩展到 public 模式失败，主错误=%s，次错误=%s", e, alter_e)

            schemas = {
                table.schema
                for table in SQLModel.metadata.tables.values()
                if table.schema
            }
            for schema in sorted(schemas):
                await conn.execute(CreateSchema(schema, if_not_exists=True))
            await conn.run_sync(SQLModel.metadata.create_all)
            # create_all 不会给已有表加列；评测重试依赖 sample_config，
            # 执行链路追踪依赖 eval_run_items.pipeline_trace
            try:
                await conn.execute(text(
                    "ALTER TABLE public.eval_runs ADD COLUMN IF NOT EXISTS sample_config jsonb"
                ))
                await conn.execute(text(
                    "ALTER TABLE public.eval_run_items ADD COLUMN IF NOT EXISTS pipeline_trace jsonb"
                ))
            except Exception as e:
                logger.warning("[数据库] 补齐评测表增量列失败 错误=%s", e)
            # eval worker 领取/心跳列：评测执行已拆至独立 worker 进程
            try:
                await conn.execute(text(
                    "ALTER TABLE public.eval_runs ADD COLUMN IF NOT EXISTS claimed_by varchar(64)"
                ))
                await conn.execute(text(
                    "ALTER TABLE public.eval_runs ADD COLUMN IF NOT EXISTS claimed_at timestamp"
                ))
                await conn.execute(text(
                    "ALTER TABLE public.eval_runs ADD COLUMN IF NOT EXISTS heartbeat_at timestamp"
                ))
            except Exception as e:
                logger.warning("[数据库] 补齐评测 worker 领取列失败 错误=%s", e)
            # 登记表"进行中"行：status/job_id/error_message；doc_id/file_path 放宽可空
            # （processing 占位行尚无产物文件与 doc_id，完成时回填）
            try:
                await conn.execute(text(
                    "ALTER TABLE public.studio_pipeline_artifacts "
                    "ADD COLUMN IF NOT EXISTS status varchar(16) NOT NULL DEFAULT 'completed'"
                ))
                await conn.execute(text(
                    "ALTER TABLE public.studio_pipeline_artifacts "
                    "ADD COLUMN IF NOT EXISTS job_id varchar(36)"
                ))
                await conn.execute(text(
                    "ALTER TABLE public.studio_pipeline_artifacts "
                    "ADD COLUMN IF NOT EXISTS error_message text"
                ))
                await conn.execute(text(
                    "ALTER TABLE public.studio_pipeline_artifacts ALTER COLUMN doc_id DROP NOT NULL"
                ))
                await conn.execute(text(
                    "ALTER TABLE public.studio_pipeline_artifacts ALTER COLUMN file_path DROP NOT NULL"
                ))
                await conn.execute(text(
                    "CREATE INDEX IF NOT EXISTS idx_studio_pipeline_artifacts_status "
                    "ON public.studio_pipeline_artifacts (status)"
                ))
                await conn.execute(text(
                    "CREATE INDEX IF NOT EXISTS idx_studio_pipeline_artifacts_job_id "
                    "ON public.studio_pipeline_artifacts (job_id)"
                ))
            except Exception as e:
                logger.warning("[数据库] 补齐产物登记表增量列失败 错误=%s", e)
    except Exception as e:
        logger.error("[数据库] 初始化失败 错误=%s", e)
        raise


# ========== 同步数据库支持 ==========
# 用于调用同步服务（如 EmbeddingDocumentService、ChunkDocumentService 等）
# 这些服务使用同步 SQLAlchemy，因此需要同步 Session

_sync_engine = None
_SyncSessionLocal = None


def get_sync_db() -> Session:
    """
    获取同步数据库会话（用于调用同步服务）

    将异步数据库 URL 转换为同步 URL，并创建同步引擎和会话。
    适用于需要在 asyncio.to_thread() 中执行的同步 service。

    Returns:
        Session: 同步数据库会话

    Usage:
        sync_db = get_sync_db()
        try:
            result = await asyncio.to_thread(service.do_work, db=sync_db)
        finally:
            sync_db.close()
    """
    global _sync_engine, _SyncSessionLocal

    if _sync_engine is None:
        # 将异步数据库 URL 转换为同步 URL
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
