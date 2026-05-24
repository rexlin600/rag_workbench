"""
向量数据库服务层
提供向量数据库的业务逻辑处理
"""

from typing import Any, Dict, Optional

from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.logging import setup_logger
from src.services.common.base_service import BaseService
from src.models.vector_database import VectorDatabase
from src.schemas.resource.req.vector_database_req import VectorDatabaseCreate, VectorDatabaseUpdate
from src.schemas.resource.resp.vector_database_resp import VectorDatabaseRead

logger = setup_logger(__name__)


class VectorDatabaseService(BaseService):
    """向量数据库服务类"""

    def __init__(self, session: AsyncSession):
        """
        初始化服务

        Args:
            session: 数据库会话
        """
        super().__init__(session)

    async def get_vector_databases_paginated(
        self, page: int = 1, page_size: int = 20
    ) -> Dict[str, Any]:
        """
        分页查询向量数据库列表

        Args:
            page: 页码，从1开始
            page_size: 每页数量，默认20

        Returns:
            包含向量数据库列表和分页信息的字典
        """
        try:
            # 计算偏移量
            offset = (page - 1) * page_size

            # 查询总数
            count_stmt = select(func.count()).select_from(VectorDatabase)
            # 添加软删除过滤
            count_stmt = self.filter_not_deleted(count_stmt, VectorDatabase)
            count_result = await self.session.execute(count_stmt)
            total = count_result.scalar() or 0

            # 查询分页数据（按 id 排序）
            stmt = select(VectorDatabase)
            # 添加软删除过滤
            stmt = self.filter_not_deleted(stmt, VectorDatabase)
            stmt = stmt.order_by(VectorDatabase.id).offset(offset).limit(page_size)
            result = await self.session.execute(stmt)
            vector_databases = result.scalars().all()

            # 转换为响应模型
            items = [
                VectorDatabaseRead.model_validate(vdb) for vdb in vector_databases
            ]

            # 计算总页数
            total_pages = (total + page_size - 1) // page_size if total > 0 else 0

            return {
                "success": True,
                "data": {
                    "items": items,
                    "pagination": {
                        "page": page,
                        "page_size": page_size,
                        "total": total,
                        "total_pages": total_pages,
                    },
                },
            }
        except Exception as e:
            self.logger.error(f"分页查询向量数据库失败: {str(e)}")
            raise

    async def get_vector_database_by_provider_and_name(
        self, provider: str, vector_db_name: str
    ) -> Optional[VectorDatabaseRead]:
        """
        根据供应商和数据库名称获取向量数据库

        Args:
            provider: 供应商标识
            vector_db_name: 向量数据库名称

        Returns:
            向量数据库数据，如果不存在则返回 None
        """
        try:
            stmt = select(VectorDatabase).where(
                and_(
                    VectorDatabase.provider == provider,
                    VectorDatabase.vector_db_name == vector_db_name,
                )
            )
            result = await self.session.execute(stmt)
            vector_database = result.scalar_one_or_none()

            if vector_database:
                return VectorDatabaseRead.model_validate(vector_database)
            return None
        except Exception as e:
            self.logger.error(f"查询向量数据库失败: {str(e)}")
            raise

    async def create_vector_database(
        self, vector_database_data: VectorDatabaseCreate
    ) -> Dict[str, Any]:
        """
        创建新的向量数据库

        Args:
            vector_database_data: 向量数据库创建数据

        Returns:
            包含创建结果和数据的字典
        """
        try:
            # 检查 (provider, vector_db_name) 是否已存在
            stmt = select(VectorDatabase).where(
                and_(
                    VectorDatabase.provider == vector_database_data.provider,
                    VectorDatabase.vector_db_name == vector_database_data.vector_db_name,
                )
            )
            result = await self.session.execute(stmt)
            existing = result.scalar_one_or_none()

            if existing:
                return {
                    "success": False,
                    "message": f"向量数据库 '{vector_database_data.provider}/{vector_database_data.vector_db_name}' 已存在",
                }

            # 创建新记录
            new_vector_database = VectorDatabase(**vector_database_data.model_dump())
            self.session.add(new_vector_database)
            await self.session.commit()
            await self.session.refresh(new_vector_database)

            return {
                "success": True,
                "message": "向量数据库创建成功",
                "data": VectorDatabaseRead.model_validate(new_vector_database),
            }
        except Exception as e:
            await self.session.rollback()
            self.logger.error(f"创建向量数据库失败: {str(e)}")
            raise

    async def update_vector_database(
        self, provider: str, vector_db_name: str, vector_database_data: VectorDatabaseUpdate
    ) -> Dict[str, Any]:
        """
        更新向量数据库

        Args:
            provider: 供应商标识（业务主键的一部分）
            vector_db_name: 向量数据库名称（业务主键的一部分）
            vector_database_data: 向量数据库更新数据

        Returns:
            包含更新结果和数据的字典
        """
        try:
            # 查找要更新的记录
            stmt = select(VectorDatabase).where(
                and_(
                    VectorDatabase.provider == provider,
                    VectorDatabase.vector_db_name == vector_db_name,
                )
            )
            result = await self.session.execute(stmt)
            vector_database = result.scalar_one_or_none()

            if not vector_database:
                return {
                    "success": False,
                    "message": f"向量数据库 '{provider}/{vector_db_name}' 不存在",
                }

            # 更新字段（只更新提供的字段，但排除 enable 字段和主键字段）
            update_data = vector_database_data.model_dump(exclude_unset=True)
            # 不允许通过更新接口修改启用/禁用状态
            update_data.pop("enable", None)
            # 不允许修改主键字段
            update_data.pop("provider", None)
            update_data.pop("vector_db_name", None)
            for field, value in update_data.items():
                setattr(vector_database, field, value)

            await self.session.commit()
            await self.session.refresh(vector_database)

            return {
                "success": True,
                "message": "向量数据库更新成功",
                "data": VectorDatabaseRead.model_validate(vector_database),
            }
        except Exception as e:
            await self.session.rollback()
            self.logger.error(f"更新向量数据库失败: {str(e)}")
            raise

    async def toggle_enable_status(
        self, provider: str, vector_db_name: str, enable: bool
    ) -> Dict[str, Any]:
        """
        启用或禁用向量数据库

        Args:
            provider: 供应商标识（业务主键的一部分）
            vector_db_name: 向量数据库名称（业务主键的一部分）
            enable: 是否启用，True表示启用，False表示禁用

        Returns:
            包含操作结果和数据的字典
        """
        try:
            # 查找要更新的记录
            stmt = select(VectorDatabase).where(
                and_(
                    VectorDatabase.provider == provider,
                    VectorDatabase.vector_db_name == vector_db_name,
                )
            )
            result = await self.session.execute(stmt)
            vector_database = result.scalar_one_or_none()

            if not vector_database:
                return {
                    "success": False,
                    "message": f"向量数据库 '{provider}/{vector_db_name}' 不存在",
                }

            # 更新启用状态
            vector_database.enable = enable
            await self.session.commit()
            await self.session.refresh(vector_database)

            status_text = "启用" if enable else "禁用"
            return {
                "success": True,
                "message": f"向量数据库{status_text}成功",
                "data": VectorDatabaseRead.model_validate(vector_database),
            }
        except Exception as e:
            await self.session.rollback()
            self.logger.error(
                f"{'启用' if enable else '禁用'}向量数据库失败: {str(e)}"
            )
            raise

    async def delete_vectordatabase(self, id: int) -> Dict[str, Any]:
        """
        软删除记录

        Args:
            id: 记录ID

        Returns:
            包含操作结果的字典
        """
        try:
            # 查找要删除的记录
            obj = await self.get_by_id(VectorDatabase, id, include_deleted=False)
            if not obj:
                return {
                    "success": False,
                    "message": f"记录不存在",
                }
            # 软删除
            await self.soft_delete(obj, self.session)
            return {
                "success": True,
                "message": f"记录已删除",
            }
        except Exception as e:
            await self.session.rollback()
            self.logger.error(f"删除记录失败: {str(e)}")
            raise

    async def restore_vectordatabase(self, id: int) -> Dict[str, Any]:
        """
        恢复已删除的记录

        Args:
            id: 记录ID

        Returns:
            包含操作结果和数据的字典
        """
        try:
            # 查找已删除的记录
            from sqlalchemy import and_
            stmt = select(VectorDatabase).where(
                and_(
                    VectorDatabase.id == id,
                    VectorDatabase.deleted_flag == True,
                )
            )
            result = await self.session.execute(stmt)
            obj = result.scalar_one_or_none()
            if not obj:
                return {
                    "success": False,
                    "message": f"未找到已删除的记录",
                }
            # 恢复
            await self.restore(obj, self.session)
            return {
                "success": True,
                "message": f"记录已恢复",
            }
        except Exception as e:
            await self.session.rollback()
            self.logger.error(f"恢复记录失败: {str(e)}")
            raise
