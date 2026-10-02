"""VectorDatabase CRUD 服务"""

import logging
from typing import Any, Dict, Optional

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from rag_workbench.models.vector_database import VectorDatabase
from rag_workbench.services.base_service import BaseService

logger = logging.getLogger(__name__)

# 连接配置中的 provider 是底层引擎归属；请求侧可能使用托管服务品牌。
# Zilliz 的检索协议/能力与 Milvus 共用，不能因展示名称大小写或品牌别名而
# 丢失 cfg_vector_database.hybrid_support，进而静默退化为纯向量。
_PROVIDER_ENGINE_ALIASES = {
    "zilliz": "milvus",
}


def _lookup_token(value: str) -> str:
    return (value or "").strip().lower()


def _canonical_provider(provider: str) -> str:
    token = _lookup_token(provider)
    return _PROVIDER_ENGINE_ALIASES.get(token, token)


class VectorDatabaseCRUDService(BaseService):
    def __init__(self, session: AsyncSession):
        super().__init__(session)

    async def list_all(
        self, provider: Optional[str] = None, page: int = 1, page_size: int = 20
    ) -> Dict[str, Any]:
        """分页查询向量数据库配置列表"""
        try:
            offset = (page - 1) * page_size

            # 统计总数
            count_stmt = select(func.count()).select_from(VectorDatabase).where(VectorDatabase.deleted_flag.is_(False))
            if provider:
                count_stmt = count_stmt.where(VectorDatabase.provider == provider)
            count_result = await self.session.execute(count_stmt)
            total = count_result.scalar() or 0

            # 查询列表
            stmt = select(VectorDatabase).where(VectorDatabase.deleted_flag.is_(False))
            if provider:
                stmt = stmt.where(VectorDatabase.provider == provider)
            stmt = stmt.order_by(VectorDatabase.provider, VectorDatabase.id).offset(offset).limit(page_size)
            result = await self.session.execute(stmt)
            items = result.scalars().all()

            total_pages = (total + page_size - 1) // page_size if total > 0 else 0

            return {
                "items": items,
                "pagination": {
                    "page": page,
                    "page_size": page_size,
                    "total": total,
                    "total_pages": total_pages,
                }
            }
        except Exception as e:
            logger.error("分页查询向量数据库失败 错误=%s", e)
            raise

    async def get_by_id(self, db_id: int) -> Optional[VectorDatabase]:
        stmt = select(VectorDatabase).where(
            VectorDatabase.id == db_id,
            VectorDatabase.deleted_flag.is_(False),
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_provider_and_name(
        self, provider: str, vector_db_name: str
    ) -> Optional[VectorDatabase]:
        """按不区分大小写的 provider/name 查询，必要时回退到底层引擎别名。"""
        provider_token = _lookup_token(provider)
        name_token = _lookup_token(vector_db_name)

        def _stmt(candidate_provider: str):
            return select(VectorDatabase).where(
                func.lower(func.trim(VectorDatabase.provider)) == candidate_provider,
                func.lower(func.trim(VectorDatabase.vector_db_name)) == name_token,
                VectorDatabase.deleted_flag.is_(False),
            )

        result = await self.session.execute(_stmt(provider_token))
        configured = result.scalar_one_or_none()
        if configured is not None:
            return configured

        engine_provider = _canonical_provider(provider_token)
        if engine_provider == provider_token:
            return None
        logger.info(
            "向量库配置未命中品牌 provider=%s，回退底层引擎 provider=%s db=%s",
            provider, engine_provider, vector_db_name,
        )
        result = await self.session.execute(_stmt(engine_provider))
        return result.scalar_one_or_none()

    async def get_any_by_provider_and_name(
        self, provider: str, vector_db_name: str
    ) -> Optional[VectorDatabase]:
        """根据供应商和数据库名称查询（含软删除行）。

        (provider, vector_db_name) 上有唯一约束，软删除行仍占用键位：
        重建同名配置前必须先查它，命中软删除行时走复活而不是撞唯一键。
        """
        stmt = select(VectorDatabase).where(
            VectorDatabase.provider == provider,
            VectorDatabase.vector_db_name == vector_db_name,
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def resurrect(self, db_id: int, data: Dict[str, Any]) -> VectorDatabase:
        """复活软删除行：清除删除标记并覆盖为最新配置。"""
        stmt = select(VectorDatabase).where(VectorDatabase.id == db_id)
        result = await self.session.execute(stmt)
        db = result.scalar_one_or_none()
        if db is None:
            raise ValueError(f"向量数据库配置不存在: id={db_id}")
        for key, value in data.items():
            if hasattr(db, key) and value is not None:
                setattr(db, key, value)
        db.deleted_flag = False
        db.enable = bool(data.get("enable", True))
        await self.session.commit()
        await self.session.refresh(db)
        return db

    async def create(self, data: Dict[str, Any]) -> VectorDatabase:
        db = VectorDatabase(**data)
        self.session.add(db)
        await self.session.commit()
        await self.session.refresh(db)
        return db

    async def update(self, db_id: int, data: Dict[str, Any]) -> Optional[VectorDatabase]:
        db = await self.get_by_id(db_id)
        if not db:
            return None
        for key, value in data.items():
            if hasattr(db, key) and value is not None:
                setattr(db, key, value)
        await self.session.commit()
        await self.session.refresh(db)
        return db

    async def toggle_enable(self, db_id: int, enable: bool) -> Optional[VectorDatabase]:
        db = await self.get_by_id(db_id)
        if not db:
            return None
        db.enable = enable
        await self.session.commit()
        await self.session.refresh(db)
        return db

    async def soft_delete(self, db_id: int) -> bool:
        db = await self.get_by_id(db_id)
        if not db:
            return False
        db.deleted_flag = True
        await self.session.commit()
        return True
