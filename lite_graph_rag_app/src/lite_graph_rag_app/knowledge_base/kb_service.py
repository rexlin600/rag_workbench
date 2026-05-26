"""
知识库 CRUD 服务

KnowledgeBase 封装多个 Collection，提供知识库级别的管理接口。
"""
from __future__ import annotations

import logging
from typing import List, Optional, Tuple

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from lite_graph_rag_app.models.knowledge_base import KnowledgeBase
from lite_graph_rag_app.services.base_service import BaseService, SoftDeleteMixin

logger = logging.getLogger(__name__)


class KnowledgeBaseService(BaseService, SoftDeleteMixin):
    """知识库 CRUD 服务"""

    def __init__(self, session: AsyncSession):
        super().__init__(session)

    async def create(
        self,
        name: str,
        description: Optional[str] = None,
        collection_name: Optional[str] = None,
        embedding_model_id: Optional[int] = None,
        vector_db_id: Optional[int] = None,
    ) -> KnowledgeBase:
        kb = KnowledgeBase(
            name=name,
            description=description,
            collection_name=collection_name,
            embedding_model_id=embedding_model_id,
            vector_db_id=vector_db_id,
        )
        self.session.add(kb)
        await self.session.commit()
        await self.session.refresh(kb)
        logger.info("创建知识库 ID=%s 名称=%s", kb.id, kb.name)
        return kb

    async def get(self, kb_id: int) -> Optional[KnowledgeBase]:
        stmt = select(KnowledgeBase).where(
            KnowledgeBase.id == kb_id,
            KnowledgeBase.deleted_flag == False,
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list(
        self,
        page: int = 1,
        page_size: int = 20,
    ) -> Tuple[List[KnowledgeBase], int]:
        base = select(KnowledgeBase).where(
            KnowledgeBase.deleted_flag == False,
        )
        count_stmt = select(func.count()).select_from(base.subquery())
        total = (await self.session.execute(count_stmt)).scalar_one()

        offset = (page - 1) * page_size
        items_stmt = base.order_by(KnowledgeBase.id.desc()).offset(offset).limit(page_size)
        items = (await self.session.execute(items_stmt)).scalars().all()
        return list(items), total

    async def update(
        self,
        kb_id: int,
        **fields,
    ) -> Optional[KnowledgeBase]:
        kb = await self.get(kb_id)
        if not kb:
            return None

        allowed = {"name", "description", "collection_name", "embedding_model_id", "vector_db_id", "metadata_json"}
        for k, v in fields.items():
            if k in allowed and v is not None:
                setattr(kb, k, v)

        await self.session.commit()
        await self.session.refresh(kb)
        logger.info("更新知识库 ID=%s", kb_id)
        return kb

    async def delete(self, kb_id: int) -> bool:
        kb = await self.get(kb_id)
        if not kb:
            return False
        await self.soft_delete(kb, self.session)
        logger.info("删除知识库 ID=%s", kb_id)
        return True
