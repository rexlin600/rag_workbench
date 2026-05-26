"""
基础服务类
提供通用的业务逻辑处理，包括软删除功能
"""

from typing import Type, TypeVar, Optional
from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql import Select

import logging

logger = logging.getLogger(__name__)

T = TypeVar('T')


class SoftDeleteMixin:
    """软删除混入类"""

    @staticmethod
    def filter_not_deleted(stmt: Select, model: Type[T]) -> Select:
        if hasattr(model, 'deleted_flag'):
            return stmt.where(model.deleted_flag == False)
        return stmt

    async def soft_delete(self, obj: T, session: AsyncSession) -> bool:
        try:
            if hasattr(obj, 'deleted_flag'):
                obj.deleted_flag = True
                await session.commit()
                await session.refresh(obj)
                return True
            return False
        except Exception as e:
            await session.rollback()
            logger.error("[数据库] 软删除失败 错误=%s", e)
            raise

    async def restore(self, obj: T, session: AsyncSession) -> bool:
        try:
            if hasattr(obj, 'deleted_flag'):
                obj.deleted_flag = False
                await session.commit()
                await session.refresh(obj)
                return True
            return False
        except Exception as e:
            await session.rollback()
            logger.error("[数据库] 恢复记录失败 错误=%s", e)
            raise


class BaseService(SoftDeleteMixin):
    """基础服务类"""

    def __init__(self, session: AsyncSession):
        self.session = session
        self.logger = logger

    async def get_by_id(
        self, model: Type[T], obj_id: int, include_deleted: bool = False
    ) -> Optional[T]:
        try:
            stmt = select(model).where(model.id == obj_id)
            if not include_deleted:
                stmt = self.filter_not_deleted(stmt, model)
            result = await self.session.execute(stmt)
            return result.scalar_one_or_none()
        except Exception as e:
            self.logger.error("[数据库] 按ID查询失败 ID=%s 错误=%s", obj_id, e)
            raise

    async def get_count(self, model: Type[T], include_deleted: bool = False) -> int:
        try:
            from sqlalchemy import func
            stmt = select(func.count()).select_from(model)
            if not include_deleted:
                stmt = self.filter_not_deleted(stmt, model)
            result = await self.session.execute(stmt)
            return result.scalar() or 0
        except Exception as e:
            self.logger.error("[数据库] 统计数量失败 错误=%s", e)
            raise

    async def exists(
        self, model: Type[T], conditions: list, include_deleted: bool = False
    ) -> bool:
        try:
            stmt = select(model).where(and_(*conditions))
            if not include_deleted:
                stmt = self.filter_not_deleted(stmt, model)
            result = await self.session.execute(stmt.limit(1))
            return result.scalar_one_or_none() is not None
        except Exception as e:
            self.logger.error("[数据库] 存在性检查失败 错误=%s", e)
            raise
