"""
向量存储阶段资源服务
- VectorDatabaseService:    向量数据库配置 CRUD
- VectorDataManageService:  向量数据查询/删除
"""

from typing import Any, Dict, Optional

from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

import logging

from services.base_service import BaseService
from models.vector_database import VectorDatabase
from schemas.datahub.configuration.req.vector_database_req import (
    VectorDatabaseCreate,
    VectorDatabaseUpdate,
)
from schemas.datahub.configuration.resp.vector_database_resp import VectorDatabaseRead

logger = logging.getLogger(__name__)


class VectorDatabaseService(BaseService):
    """向量数据库服务类"""

    def __init__(self, session: AsyncSession):
        super().__init__(session)

    async def get_vector_databases_paginated(
        self, page: int = 1, page_size: int = 20
    ) -> Dict[str, Any]:
        """分页查询向量数据库列表"""
        try:
            offset = (page - 1) * page_size

            count_stmt = select(func.count()).select_from(VectorDatabase)
            count_stmt = self.filter_not_deleted(count_stmt, VectorDatabase)
            count_result = await self.session.execute(count_stmt)
            total = count_result.scalar() or 0

            stmt = select(VectorDatabase)
            stmt = self.filter_not_deleted(stmt, VectorDatabase)
            stmt = stmt.order_by(VectorDatabase.id).offset(offset).limit(page_size)
            result = await self.session.execute(stmt)
            vector_databases = result.scalars().all()

            items = [VectorDatabaseRead.model_validate(vdb) for vdb in vector_databases]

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
        """根据供应商和数据库名称获取向量数据库"""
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
        """创建新的向量数据库"""
        try:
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
        """更新向量数据库"""
        try:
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

            update_data = vector_database_data.model_dump(exclude_unset=True)
            update_data.pop("enable", None)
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
        """启用或禁用向量数据库"""
        try:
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
            self.logger.error(f"{'启用' if enable else '禁用'}向量数据库失败: {str(e)}")
            raise

    async def delete_vectordatabase(self, id: int) -> Dict[str, Any]:
        """软删除记录"""
        try:
            obj = await self.get_by_id(VectorDatabase, id, include_deleted=False)
            if not obj:
                return {"success": False, "message": "记录不存在"}
            await self.soft_delete(obj, self.session)
            return {"success": True, "message": "记录已删除"}
        except Exception as e:
            await self.session.rollback()
            self.logger.error(f"删除记录失败: {str(e)}")
            raise

    async def restore_vectordatabase(self, id: int) -> Dict[str, Any]:
        """恢复已删除的记录"""
        try:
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
                return {"success": False, "message": "未找到已删除的记录"}
            await self.restore(obj, self.session)
            return {"success": True, "message": "记录已恢复"}
        except Exception as e:
            await self.session.rollback()
            self.logger.error(f"恢复记录失败: {str(e)}")
            raise


from typing import Optional

from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

import logging
from services.pipeline.engine.vector_store.base import (
    VectorDataListResponse,
    VectorDataQueryResult,
)
from services.pipeline.engine.vector_store.factory import VectorStoreStrategyFactory
from models.vector_database import VectorDatabase

logger = logging.getLogger(__name__)


class VectorDataManageService:
    """向量数据管理服务层"""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def _get_strategy(self, provider: str, vector_db_name: str):
        """获取对应的策略实例"""
        stmt = select(VectorDatabase).where(
            and_(
                VectorDatabase.provider == provider,
                VectorDatabase.vector_db_name == vector_db_name
            )
        )
        result = await self.session.execute(stmt)
        vector_db = result.scalar_one_or_none()

        if not vector_db:
            raise ValueError(f"未找到向量数据库配置: {provider}/{vector_db_name}")

        if not vector_db.enable:
            raise ValueError(f"向量数据库 {provider}/{vector_db_name} 未启用")

        # 转换 parameters 列表为字典
        config = {}
        if isinstance(vector_db.parameters, list):
            for param in vector_db.parameters:
                name = param.get("name")
                value = param.get("value")
                if value is None or value == "":
                    value = param.get("default")
                if name:
                    config[name] = value
        else:
            config = vector_db.parameters

        return VectorStoreStrategyFactory.get_strategy(vector_db_name, config)

    async def query_vectors(
        self,
        provider: str,
        vector_db_name: str,
        collection_name: str,
        page: int = 1,
        page_size: int = 20,
        expr: Optional[str] = None
    ) -> VectorDataListResponse:
        """分页查询向量数据"""
        strategy = await self._get_strategy(provider, vector_db_name)
        return strategy.query_vectors(
            collection_name=collection_name,
            page=page,
            page_size=page_size,
            expr=expr
        )

    async def get_vector_by_id(
        self,
        provider: str,
        vector_db_name: str,
        collection_name: str,
        vector_id: str
    ) -> Optional[VectorDataQueryResult]:
        """获取向量数据详情"""
        strategy = await self._get_strategy(provider, vector_db_name)
        return strategy.get_vector_by_id(
            collection_name=collection_name,
            vector_id=vector_id
        )

    async def delete_vectors(
        self,
        provider: str,
        vector_db_name: str,
        collection_name: str,
        ids: list
    ) -> int:
        """删除向量数据"""
        strategy = await self._get_strategy(provider, vector_db_name)
        return strategy.delete_vectors(
            collection_name=collection_name,
            ids=ids
        )
