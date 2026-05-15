"""
基础服务类
提供通用的业务逻辑处理，包括软删除功能
"""

from typing import Type, TypeVar, Optional
from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql import Select

from src.core.logging import setup_logger

logger = setup_logger(__name__)

T = TypeVar('T')


class SoftDeleteMixin:
    """
    软删除混入类
    为服务类提供软删除功能
    """

    @staticmethod
    def filter_not_deleted(stmt: Select, model: Type[T]) -> Select:
        """
        过滤掉已删除的记录

        Args:
            stmt: SQLAlchemy 查询语句
            model: ORM 模型类

        Returns:
            添加了 deleted_flag 过滤条件的查询语句
        """
        # 检查模型是否有 deleted_flag 属性
        if hasattr(model, 'deleted_flag'):
            return stmt.where(model.deleted_flag == False)
        return stmt

    async def soft_delete(self, obj: T, session: AsyncSession) -> bool:
        """
        软删除记录（设置 deleted_flag = True）

        Args:
            obj: 要删除的 ORM 对象
            session: 数据库会话

        Returns:
            是否删除成功
        """
        try:
            if hasattr(obj, 'deleted_flag'):
                obj.deleted_flag = True
                await session.commit()
                await session.refresh(obj)
                return True
            return False
        except Exception as e:
            await session.rollback()
            self.logger.error("[DB] soft_delete 失败 | error=%s", e)
            raise

    async def restore(self, obj: T, session: AsyncSession) -> bool:
        """
        恢复已删除的记录（设置 deleted_flag = False）

        Args:
            obj: 要恢复的 ORM 对象
            session: 数据库会话

        Returns:
            是否恢复成功
        """
        try:
            if hasattr(obj, 'deleted_flag'):
                obj.deleted_flag = False
                await session.commit()
                await session.refresh(obj)
                return True
            return False
        except Exception as e:
            await session.rollback()
            self.logger.error("[DB] restore 失败 | error=%s", e)
            raise


class BaseService(SoftDeleteMixin):
    """
    基础服务类
    提供通用的服务功能
    """

    def __init__(self, session: AsyncSession):
        """
        初始化服务

        Args:
            session: 数据库会话
        """
        self.session = session
        self.logger = logger

    async def get_by_id(
        self, model: Type[T], obj_id: int, include_deleted: bool = False
    ) -> Optional[T]:
        """
        根据 ID 获取单条记录

        Args:
            model: ORM 模型类
            obj_id: 记录 ID
            include_deleted: 是否包含已删除的记录

        Returns:
            ORM 对象或 None
        """
        try:
            stmt = select(model).where(model.id == obj_id)
            if not include_deleted:
                stmt = self.filter_not_deleted(stmt, model)

            result = await self.session.execute(stmt)
            return result.scalar_one_or_none()
        except Exception as e:
            self.logger.error("[DB] get_by_id 失败 | id=%s | error=%s", obj_id, e)
            raise

    async def get_count(self, model: Type[T], include_deleted: bool = False) -> int:
        """
        获取记录总数

        Args:
            model: ORM 模型类
            include_deleted: 是否包含已删除的记录

        Returns:
            记录总数
        """
        try:
            from sqlalchemy import func

            stmt = select(func.count()).select_from(model)
            if not include_deleted:
                stmt = self.filter_not_deleted(stmt, model)

            result = await self.session.execute(stmt)
            return result.scalar() or 0
        except Exception as e:
            self.logger.error("[DB] get_count 失败 | error=%s", e)
            raise

    async def exists(
        self, model: Type[T], conditions: list, include_deleted: bool = False
    ) -> bool:
        """
        检查是否存在满足条件的记录

        Args:
            model: ORM 模型类
            conditions: 查询条件列表
            include_deleted: 是否包含已删除的记录

        Returns:
            是否存在
        """
        try:
            stmt = select(model).where(and_(*conditions))
            if not include_deleted:
                stmt = self.filter_not_deleted(stmt, model)

            result = await self.session.execute(stmt.limit(1))
            return result.scalar_one_or_none() is not None
        except Exception as e:
            self.logger.error("[DB] exists 失败 | error=%s", e)
            raise
