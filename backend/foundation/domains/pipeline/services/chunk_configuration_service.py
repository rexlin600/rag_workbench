"""
切块阶段资源服务
- ChunkConfigurationService:  分块策略配置 CRUD
- ChunkedDocumentService: 已切块文档资源管理
"""

import logging
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session

from foundation.domains.pipeline.models.chunking_strategy import ChunkingStrategy
from foundation.domains.pipeline.schemas.req.chunk_strategy_req import (
    ChunkingStrategyCreate,
    ChunkingStrategyUpdate,
)
from foundation.domains.pipeline.schemas.resp.chunk_strategy_resp import (
    ChunkingStrategyRead,
)
from foundation.services.base_service import BaseService

logger = logging.getLogger(__name__)

RECORD_CHUNK_STRATEGY_SEED = {
    "strategy_code": "record",
    "category": "basic",
    "display_name": "按记录切分",
    "icon": "🗂️",
    "class_path": "foundation.engine.processing.chunker.strategies.record_chunk.RecordChunk",
    "description": (
        "一条结构化记录切成一块，不按字数再切。"
        "正文来自加载时的内容键，其余字段原样保留，供入库时映射到集合列。"
        "只适用于 JSON / JSONL / CSV / Excel（按行）。"
    ),
    "use_cases": ["JSON/JSONL", "CSV", "Excel 表格"],
    "parameters": [],
    "is_enable": True,
}


def _ensure_record_strategy_sync(db: Session) -> None:
    stmt = select(ChunkingStrategy).where(ChunkingStrategy.strategy_code == "record")
    existing = db.execute(stmt).scalar_one_or_none()
    if existing:
        return
    db.add(ChunkingStrategy(**RECORD_CHUNK_STRATEGY_SEED))
    db.commit()


