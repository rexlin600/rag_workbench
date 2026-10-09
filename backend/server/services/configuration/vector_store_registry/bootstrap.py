"""内置默认向量库（PostgreSQL/pgvector）配置行保障。

应用启动时幂等 upsert：不存在则创建，存在则回填展示信息。
保留标识为 provider=PostgreSQL + vector_db_name=PostgreSQL（删除接口拒绝）。

启动期可用性探测（probe_and_ensure_pgvector）复用运行时同一条连接路径
（pgvector_common.connect），在启动时即：
- 幂等创建 pgvector 扩展与 rag_vectors schema（存在则跳过）；
- 判定目标库是否真的可用，供 ensure_builtin_vector_database 决定是否把
  内置行强推为启用——探测失败时不再强推，避免界面显示「已用」却无法建集合。
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any, Dict, Tuple

from sqlalchemy import select

from foundation.domains.ai_config.models.vector_database import VectorDatabase
from server.services.configuration.vector_store_registry.catalog import (
    BUILTIN_KEY,
    get_vector_store_catalog_service,
)

logger = logging.getLogger(__name__)

_BUILTIN_DESCRIPTION = "默认向量数据库：本服务启动连接的 PostgreSQL（pgvector 扩展），连接信息继承服务配置"


def _parse_pg_parameters(parameters: Any) -> Dict[str, Any]:
    """cfg_vector_database.parameters（list[dict]）→ 连接参数字典，空值回退 default。

    与运行时 collection_pipeline_service._get_strategy 的解析口径一致，
    保证启动探测连接的库 == 之后集合管理实际操作的库。
    """
    if isinstance(parameters, dict):
        return dict(parameters)
    config: Dict[str, Any] = {}
    if isinstance(parameters, list):
        for param in parameters:
            if not isinstance(param, dict):
                continue
            name = param.get("name")
            if not name:
                continue
            value = param.get("value")
            if value is None or value == "":
                value = param.get("default")
            config[name] = value
    return config


async def probe_and_ensure_pgvector(session) -> Tuple[bool, str]:
    """启动期探测 pgvector 可用性，并幂等创建扩展与 rag_vectors schema。

    复用 pgvector_common.connect()：该函数内部执行
    ``CREATE EXTENSION IF NOT EXISTS vector`` 与
    ``CREATE SCHEMA IF NOT EXISTS rag_vectors``，因此探测通过即代表
    「扩展 + schema 均已就绪」，后续建集合不会再因环境缺失失败。

    探测失败只返回 (False, 原因)，不抛异常；调用方据此决定是否强推
    内置配置行为「启用」。空配置（尚无内置行）时走 DATABASE_URL 回退。
    """
    result = await session.execute(
        select(VectorDatabase).where(
            VectorDatabase.provider == BUILTIN_KEY[0],
            VectorDatabase.vector_db_name == BUILTIN_KEY[1],
        )
    )
    row = result.scalar_one_or_none()
    config = _parse_pg_parameters(row.parameters if row is not None else None)

    def _probe() -> Tuple[bool, str]:
        from foundation.engine.vector.pgvector_common import connect

        try:
            conn = connect(config)
        except Exception as e:  # noqa: BLE001
            return False, str(e)
        try:
            return True, "pgvector 就绪（扩展与 rag_vectors schema 已确认）"
        finally:
            try:
                conn.close()
            except Exception:  # noqa: BLE001
                pass

    return await asyncio.to_thread(_probe)


async def ensure_builtin_vector_database(session, pgvector_available: bool = True) -> bool:
    """确保内置 PostgreSQL 默认库配置行存在；返回是否发生了写入。

    pgvector_available=False（启动探测判定目标库缺扩展/无权限）时，不再把
    默认库强推为启用，保留已有行的 enable/deleted_flag 原值；探测恢复可用后，
    下次启动会重新置为启用。
    """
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
            enable=pgvector_available,
            hybrid_support="none",
            deleted_flag=False,
        )
        session.add(row)
        await session.commit()
        logger.info(
            "[启动] 已创建内置默认向量库 PostgreSQL (pgvector)，enable=%s",
            pgvector_available,
        )
        return True

    changed = False
    if pgvector_available:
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
