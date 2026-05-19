"""
Rerank 模型服务层
提供 Rerank 模型的业务逻辑处理
"""

from typing import Any, Dict, Optional

from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.logging import setup_logger
from src.models.rerank_config import RerankConfig
from src.schemas.resource.req.rerank_config_req import RerankConfigCreate, RerankConfigUpdate
from src.schemas.resource.resp.rerank_config_resp import RerankConfigRead
from src.services.common.base_service import BaseService

logger = setup_logger(__name__)


class RerankConfigService(BaseService):
    """Rerank 模型服务类"""

    def __init__(self, session: AsyncSession):
        """
        初始化服务

        Args:
            session: 数据库会话
        """
        super().__init__(session)

    async def get_rerank_configs_paginated(
        self, page: int = 1, page_size: int = 20, provider: str = None
    ) -> Dict[str, Any]:
        """
        分页查询 Rerank 模型列表

        Args:
            page: 页码，从1开始
            page_size: 每页数量，默认20
            provider: 供应商名称，用于筛选（可选）

        Returns:
            包含 Rerank 模型列表和分页信息的字典
        """
        try:
            # 计算偏移量
            offset = (page - 1) * page_size

            # 构建查询条件
            where_conditions = []
            if provider:
                where_conditions.append(RerankConfig.provider == provider)

            # 查询总数
            count_stmt = select(func.count()).select_from(RerankConfig)
            # 添加软删除过滤
            count_stmt = self.filter_not_deleted(count_stmt, RerankConfig)
            if where_conditions:
                count_stmt = count_stmt.where(and_(*where_conditions))
            count_result = await self.session.execute(count_stmt)
            total = count_result.scalar() or 0

            # 查询分页数据（按 id 排序）
            stmt = select(RerankConfig).order_by(RerankConfig.id)
            # 添加软删除过滤
            stmt = self.filter_not_deleted(stmt, RerankConfig)
            if where_conditions:
                stmt = stmt.where(and_(*where_conditions))
            stmt = stmt.offset(offset).limit(page_size)

            result = await self.session.execute(stmt)
            rerank_configs = result.scalars().all()

            # 转换为响应模型
            items = [RerankConfigRead.model_validate(rc) for rc in rerank_configs]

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
            self.logger.error(f"分页查询 Rerank 模型失败: {str(e)}")
            raise

    async def create_rerank_config(
        self, rerank_config_data: RerankConfigCreate
    ) -> Dict[str, Any]:
        """
        创建新的 Rerank 模型

        Args:
            rerank_config_data: Rerank 模型创建数据

        Returns:
            包含创建结果和数据的字典
        """
        try:
            # 检查 (provider, model_name) 是否已存在
            stmt = select(RerankConfig).where(
                and_(
                    RerankConfig.provider == rerank_config_data.provider,
                    RerankConfig.model_name == rerank_config_data.model_name,
                )
            )
            # 添加软删除过滤
            stmt = self.filter_not_deleted(stmt, RerankConfig)

            result = await self.session.execute(stmt)
            existing = result.scalar_one_or_none()

            if existing:
                return {
                    "success": False,
                    "message": f"Rerank 模型 '{rerank_config_data.provider}/{rerank_config_data.model_name}' 已存在",
                }

            # 创建新记录
            new_rerank_config = RerankConfig(**rerank_config_data.model_dump())
            self.session.add(new_rerank_config)
            await self.session.commit()
            await self.session.refresh(new_rerank_config)

            return {
                "success": True,
                "message": "Rerank 模型创建成功",
                "data": RerankConfigRead.model_validate(new_rerank_config),
            }
        except Exception as e:
            await self.session.rollback()
            self.logger.error(f"创建 Rerank 模型失败: {str(e)}")
            raise

    async def update_rerank_config(
        self, provider: str, model_name: str, rerank_config_data: RerankConfigUpdate
    ) -> Dict[str, Any]:
        """
        更新 Rerank 模型

        Args:
            provider: 供应商标识（业务主键的一部分）
            model_name: 模型技术名称（业务主键的一部分）
            rerank_config_data: Rerank 模型更新数据

        Returns:
            包含更新结果和数据的字典
        """
        try:
            # 查找要更新的记录
            stmt = select(RerankConfig).where(
                and_(
                    RerankConfig.provider == provider,
                    RerankConfig.model_name == model_name,
                )
            )
            # 添加软删除过滤
            stmt = self.filter_not_deleted(stmt, RerankConfig)

            result = await self.session.execute(stmt)
            rerank_config = result.scalar_one_or_none()

            if not rerank_config:
                return {
                    "success": False,
                    "message": f"Rerank 模型 '{provider}/{model_name}' 不存在",
                }

            # 更新字段（只更新提供的字段，但排除 is_enabled 字段）
            update_data = rerank_config_data.model_dump(exclude_unset=True)
            # 不允许通过更新接口修改启用/禁用状态
            update_data.pop("is_enabled", None)
            for field, value in update_data.items():
                setattr(rerank_config, field, value)

            await self.session.commit()
            await self.session.refresh(rerank_config)

            return {
                "success": True,
                "message": "Rerank 模型更新成功",
                "data": RerankConfigRead.model_validate(rerank_config),
            }
        except Exception as e:
            await self.session.rollback()
            self.logger.error(f"更新 Rerank 模型失败: {str(e)}")
            raise

    async def toggle_enable_status(
        self, provider: str, model_name: str, is_enabled: bool
    ) -> Dict[str, Any]:
        """
        启用或禁用 Rerank 模型

        Args:
            provider: 供应商标识（业务主键的一部分）
            model_name: 模型技术名称（业务主键的一部分）
            is_enabled: 是否启用，True表示启用，False表示禁用

        Returns:
            包含操作结果和数据的字典
        """
        try:
            # 查找要更新的记录
            stmt = select(RerankConfig).where(
                and_(
                    RerankConfig.provider == provider,
                    RerankConfig.model_name == model_name,
                )
            )
            # 添加软删除过滤
            stmt = self.filter_not_deleted(stmt, RerankConfig)

            result = await self.session.execute(stmt)
            rerank_config = result.scalar_one_or_none()

            if not rerank_config:
                return {
                    "success": False,
                    "message": f"Rerank 模型 '{provider}/{model_name}' 不存在",
                }

            # 更新启用状态
            rerank_config.is_enabled = is_enabled
            await self.session.commit()
            await self.session.refresh(rerank_config)

            status_text = "启用" if is_enabled else "禁用"
            return {
                "success": True,
                "message": f"Rerank 模型{status_text}成功",
                "data": RerankConfigRead.model_validate(rerank_config),
            }
        except Exception as e:
            await self.session.rollback()
            self.logger.error(
                f"{'启用' if is_enabled else '禁用'}Rerank 模型失败: {str(e)}"
            )
            raise

    async def get_rerank_config_by_model_name(
        self, model_name: str
    ) -> Optional[RerankConfigRead]:
        """
        根据 model_name 查询 Rerank 模型

        Args:
            model_name: 模型技术名称

        Returns:
            RerankConfigRead 或 None
        """
        try:
            # 查询启用且匹配 model_name 的模型
            stmt = select(RerankConfig).where(
                and_(
                    RerankConfig.model_name == model_name,
                    RerankConfig.is_enabled == True,
                )
            )
            # 添加软删除过滤
            stmt = self.filter_not_deleted(stmt, RerankConfig)

            result = await self.session.execute(stmt)
            rerank_config = result.scalar_one_or_none()

            if rerank_config:
                return RerankConfigRead.model_validate(rerank_config)
            return None
        except Exception as e:
            self.logger.error(f"查询 Rerank 模型失败: {str(e)}")
            raise

    async def get_rerank_configs_by_local(
        self, is_local: bool = True, page: int = 1, page_size: int = 100
    ) -> Dict[str, Any]:
        """
        查询本地/远程 Rerank 模型列表

        Args:
            is_local: 是否为本地模型，True 表示本地模型
            page: 页码，从1开始
            page_size: 每页数量

        Returns:
            包含 Rerank 模型列表和分页信息的字典
        """
        try:
            # 计算偏移量
            offset = (page - 1) * page_size

            # 构建查询条件
            where_conditions = [
                RerankConfig.is_local == is_local,
                RerankConfig.is_enabled == True,
            ]

            # 查询总数
            count_stmt = select(func.count()).select_from(RerankConfig).where(
                and_(*where_conditions)
            )
            # 添加软删除过滤
            count_stmt = self.filter_not_deleted(count_stmt, RerankConfig)
            count_result = await self.session.execute(count_stmt)
            total = count_result.scalar() or 0

            # 查询分页数据（按 provider, model_name 排序）
            stmt = (
                select(RerankConfig)
                .order_by(RerankConfig.provider, RerankConfig.model_name)
                .where(and_(*where_conditions))
                .offset(offset)
                .limit(page_size)
            )
            # 添加软删除过滤
            stmt = self.filter_not_deleted(stmt, RerankConfig)

            result = await self.session.execute(stmt)
            rerank_configs = result.scalars().all()

            # 转换为响应模型
            items = [RerankConfigRead.model_validate(rc) for rc in rerank_configs]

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
            self.logger.error(f"查询 Rerank 模型列表失败: {str(e)}")
            raise

    async def delete_rerank_config(
        self, provider: str, model_name: str
    ) -> Dict[str, Any]:
        """
        软删除 Rerank 模型

        Args:
            provider: 供应商标识
            model_name: 模型名称

        Returns:
            包含操作结果的字典
        """
        try:
            # 查找要删除的记录
            stmt = select(RerankConfig).where(
                and_(
                    RerankConfig.provider == provider,
                    RerankConfig.model_name == model_name,
                )
            )
            # 添加软删除过滤
            stmt = self.filter_not_deleted(stmt, RerankConfig)

            result = await self.session.execute(stmt)
            rerank_config = result.scalar_one_or_none()

            if not rerank_config:
                return {
                    "success": False,
                    "message": f"Rerank 模型 '{provider}/{model_name}' 不存在",
                }

            # 软删除
            await self.soft_delete(rerank_config, self.session)

            return {
                "success": True,
                "message": f"Rerank 模型 '{provider}/{model_name}' 已删除",
            }
        except Exception as e:
            await self.session.rollback()
            self.logger.error(f"删除 Rerank 模型失败: {str(e)}")
            raise

    async def restore_rerank_config(
        self, provider: str, model_name: str
    ) -> Dict[str, Any]:
        """
        恢复已删除的 Rerank 模型

        Args:
            provider: 供应商标识
            model_name: 模型名称

        Returns:
            包含操作结果和数据的字典
        """
        try:
            # 查找已删除的记录（不使用软删除过滤）
            stmt = select(RerankConfig).where(
                and_(
                    RerankConfig.provider == provider,
                    RerankConfig.model_name == model_name,
                    RerankConfig.deleted_flag == True,
                )
            )
            result = await self.session.execute(stmt)
            rerank_config = result.scalar_one_or_none()

            if not rerank_config:
                return {
                    "success": False,
                    "message": f"未找到已删除的 Rerank 模型 '{provider}/{model_name}'",
                }

            # 恢复
            await self.restore(rerank_config, self.session)

            return {
                "success": True,
                "message": f"Rerank 模型 '{provider}/{model_name}' 已恢复",
                "data": RerankConfigRead.model_validate(rerank_config),
            }
        except Exception as e:
            await self.session.rollback()
            self.logger.error(f"恢复 Rerank 模型失败: {str(e)}")
            raise
