"""解析引擎实例聚合根仓库。"""
from __future__ import annotations

from sqlalchemy import select

from foundation.domains.ai_config.models.parsing_engine import ParsingEngine
from foundation.domains.ai_config.repository.base import BaseRepository


class ParsingEngineRepository(BaseRepository[ParsingEngine]):
    model = ParsingEngine

    async def get_by_type_and_name(
        self, engine_type: str, engine_name: str, *, include_deleted: bool = False
    ) -> ParsingEngine | None:
        stmt = select(ParsingEngine).where(
            ParsingEngine.engine_type == engine_type,
            ParsingEngine.engine_name == engine_name,
        )
        if not include_deleted:
            stmt = stmt.where(ParsingEngine.deleted_flag.is_(False))
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_by_type(self, engine_type: str | None = None) -> list[ParsingEngine]:
        stmt = select(ParsingEngine).where(ParsingEngine.deleted_flag.is_(False))
        if engine_type:
            stmt = stmt.where(ParsingEngine.engine_type == engine_type)
        stmt = stmt.order_by(ParsingEngine.id)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def list_builtin(self) -> list[ParsingEngine]:
        stmt = select(ParsingEngine).where(
            ParsingEngine.engine_type == "builtin",
            ParsingEngine.deleted_flag.is_(False),
        )
        stmt = stmt.order_by(ParsingEngine.id)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
