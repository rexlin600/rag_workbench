"""VectorDatabase 配置聚合根仓库。"""
from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from sqlalchemy import func, select

from foundation.domains.ai_config.models.vector_database import VectorDatabase
from foundation.domains.ai_config.repository.base import BaseRepository

logger = logging.getLogger(__name__)

# 连接配置中的 provider 是底层引擎归属；请求侧可能使用托管服务品牌。
# Zilliz 的检索协议/能力与 Milvus 共用，不能因展示名称大小写或品牌别名而
# 丢失 cfg_vector_database.hybrid_support，进而静默退化为纯向量。
_PROVIDER_ENGINE_ALIASES = {"zilliz": "milvus"}


def _lookup_token(value: str) -> str:
    return (value or "").strip().lower()


def _canonical_provider(provider: str) -> str:
    token = _lookup_token(provider)
    return _PROVIDER_ENGINE_ALIASES.get(token, token)


class VectorDatabaseRepository(BaseRepository[VectorDatabase]):
    model = VectorDatabase

    async def list_page(
        self, provider: Optional[str] = None, page: int = 1, page_size: int = 20
    ) -> Dict[str, Any]:
        offset = (page - 1) * page_size

        count_stmt = (
            select(func.count())
            .select_from(VectorDatabase)
            .where(VectorDatabase.deleted_flag.is_(False))
        )
        if provider:
            count_stmt = count_stmt.where(VectorDatabase.provider == provider)
        total = (await self.session.execute(count_stmt)).scalar() or 0

        stmt = select(VectorDatabase).where(VectorDatabase.deleted_flag.is_(False))
        if provider:
            stmt = stmt.where(VectorDatabase.provider == provider)
        stmt = stmt.order_by(VectorDatabase.provider, VectorDatabase.id).offset(offset).limit(page_size)
        items = (await self.session.execute(stmt)).scalars().all()

        total_pages = (total + page_size - 1) // page_size if total > 0 else 0
        return {
            "items": items,
            "pagination": {
                "page": page,
                "page_size": page_size,
                "total": total,
                "total_pages": total_pages,
            },
        }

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

        configured = (await self.session.execute(_stmt(provider_token))).scalar_one_or_none()
        if configured is not None:
            return configured

        engine_provider = _canonical_provider(provider_token)
        if engine_provider == provider_token:
            return None
        logger.info(
            "向量库配置未命中品牌 provider=%s，回退底层引擎 provider=%s db=%s",
            provider, engine_provider, vector_db_name,
        )
        return (await self.session.execute(_stmt(engine_provider))).scalar_one_or_none()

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
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def resurrect(self, obj: VectorDatabase, data: Dict[str, Any]) -> VectorDatabase:
        """复活软删除行：清除删除标记并覆盖为最新配置。"""
        for key, value in data.items():
            if hasattr(obj, key) and value is not None:
                setattr(obj, key, value)
        obj.deleted_flag = False
        obj.enable = bool(data.get("enable", True))
        return await self.save(obj)