class ChunkConfigurationService(BaseService):
    """分块策略服务类"""

    def __init__(self, session: AsyncSession):
        """
        初始化服务

        Args:
            session: 数据库会话
        """
        super().__init__(session)

    async def get_chunk_strategies_paginated(
        self, page: int = 1, page_size: int = 20
    ) -> dict[str, Any]:
        """
        分页查询分块策略列表

        Args:
            page: 页码，从1开始
            page_size: 每页数量，默认20

        Returns:
            包含分块策略列表和分页信息的字典
        """
        try:
            await self._ensure_record_strategy()
            offset = (page - 1) * page_size

            count_stmt = select(func.count()).select_from(ChunkingStrategy)
            count_stmt = self.filter_not_deleted(count_stmt, ChunkingStrategy)
            count_result = await self.session.execute(count_stmt)
            total = count_result.scalar() or 0

            stmt = select(ChunkingStrategy)
            stmt = self.filter_not_deleted(stmt, ChunkingStrategy)
            stmt = stmt.order_by(ChunkingStrategy.id).offset(offset).limit(page_size)
            result = await self.session.execute(stmt)
            chunk_strategies = result.scalars().all()

            items = [ChunkingStrategyRead.model_validate(cs) for cs in chunk_strategies]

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
            self.logger.error("分页查询分块策略失败 错误=%s", e)
            raise

    async def create_chunk_strategy(
        self, chunk_strategy_data: ChunkingStrategyCreate
    ) -> dict[str, Any]:
        """
        创建新的分块策略

        Args:
            chunk_strategy_data: 分块策略创建数据

        Returns:
            包含创建结果和数据的字典
        """
        try:
            stmt = select(ChunkingStrategy).where(
                ChunkingStrategy.strategy_code == chunk_strategy_data.strategy_code
            )
            stmt = self.filter_not_deleted(stmt, ChunkingStrategy)

            result = await self.session.execute(stmt)
            existing = result.scalar_one_or_none()

            if existing:
                return {
                    "success": False,
                    "message": f"分块策略代码 '{chunk_strategy_data.strategy_code}' 已存在",
                }

            new_chunk_strategy = ChunkingStrategy(**chunk_strategy_data.model_dump())
            self.session.add(new_chunk_strategy)
            await self.session.commit()
            await self.session.refresh(new_chunk_strategy)

            return {
                "success": True,
                "message": "分块策略创建成功",
                "data": ChunkingStrategyRead.model_validate(new_chunk_strategy),
            }
        except Exception as e:
            await self.session.rollback()
            self.logger.error("创建分块策略失败 错误=%s", e)
            raise

    async def update_chunk_strategy(
        self, strategy_code: str, chunk_strategy_data: ChunkingStrategyUpdate
    ) -> dict[str, Any]:
        """
        更新分块策略

        Args:
            strategy_code: 分块策略代码（业务主键）
            chunk_strategy_data: 分块策略更新数据

        Returns:
            包含更新结果和数据的字典
        """
        try:
            stmt = select(ChunkingStrategy).where(
                ChunkingStrategy.strategy_code == strategy_code
            )
            stmt = self.filter_not_deleted(stmt, ChunkingStrategy)

            result = await self.session.execute(stmt)
            chunk_strategy = result.scalar_one_or_none()

            if not chunk_strategy:
                return {
                    "success": False,
                    "message": f"分块策略 '{strategy_code}' 不存在",
                }

            update_data = chunk_strategy_data.model_dump(exclude_unset=True)
            update_data.pop("is_enable", None)
            for field, value in update_data.items():
                setattr(chunk_strategy, field, value)

            await self.session.commit()
            await self.session.refresh(chunk_strategy)

            return {
                "success": True,
                "message": "分块策略更新成功",
                "data": ChunkingStrategyRead.model_validate(chunk_strategy),
            }
        except Exception as e:
            await self.session.rollback()
            self.logger.error("更新分块策略失败 错误=%s", e)
            raise

    async def toggle_enable_status(
        self, strategy_code: str, is_enable: bool
    ) -> dict[str, Any]:
        """
        启用或禁用分块策略

        Args:
            strategy_code: 分块策略代码（业务主键）
            is_enable: 是否启用

        Returns:
            包含操作结果和数据的字典
        """
        try:
            stmt = select(ChunkingStrategy).where(
                ChunkingStrategy.strategy_code == strategy_code
            )
            stmt = self.filter_not_deleted(stmt, ChunkingStrategy)

            result = await self.session.execute(stmt)
            chunk_strategy = result.scalar_one_or_none()

            if not chunk_strategy:
                return {
                    "success": False,
                    "message": f"分块策略 '{strategy_code}' 不存在",
                }

            chunk_strategy.is_enable = is_enable
            await self.session.commit()
            await self.session.refresh(chunk_strategy)

            status_text = "启用" if is_enable else "禁用"
            return {
                "success": True,
                "message": f"分块策略{status_text}成功",
                "data": ChunkingStrategyRead.model_validate(chunk_strategy),
            }
        except Exception as e:
            await self.session.rollback()
            self.logger.error("%s分块策略失败 错误=%s", '启用' if is_enable else '禁用', e)
            raise

    @staticmethod
    def get_chunk_strategy_by_code_sync(
        db: Session, strategy_code: str
    ) -> ChunkingStrategy | None:
        """
        根据 strategy_code 查询对应的切块策略内容（同步版本）

        Args:
            db: 同步数据库会话
            strategy_code: 切块策略代码

        Returns:
            Optional[ChunkingStrategy]: 切块策略对象，如果不存在则返回 None
        """
        try:
            if strategy_code == "record":
                _ensure_record_strategy_sync(db)
            stmt = select(ChunkingStrategy).where(
                ChunkingStrategy.strategy_code == strategy_code
            )
            result = db.execute(stmt)
            return result.scalar_one_or_none()
        except Exception as e:
            logger.error("查询切块策略失败 strategy_code=%s 错误=%s", strategy_code, e)
            raise

    async def get_chunk_strategy_by_code(self, strategy_code: str) -> dict[str, Any]:
        """按策略代码查询单条（不启用也返回；返回 {success, data?}）"""
        try:
            stmt = select(ChunkingStrategy).where(
                ChunkingStrategy.strategy_code == strategy_code
            )
            stmt = self.filter_not_deleted(stmt, ChunkingStrategy)
            result = await self.session.execute(stmt)
            obj = result.scalar_one_or_none()
            if not obj:
                return {"success": False, "message": f"分块策略 '{strategy_code}' 不存在"}
            return {"success": True, "data": ChunkingStrategyRead.model_validate(obj)}
        except Exception as e:
            await self.session.rollback()
            self.logger.error("查询切块策略失败 strategy_code=%s 错误=%s", strategy_code, e)
            raise

    async def get_chunk_strategies_by_codes(
        self, strategy_codes: list[str]
    ) -> dict[str, Any]:
        """
        根据策略代码列表查询切块策略列表

        Args:
            strategy_codes: 策略代码列表

        Returns:
            包含切块策略列表的字典
        """
        try:
            if not strategy_codes:
                return {
                    "success": True,
                    "data": [],
                }

            stmt = select(ChunkingStrategy).where(
                ChunkingStrategy.strategy_code.in_(strategy_codes),
                ChunkingStrategy.is_enable,
            )
            stmt = self.filter_not_deleted(stmt, ChunkingStrategy)

            result = await self.session.execute(stmt)
            chunk_strategies = result.scalars().all()

            strategy_dict = {
                cs.strategy_code: ChunkingStrategyRead.model_validate(cs)
                for cs in chunk_strategies
            }

            items = [
                strategy_dict[code] for code in strategy_codes if code in strategy_dict
            ]

            return {
                "success": True,
                "data": items,
            }
        except Exception as e:
            self.logger.error("根据策略代码列表查询切块策略失败 strategy_codes=%s 错误=%s", strategy_codes, e)
            raise

    async def _ensure_record_strategy(self) -> None:
        stmt = select(ChunkingStrategy).where(ChunkingStrategy.strategy_code == "record")
        result = await self.session.execute(stmt)
        if result.scalar_one_or_none():
            return
        self.session.add(ChunkingStrategy(**RECORD_CHUNK_STRATEGY_SEED))
        await self.session.commit()

    async def soft_delete_by_code(self, strategy_code: str) -> bool:
        """按策略代码软删除（批量操作 delete 用），返回是否命中"""
        try:
            stmt = select(ChunkingStrategy).where(
                ChunkingStrategy.strategy_code == strategy_code
            )
            stmt = self.filter_not_deleted(stmt, ChunkingStrategy)
            result = await self.session.execute(stmt)
            obj = result.scalar_one_or_none()
            if not obj:
                return False
            await self.soft_delete(obj, self.session)
            return True
        except Exception as e:
            await self.session.rollback()
            self.logger.error("按代码软删除分块策略失败 code=%s 错误=%s", strategy_code, e)
            raise

    async def delete_chunkingstrategy(self, id: int) -> dict[str, Any]:
        """软删除记录"""
        try:
            obj = await self.get_by_id(ChunkingStrategy, id, include_deleted=False)
            if not obj:
                return {"success": False, "message": "记录不存在"}
            await self.soft_delete(obj, self.session)
            return {"success": True, "message": "记录已删除"}
        except Exception as e:
            await self.session.rollback()
            self.logger.error("删除记录失败 错误=%s", e)
            raise

    async def restore_chunkingstrategy(self, id: int) -> dict[str, Any]:
        """恢复已删除的记录"""
        try:
            from sqlalchemy import and_
            stmt = select(ChunkingStrategy).where(
                and_(
                    ChunkingStrategy.id == id,
                    ChunkingStrategy.deleted_flag,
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
            self.logger.error("恢复记录失败 错误=%s", e)
            raise
