"""厂商管理聚合根仓库。"""

from __future__ import annotations

from sqlalchemy import func, select

from foundation.domains.ai_config.models.provider import Provider
from foundation.domains.ai_config.repository.base import BaseRepository


class ProviderRepository(BaseRepository[Provider]):
    model = Provider

    async def get_by_provider(self, provider: str) -> Provider | None:
        """按厂商标识精确查询（未删除）。"""
        stmt = select(Provider).where(
            Provider.provider == (provider or "").strip().lower(),
            Provider.deleted_flag.is_(False),
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_all(self, *, include_deleted: bool = False) -> list[Provider]:
        stmt = select(Provider)
        if not include_deleted:
            stmt = stmt.where(Provider.deleted_flag.is_(False))
        # generic（自定义兼容接口）固定置底——「自定义」类选项永远排在最后；
        # 其余按厂商标识字母序，保证下拉顺序稳定。
        generic_last = Provider.provider == "generic"
        stmt = stmt.order_by(generic_last, Provider.provider)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def count_active(self) -> int:
        stmt = (
            select(func.count())
            .select_from(Provider)
            .where(Provider.deleted_flag.is_(False))
        )
        return int((await self.session.execute(stmt)).scalar_one())
