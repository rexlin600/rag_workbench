"""应用生命周期：启动初始化（幂等）与优雅关闭。

启动顺序（TESTING=true 时跳过 DB 依赖段，测试自行建表）：
1. 第三方日志配置；
2. DB 连接检查 + init_db（建表/幂等迁移）；
3. 内置默认向量库保障（pgvector 探测 + 配置行保障）；
4. 产物登记表存量回填（PG 咨询锁保证多 worker 只回填一次）；
5. jieba 分词器预热（DashVector 稀疏编码首请求防卡）；
6. app_context 注入（AsyncSessionLocal / redis 工厂）。

领域事件订阅在 create_app 装配期完成（见 app_factory.register_domain_events）。
评测中断回收改由独立 eval worker 启动时按心跳判定（eval_worker_claim），
API 进程不再"启动即回收"——多 worker 下那会误杀其他进程正在执行的 run。
"""

from __future__ import annotations

import asyncio
import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI

logger = logging.getLogger(__name__)


def _prewarm_jieba_sync() -> None:
    """同步预热 jieba，避免 DashVector 稀疏编码首次请求卡住。"""
    try:
        import logging as _logging

        import jieba

        jieba.setLogLevel(_logging.WARNING)
        list(jieba.cut("预热"))
    except ImportError:
        pass
    except Exception:
        pass


@asynccontextmanager
async def lifespan(app: FastAPI):
    from foundation.infra.database import (
        AsyncSessionLocal,
        check_db_connection,
        close_database,
        engine,
        init_db,
    )
    from foundation.infra.logger import configure_third_party_loggers
    from foundation.utils.app_context_util import configure as configure_app_context

    configure_third_party_loggers()

    if os.getenv("TESTING") != "true":
        try:
            db_ok = await check_db_connection(retry=2, timeout=5.0)
            if db_ok:
                await init_db()
                logger.info("[启动] 数据库初始化完成")

                # 内置默认向量库（PostgreSQL/pgvector）：启动期探测 + 配置行保障（幂等）
                try:
                    from foundation.domains.ai_config.api import ai_config_api
                    from foundation.infra.database import (
                        AsyncSessionLocal as _session_local,
                    )

                    async with _session_local() as _session:
                        pg_ready, pg_detail = True, ""
                        try:
                            pg_ready, pg_detail = await ai_config_api.probe_and_ensure_pgvector(_session)
                        except Exception as e:  # noqa: BLE001
                            pg_ready, pg_detail = False, str(e)
                        if not pg_ready:
                            logger.warning(
                                "[启动] pgvector 不可用，PostgreSQL 向量库暂无法建集合/读写；"
                                "如需启用请检查目标库已安装 pgvector 扩展且账号具备权限 原因=%s",
                                pg_detail,
                            )
                        await ai_config_api.ensure_builtin_vector_database(
                            _session, pgvector_available=pg_ready
                        )

                        # 数据与扩展：内置文件存储（本地磁盘）+ 内置解析引擎（loader 目录）
                        try:
                            await ai_config_api.ensure_builtin_file_storage(_session)
                        except Exception as e:  # noqa: BLE001
                            logger.warning("[启动] 内置文件存储实例保障失败 错误=%s", e)
                        try:
                            await ai_config_api.ensure_builtin_parsing_engines(_session)
                        except Exception as e:  # noqa: BLE001
                            logger.warning("[启动] 内置解析引擎目录灌入失败 错误=%s", e)
                except Exception as e:
                    logger.warning("[启动] 内置默认向量库保障失败 错误=%s", e)

                # 产物登记表存量回填：为升级前已产生的产物文件补登记（幂等）。
                # 多 worker 下用 PG 咨询锁保证只回填一次（sqlite 测试库跳过锁）
                try:
                    from foundation.domains.pipeline.api import pipeline_api
                    from sqlalchemy import text as _text

                    async def _backfill_locked():
                        if engine.dialect.name == "postgresql":
                            async with engine.connect() as _conn:
                                await _conn.execute(_text("SELECT pg_advisory_lock(94001)"))
                                try:
                                    registered = await asyncio.to_thread(
                                        pipeline_api.backfill_artifacts_from_dirs
                                    )
                                    attributed = await asyncio.to_thread(
                                        pipeline_api.backfill_kb_attribution
                                    )
                                    return registered, attributed
                                finally:
                                    await _conn.execute(_text("SELECT pg_advisory_unlock(94001)"))
                        registered = await asyncio.to_thread(pipeline_api.backfill_artifacts_from_dirs)
                        attributed = await asyncio.to_thread(pipeline_api.backfill_kb_attribution)
                        return registered, attributed

                    registered, attributed = await _backfill_locked()
                    if registered:
                        logger.info("[启动] 产物登记存量回填完成 数量=%d", registered)
                    if attributed:
                        logger.info("[启动] 产物 KB 归属存量回填完成 行数=%d", attributed)
                except Exception as e:
                    logger.warning("[启动] 产物登记存量回填失败 错误=%s", e)
            else:
                logger.warning("[启动] 数据库连接失败，部分功能不可用")
        except Exception as e:
            logger.error("[启动] 启动初始化失败 错误=%s", e)

    await asyncio.to_thread(_prewarm_jieba_sync)
    logger.info("[启动] jieba 分词器预热完成")

    from foundation.infra.cache import get_redis
    from foundation.infra.database import AsyncSessionLocal as _AsyncSessionLocal

    configure_app_context(
        async_session_local=_AsyncSessionLocal,
        redis_factory=get_redis,
    )
    logger.info("[启动] app_context 注入完成")

    yield

    await close_database()
    logger.info("[关闭] 数据库连接池已关闭")


def register_domain_events() -> None:
    """把五域的事件订阅关系注册到容器事件总线（幂等，可重复调用）。

    server 是装配层：域间「谁发布 / 谁消费」的接线在这里一次性完成，
    各域只暴露 ``<域>_api.register_event_handlers(bus)``。
    """
    from foundation.domains.ai_config.api import ai_config_api
    from foundation.domains.eval.api import eval_api
    from foundation.domains.graph.api import graph_api
    from foundation.domains.pipeline.api import pipeline_api
    from foundation.domains.qa.api import qa_api
    from foundation.infra.container import get_container

    bus = get_container().event_bus
    for register in (
        ai_config_api.register_event_handlers,
        pipeline_api.register_event_handlers,
        graph_api.register_event_handlers,
        qa_api.register_event_handlers,
        eval_api.register_event_handlers,
    ):
        register(bus)
    logger.info("[启动] 领域事件订阅注册完成")
