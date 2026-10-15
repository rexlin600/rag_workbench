"""内置默认文件存储（本地磁盘）实例保障。

应用启动时幂等 upsert：不存在则创建本地磁盘内置实例，存在则回填
内置标识与描述。保留标识为 storage_type=local + storage_name=本地磁盘
（删除接口拒绝）；root_path 留空表示跟随服务运行数据目录。
"""

from __future__ import annotations

import logging

from sqlalchemy import select

from foundation.domains.ai_config.models.file_storage import FileStorage
from foundation.domains.ai_config.file_storage_registry.catalog import (
    BUILTIN_LOCAL_NAME,
    BUILTIN_LOCAL_TYPE,
)

logger = logging.getLogger(__name__)

_BUILTIN_DESCRIPTION = "内置文件存储：服务运行数据目录（文档与图片默认落盘位置）"


async def ensure_builtin_file_storage(session) -> bool:
    """确保内置本地磁盘存储实例存在；返回是否发生了写入。"""
    result = await session.execute(
        select(FileStorage).where(
            FileStorage.storage_type == BUILTIN_LOCAL_TYPE,
            FileStorage.storage_name == BUILTIN_LOCAL_NAME,
        )
    )
    row = result.scalar_one_or_none()
    if row is None:
        session.add(
            FileStorage(
                storage_type=BUILTIN_LOCAL_TYPE,
                storage_name=BUILTIN_LOCAL_NAME,
                display_name="本地磁盘",
                description=_BUILTIN_DESCRIPTION,
                connection_config={},
                is_builtin=True,
                enabled=True,
                deleted_flag=False,
            )
        )
        await session.commit()
        logger.info("[启动] 已创建内置文件存储实例：本地磁盘")
        return True

    changed = False
    if row.deleted_flag:
        row.deleted_flag = False
        changed = True
    if not row.is_builtin:
        row.is_builtin = True
        changed = True
    if not row.enabled:
        row.enabled = True
        changed = True
    if (row.description or "") != _BUILTIN_DESCRIPTION:
        row.description = _BUILTIN_DESCRIPTION
        changed = True
    if changed:
        await session.commit()
        logger.info("[启动] 内置文件存储实例（本地磁盘）配置已修复")
    return changed
