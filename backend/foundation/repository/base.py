"""Repository 基类：实体持久化聚合根的通用 CRUD（含软删除）。

子类通过 ``model`` 指定 ORM 模型，并用领域语义方法（如
``list_by_provider``）封装查询；写路径统一走 ``add / update_fields /
soft_delete``，事务（commit）由本层负责。
"""
from __future__ import annotations

from typing import Any, Generic, List, Optional, Type, TypeVar

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql import Select

T = TypeVar("T")


class BaseRepository(Generic[T]):
    model: Type[T] = None  # type: ignore[assignment]

    def __init__(self, session: AsyncSession):
        self.session = session

    # ------------------------------------------------------------------ 过滤
    def _not_deleted(self, stmt: Select) -> Select:
        if hasattr(self.model, "deleted_flag"):
            return stmt.where(self.model.deleted_flag.is_(False))
        return stmt

    # ------------------------------------------------------------------ 读
    async def get_by_id(self, obj_id: int, *, include_deleted: bool = False) -> Optional[T]:
        stmt = select(self.model).where(self.model.id == obj_id)
        if not include_deleted:
            stmt = self._not_deleted(stmt)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_all(self, *, include_deleted: bool = False) -> List[T]:
        stmt = select(self.model)
        if not include_deleted:
            stmt = self._not_deleted(stmt)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def exists(self, *conditions: Any, include_deleted: bool = False) -> bool:
        stmt = select(self.model).where(*conditions)
        if not include_deleted:
            stmt = self._not_deleted(stmt)
        result = await self.session.execute(stmt.limit(1))
        return result.scalar_one_or_none() is not None

    # ------------------------------------------------------------------ 写
    async def add(self, obj: T) -> T:
        self.session.add(obj)
        await self.session.commit()
        await self.session.refresh(obj)
        return obj

    async def update_fields(self, obj: T, data: dict) -> T:
        """把非 None 字段写回实体并提交（部分更新语义）。"""
        for key, value in data.items():
            if hasattr(obj, key) and value is not None:
                setattr(obj, key, value)
        await self.session.commit()
        await self.session.refresh(obj)
        return obj

    async def save(self, obj: T) -> T:
        """提交并刷新由调用方就地修改后的实体。"""
        await self.session.commit()
        await self.session.refresh(obj)
        return obj

    async def soft_delete(self, obj: T) -> bool:
        if not hasattr(obj, "deleted_flag"):
            return False
        obj.deleted_flag = True
        await self.session.commit()
        return True
