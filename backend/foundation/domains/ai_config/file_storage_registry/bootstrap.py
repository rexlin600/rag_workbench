"""内置默认文件存储（local-default）实例保障。

应用启动时幂等 upsert：不存在则按方案 §2 创建 ``local-default`` 实例
（展示名「本地存储」），存在则回填内置标识、描述与能力声明。保留标识
为 storage_type=local + storage_name=local-default（删除接口拒绝）；
root_path 留空表示跟随服务运行数据目录（RAGWB_DATA_DIR/storage）。

历史内置行（storage_name=本地磁盘）在同一迁移中原地改名为
local-default——保留行 ID，避免任何既有引用断裂。
"""

from __future__ import annotations

import logging

from sqlalchemy import select, update

from foundation.domains.ai_config.models.file_storage import FileStorage
from foundation.domains.ai_config.file_storage_registry.catalog import (
    BUILTIN_LOCAL_NAME,
    BUILTIN_LOCAL_TYPE,
    LEGACY_BUILTIN_LOCAL_NAME,
)
from foundation.engine.provider.storage import LocalStorageDriver

logger = logging.getLogger(__name__)

_BUILTIN_DESCRIPTION = "内置本地存储：服务运行数据目录（RAGWB_DATA_DIR/storage），新知识库默认文件存储"
_BUILTIN_DISPLAY_NAME = "本地存储"


async def ensure_builtin_file_storage(session) -> bool:
    """确保 local-default 内置存储实例存在且配置完整；返回是否发生了写入。"""
    # 1) 历史内置行原地改名（同 ID 迁移，保留全部引用）
    legacy = await session.execute(
        select(FileStorage).where(
            FileStorage.storage_type == BUILTIN_LOCAL_TYPE,
            FileStorage.storage_name == LEGACY_BUILTIN_LOCAL_NAME,
            FileStorage.is_builtin.is_(True),
        )
    )
    legacy_row = legacy.scalar_one_or_none()
    renamed = False
    if legacy_row is not None:
        conflict = await session.execute(
            select(FileStorage).where(
                FileStorage.storage_type == BUILTIN_LOCAL_TYPE,
                FileStorage.storage_name == BUILTIN_LOCAL_NAME,
            )
        )
        if conflict.scalar_one_or_none() is None:
            await session.execute(
                update(FileStorage)
                .where(FileStorage.id == legacy_row.id)
                .values(storage_name=BUILTIN_LOCAL_NAME)
            )
            renamed = True
            logger.info("[启动] 内置文件存储已按方案改名：%s → %s（保留实例 ID %s）",
                        LEGACY_BUILTIN_LOCAL_NAME, BUILTIN_LOCAL_NAME, legacy_row.id)

    # 2) upsert local-default 实例
    result = await session.execute(
        select(FileStorage).where(
            FileStorage.storage_type == BUILTIN_LOCAL_TYPE,
            FileStorage.storage_name == BUILTIN_LOCAL_NAME,
        )
    )
    row = result.scalar_one_or_none()

    driver_capabilities = dict(LocalStorageDriver.capabilities)

    if row is None:
        session.add(
            FileStorage(
                storage_type=BUILTIN_LOCAL_TYPE,
                storage_name=BUILTIN_LOCAL_NAME,
                display_name=_BUILTIN_DISPLAY_NAME,
                description=_BUILTIN_DESCRIPTION,
                connection_config={},
                is_builtin=True,
                enabled=True,
                capabilities=driver_capabilities,
                deleted_flag=False,
            )
        )
        await session.commit()
        logger.info("[启动] 已创建内置文件存储实例：%s", BUILTIN_LOCAL_NAME)
        return True

    changed = renamed
    if row.deleted_flag:
        row.deleted_flag = False
        changed = True
    if not row.is_builtin:
        row.is_builtin = True
        changed = True
    if not row.enabled:
        row.enabled = True
        changed = True
    if row.display_name != _BUILTIN_DISPLAY_NAME:
        row.display_name = _BUILTIN_DISPLAY_NAME
        changed = True
    if (row.description or "") != _BUILTIN_DESCRIPTION:
        row.description = _BUILTIN_DESCRIPTION
        changed = True
    if (row.capabilities or {}) != driver_capabilities:
        row.capabilities = driver_capabilities
        changed = True
    if changed:
        await session.commit()
        logger.info("[启动] 内置文件存储实例（%s）配置已修复", BUILTIN_LOCAL_NAME)
    return changed
