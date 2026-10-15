"""内置解析引擎（本地 loader）实例灌入。

应用启动时按 engine loader 注册表幂等 upsert：每个 loader 一行
（engine_type=builtin，engine_name=loader_id），``supported_formats``
记录该解析方式的扩展名清单。注册表新增 loader 后，下次启动自动补行。
"""

from __future__ import annotations

import logging

from foundation.domains.ai_config.models.parsing_engine import ParsingEngine
from foundation.domains.ai_config.parsing_engine_registry.catalog import (
    builtin_loader_catalog,
)

logger = logging.getLogger(__name__)


async def ensure_builtin_parsing_engines(session) -> int:
    """确保内置 loader 行齐全（幂等）；返回新创建的行数。"""
    from sqlalchemy import select

    created = 0
    for item in builtin_loader_catalog():
        loader_id = item["loader_id"]
        result = await session.execute(
            select(ParsingEngine).where(
                ParsingEngine.engine_type == "builtin",
                ParsingEngine.engine_name == loader_id,
            )
        )
        row = result.scalar_one_or_none()
        formats = [{"extension": ext} for ext in item["extensions"]]
        if row is None:
            session.add(
                ParsingEngine(
                    engine_type="builtin",
                    engine_name=loader_id,
                    display_name=item["name"],
                    description=f"内置解析方式：{item['name']}"
                                f"（支持格式 {', '.join(item['extensions']) or '无扩展名'}）",
                    supported_formats=formats,
                    is_builtin=True,
                    enabled=True,
                    deleted_flag=False,
                )
            )
            created += 1
            continue

        changed = False
        if row.deleted_flag:
            row.deleted_flag = False
            changed = True
        if not row.is_builtin:
            row.is_builtin = True
            changed = True
        if row.supported_formats != formats:
            row.supported_formats = formats
            changed = True
        if not row.enabled:
            row.enabled = True
            changed = True
        if changed:
            created += 1
    if created:
        await session.commit()
        logger.info("[启动] 内置解析引擎目录已同步（新增/修复 %s 行）", created)
    return created
