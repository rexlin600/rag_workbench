"""
分块策略服务层
提供分块策略的业务逻辑处理
"""

from typing import Any, Dict, List, Optional

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session

from src.core.logging import setup_logger
from src.services.common.base_service import BaseService
from src.models.chunking_strategy import ChunkingStrategy
from src.schemas.resource.req.chunking_strategy_req import ChunkingStrategyCreate, ChunkingStrategyUpdate
from src.schemas.resource.resp.chunking_strategy_resp import ChunkingStrategyRead

logger = setup_logger(__name__)


class ChunkStrategyService(BaseService):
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
    ) -> Dict[str, Any]:
        """
        分页查询分块策略列表

        Args:
            page: 页码，从1开始
            page_size: 每页数量，默认20

        Returns:
            包含分块策略列表和分页信息的字典
        """
        try:
            # 计算偏移量
            offset = (page - 1) * page_size

            # 查询总数
            count_stmt = select(func.count()).select_from(ChunkingStrategy)
            # 添加软删除过滤
            count_stmt = self.filter_not_deleted(count_stmt, ChunkingStrategy)
            count_result = await self.session.execute(count_stmt)
            total = count_result.scalar() or 0

            # 查询分页数据（按 id 排序）
            stmt = select(ChunkingStrategy)
            # 添加软删除过滤
            stmt = self.filter_not_deleted(stmt, ChunkingStrategy)
            stmt = stmt.order_by(ChunkingStrategy.id).offset(offset).limit(page_size)
            result = await self.session.execute(stmt)
            chunk_strategies = result.scalars().all()

            # 转换为响应模型
            items = [ChunkingStrategyRead.model_validate(cs) for cs in chunk_strategies]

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
            self.logger.error(f"分页查询分块策略失败: {str(e)}")
            raise

    async def create_chunk_strategy(
        self, chunk_strategy_data: ChunkingStrategyCreate
    ) -> Dict[str, Any]:
        """
        创建新的分块策略

        Args:
            chunk_strategy_data: 分块策略创建数据

        Returns:
            包含创建结果和数据的字典
        """
        try:
            # 检查 strategy_code 是否已存在
            stmt = select(ChunkingStrategy).where(
                ChunkingStrategy.strategy_code == chunk_strategy_data.strategy_code
            )
            # 添加软删除过滤
            stmt = self.filter_not_deleted(stmt, ChunkingStrategy)

            result = await self.session.execute(stmt)
            existing = result.scalar_one_or_none()

            if existing:
                return {
                    "success": False,
                    "message": f"分块策略代码 '{chunk_strategy_data.strategy_code}' 已存在",
                }

            # 创建新记录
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
            self.logger.error(f"创建分块策略失败: {str(e)}")
            raise

    async def update_chunk_strategy(
        self, strategy_code: str, chunk_strategy_data: ChunkingStrategyUpdate
    ) -> Dict[str, Any]:
        """
        更新分块策略

        Args:
            strategy_code: 分块策略代码（业务主键）
            chunk_strategy_data: 分块策略更新数据

        Returns:
            包含更新结果和数据的字典
        """
        try:
            # 查找要更新的记录
            stmt = select(ChunkingStrategy).where(
                ChunkingStrategy.strategy_code == strategy_code
            )
            # 添加软删除过滤
            stmt = self.filter_not_deleted(stmt, ChunkingStrategy)

            result = await self.session.execute(stmt)
            chunk_strategy = result.scalar_one_or_none()

            if not chunk_strategy:
                return {
                    "success": False,
                    "message": f"分块策略 '{strategy_code}' 不存在",
                }

            # 更新字段（只更新提供的字段，但排除 is_enable 字段）
            update_data = chunk_strategy_data.model_dump(exclude_unset=True)
            # 不允许通过更新接口修改启用/禁用状态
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
            self.logger.error(f"更新分块策略失败: {str(e)}")
            raise

    async def toggle_enable_status(
        self, strategy_code: str, is_enable: bool
    ) -> Dict[str, Any]:
        """
        启用或禁用分块策略

        Args:
            strategy_code: 分块策略代码（业务主键）
            is_enable: 是否启用，True表示启用，False表示禁用

        Returns:
            包含操作结果和数据的字典
        """
        try:
            # 查找要更新的记录
            stmt = select(ChunkingStrategy).where(
                ChunkingStrategy.strategy_code == strategy_code
            )
            # 添加软删除过滤
            stmt = self.filter_not_deleted(stmt, ChunkingStrategy)

            result = await self.session.execute(stmt)
            chunk_strategy = result.scalar_one_or_none()

            if not chunk_strategy:
                return {
                    "success": False,
                    "message": f"分块策略 '{strategy_code}' 不存在",
                }

            # 更新启用状态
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
            self.logger.error(
                f"{'启用' if is_enable else '禁用'}分块策略失败: {str(e)}"
            )
            raise

    @staticmethod
    def get_chunk_strategy_by_code_sync(
        db: Session, strategy_code: str
    ) -> Optional[ChunkingStrategy]:
        """
        根据 strategy_code 查询对应的切块策略内容（同步版本）

        Args:
            db: 同步数据库会话
            strategy_code: 切块策略代码

        Returns:
            Optional[ChunkingStrategy]: 切块策略对象，如果不存在则返回 None
        """
        try:
            stmt = select(ChunkingStrategy).where(
                ChunkingStrategy.strategy_code == strategy_code
            )
            result = db.execute(stmt)
            return result.scalar_one_or_none()
        except Exception as e:
            logger.error(
                f"查询切块策略失败: strategy_code={strategy_code}, 错误={str(e)}"
            )
            raise

    async def get_chunk_strategies_by_codes(
        self, strategy_codes: List[str]
    ) -> Dict[str, Any]:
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

            # 查询指定策略代码的所有启用策略
            stmt = select(ChunkingStrategy).where(
                ChunkingStrategy.strategy_code.in_(strategy_codes),
                ChunkingStrategy.is_enable == True,
            )
            # 添加软删除过滤
            stmt = self.filter_not_deleted(stmt, ChunkingStrategy)

            result = await self.session.execute(stmt)
            chunk_strategies = result.scalars().all()

            # 转换为字典，以 strategy_code 为键
            strategy_dict = {
                cs.strategy_code: ChunkingStrategyRead.model_validate(cs)
                for cs in chunk_strategies
            }

            # 按照传入的 strategy_codes 顺序排序
            items = [
                strategy_dict[code] for code in strategy_codes if code in strategy_dict
            ]

            return {
                "success": True,
                "data": items,
            }
        except Exception as e:
            self.logger.error(
                f"根据策略代码列表查询切块策略失败: strategy_codes={strategy_codes}, 错误={str(e)}"
            )
            raise

    async def delete_chunkingstrategy(self, id: int) -> Dict[str, Any]:
        """
        软删除记录

        Args:
            id: 记录ID

        Returns:
            包含操作结果的字典
        """
        try:
            # 查找要删除的记录
            obj = await self.get_by_id(ChunkingStrategy, id, include_deleted=False)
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

    async def restore_chunkingstrategy(self, id: int) -> Dict[str, Any]:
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
            stmt = select(ChunkingStrategy).where(
                and_(
                    ChunkingStrategy.id == id,
                    ChunkingStrategy.deleted_flag == True,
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
