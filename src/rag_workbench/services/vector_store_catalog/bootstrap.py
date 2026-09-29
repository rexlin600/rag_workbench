"""内置默认向量库（PostgreSQL/pgvector）配置行保障。

应用启动时幂等 upsert：不存在则创建，存在则回填展示信息。
保留标识为 provider=PostgreSQL + vector_db_name=PostgreSQL（删除接口拒绝）。
"""

from __future__ import annotations

import logging

from sqlalchemy import select

from rag_workbench.models.vector_database import VectorDatabase
from rag_workbench.services.vector_store_catalog.catalog import (
    BUILTIN_KEY,
    get_vector_store_catalog_service,
)

logger = logging.getLogger(__name__)

_BUILTIN_DESCRIPTION = "默认向量数据库：本服务启动连接的 PostgreSQL（pgvector 扩展），连接信息继承服务配置"


async def ensure_builtin_vector_database(session) -> bool:
    """确保内置 PostgreSQL 默认库配置行存在；返回是否发生了写入。"""
    provider, db_name = BUILTIN_KEY
    catalog = get_vector_store_catalog_service()
    pg_type = catalog.get_type("postgresql") or {}
    connection_fields = pg_type.get("connection_fields", [])
    index_fields = pg_type.get("index_fields", [])

    result = await session.execute(
        select(VectorDatabase).where(
            VectorDatabase.provider == provider,
            VectorDatabase.vector_db_name == db_name,
        )
    )
    row = result.scalar_one_or_none()
    if row is None:
        row = VectorDatabase(
            provider=provider,
            provider_display_name="PostgreSQL",
            vector_db_name=db_name,
            vector_db_display_name="PostgreSQL (pgvector)",
            description=_BUILTIN_DESCRIPTION,
            is_local=True,
            parameters=connection_fields + index_fields,
            enable=True,
            hybrid_support="none",
            deleted_flag=False,
        )
        session.add(row)
        await session.commit()
        logger.info("[启动] 已创建内置默认向量库 PostgreSQL (pgvector)")
        return True

    changed = False
    if row.deleted_flag:
        row.deleted_flag = False
        changed = True
    if not row.enable:
        row.enable = True
        changed = True
    if (row.description or "") != _BUILTIN_DESCRIPTION:
        row.description = _BUILTIN_DESCRIPTION
        changed = True
    if changed:
        await session.commit()
        logger.info("[启动] 内置默认向量库 PostgreSQL 配置已修复")
    return changed
